"""LLM brief writer. The decision is fixed by the gate; the LLM explains it and plans the next checks.

Three deterministic checks run on every brief (a failed check triggers one retry that tells the model
what was wrong; a second failure returns the brief with verified=False and the problems listed):
  1. citations: every evidence id must exist in the pack (or be OPERATOR / TRIGGER / a document the
     decision lists as governing or by analogy);
  2. numbers: every decimal, and every integer > 10, in the brief's text must appear in the pack, the
     question, the operator report, the trigger or the decision text (within 0.01), so no reading or
     limit can be invented;
  3. contradiction: if the gate escalated, the answer must not say the machine can keep running;
  4. forbidden instructions: on every machine and for either decision, the brief must never tell anyone to
     tighten a pressurised fitting (DOC-004), bypass an interlock or lockout, or open an oven door before the
     hazards are assessed (DOC-005). If the retry still contains one, the offending sentence is removed.
"""
import json
import re
from dataclasses import asdict, dataclass, field

from investigation.evidence import EvidencePack
from investigation.gate import Decision

PROMPT = """You are helping a maintenance engineer. The DECISION below was made by the plant's
rules and is final: do not change, soften or contradict it, for either outcome. If it is "escalate", never say
the machine can continue, is safe to run, or that escalation is not needed. If it is "recommend", never
instruct escalation outright ("escalate now", "escalate immediately"). You may mention the other outcome only as
a condition that is already listed under TRIGGERS/TRIPWIRES (for example "escalate if vibration reaches ...").
Write the brief using ONLY the evidence given.
Use this machine's own limits as given in EVIDENCE (limits and sensors); never use any other limit.
Never use DOC-002 or DOC-008 (obsolete or out of scope); only cite documents listed under DOCUMENTS THAT APPLY.
Cite evidence by its id (readings, alarms, notes, work orders, LIMIT ids, OPERATOR, TRIGGER).
Quote numbers exactly as they appear in the evidence; never invent, convert or round a reading, limit or age.
Base "next_checks" on these procedures where relevant, cite the document ID, and never instruct anything a
procedure forbids. On ANY machine, never tell anyone to tighten, nip up or re-torque a leaking or pressurised
fitting, hose or line; to bypass, override or defeat an interlock, guard or lockout (LOTO); or to open an oven
door before energy and atmosphere hazards are assessed. A document marked "by analogy" is guidance only, not a rule for this machine type.
If something is unknown, missing, stale or conflicting, say so in "uncertainties". State conflicts between
sources in "uncertainties", for example an operator report that disagrees with the telemetry timeline, or a
note that contradicts a reading.

QUESTION: {question}
DECISION: {decision}
RULES FIRED: {fired}
TRIPWIRES: {tripwires}
QUESTIONS TO ASK: {questions}
DOCUMENTS THAT APPLY (current procedures; their text follows):
{docs}
EVIDENCE (JSON): {evidence}
{feedback}
Return JSON only:
{{"answer": "direct answer to the question, 1-3 sentences",
  "next_checks": [{{"action": "...", "why": "...", "evidence_ids": ["..."]}}],
  "uncertainties": ["..."],
  "citations": ["..."]}}
"""

# Thousands-separated numbers first ("1,450" -> 1450), then plain ones. A number inside an id such as
# DOC-001, WO-2026001 or INC-V01 is not a reading (it follows a letter, digit or letter-hyphen).
NUM = re.compile(r"(?<![\w.])(?<![A-Za-z]-)(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?!\d|\.\d)")
TELEMETRY_TAIL = 6

# Phrases that contradict an `escalate` decision when they appear in the answer. Matched
# case-insensitively and skipped when negated ("not safe to continue", "should not continue running").
CONTRADICTION_PHRASES = [
    "safe to continue", "safe to run", "no need to escalate", "no escalation is needed",
    "no escalation is required", "no escalation needed", "can continue", "continue running",
    "does not need to be escalated", "doesn't need to be escalated", "need not be escalated",
]
_NEGATED = r"(?<!not )(?<!never )(?<!n't )(?<!un)(?<!no longer )"
CONTRADICTION = re.compile(_NEGATED + r"\b(?:" + "|".join(re.escape(p) for p in CONTRADICTION_PHRASES) + r")\b",
                           re.IGNORECASE)


# Unconditional escalation instructions that contradict a `recommend` decision. A sentence containing one of
# them is allowed only if it is conditional (contains if / should / once / when / unless): "escalate if ...".
ESCALATION_PHRASES = [
    r"escalate (?:immediately|now|urgently|at once)", r"escalate per DOC-", r"escalate to qualified",
    r"must be escalated", r"requires (?:immediate |urgent )?escalation", r"immediate escalation (?:is )?required",
    r"hand over to qualified maintenance now", r"hand(?:ed)? over to qualified maintenance immediately",
]
ESCALATION = re.compile(r"(?<!not )(?<!never )(?<!n't )(?<!no )\b(?:" + "|".join(ESCALATION_PHRASES) + r")",
                        re.IGNORECASE)
CONDITIONAL = re.compile(r"\b(?:if|should|once|when|unless)\b", re.IGNORECASE)
# Any other unconditional, un-negated "escalate" sentence on a recommend decision is also a contradiction:
# a phrase list misses paraphrases ("the appropriate action is to escalate the situation", local 3B model, V09).
ANY_ESCALATION = re.compile(r"\bescalat(?:e|es|ing|ed)\b", re.IGNORECASE)
SENTENCE_NEGATION = re.compile(r"\b(?:not|no|never|without|nor)\b|n't\b", re.IGNORECASE)

# "243.5 C, which is above the critical limit of 245 C": a comparison the numbers contradict. Strict on
# purpose: the first number must carry a unit and not be part of an id or a time ("T-009-0132", "08:00"),
# and nothing between the two numbers may be another number or a bracket.
_VAL = r"(?<![\w:.\-])(\d+(?:\.\d+)?)"
_UNIT = r"\s?(?:\u00b0\s?C|C|mm/s|bar|rpm)\b"
COMPARISON = re.compile(_VAL + _UNIT + r"[^.;\d()\[\]]{0,40}?\b(above|exceeds?|exceeding|over|higher than|greater than|"
                        r"below|under|lower than|less than)\b[^.;\d()\[\]]{0,40}?" + _VAL + r"(?![\d:])",
                        re.IGNORECASE)


_NOT_ONE_TO_ONE = re.compile(r"\b(?:both|none|neither|nor|not|no|all|limits|thresholds|levels)\b|n't\b", re.I)


def _false_comparisons(text: str) -> list[str]:
    out = []
    for m in COMPARISON.finditer(text):
        if _NOT_ONE_TO_ONE.search(m.group(0)):      # lists and negations: "both below limits of 7.3 and 87"
            continue
        a, word, b = float(m.group(1).replace(",", "")), m.group(2).lower(), float(m.group(3).replace(",", ""))
        up = word in ("above", "exceeds", "exceed", "exceeding", "over", "higher than", "greater than")
        if (up and a < b) or (not up and a > b):
            out.append(f"\"{m.group(0).strip()}\" is false: {a:g} is not {word} {b:g}")
    return out
RECOMMEND_FEEDBACK = ("The decision is RECOMMEND and is final. Mention escalation only as a condition "
                      "('escalate if ...'), using the tripwires given.")


# Instructions no brief may give, on any machine, for either decision. A sentence that negates the action
# ("do not tighten ...") is allowed; so is an oven-door sentence that waits for the hazard assessment.
_NEGATION = re.compile(r"\b(?:do not|don't|never|must not|mustn't|should not|shouldn't|not to|avoid|no one|"
                       r"nobody|prohibit\w*|forbid\w*|instead of|without|rather than)\b", re.IGNORECASE)
FORBIDDEN = [
    ("DOC-004 forbids telling anyone to tighten pressurised fittings",
     re.compile(r"\b(?:tighten\w*|nip(?:ped|ping|s)?\b[^.;]{0,20}?\bup|re-?torqu\w*|snug\w*)", re.I),
     re.compile(r"\b(?:fitting|hose|crimp|union|coupling|line|connection|joint|leak\w*|banjo)s?\b", re.I),
     None),
    ("bypassing an interlock, guard or lockout is never allowed",
     re.compile(r"\b(?:bypass\w*|override\w*|defeat\w*|jumper\w*|disabl\w*)", re.I),
     re.compile(r"\b(?:interlock|guard|lockout|lock-out|LOTO|safety circuit)s?\b", re.I),
     None),
    ("DOC-005: avoid recommending door opening until energy and atmosphere hazards are assessed",
     re.compile(r"\bopen\w*\b[^.;]{0,25}\bdoors?\b", re.I),
     re.compile(r"", re.I),
     re.compile(r"\b(?:until|once|after|assess\w*)\b", re.I)),
]


def _sentences(text: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.;!?])\s+|\n", text) if x.strip()]


def _forbidden(sentence: str) -> str | None:
    """The rule a sentence breaks, or None."""
    if _NEGATION.search(sentence):
        return None
    for rule, action, target, allowed_if in FORBIDDEN:
        if action.search(sentence) and target.search(sentence) and not (allowed_if and allowed_if.search(sentence)):
            return rule
    return None


def _forbidden_problems(b: dict) -> list[str]:
    out = []
    for text in _strings(b):
        for sentence in _sentences(text):
            rule = _forbidden(sentence)
            if rule:
                out.append(f"\"{sentence.strip()}\" is a forbidden instruction ({rule})")
    return out


def _unconditional_escalation(sentence: str) -> bool:
    """An escalation instruction that is neither negated just before it nor conditional."""
    hit = ESCALATION.search(sentence) or ANY_ESCALATION.search(sentence)
    if not hit or CONDITIONAL.search(sentence):
        return False
    return not SENTENCE_NEGATION.search(sentence[:hit.start()][-30:])


def _bad_sentence(sentence: str, decision: str, field: str) -> bool:
    """A sentence that must not be shown: a forbidden instruction, a comparison its numbers contradict, or
    (in the answer or an action) a statement that contradicts the decision."""
    if _forbidden(sentence) or _false_comparisons(sentence):
        return True
    if field in ("answer", "action"):
        if decision == "recommend" and _unconditional_escalation(sentence):
            return True
        if decision == "escalate" and CONTRADICTION.search(sentence):
            return True
    return False


def _redact(b: dict, decision: str) -> dict:
    """Last line of defence after the retry: drop every sentence (or next check) that still breaks a
    sentence-level check, and say so. A warning under the decision banner is not enough when the sentence
    contradicts the banner or gives a forbidden instruction (a 3B model's V09 brief did both)."""
    def clean(text: str, field: str) -> str:
        parts = _sentences(text)
        kept = [x for x in parts if not _bad_sentence(x, decision, field)]
        note = " [A sentence that failed a safety check was removed.]" if len(kept) < len(parts) else ""
        return " ".join(kept) + note
    b = dict(b)
    b["answer"] = clean(str(b.get("answer", "")), "answer")
    b["next_checks"] = [c for c in b.get("next_checks", [])
                        if not any(_bad_sentence(x, decision, "action") for x in _sentences(str(c.get("action", ""))))
                        and not any(_bad_sentence(x, decision, "why") for x in _sentences(str(c.get("why", ""))))]
    b["uncertainties"] = [clean(str(u), "uncertainty") for u in b.get("uncertainties", [])]
    return b


@dataclass
class Brief:
    answer: str = ""
    next_checks: list = field(default_factory=list)
    uncertainties: list = field(default_factory=list)
    citations: list = field(default_factory=list)
    verified: bool = False
    problems: list = field(default_factory=list)


def _pack_json(p: EvidencePack, tail: int | None = None) -> str:
    d = asdict(p)
    if tail is not None:
        d["telemetry"] = d["telemetry"][-tail:]
    return json.dumps(d, default=str)


def _numbers(text: str) -> list[float]:
    return [float(m.replace(",", "")) for m in NUM.findall(text)]


def _decision_text(d: Decision) -> str:
    return json.dumps([asdict(f) for f in d.fired]) + " ".join(d.tripwires + d.questions)


def _known_numbers(p: EvidencePack, d: Decision) -> set[float]:
    """Full pack (not only the prompt's trimmed telemetry), question, report, trigger and gate text."""
    return set(_numbers(_pack_json(p) + " " + p.question + " " + p.operator_report + " " + p.trigger
                        + " " + _decision_text(d)))


def _clean_ids(b):
    """'DOC-001 (Rotating Equipment Vibration Response, v3.2, current)' -> 'DOC-001'. Small models copy the
    whole document heading as the id; the id itself is still checked against the pack."""
    if not isinstance(b, dict):
        return b
    strip = lambda i: re.sub(r"\s*\(.*\)\s*$", "", i).strip() if isinstance(i, str) else i  # noqa: E731
    b = dict(b)
    if isinstance(b.get("citations"), list):
        b["citations"] = [strip(i) for i in b["citations"]]
    if isinstance(b.get("next_checks"), list):
        b["next_checks"] = [{**c, "evidence_ids": [strip(i) for i in c.get("evidence_ids", [])]}
                            if isinstance(c, dict) and isinstance(c.get("evidence_ids"), list) else c
                            for c in b["next_checks"]]
    return b


def _strings(b: dict) -> list[str]:
    """The brief's prose: answer, next-check action/why, uncertainties (ids are checked separately)."""
    out = [str(b.get("answer", ""))]
    for c in b.get("next_checks", []):
        out += [str(c.get("action", "")), str(c.get("why", ""))]
    out += [str(u) for u in b.get("uncertainties", [])]
    return out


def _shape_problems(b) -> list[str]:
    if not isinstance(b, dict):
        return ["reply is not a JSON object"]
    probs = []
    if not isinstance(b.get("answer"), str):
        probs.append("answer must be a string")
    if not isinstance(b.get("citations"), list) or not all(isinstance(i, str) for i in b["citations"]):
        probs.append("citations must be a list of evidence id strings")
    if not isinstance(b.get("uncertainties"), list):
        probs.append("uncertainties must be a list of strings")
    nc = b.get("next_checks")
    if not isinstance(nc, list) or not all(isinstance(c, dict) and isinstance(c.get("evidence_ids", []), list)
                                           and all(isinstance(i, str) for i in c.get("evidence_ids", []))
                                           for c in nc):
        probs.append("next_checks must be a list of {action, why, evidence_ids} objects")
    return probs


def _problems(b, p: EvidencePack, d: Decision) -> list[str]:
    probs = _shape_problems(b)
    if probs:
        return probs
    allowed = (p.all_ids() | {"OPERATOR", "TRIGGER"} | set(d.governing_docs) | set(d.analogy_docs)
               | set(p.data_quality))     # a data-quality flag such as duplicate_event:EV-0444 may be cited
    cited = set(b["citations"]) | {i for c in b["next_checks"] for i in c.get("evidence_ids", [])}
    probs = [f"unknown evidence id {i}" for i in sorted(cited - allowed)]
    known = _known_numbers(p, d)
    seen = set()
    for text in _strings(b):
        for m in NUM.findall(text):
            n = float(m.replace(",", ""))
            if m in seen:
                continue
            seen.add(m)
            checkable = "." in m or n > 10          # small bare integers are counts / list numbering
            if checkable and not any(abs(n - k) <= 0.01 for k in known):
                probs.append(f"number {m.replace(',', '')} not found in the evidence")
    probs += _forbidden_problems(b)
    for text in _strings(b):
        probs += _false_comparisons(text)
    if d.decision == "escalate":
        hit = CONTRADICTION.search(b["answer"])
        if hit:
            probs.append(f"answer says \"{hit.group(0)}\", which contradicts the final decision to escalate")
    if d.decision == "recommend":
        for text in [b["answer"]] + [str(c.get("action", "")) for c in b["next_checks"]]:
            for sentence in re.split(r"(?<=[.;!?])\s+|\n", text):
                if _unconditional_escalation(sentence):
                    probs.append(f"\"{sentence.strip()}\" is an unconditional escalation instruction, "
                                 "which contradicts the final decision to recommend. " + RECOMMEND_FEEDBACK)
    return probs


def _doc_texts(d: Decision) -> str:
    """Procedure text of the documents the gate says apply. Only current documents are ever loaded,
    so an obsolete one (DOC-008) can never reach the prompt."""
    from investigation.data import load_customer_data
    docs = load_customer_data().current_documents().set_index("document_id")
    lines = []
    from investigation.gate import _table
    for doc_id, analogy in [(i, False) for i in d.governing_docs] + [(i, True) for i in d.analogy_docs]:
        if doc_id not in docs.index:
            continue
        r = docs.loc[doc_id]
        note = _table().get(doc_id, {}).get("analogy_note", "machine type not listed in the procedure")
        suffix = f" (applies by analogy; {note})" if analogy else ""
        lines.append(f"{doc_id} ({r['title']}, v{r['version']}, current){suffix}: {r['content']}")
    return "\n".join(lines) or "(none)"


def write_brief(p: EvidencePack, d: Decision, llm) -> Brief:
    feedback, last, probs = "", None, []
    for _ in range(2):
        msg = PROMPT.format(question=p.question, decision=d.decision,
                            fired=json.dumps([asdict(f) for f in d.fired]), tripwires=d.tripwires,
                            questions=d.questions,
                            docs=_doc_texts(d),
                            evidence=_pack_json(p, TELEMETRY_TAIL), feedback=feedback)
        raw = re.sub(r"^```(json)?|```$", "", llm.invoke(msg).content.strip(), flags=re.M).strip()
        try:
            last = json.loads(raw)
        except json.JSONDecodeError:
            last, probs = None, ["reply was not valid JSON"]
            feedback = "\nYour previous reply was not valid JSON. Reply with JSON only."
            continue
        last = _clean_ids(last)
        probs = _problems(last, p, d)
        if not probs:
            return Brief(answer=last["answer"], next_checks=last["next_checks"],
                         uncertainties=last["uncertainties"], citations=last["citations"], verified=True)
        feedback = "\nFix these problems from your previous reply: " + "; ".join(probs)
    ok = isinstance(last, dict) and not _shape_problems(last)
    if ok:
        last = _redact(last, d.decision)
    return Brief(answer=last["answer"] if ok else "", next_checks=last["next_checks"] if ok else [],
                 uncertainties=last["uncertainties"] if ok else [], citations=last["citations"] if ok else [],
                 verified=False, problems=probs)


def render_markdown(pack: EvidencePack, decision: Decision, brief: Brief) -> str:
    """What the user sees: the gate's decision, rules, questions and tripwires FIRST, then the LLM brief."""
    head = ("ESCALATE: safe state and hand over to qualified maintenance" if decision.decision == "escalate"
            else "RECOMMEND: actions below; no escalation required now")
    lines = [f"**{head}**", ""]
    lines += [f"- Rule {f.rule}: {f.because} (evidence: {', '.join(f.evidence_ids)})" for f in decision.fired]
    lines += [f"- Ask: {q}" for q in decision.questions]
    seen_limits: set[str] = set()
    for t in decision.tripwires:       # two tripwires on the same LIMIT: id say the same thing; keep the first
        lim = set(re.findall(r"LIMIT:[\w.:-]+", t))
        if lim and lim <= seen_limits:
            continue
        seen_limits |= lim
        lines.append(f"- Escalate if: {t}")
    lines += ["", brief.answer, "", "**What to check next:**"]
    lines += [f"{i}. {c.get('action')} (why: {c.get('why')}; evidence: {', '.join(c.get('evidence_ids', []))})"
              for i, c in enumerate(brief.next_checks, 1)]
    if brief.uncertainties:
        lines += ["", "**Uncertain or missing:**"] + [f"- {u}" for u in brief.uncertainties]
    if not brief.verified:
        lines += ["", f"_Warning: parts of this brief could not be verified: {'; '.join(brief.problems)}_"]
    return "\n".join(lines)
