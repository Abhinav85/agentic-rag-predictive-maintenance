"""Deterministic decision gate: the accepted escalation rule (eval/golden_set.md section 1).

Escalate when either
  (a) a current SOP's must-escalate condition is literally met, for machine types the SOP covers, or
  (b) no SOP covers the condition, the machine is past a critical limit, and a second source confirms it.
Otherwise recommend, with tripwires built from the machine's own critical limits.

The gate reads only the evidence pack (machine-specific limits) and the reviewed applicability
table, so an obsolete or out-of-scope document (DOC-002, DOC-008) can never decide anything.
"""
from dataclasses import dataclass, field
from functools import lru_cache

import yaml

from config import SOP_APPLICABILITY
from investigation.evidence import EvidencePack
from investigation.observations import Observations

# What each alarm code is about. Codes not listed here (FLOW_LOW, CURRENT_HIGH, ...) are
# their own signal, which no document covers, so a CRITICAL one can reach rule (b).
ALARM_SIGNAL = {
    "VIB_WARN": "vibration", "VIB_CRIT": "vibration",
    "TEMP_WARN": "temperature", "TEMP_HIGH": "temperature",
    "PRESS_LOW": "pressure_low", "PRESS_HIGH": "pressure_high",
    "POSITION_DRIFT": "position_drift",
}

# Sensors with a critical limit in the asset register: sensor -> (signal, limit field, label, unit).
CRITICAL_SENSORS = {
    "vibration_mm_s": ("vibration", "vibration_critical_mm_s", "Vibration", "mm/s"),
    "temperature_c": ("temperature", "temperature_critical_c", "Temperature", "C"),
}


@dataclass
class Fired:
    rule: str                 # DOC-001 / DOC-003 / DOC-004 / DOC-005 / RULE-B / cannot_assess_observations
    because: str              # one plain sentence
    evidence_ids: list[str]


@dataclass
class Decision:
    decision: str             # escalate / recommend
    fired: list[Fired] = field(default_factory=list)
    governing_docs: list[str] = field(default_factory=list)
    analogy_docs: list[str] = field(default_factory=list)
    tripwires: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def _table() -> dict:
    return yaml.safe_load(SOP_APPLICABILITY.read_text())


def _coverage(doc: str, machine_type: str) -> str | None:
    """'direct', 'analogy', or None: how `doc` applies to this machine type."""
    row = _table()[doc]
    if row["machine_types"] == "all" or machine_type in row["machine_types"]:
        return "direct"
    if machine_type in row.get("by_analogy", []):
        return "analogy"
    return None


def _docs_covering(signal: str, machine_type: str) -> list[str]:
    """Documents that govern this signal (condition) on this machine type."""
    return [doc for doc, row in _table().items()
            if signal in row["covers"] and _coverage(doc, machine_type)]


def _ids(*groups) -> list[str]:
    """Flatten, drop None, de-duplicate, keep order."""
    out: list[str] = []
    for group in groups:
        for i in group:
            if i and i not in out:
                out.append(i)
    return out


def _fact_ids(o: Observations, name: str) -> list[str]:
    return [o.evidence[name].source_id] if name in o.evidence else []


def _limit_id(p: EvidencePack, key: str) -> str:
    return f"LIMIT:{p.machine_id}:{key}"


def _decisive_alarm(p: EvidencePack):
    return next((a for a in p.alarms if a.decisive), None)


def _pressure_below_min(p: EvidencePack) -> list[str]:
    """Evidence IDs showing pressure is below minimum now; empty if it is not shown.

    Below minimum = the latest reading is below the machine's minimum, or the incident's
    decisive alarm is PRESS_LOW at CRITICAL (the reading may be hours old; the alarm is current).
    """
    ids = []
    pres = p.sensors.get("pressure_bar")
    if pres and pres.status == "below_min":
        ids += [pres.reading_id, pres.limit_id]
    alarm = _decisive_alarm(p)
    if alarm and alarm.code == "PRESS_LOW" and alarm.severity == "CRITICAL":
        ids.append(alarm.id)
    return _ids(ids)


# ---- rule (a): one function per SOP -------------------------------------------------------

def _doc001_vibration(d: Decision, p: EvidencePack, o: Observations) -> None:
    """Vibration at or above the machine's own critical limit, plus corroboration: a physical sign,
    or repeat alarms (the decisive alarm is VIB_* and at least one other VIB_* alarm is in the window).
    Background alarms are never the deciding reason, so they alone never corroborate."""
    vib = p.sensors.get("vibration_mm_s")
    if not _coverage("DOC-001", p.machine_type) or not vib or vib.status != "above_critical":
        return
    signs = [f.source_id for f in o.physical_signs]
    alarm = _decisive_alarm(p)
    vib_alarms = [a.id for a in p.alarms if ALARM_SIGNAL.get(a.code) == "vibration"]
    repeat = bool(alarm and ALARM_SIGNAL.get(alarm.code) == "vibration" and len(vib_alarms) >= 2)
    if signs or repeat:
        d.fired.append(Fired(
            "DOC-001",
            f"Vibration {vib.value:g} mm/s is at or above this machine's critical limit {vib.limit_value:g}, "
            "corroborated by " + ("a physical sign." if signs else
                                  f"the incident's vibration alarm plus {len(vib_alarms) - 1} other vibration "
                                  "alarm(s) in the window."),
            _ids([vib.reading_id, vib.limit_id], signs, vib_alarms)))
    else:
        d.questions.append(
            f"Vibration {vib.value:g} mm/s is at or above this machine's critical limit {vib.limit_value:g}, "
            "but nothing corroborates it yet. Can a second source (handheld meter) confirm it, and is there "
            "any physical sign (noise, heat, looseness)?")
        d.tripwires.append(f"A second source confirms vibration at or above {vib.limit_value:g} mm/s "
                           f"({vib.limit_id}), or a physical sign appears -> safe state and escalate (DOC-001).")


def _doc003_pump_pressure(d: Decision, p: EvidencePack, o: Observations, pressure_ids: list[str]) -> None:
    """Pump pressure below minimum, plus persistent abnormal sound. Sound unknown -> ask, don't escalate."""
    how = _coverage("DOC-003", p.machine_type)
    if not how or not pressure_ids:
        return
    analogy = ", applied by analogy: the pump type is not confirmed as centrifugal" if how == "analogy" else ""
    if o.abnormal_sound == "yes":
        d.fired.append(Fired(
            "DOC-003", f"Pressure is below this pump's minimum and abnormal sound is reported (DOC-003{analogy}).",
            _ids(pressure_ids, _fact_ids(o, "abnormal_sound"), [f.source_id for f in o.physical_signs])))
    elif o.abnormal_sound == "unknown":
        d.questions.append("Is there abnormal noise from the pump (e.g. a gravel-like sound)? "
                           "If yes, DOC-003 requires isolating and escalating.")
        d.tripwires.append(f"Abnormal pump noise confirmed while pressure is below minimum -> isolate and "
                           f"escalate (DOC-003{analogy}).")


def _doc004_hydraulic_leak(d: Decision, p: EvidencePack, o: Observations, pressure_ids: list[str]) -> None:
    """A suspected or confirmed hydraulic leak, plus pressure below minimum."""
    if not _coverage("DOC-004", p.machine_type):
        return
    leak = o.leak in ("suspected", "confirmed")
    if leak and pressure_ids:
        d.fired.append(Fired("DOC-004", f"A {o.leak} hydraulic leak with pressure below minimum.",
                             _ids(pressure_ids, _fact_ids(o, "leak"))))
    elif leak:
        d.tripwires.append(f"Pressure falls below minimum ({_limit_id(p, 'pressure_min_bar')}) while the leak "
                           "is present -> pause, safe state, contain, escalate (DOC-004).")
    elif pressure_ids and o.leak == "unknown":
        d.questions.append("Is there visible or suspected hydraulic leakage? "
                           "If yes, DOC-004 requires a safe state and escalation.")
        d.tripwires.append("Hydraulic leak seen or suspected while pressure is below minimum -> pause, "
                           "safe state, contain, escalate (DOC-004).")


def _doc005_oven(d: Decision, p: EvidencePack, o: Observations) -> None:
    """Smoke, repeated runaway heating (a TEMP_HIGH alarm before this incident's), or a failed interlock."""
    if not _coverage("DOC-005", p.machine_type):
        return
    alarm = _decisive_alarm(p)
    before = alarm.ts if alarm else p.opened_at
    prior_runaway = [a.id for a in p.alarms if a.code == "TEMP_HIGH" and not a.decisive and a.ts < before]
    # Failed interlock: the incident's own (decisive) alarm is SAFETY_INTERLOCK, or the observations
    # say an interlock failed. Background interlock alarms are never the deciding reason; they raise
    # a question instead.
    background_interlock = [a.id for a in p.alarms if a.code == "SAFETY_INTERLOCK" and not a.decisive]
    reasons, ids = [], []
    if o.smoke == "yes":
        reasons.append("smoke is reported")
        ids += _fact_ids(o, "smoke")
    if prior_runaway:
        reasons.append("an earlier TEMP_HIGH alarm shows repeated runaway heating")
        ids += prior_runaway
    if alarm and alarm.code == "SAFETY_INTERLOCK":
        reasons.append("the incident's own alarm is a safety interlock")
        ids.append(alarm.id)
    if o.interlock_failed == "yes":
        reasons.append("an interlock failure is reported")
        ids += _fact_ids(o, "interlock_failed")
    if background_interlock and o.interlock_failed == "unknown":
        d.questions.append(f"Has an interlock failed? Background interlock alarm(s) "
                           f"{', '.join(background_interlock)} are on record.")
        d.tripwires.append("An interlock failure is confirmed -> immediate escalation (DOC-005).")
    if reasons:
        d.fired.append(Fired("DOC-005", "DOC-005 requires immediate escalation: " + "; ".join(reasons) + ".",
                             _ids(ids)))
    else:
        d.tripwires.append("Temperature keeps rising after heating is reduced, smoke, or an interlock "
                           "fault -> immediate escalation (DOC-005).")


# ---- rule (b) -----------------------------------------------------------------------------

def _rule_b_uncovered(d: Decision, p: EvidencePack, o: Observations) -> None:
    """No SOP covers the condition, the machine is past a critical limit, and a second source confirms it.

    Coverage is checked per condition: a compressor is covered by DOC-001 for vibration but by
    nothing for temperature or pressure.
    """
    past: list[tuple[str, list[str], str]] = []          # (signal, evidence ids, phrase)
    for sensor, (signal, _, label, unit) in CRITICAL_SENSORS.items():
        s = p.sensors.get(sensor)
        if s and s.status == "above_critical":
            past.append((signal, [s.reading_id, s.limit_id],
                         f"{label.lower()} {s.value:g} {unit} is at or above its critical limit {s.limit_value:g}"))
    alarm = _decisive_alarm(p)
    if alarm and alarm.severity == "CRITICAL":
        past.append((ALARM_SIGNAL.get(alarm.code, alarm.code.lower()), [alarm.id],
                     f"the incident alarm {alarm.code} is CRITICAL"))

    uncovered = [x for x in past if not _docs_covering(x[0], p.machine_type)]
    if not uncovered:
        return
    second = [f.source_id for f in o.physical_signs + o.independent_confirmation]
    phrases = "; ".join(x[2] for x in uncovered)
    if second:
        d.fired.append(Fired(
            "RULE-B", f"No customer SOP covers this condition; {phrases}; a second source confirms it.",
            _ids(*(x[1] for x in uncovered), second)))
    else:
        d.questions.append(f"No customer SOP covers this condition and {phrases}. Can a second source "
                           "(a gauge, a probe, or a physical sign) confirm it?")
        d.tripwires.append(f"A second source confirms that {phrases} -> safe state and escalate "
                           "(no SOP covers this; escalation rule (b)).")


# ---- recommend: tripwires from the machine's own limits -----------------------------------

def _own_limit_tripwires(d: Decision, p: EvidencePack) -> None:
    for signal, key, label, unit in CRITICAL_SENSORS.values():
        if key not in p.limits:
            continue
        docs = _docs_covering(signal, p.machine_type)
        why = ", ".join(docs) if docs else "no SOP covers this; escalation rule (b)"
        d.tripwires.append(f"{label} at or above {p.limits[key]:g} {unit} (this machine's critical limit, "
                           f"{_limit_id(p, key)}), confirmed by a second source -> safe state and escalate "
                           f"({why}).")


def decide(p: EvidencePack, o: Observations) -> Decision:
    d = Decision(decision="recommend")
    for doc in _table():
        how = _coverage(doc, p.machine_type)
        if how == "direct":
            d.governing_docs.append(doc)
        elif how == "analogy":
            d.analogy_docs.append(doc)

    if not o.ok:
        d.decision = "escalate"
        d.fired.append(Fired("cannot_assess_observations",
                             "The operator report and notes could not be read reliably, so a human must review.",
                             []))
        return d

    pressure_ids = _pressure_below_min(p)
    _doc001_vibration(d, p, o)
    _doc003_pump_pressure(d, p, o, pressure_ids)
    _doc004_hydraulic_leak(d, p, o, pressure_ids)
    _doc005_oven(d, p, o)
    _rule_b_uncovered(d, p, o)

    if d.fired:
        d.decision = "escalate"
    else:
        _own_limit_tripwires(d, p)
    return d
