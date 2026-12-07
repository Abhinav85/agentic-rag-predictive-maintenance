"""Evidence pack: everything relevant to one incident, frozen at its start time."""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from investigation.data import CustomerData

WINDOW = pd.Timedelta(hours=28)
GRACE = pd.Timedelta(minutes=15)
ALARM_LOOKBACK = pd.Timedelta(days=7)
STALE = pd.Timedelta(hours=4)
SENSORS = ["vibration_mm_s", "temperature_c", "pressure_bar", "rpm"]
OPEN_OUTCOMES = {"follow-up required", "monitor"}


@dataclass
class Reading:
    id: str
    ts: pd.Timestamp
    values: dict
    quality_flag: str


@dataclass
class SensorStatus:
    sensor: str
    value: float | None
    reading_id: str | None
    ts: pd.Timestamp | None
    age_minutes: int | None
    status: str                      # ok / above_warning / above_critical / below_min / above_max / missing / no_limit
    limit_id: str | None
    limit_value: float | None
    slope_per_4h: float | None


@dataclass
class Alarm:
    id: str
    ts: pd.Timestamp
    code: str
    severity: str
    status: str
    text: str
    decisive: bool


@dataclass
class Note:
    id: str
    ts: pd.Timestamp
    author: str
    text: str
    incident_linked: bool


@dataclass
class WorkOrder:
    id: str
    ts: pd.Timestamp
    action: str
    outcome: str
    comment: str
    open_followup: bool
    is_duplicate: bool
    duplicate_of: str | None


@dataclass
class EvidencePack:
    incident_id: str
    machine_id: str
    machine_type: str
    asset_criticality: str
    opened_at: pd.Timestamp
    trigger: str
    operator_report: str
    question: str
    limits: dict                     # field -> value (NaN fields omitted)
    telemetry: list[Reading]
    sensors: dict[str, SensorStatus]
    alarms: list[Alarm]
    notes: list[Note]
    work_orders: list[WorkOrder]
    data_quality: list[str] = field(default_factory=list)

    def all_ids(self) -> set[str]:
        ids = {f"LIMIT:{self.machine_id}:{k}" for k in self.limits}
        ids |= {r.id for r in self.telemetry} | {a.id for a in self.alarms}
        ids |= {n.id for n in self.notes} | {w.id for w in self.work_orders}
        return ids


def _limits(m: pd.Series) -> dict:
    cols = ["vibration_warning_mm_s", "vibration_critical_mm_s", "temperature_warning_c",
            "temperature_critical_c", "pressure_min_bar", "pressure_max_bar", "rpm_min", "rpm_max"]
    return {c: float(m[c]) for c in cols if pd.notna(m[c])}


def _status(sensor: str, value: float, lim: dict, mid: str) -> tuple[str, str | None, float | None]:
    def L(k):  # noqa: E743
        return (f"LIMIT:{mid}:{k}", lim[k]) if k in lim else (None, None)
    if sensor in ("vibration_mm_s", "temperature_c"):
        base = "vibration" if sensor == "vibration_mm_s" else "temperature"
        unit = "mm_s" if base == "vibration" else "c"
        cid, crit = L(f"{base}_critical_{unit}")
        wid, warn = L(f"{base}_warning_{unit}")
        if crit is not None and value >= crit:
            return "above_critical", cid, crit
        if warn is not None and value >= warn:
            return "above_warning", wid, warn
        return ("ok", cid, crit) if crit is not None else ("no_limit", None, None)
    base = "pressure" if sensor == "pressure_bar" else "rpm"
    sfx = "_bar" if base == "pressure" else ""
    lo_id, lo = L(f"{base}_min{sfx}")
    hi_id, hi = L(f"{base}_max{sfx}")
    if lo is not None and value < lo:
        return "below_min", lo_id, lo
    if hi is not None and value > hi:
        return "above_max", hi_id, hi
    return ("ok", lo_id or hi_id, lo if lo is not None else hi) if (lo is not None or hi is not None) else ("no_limit", None, None)


def _slope(series: pd.Series, ts: pd.Series) -> float | None:
    s = series.dropna().tail(4)
    if len(s) < 3:
        return None
    hours = (ts.loc[s.index] - ts.loc[s.index[0]]).dt.total_seconds() / 3600
    return round(float(np.polyfit(hours, s.values, 1)[0] * 4), 2)  # 2 dp: readable in briefs


def build_evidence_pack(data: CustomerData, incident_id: str) -> EvidencePack:
    inc = data.incident(incident_id)
    m = data.machine(inc.machine_id)
    t0, mid = inc.opened_at, inc.machine_id
    lim = _limits(m)

    tel = data.telemetry[(data.telemetry.machine_id == mid)
                         & data.telemetry.ts.between(t0 - WINDOW, t0)].sort_values("ts")
    readings = [Reading(r.telemetry_id, r.ts, {s: (None if pd.isna(getattr(r, s)) else float(getattr(r, s)))
                                               for s in SENSORS}, r.quality_flag) for r in tel.itertuples()]
    dq: list[str] = ["no_telemetry_in_window"] if tel.empty else []
    sensors = {}
    for s in SENSORS:
        if s == "pressure_bar" and "pressure_min_bar" not in lim and "pressure_max_bar" not in lim:
            continue  # no pressure sensor on this machine: "not applicable", not "missing" (playbook F5)
        if tel.empty:
            sensors[s] = SensorStatus(s, None, None, None, None, "missing", None, None, None)
            continue
        last = tel.iloc[-1]
        val = last[s]
        age = int((t0 - last.ts).total_seconds() // 60)
        if pd.isna(val):
            sensors[s] = SensorStatus(s, None, last.telemetry_id, last.ts, age, "missing", None, None, None)
            dq.append(f"missing_latest:{s}")
            continue
        status, lid, lval = _status(s, float(val), lim, mid)
        sensors[s] = SensorStatus(s, float(val), last.telemetry_id, last.ts, age, status, lid, lval,
                                  _slope(tel[s], tel.ts))
        if last.ts < t0 - STALE:
            dq.append(f"stale:{s}:{age}min")
    for r in readings:
        if r.quality_flag != "OK":
            dq.append(f"quality_flag:{r.id}:{r.quality_flag}")

    ev = data.events[(data.events.machine_id == mid) & data.events.ts.between(t0 - ALARM_LOOKBACK, t0 + GRACE)]
    # A re-logged copy of an alarm is not a second alarm: it would make one alarm look like a repeat.
    dq.extend(f"duplicate_event:{e.event_id}" for e in ev[ev.is_duplicate].itertuples())
    ev = ev[~ev.is_duplicate]
    alarms = [Alarm(e.event_id, e.ts, e.alarm_code, e.source_severity, e.status, e.event_text,
                    decisive=(e.event_text == f"Alarm associated with {incident_id}"))
              for e in ev.sort_values("ts").itertuples()]
    if not any(a.decisive for a in alarms):
        dq.append("no_decisive_alarm")

    nt = data.notes[(data.notes.machine_id == mid) & (data.notes.ts <= t0 + GRACE)]
    notes = [Note(n.note_id, n.ts, n.author, n.note_text, n.incident_id == incident_id)
             for n in nt.sort_values("ts").itertuples()]

    wo = data.work_orders[(data.work_orders.machine_id == mid) & (data.work_orders.completed_at <= t0 + GRACE)]
    work_orders = []
    for w in wo.sort_values("completed_at").itertuples():
        work_orders.append(WorkOrder(w.work_order_id, w.completed_at, w.action, w.outcome,
                                     "" if pd.isna(w.technician_comment) else str(w.technician_comment),
                                     w.outcome in OPEN_OUTCOMES, bool(w.is_duplicate), w.duplicate_of))
        if w.is_duplicate:
            dq.append(f"duplicate_work_order:{w.work_order_id}")

    return EvidencePack(incident_id, mid, m.machine_type, m.asset_criticality, t0, inc.trigger,
                        inc.operator_report, inc.customer_question, lim, readings, sensors, alarms,
                        notes, work_orders, dq)
