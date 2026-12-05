"""Print everything known about one machine up to a cut-off time.

A study aid for writing the golden set: it "freezes the clock" at the incident
time, so nothing from after the decision moment leaks in (playbook F10).

Usage:
    python scripts/show_evidence.py M-014 "2026-11-13 17:05"
    python scripts/show_evidence.py M-014 "2026-11-13 17:05" --hours 96 --days 60

    --hours  how far back to show telemetry   (default 48)
    --days   how far back to show alarms      (default 30)
    --grace  minutes after the cut-off for which alarms, technician notes and
             work orders still count (default 15). Incident triage notes are written a few
             minutes after the incident opens, and the golden set treats them
             as part of the incident record.
Notes and work orders are shown for the machine's whole history up to cut-off + grace.
"""
import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
WORKBOOK = ROOT / "eval" / "fixtures" / "Factory_Maintenance_Synthetic_Data_Candidate.xlsx"

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 120)
pd.set_option("display.max_rows", 500)


def section(title: str, df: pd.DataFrame) -> None:
    print(f"\n=== {title} ({len(df)} rows) ===")
    print(df.to_string(index=False) if len(df) else "(none)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("machine_id")
    ap.add_argument("cutoff", help='incident time, e.g. "2026-11-13 17:05" (UTC)')
    ap.add_argument("--hours", type=int, default=48)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--grace", type=int, default=15)
    a = ap.parse_args()

    cutoff = pd.Timestamp(a.cutoff)
    grace = cutoff + pd.Timedelta(minutes=a.grace)
    xl = pd.ExcelFile(WORKBOOK)
    read = lambda sheet: pd.read_excel(xl, sheet_name=sheet)

    mm = read("Machine_Master")
    section("Machine limits", mm[mm.machine_id == a.machine_id].T.reset_index()
            .set_axis(["field", "value"], axis=1))

    tel = read("Telemetry")
    tel = tel[tel.machine_id == a.machine_id].copy()
    tel["ts"] = pd.to_datetime(tel.timestamp_utc.astype(str), format="mixed", utc=True).dt.tz_localize(None)
    tel = tel[tel.ts.between(cutoff - pd.Timedelta(hours=a.hours), cutoff)].sort_values("ts")
    section(f"Telemetry, last {a.hours}h before cut-off",
            tel.drop(columns=["timestamp_utc", "machine_id"]))

    ev = read("Events")
    ev = ev[(ev.machine_id == a.machine_id)]
    t = pd.to_datetime(ev.event_time_utc)
    section(f"Alarms/events, last {a.days} days",
            ev[t.between(cutoff - pd.Timedelta(days=a.days), grace)].sort_values("event_time_utc"))

    notes = read("Technician_Notes")
    notes = notes[notes.machine_id == a.machine_id]
    section(f"Technician notes up to cut-off + {a.grace} min",
            notes[pd.to_datetime(notes.created_at_utc) <= grace].sort_values("created_at_utc"))

    wo = read("Maintenance")
    wo = wo[wo.machine_id == a.machine_id]
    section(f"Work orders up to cut-off + {a.grace} min",
            wo[pd.to_datetime(wo.completed_at_utc) <= grace].sort_values("completed_at_utc"))

    print(f"\nClock frozen at {cutoff} (alarms, notes, work orders until {grace}). Anything later is hidden on purpose.")


if __name__ == "__main__":
    main()
