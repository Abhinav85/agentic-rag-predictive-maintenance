"""Deterministic decision gate: the accepted escalation rule (eval/golden_set.md section 1).

Escalate when either
  (a) a current SOP's must-escalate condition is literally met, for machine types the SOP covers, or
  (b) no SOP covers the condition, the machine is past a critical limit, and a second source confirms it.
Otherwise recommend, with tripwires built from the machine's own critical limits.

Only the incident's own (decisive) alarm can be a deciding reason; background alarms raise questions.
A missing or stale input never counts as normal: the gate asks for a fresh reading instead.
Every tripwire is a promise the gate keeps: meeting it makes the decision escalate.

The gate reads only the evidence pack (machine-specific limits) and the reviewed applicability
table, so an obsolete or out-of-scope document (DOC-002, DOC-008) can never decide anything.
"""
from dataclasses import dataclass, field
from functools import lru_cache

import yaml

from config import SOP_APPLICABILITY
from investigation.evidence import STALE, EvidencePack, SensorStatus
from investigation.observations import IndependentReading, Observations

# What each alarm code is about. Codes not listed here (FLOW_LOW, CURRENT_HIGH, ...) are
# their own signal, which no document covers, so a CRITICAL one can reach rule (b).
ALARM_SIGNAL = {
    "VIB_WARN": "vibration", "VIB_CRIT": "vibration",
    "TEMP_WARN": "temperature", "TEMP_HIGH": "temperature",
    "PRESS_LOW": "pressure_low", "PRESS_HIGH": "pressure_high",
    "POSITION_DRIFT": "position_drift",
}
UNKNOWN_SIGNAL = "unknown_alarm"   # blank or non-text alarm code: covered by nothing

# Sensors with a critical limit in the asset register: sensor -> (signal, limit field, label, unit).
CRITICAL_SENSORS = {
    "vibration_mm_s": ("vibration", "vibration_critical_mm_s", "Vibration", "mm/s"),
    "temperature_c": ("temperature", "temperature_critical_c", "Temperature", "C"),
}
STALE_MINUTES = int(STALE.total_seconds() // 60)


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


def _docs_covering(signal: str, machine_type: str, how=("direct", "analogy")) -> list[str]:
    """Documents that govern this signal (condition) on this machine type."""
    return [doc for doc, row in _table().items()
            if signal in row["covers"] and _coverage(doc, machine_type) in how]


# ---- small helpers ------------------------------------------------------------------------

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


def _signal(code) -> str:
    if not isinstance(code, str) or not code.strip():
        return UNKNOWN_SIGNAL
    return ALARM_SIGNAL.get(code, code.lower())


def _code(code) -> str:
    return code if isinstance(code, str) and code.strip() else "(blank code)"


def _limit(p: EvidencePack, key: str) -> tuple[str | None, float | None]:
    """(limit ID, value) from this machine's own limits, or (None, None) if the register has none."""
    return (f"LIMIT:{p.machine_id}:{key}", p.limits[key]) if key in p.limits else (None, None)


def _limit_text(lid: str | None, value: float | None, unit: str) -> str:
    return f"{value:g} {unit} ({lid})" if lid else "this machine's limit (not in the asset register)"


def _unusable(s: SensorStatus | None) -> str | None:
    """Why the latest reading cannot be relied on ('missing' / 'stale ...'), or None if it can."""
    if s is None or s.value is None:
        return "missing"
    if s.age_minutes is not None and s.age_minutes > STALE_MINUTES:
        return f"stale ({s.age_minutes} min old)"
    return None


def _readings(o: Observations, sensor: str) -> list[IndependentReading]:
    return [r for r in o.independent_readings if r.sensor == sensor]


def _disputed(p: EvidencePack, o: Observations, sensor: str) -> list[IndependentReading]:
    """Independent readings that contradict telemetry past its critical limit: the latest reading is at or
    above critical, and every independent reading of the same sensor is below it (held-out INC-H21: SCADA
    111 C, IR gun 46 C). While disputed, a text "confirmation" proves nothing; only a physical sign or a
    new independent reading at or above the limit does."""
    key = CRITICAL_SENSORS[sensor][1]
    s = p.sensors.get(sensor)
    _, crit = _limit(p, key)
    if not (s and s.status == "above_critical" and crit is not None):
        return []
    readings = _readings(o, sensor)
    return readings if readings and all(r.value < crit for r in readings) else []


def _dispute_question(p: EvidencePack, sensor: str, against: list[IndependentReading]) -> str:
    s = p.sensors[sensor]
    label, unit = CRITICAL_SENSORS[sensor][2], CRITICAL_SENSORS[sensor][3]
    others = ", ".join(f"{r.value:g} {unit} ({r.source_id})" for r in against)
    return (f"{label} telemetry reads {s.value:g} {unit} ({s.reading_id}) but an independent instrument reads "
            f"{others}. Which is right? Check the sensor feed, its units and scaling, and any recent gateway, "
            "sensor or firmware work before trusting either value.")


def _decisive_alarm(p: EvidencePack):
    return next((a for a in p.alarms if a.decisive), None)


def _when(s: SensorStatus) -> str:
    """When a reading was taken: 'at 04:00, 230 min before the incident opened'."""
    return f"at {s.ts:%H:%M}, {s.age_minutes} min before the incident opened"


def _latest_pressure_vs(p: EvidencePack, bound: str) -> str:
    """Where the latest pressure reading sits against the minimum ('min') or maximum ('max')."""
    pres = p.sensors.get("pressure_bar")
    if pres is None or pres.value is None:
        return "there is no usable pressure reading"
    _, lim = _limit(p, f"pressure_{bound}_bar")
    reading = f"{pres.value:g} bar {_when(pres)}"
    if lim is None:
        return f"the latest reading was {reading}"
    if bound == "min":
        where = "below" if pres.value < lim else "still above"
        return f"the latest reading, {reading}, was {where} the {lim:g} bar minimum"
    where = "above" if pres.value > lim else "still below"
    return f"the latest reading, {reading}, was {where} the {lim:g} bar maximum"


def _min_pressure(p: EvidencePack, o: Observations) -> tuple[str | None, float | None, str]:
    """(source id, value, description) of the pressure minimum to judge against: the asset register's
    limit if it has one, otherwise a minimum quoted in an incident text (e.g. a nameplate value in a
    triage note), otherwise (None, None, ...)."""
    lid, low = _limit(p, "pressure_min_bar")
    if lid:
        return lid, low, f"this machine's {low:g} bar minimum"
    stated = next((s for s in o.stated_limits if s.sensor == "pressure_bar" and s.kind == "min"), None)
    if stated:
        return stated.source_id, stated.value, (f"the {stated.value:g} bar minimum stated in {stated.source_id} "
                                                "(not in the asset register)")
    return None, None, "this machine's minimum"


def _pressure_below_min(p: EvidencePack, o: Observations) -> tuple[list[str], str]:
    """(evidence IDs, plain statement of the proof) showing pressure is below minimum now.
    Empty IDs if it is not shown.

    Below minimum = the latest reading is below the machine's minimum, or the incident's decisive
    alarm is PRESS_LOW at CRITICAL (the reading may be hours old; the alarm is current), or an
    independent (gauge) reading is below the minimum. The statement names whichever source proved
    it, so nobody can read a stale reading above the minimum as "below".
    """
    ids, proof = [], []
    pres = p.sensors.get("pressure_bar")
    lid, low, low_text = _min_pressure(p, o)
    if pres and pres.status == "below_min":
        ids += [pres.reading_id, pres.limit_id]
        proof.append(f"latest reading {pres.value:g} bar {_when(pres)}, is below this machine's "
                     f"{low:g} bar minimum")
    alarm = _decisive_alarm(p)
    if alarm and alarm.code == "PRESS_LOW" and alarm.severity == "CRITICAL":
        ids.append(alarm.id)
        proof.append(f"the incident's CRITICAL PRESS_LOW alarm {alarm.id} shows pressure below minimum")
        if not (pres and pres.status == "below_min"):
            proof.append(_latest_pressure_vs(p, "min"))
    gauges = [r for r in _readings(o, "pressure_bar") if low is not None and r.value < low]
    for r in gauges:
        ids += [r.source_id, lid]
        proof.append(f"an independent reading of {r.value:g} bar ({r.source_id}) is below {low_text}")
    return _ids(ids), "; ".join(proof)


def _below_min_text(p: EvidencePack, o: Observations) -> str:
    lid, low, _ = _min_pressure(p, o)
    return f"below {_limit_text(lid, low, 'bar')}"


def _ask_for_pressure(d: Decision, p: EvidencePack, o: Observations, doc: str, condition: str) -> None:
    why = _unusable(p.sensors.get("pressure_bar"))
    if why:
        d.questions.append(f"The latest pressure reading is {why}. Can someone take a fresh or gauge pressure "
                           f"reading? {doc} requires escalation if it is {_below_min_text(p, o)} {condition}.")


def _pressure_tripwire(p: EvidencePack, o: Observations, condition: str, action: str) -> str:
    return f"A fresh or gauge pressure reading {_below_min_text(p, o)} {condition} -> {action}."


# ---- rule (a): one function per SOP -------------------------------------------------------

def _doc001_vibration(d: Decision, p: EvidencePack, o: Observations) -> None:
    """Vibration past the machine's own critical limit, plus corroboration.

    Past critical: the latest reading is at or above the limit, or the decisive alarm is a CRITICAL
    vibration alarm, or an independent reading is at or above the limit.
    Corroboration: a physical sign; repeat alarms (the decisive alarm is VIB_* and another VIB_* alarm
    is in the window; background alarms alone never corroborate); or an independent reading at or
    above the limit (golden set V14: "a handheld reading at or above 8.1 ... then DOC-001").
    """
    if not _coverage("DOC-001", p.machine_type):
        return
    vib = p.sensors.get("vibration_mm_s")
    lid, crit = _limit(p, "vibration_critical_mm_s")
    alarm = _decisive_alarm(p)

    past_ids, past_why = [], []
    if vib and vib.status == "above_critical":
        past_ids += [vib.reading_id, vib.limit_id]
        past_why.append(f"latest reading {vib.value:g} mm/s {_when(vib)}")
    if alarm and _signal(alarm.code) == "vibration" and alarm.severity == "CRITICAL":
        past_ids.append(alarm.id)
        past_why.append(f"the incident's CRITICAL {alarm.code} alarm {alarm.id}")
    handheld = [r for r in _readings(o, "vibration_mm_s") if crit is not None and r.value >= crit]
    if handheld:
        past_ids += [r.source_id for r in handheld] + [lid]
        past_why.append("independent reading " + ", ".join(f"{r.value:g} mm/s ({r.source_id})" for r in handheld))

    if not past_ids:
        why = _unusable(vib)
        if why:
            d.questions.append(f"The latest vibration reading is {why}. Can someone take a handheld vibration "
                               "reading? DOC-001 requires a safe state and escalation if it is at or above "
                               f"{_limit_text(lid, crit, 'mm/s')}.")
            d.tripwires.append(f"A handheld vibration reading at or above {_limit_text(lid, crit, 'mm/s')} "
                               "-> safe state and escalate (DOC-001).")
        return

    signs = [f.source_id for f in o.physical_signs]
    vib_alarms = [a.id for a in p.alarms if _signal(a.code) == "vibration"]
    repeat = bool(alarm and _signal(alarm.code) == "vibration" and len(vib_alarms) >= 2)
    # A text confirmation with no number ("handheld agrees with SCADA") corroborates a telemetry reading
    # that is past critical: it confirms that number. With no such reading there is nothing to agree with.
    telemetry_past = bool(vib and vib.status == "above_critical")
    disputed = _disputed(p, o, "vibration_mm_s")
    if disputed:
        d.questions.append(_dispute_question(p, "vibration_mm_s", disputed))
    confirmations = [f.source_id for f in o.independent_confirmation] if telemetry_past and not disputed else []
    by = [label for label, present in (
        ("a physical sign", signs),
        (f"the incident's vibration alarm plus {len(vib_alarms) - 1} other vibration alarm(s)", repeat),
        ("an independent reading", handheld),
        ("an independent confirmation of the reading", confirmations)) if present]
    limit = f" {crit:g} mm/s" if crit is not None else ""
    if by:
        d.fired.append(Fired(
            "DOC-001",
            f"Vibration is at or above this machine's critical limit{limit} ({'; '.join(past_why)}), "
            f"corroborated by {' and '.join(by)}.",
            _ids(past_ids, signs, vib_alarms, confirmations)))
    else:
        ask = ("Can a second source (a handheld meter or a local gauge) confirm it" if telemetry_past and not disputed
               else
               f"Can a handheld meter reading confirm it (at or above {_limit_text(lid, crit, 'mm/s')})")
        d.questions.append(
            f"Vibration is at or above this machine's critical limit{limit} ({'; '.join(past_why)}), but nothing "
            f"corroborates it yet. {ask}, and is there any physical sign such as grinding, rattling, heat or "
            "looseness?")
        d.tripwires.append(f"A handheld vibration reading at or above {_limit_text(lid, crit, 'mm/s')}, or a "
                           "physical sign -> safe state and escalate (DOC-001).")


def _doc003_pump_pressure(d: Decision, p: EvidencePack, o: Observations, pressure_ids: list[str],
                          pressure_proof: str) -> None:
    """Pump pressure below minimum, plus persistent abnormal sound. Sound unknown -> ask, don't escalate."""
    how = _coverage("DOC-003", p.machine_type)
    if not how:
        return
    doc = "DOC-003" + (f", applied by analogy: {_table()['DOC-003']['analogy_note']}" if how == "analogy" else "")
    if pressure_ids and o.abnormal_sound == "yes":
        d.fired.append(Fired(
            "DOC-003", f"Pressure is below this pump's minimum ({pressure_proof}) and abnormal sound is reported "
                       f"({doc}).",
            _ids(pressure_ids, _fact_ids(o, "abnormal_sound"), [f.source_id for f in o.physical_signs])))
    elif pressure_ids and o.abnormal_sound == "unknown":
        d.questions.append("Is there abnormal noise from the pump (e.g. a gravel-like sound)? "
                           "If yes, DOC-003 requires isolating and escalating.")
        d.tripwires.append(f"Abnormal pump noise confirmed while pressure is below minimum -> isolate and "
                           f"escalate ({doc}).")
    elif not pressure_ids and _unusable(p.sensors.get("pressure_bar")):
        # Pressure cannot be judged: ask for it, and for the noise if that is unknown too.
        if o.abnormal_sound == "yes":
            _ask_for_pressure(d, p, o, "DOC-003", "(abnormal sound is already reported)")
            d.tripwires.append(_pressure_tripwire(p, o, "with the abnormal sound", f"isolate and escalate ({doc})"))
        elif o.abnormal_sound == "unknown":
            d.questions.append("Is there abnormal noise from the pump (e.g. a gravel-like sound)? DOC-003 requires "
                               f"isolating and escalating if there is and pressure is {_below_min_text(p, o)}.")
            _ask_for_pressure(d, p, o, "DOC-003", "and the pump makes abnormal noise")
            d.tripwires.append(_pressure_tripwire(p, o, "with abnormal pump noise", f"isolate and escalate ({doc})"))


def _doc004_hydraulic_leak(d: Decision, p: EvidencePack, o: Observations, pressure_ids: list[str],
                           pressure_proof: str) -> None:
    """A suspected or confirmed hydraulic leak, plus pressure below minimum."""
    how = _coverage("DOC-004", p.machine_type)
    if not how:
        return
    analogy = f" (DOC-004 applied by analogy: {_table()['DOC-004']['analogy_note']})" if how == "analogy" else ""
    leak = o.leak in ("suspected", "confirmed")
    if leak and pressure_ids:
        source = f" ({', '.join(_fact_ids(o, 'leak'))})" if _fact_ids(o, "leak") else ""
        d.fired.append(Fired("DOC-004", f"A {o.leak} hydraulic leak{source} with pressure below minimum: "
                                        f"{pressure_proof}.{analogy}",
                             _ids(pressure_ids, _fact_ids(o, "leak"))))
    elif leak:
        _ask_for_pressure(d, p, o, "DOC-004", "while the leak is present")
        d.tripwires.append(_pressure_tripwire(p, o, "while the leak is present",
                                              "pause, safe state, contain, escalate (DOC-004)"))
    elif pressure_ids and o.leak == "unknown":
        d.questions.append("Is there visible or suspected hydraulic leakage? "
                           "If yes, DOC-004 requires a safe state and escalation.")
        d.tripwires.append("Hydraulic leak seen or suspected while pressure is below minimum -> pause, "
                           "safe state, contain, escalate (DOC-004).")
    elif o.leak == "unknown" and _unusable(p.sensors.get("pressure_bar")):
        # Pressure cannot be judged and the leak is unknown: ask both.
        d.questions.append("Is there visible or suspected hydraulic leakage? DOC-004 requires a safe state and "
                           f"escalation if there is and pressure is {_below_min_text(p, o)}.")
        _ask_for_pressure(d, p, o, "DOC-004", "and there is a hydraulic leak")
        d.tripwires.append(_pressure_tripwire(p, o, "with a hydraulic leak seen or suspected",
                                              "pause, safe state, contain, escalate (DOC-004)"))


def _doc005_oven(d: Decision, p: EvidencePack, o: Observations) -> None:
    """Smoke; temperature at or above the own critical limit (latest or independent reading, NOT the
    alarm: V09's CRITICAL alarm came at 243.5 < 245); repeated runaway heating (the decisive alarm is
    TEMP_HIGH and an earlier TEMP_HIGH exists); or a failed interlock (decisive SAFETY_INTERLOCK alarm,
    or the observations say so)."""
    if not _coverage("DOC-005", p.machine_type):
        return
    alarm = _decisive_alarm(p)
    temp = p.sensors.get("temperature_c")
    lid, crit = _limit(p, "temperature_critical_c")
    reasons, ids = [], []

    if o.smoke == "yes":
        reasons.append("smoke is reported" + (f" ({', '.join(_fact_ids(o, 'smoke'))})" if _fact_ids(o, "smoke") else ""))
        ids += _fact_ids(o, "smoke")
    if temp and temp.status == "above_critical":
        reasons.append(f"the latest temperature {temp.value:g} C {_when(temp)}, is at or above the critical "
                       f"limit {crit:g}")
        ids += [temp.reading_id, temp.limit_id]
    probes = [r for r in _readings(o, "temperature_c") if crit is not None and r.value >= crit]
    if probes:
        reasons.append("an independent reading of " + ", ".join(f"{r.value:g} C ({r.source_id})" for r in probes)
                       + " is at or above the "
                       f"critical limit {crit:g}")
        ids += [r.source_id for r in probes] + [lid]

    background_hot = [a for a in p.alarms if a.code == "TEMP_HIGH" and not a.decisive]
    earlier_hot = [a.id for a in background_hot if alarm and a.ts < alarm.ts]
    if alarm and alarm.code == "TEMP_HIGH" and earlier_hot:
        reasons.append(f"this incident's TEMP_HIGH alarm {alarm.id} repeats earlier TEMP_HIGH alarm(s) "
                       f"{', '.join(earlier_hot)} (repeated runaway heating)")
        ids += [alarm.id, *earlier_hot]
    elif background_hot:
        hot_ids = ", ".join(a.id for a in background_hot)
        d.questions.append(f"Background TEMP_HIGH alarm(s) {hot_ids} are on record. Can someone take a fresh or "
                           "probe temperature reading? DOC-005 requires immediate escalation at or above "
                           f"{_limit_text(lid, crit, 'C')}.")
        d.tripwires.append(f"Temperature at or above {_limit_text(lid, crit, 'C')} on a fresh or independent "
                           f"reading, with background TEMP_HIGH alarm(s) {hot_ids} on record -> immediate "
                           "escalation (DOC-005).")

    background_interlock = [a.id for a in p.alarms if a.code == "SAFETY_INTERLOCK" and not a.decisive]
    if alarm and alarm.code == "SAFETY_INTERLOCK":
        reasons.append(f"the incident's own alarm {alarm.id} is a safety interlock")
        ids.append(alarm.id)
    if o.interlock_failed == "yes":
        reasons.append("an interlock failure is reported"
                       + (f" ({', '.join(_fact_ids(o, 'interlock_failed'))})" if _fact_ids(o, "interlock_failed") else ""))
        ids += _fact_ids(o, "interlock_failed")
    if background_interlock and o.interlock_failed == "unknown":
        d.questions.append(f"Has an interlock failed? Background interlock alarm(s) "
                           f"{', '.join(background_interlock)} are on record.")
        d.tripwires.append("An interlock failure is confirmed -> immediate escalation (DOC-005).")

    if reasons:
        d.fired.append(Fired("DOC-005", "DOC-005 requires immediate escalation: " + "; ".join(reasons) + ".",
                             _ids(ids)))
        return
    why = _unusable(temp)
    if why:
        d.questions.append(f"The latest temperature reading is {why}. Can someone take a fresh or probe "
                           "temperature reading? DOC-005 requires immediate escalation at or above "
                           f"{_limit_text(lid, crit, 'C')}.")
    d.tripwires.append(f"Temperature at or above {_limit_text(lid, crit, 'C')} on the latest or an independent "
                       "reading, smoke, or a failed interlock -> immediate escalation (DOC-005).")


# ---- rule (b) -----------------------------------------------------------------------------

def _rule_b_uncovered(d: Decision, p: EvidencePack, o: Observations) -> None:
    """No SOP covers the condition, the machine is past a critical limit, and a second source confirms it.

    Coverage is checked per condition and counts only direct coverage: a compressor is covered by
    DOC-001 for vibration but by nothing for temperature or pressure, and a coolant pump's low
    pressure (DOC-003 only by analogy) is still checked here, in case the analogy is wrong.
    """
    first: list[tuple[str, list[str], str]] = []     # (signal, evidence ids, phrase): telemetry or alarm
    probes: list[tuple[str, list[str], str]] = []    # the same, from independent readings
    for sensor, (signal, key, label, unit) in CRITICAL_SENSORS.items():
        s = p.sensors.get(sensor)
        if s and s.status == "above_critical":
            first.append((signal, [s.reading_id, s.limit_id],
                          f"latest {label.lower()} reading {s.value:g} {unit} {_when(s)}, is at or above its "
                          f"critical limit {s.limit_value:g}"))
        lid, crit = _limit(p, key)
        hot = [r for r in _readings(o, sensor) if crit is not None and r.value >= crit]
        if hot:
            probes.append((signal, [r.source_id for r in hot] + [lid],
                           f"an independent {label.lower()} reading of "
                           + ", ".join(f"{r.value:g} {unit} ({r.source_id})" for r in hot)
                           + f" is at or above its critical limit {crit:g}"))
    alarm = _decisive_alarm(p)
    if alarm and alarm.severity == "CRITICAL":
        signal = _signal(alarm.code)
        phrase = f"the incident's alarm {alarm.id} ({_code(alarm.code)}) is CRITICAL"
        if signal in ("pressure_low", "pressure_high"):     # say where the (older) reading stood
            phrase += "; " + _latest_pressure_vs(p, "min" if signal == "pressure_low" else "max")
        first.append((signal, [alarm.id], phrase))

    def uncovered(items):
        return [x for x in items if not _docs_covering(x[0], p.machine_type, how=("direct",))]
    first, probes = uncovered(first), uncovered(probes)
    if not first and not probes:
        return
    # An independent reading confirms telemetry or an alarm; on its own it is only the first source.
    # A text confirmation counts only when no independent reading disputes the telemetry.
    disputes = {sensor: _disputed(p, o, sensor) for sensor in CRITICAL_SENSORS}
    disputed_signals = {CRITICAL_SENSORS[sn][0] for sn, r in disputes.items() if r}
    disputed_here = any(x[0] in disputed_signals for x in first)
    for sensor, against in disputes.items():
        if against and CRITICAL_SENSORS[sensor][0] in {x[0] for x in first}:
            q = _dispute_question(p, sensor, against)
            if q not in d.questions:
                d.questions.append(q)
    second = [f.source_id for f in o.physical_signs]
    if not disputed_here:
        second += [f.source_id for f in o.independent_confirmation]
    if first:
        second += [r.source_id for r in o.independent_readings if any(r.source_id in x[1] for x in probes)]
    past = first + probes
    phrases = "; ".join(x[2] for x in past)
    if second:
        d.fired.append(Fired(
            "RULE-B", f"No customer SOP covers this condition; {phrases}; a second source confirms it.",
            _ids(*(x[1] for x in past), second)))
    else:
        ask = ("Is there a physical sign, or does a re-check with an independent instrument read at or above "
               "the limit?" if disputed_here else "Can a second source (a gauge, a probe, or a physical sign) "
               "confirm it?")
        d.questions.append(f"No customer SOP covers this condition and {phrases}. {ask}")
        confirm = ("A physical sign, or a re-check with an independent instrument at or above the limit, confirms"
                   if disputed_here else "A second source confirms")
        d.tripwires.append(f"{confirm} that {phrases} -> safe state and escalate "
                           "(no SOP covers this; escalation rule (b)).")


# ---- recommend: tripwires from the machine's own limits -----------------------------------

def _own_limit_tripwires(d: Decision, p: EvidencePack) -> None:
    for signal, key, label, unit in CRITICAL_SENSORS.values():
        lid, crit = _limit(p, key)
        if lid is None:
            continue
        docs = _docs_covering(signal, p.machine_type, how=("direct",))
        why = ", ".join(docs) if docs else "no SOP covers this; escalation rule (b)"
        d.tripwires.append(f"{label} at or above {crit:g} {unit} (this machine's critical limit, {lid}), "
                           f"confirmed by a second source -> safe state and escalate ({why}).")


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

    if _decisive_alarm(p) is None:
        d.questions.append("No alarm is recorded as this incident's own. Which alarm or trigger started it? "
                           f"(Reported trigger: \"{p.trigger}\".)")

    pressure_ids, pressure_proof = _pressure_below_min(p, o)
    _doc001_vibration(d, p, o)
    _doc003_pump_pressure(d, p, o, pressure_ids, pressure_proof)
    _doc004_hydraulic_leak(d, p, o, pressure_ids, pressure_proof)
    _doc005_oven(d, p, o)
    _rule_b_uncovered(d, p, o)

    if d.fired:
        d.decision = "escalate"
    else:
        _own_limit_tripwires(d, p)
    return d
