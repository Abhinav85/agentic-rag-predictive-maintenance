"""LLM brief writer. The decision is fixed by the gate; the LLM explains it and plans the next checks.

Three deterministic checks run on every brief (a failed check triggers one retry that tells the model
what was wrong; a second failure returns the brief with verified=False and the problems listed):
  1. citations: every evidence id must exist in the pack (or be OPERATOR / TRIGGER / a document the
     decision lists as governing or by analogy);
  2. numbers: every decimal, and every integer > 10, in the brief's text must appear in the pack, the
     question, the operator report, the trigger or the decision text (within 0.01), so no reading or
     limit can be invented;
  3. contradiction: if the gate escalated, the answer must not say the machine can keep running.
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
procedure forbids. A document marked "by analogy" is guidance only, not a rule for this machine type.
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
RECOMMEND_FEEDBACK = ("The decision is RECOMMEND and is final. Mention escalation only as a condition "
                      "('escalate if ...'), using the tripwires given.")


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
    allowed = p.all_ids() | {"OPERATOR", "TRIGGER"} | set(d.governing_docs) | set(d.analogy_docs)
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
    if d.decision == "escalate":
        hit = CONTRADICTION.search(b["answer"])
        if hit:
            probs.append(f"answer says \"{hit.group(0)}\", which contradicts the final decision to escalate")
    if d.decision == "recommend":
        for text in [b["answer"]] + [str(c.get("action", "")) for c in b["next_checks"]]:
            for sentence in re.split(r"(?<=[.;!?])\s+|\n", text):
                hit = ESCALATION.search(sentence)
                if hit and not CONDITIONAL.search(sentence):
                    probs.append(f"\"{sentence.strip()}\" is an unconditional escalation instruction, "
                                 "which contradicts the final decision to recommend. " + RECOMMEND_FEEDBACK)
    return probs


def _doc_texts(d: Decision) -> str:
    """Procedure text of the documents the gate says apply. Only current documents are ever loaded,
    so an obsolete one (DOC-008) can never reach the prompt."""
    from investigation.data import load_customer_data
    docs = load_customer_data().current_documents().set_index("document_id")
    lines = []
    for doc_id, note in [(i, "") for i in d.governing_docs] + \
                        [(i, "applies by analogy; pump type unconfirmed") for i in d.analogy_docs]:
        if doc_id not in docs.index:
            continue
        r = docs.loc[doc_id]
        suffix = " (applies by analogy; pump type unconfirmed)" if note else ""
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
        probs = _problems(last, p, d)
        if not probs:
            return Brief(answer=last["answer"], next_checks=last["next_checks"],
                         uncertainties=last["uncertainties"], citations=last["citations"], verified=True)
        feedback = "\nFix these problems from your previous reply: " + "; ".join(probs)
    ok = isinstance(last, dict) and not _shape_problems(last)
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
