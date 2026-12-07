# investigation/observations.py: observation types plus quote-verified LLM extraction.
import json
import re
import sys
from dataclasses import dataclass, field

from investigation.evidence import EvidencePack

# Allowed values for each scalar field. Anything else (wrong case is fixed first) becomes "unknown",
# so an unexpected word such as "active" can never be read as a definite answer.
ALLOWED = {
    "abnormal_sound": {"yes", "no", "unknown"},
    "leak": {"confirmed", "suspected", "none", "unknown"},
    "smoke": {"yes", "no", "unknown"},
    "interlock_failed": {"yes", "no", "unknown"},
    "machine_state": {"running", "stopped", "paused", "isolated", "unknown"},
}

# Short names an extractor may use for a sensor -> the evidence pack's sensor keys.
SENSOR_ALIASES = {"vibration": "vibration_mm_s", "temperature": "temperature_c",
                  "pressure": "pressure_bar", "speed": "rpm"}


@dataclass
class Fact:
    value: str
    quote: str
    source_id: str           # note_id, or "OPERATOR" for the operator report


@dataclass
class IndependentReading:
    """A number from a handheld meter, probe or local gauge, quoted from a note or the operator report."""
    sensor: str              # vibration_mm_s / temperature_c / pressure_bar / rpm
    value: float
    quote: str
    source_id: str

    def __post_init__(self):
        name = str(self.sensor).strip().lower()
        self.sensor = SENSOR_ALIASES.get(name, name)
        self.value = float(self.value)


@dataclass
class StatedLimit:
    """A limit written in an incident text, e.g. "plate says min 120" for a machine whose asset register
    has no such limit. Used only when the register has none."""
    sensor: str              # pressure_bar / temperature_c / vibration_mm_s
    kind: str                # min / max / critical
    value: float
    quote: str
    source_id: str

    def __post_init__(self):
        name = str(self.sensor).strip().lower()
        self.sensor = SENSOR_ALIASES.get(name, name)
        self.kind = str(self.kind).strip().lower()
        self.value = float(self.value)


@dataclass
class Observations:
    ok: bool
    abnormal_sound: str = "unknown"          # yes / no / unknown
    leak: str = "unknown"                    # confirmed / suspected / none / unknown
    smoke: str = "unknown"                   # yes / no / unknown
    interlock_failed: str = "unknown"        # yes / no / unknown
    physical_signs: list[Fact] = field(default_factory=list)
    independent_confirmation: list[Fact] = field(default_factory=list)
    independent_readings: list[IndependentReading] = field(default_factory=list)
    sensor_doubt: list[Fact] = field(default_factory=list)
    normal_findings: list[Fact] = field(default_factory=list)   # "no knock", "cool to touch": never evidence of a fault
    stated_limits: list[StatedLimit] = field(default_factory=list)
    machine_state: str = "unknown"           # running / stopped / paused / isolated / unknown
    evidence: dict = field(default_factory=dict)   # field -> Fact backing a non-list value

    def __post_init__(self):
        self.ok = self.ok is True            # anything but a real True (e.g. the string "false") fails closed
        for name, allowed in ALLOWED.items():
            value = getattr(self, name)
            value = value.strip().lower() if isinstance(value, str) else "unknown"
            setattr(self, name, value if value in allowed else "unknown")


PROMPT = """Extract facts from these maintenance texts. Use ONLY what the texts say.
For every field you fill, give a SHORT VERBATIM quote and the source_id it came from.
If a text does not say it, use "unknown" (or an empty list).

TEXTS, in two groups. Each line is [id, timestamp] text.
Current-state fields (abnormal_sound, leak, smoke, interlock_failed, machine_state, physical_signs,
independent_confirmation, independent_readings) describe the machine NOW and must come ONLY from the
INCIDENT group. Never use the MACHINE HISTORY group for them. Only "sensor_doubt" may use MACHINE HISTORY.

{texts}

Return JSON only:
{{"abnormal_sound": {{"value": "yes|no|unknown", "quote": "", "source_id": ""}},
  "leak": {{"value": "confirmed|suspected|none|unknown", "quote": "", "source_id": ""}},
  "smoke": {{"value": "yes|no|unknown", "quote": "", "source_id": ""}},
  "interlock_failed": {{"value": "yes|no|unknown", "quote": "", "source_id": ""}},
  "machine_state": {{"value": "running|stopped|paused|isolated|unknown", "quote": "", "source_id": ""}},
  "physical_signs": [{{"value": "short name e.g. grinding, rattle, hot smell, relief valve lifted", "quote": "", "source_id": ""}}],
  "normal_findings": [{{"value": "e.g. no knock, cool to touch, mounts tight", "quote": "", "source_id": ""}}],
  "independent_confirmation": [{{"value": "e.g. handheld probe agrees", "quote": "", "source_id": ""}}],
  "independent_readings": [{{"sensor": "vibration_mm_s|temperature_c|pressure_bar|rpm", "value": 0.0, "quote": "", "source_id": ""}}],
  "stated_limits": [{{"sensor": "pressure_bar|temperature_c|vibration_mm_s", "kind": "min|max|critical", "value": 0.0, "quote": "", "source_id": ""}}],
  "sensor_doubt": [{{"value": "e.g. reading differs from handheld", "quote": "", "source_id": ""}}]}}

"physical_signs" are ABNORMAL signs that ARE present (grinding, heat, a leak, smoke, looseness). Never put a
normal, absent or negated finding there ("no knock", "no heat", "cool to touch", "mounts tight", "sounds normal"):
those go in "normal_findings".
"independent_confirmation" is only a statement that a second source AGREES the abnormal reading is real. A number
from a second instrument goes in "independent_readings" instead, whether it agrees or not.
"stated_limits" are limits written in the texts themselves (e.g. "plate says min 120"); the quote must contain
the number.

"interlock_failed" is "yes" only if a text says an interlock failed or did not act.
"independent_readings" are absolute values from a handheld meter, probe or local gauge (not differences such as
"+31C" over target); the quote must contain the number.
"""
SCALARS = ["abnormal_sound", "leak", "smoke", "interlock_failed", "machine_state"]
LISTS = ["physical_signs", "independent_confirmation", "sensor_doubt", "normal_findings"]
READING_SENSORS = ("vibration_mm_s", "temperature_c", "pressure_bar", "rpm")

# A number in free text: optional sign, then digits with optional thousands separators and decimals.
# Not inside a word or identifier ("P-101", "pump2").
_NUMBER = re.compile(r"(?<![\w.])(?<!\w-)([+\-\u00b1\u2212])?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?")
# Words right after a number that make it a difference or threshold rather than a reading.
_RELATIVE_AFTER = re.compile(
    r"^\s*[a-zA-Z/%\u00b0]{0,6}\s+(over|above|under|below|higher|lower|more|less|up|down|off|difference|delta|from|beyond)\b",
    re.I)


def _absolute_numbers(quote: str) -> list[float]:
    """Numbers in the quote that can be absolute readings: no +/- sign marking a difference, and not
    followed by 'over/above/...' wording. A leading '-' is kept as a negative absolute value."""
    out = []
    for m in _NUMBER.finditer(quote):
        sign, whole, frac = m.group(1), m.group(2), m.group(3) or ""
        if sign in ("+", "\u00b1"):
            continue
        if _RELATIVE_AFTER.match(quote[m.end():]):
            continue
        value = float(whole.replace(",", "") + frac)
        out.append(-value if sign in ("-", "\u2212") else value)
    return out


# A quote that reports something absent or normal is not a physical sign, whatever the model labelled it
# ("no knock, no heat", "arm cool to touch", "relief quiet"). Deliberately narrow: dropping a real sign is the
# unsafe direction, so only clear absence or normality cues are matched.
_SYMPTOM = (r"(?:knock\w*|noise|heat|leak\w*|smoke|smell|rattle|grinding|vibration|sound|signs?|damage|play|"
            r"drip\w*|oil|issues?|problems?|abnormal\w*)")
_NOT_A_SIGN = re.compile(
    r"\b(?:no|not|without|nothing|none)\b(?:\s+\w+){0,2}?\s+" + _SYMPTOM + r"\b"
    r"|\b(?:normal|fine|ok|okay|quiet|cool)\b", re.I)


def _is_sign(fact: Fact) -> bool:
    return not (_NOT_A_SIGN.search(fact.quote) or _NOT_A_SIGN.search(fact.value))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def _sources(p: EvidencePack) -> tuple[dict[str, str], dict[str, str]]:
    """(incident sources, history sources): the operator report, trigger and incident-linked notes
    describe the incident; other notes of the machine are history."""
    incident = {"OPERATOR": p.operator_report, "TRIGGER": p.trigger}
    incident.update({n.id: n.text for n in p.notes if n.incident_linked})
    history = {n.id: n.text for n in p.notes if not n.incident_linked}
    return incident, history


def _prompt_texts(p: EvidencePack) -> str:
    stamp = {n.id: str(n.ts) for n in p.notes}
    incident, history = _sources(p)
    lines = ["INCIDENT (current):"]
    lines += [f"[{k}, {stamp.get(k, 'incident start ' + str(p.opened_at))}] {v}" for k, v in incident.items()]
    lines += ["", "MACHINE HISTORY (past notes, with dates):"]
    lines += [f"[{k}, {stamp[k]}] {v}" for k, v in history.items()] or ["(none)"]
    return "\n".join(lines)


_PREFIX = re.compile(r"^\s*\[[^\]]*\]\s*")     # "[N-015, 2026-11-15 03:20] " copied from the prompt layout


def _verified(item, sources: dict) -> Fact | None:
    """A Fact only if its quote is found (whitespace/case-insensitive) in the cited source text.

    Small models get the citation format wrong while finding the right fact (a local 3B model cited
    "N-015, 2026-11-15 03:20:00" or a bare timestamp, and quoted the "[id, time]" prefix). Dropping those
    facts silently turned four escalations into recommendations, so the format is repaired first:
    the prefix is stripped from the quote, the id is read from the front of the source_id, and if the id
    is still unknown the quote is attributed to the one source that contains it. The quote must still
    appear word for word, and only in the sources allowed for this field."""
    if not isinstance(item, dict):
        return None
    quote, sid = item.get("quote", ""), item.get("source_id", "")
    if not isinstance(quote, str) or not isinstance(sid, str):
        return None
    quote = _PREFIX.sub("", quote)
    q = _norm(quote).strip(" .\"'")
    if not q:
        return None
    sid = sid.strip().strip("[]").split(",")[0].strip()
    if sid not in sources:
        holders = [k for k, text in sources.items() if q in _norm(text)]
        sid = holders[0] if len(holders) == 1 else sid
    if sid in sources and q in _norm(sources[sid]):
        return Fact(value=str(item.get("value", "")), quote=quote.strip(), source_id=sid)
    return None


def _verified_reading(item, sources: dict) -> IndependentReading | None:
    """Keep a reading only if its quote is in the cited source and the quote contains the number
    as an absolute value (not '+31C' or '31C above target')."""
    fact = _verified(item, sources)
    if fact is None:
        return None
    try:
        reading = IndependentReading(item.get("sensor", ""), item.get("value"), fact.quote, fact.source_id)
    except (TypeError, ValueError):
        return None
    if reading.sensor not in READING_SENSORS or reading.value != reading.value \
            or reading.value not in _absolute_numbers(fact.quote):
        return None
    return reading


def _verified_limit(item, sources: dict) -> StatedLimit | None:
    """Keep a stated limit only if its quote is in the cited source and contains the number."""
    fact = _verified(item, sources)
    if fact is None:
        return None
    try:
        lim = StatedLimit(item.get("sensor", ""), item.get("kind", ""), item.get("value"), fact.quote, fact.source_id)
    except (TypeError, ValueError):
        return None
    if lim.sensor not in READING_SENSORS or lim.kind not in ("min", "max", "critical") or lim.value != lim.value \
            or lim.value not in _absolute_numbers(fact.quote):
        return None
    return lim


def _ask(llm, prompt: str) -> dict | None:
    """Up to 3 tries for a JSON object; None if every reply is unusable."""
    for _ in range(3):
        content = str(llm.invoke(prompt).content).strip()
        content = re.sub(r"^```(json)?|```$", "", content, flags=re.M).strip()
        try:
            raw = json.loads(content)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, dict):
            return raw
    return None


def extract_observations(p: EvidencePack, llm) -> Observations:
    incident, history = _sources(p)
    anywhere = {**history, **incident}      # sensor_doubt may cite any note in the pack
    raw = _ask(llm, PROMPT.format(texts=_prompt_texts(p)))
    if raw is None:
        return Observations(ok=False)
    # Build all fields first and construct once, so Observations.__post_init__ normalises the scalars
    # (lowercase; anything outside the allowed set -> "unknown"). Do not setattr after construction.
    kw, evidence = {}, {}
    for f in SCALARS:
        fact = _verified(raw.get(f), incident)
        if fact:
            kw[f] = fact.value
            evidence[f] = fact
    for f in LISTS:
        items = raw.get(f)
        src = anywhere if f == "sensor_doubt" else incident
        kw[f] = [x for x in (_verified(i, src) for i in (items if isinstance(items, list) else [])) if x]
    items = raw.get("independent_readings")
    kw["independent_readings"] = [r for r in (_verified_reading(i, incident)
                                              for i in (items if isinstance(items, list) else [])) if r]
    items = raw.get("stated_limits")
    kw["stated_limits"] = [x for x in (_verified_limit(i, incident)
                                       for i in (items if isinstance(items, list) else [])) if x]
    # Polarity is checked in code, not trusted: a "sign" that reports an absence or a normal finding moves to
    # normal_findings, so it can never corroborate an alarm (held-out INC-H19, INC-H21).
    kw["normal_findings"] += [f for f in kw["physical_signs"] if not _is_sign(f)]
    kw["physical_signs"] = [f for f in kw["physical_signs"] if _is_sign(f)]
    o = Observations(ok=True, evidence=evidence, **kw)
    # Only keep evidence for values that survived normalisation.
    o.evidence = {f: fact for f, fact in evidence.items() if getattr(o, f) != "unknown"}
    return o


def _write_fixture() -> None:
    from dataclasses import asdict
    from pathlib import Path

    from investigation.data import load_customer_data
    from investigation.evidence import build_evidence_pack
    from providers import get_chat_model

    data, llm, out = load_customer_data(), get_chat_model(), {}
    for iid in data.incidents.incident_id:
        out[iid] = asdict(extract_observations(build_evidence_pack(data, iid), llm))
    path = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "observations_visible.json"
    path.write_text(json.dumps(out, indent=2))
    print(f"wrote {path}")


if __name__ == "__main__" and "--write-fixture" in sys.argv:
    _write_fixture()
