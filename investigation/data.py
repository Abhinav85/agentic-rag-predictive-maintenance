"""Load the customer workbook into clean, typed tables.

Rules: never change a source value; add parsed or derived columns next to it.
"""
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from config import WORKBOOK

DUP_WINDOW = pd.Timedelta(minutes=10)


def _ts(series: pd.Series) -> pd.Series:
    out = pd.to_datetime(series.astype(str), format="mixed", errors="coerce")
    bad = series[out.isna() & series.notna()]
    if len(bad):
        raise ValueError(f"unparseable timestamps: {bad.head().tolist()}")
    return out


def _mark_duplicates(wo: pd.DataFrame) -> pd.DataFrame:
    wo = wo.sort_values(["machine_id", "action", "completed_at"]).copy()
    wo["is_duplicate"], wo["duplicate_of"] = False, None
    for _, grp in wo.groupby(["machine_id", "action"]):
        keep = None
        for idx, row in grp.iterrows():
            if keep is not None and row.completed_at - wo.at[keep, "completed_at"] <= DUP_WINDOW:
                # Prefer the non-DUP id as the original.
                orig, dup = (keep, idx) if not str(wo.at[keep, "work_order_id"]).startswith("WO-DUP") else (idx, keep)
                wo.at[dup, "is_duplicate"], wo.at[dup, "duplicate_of"] = True, wo.at[orig, "work_order_id"]
                keep = orig
            else:
                keep = idx
    return wo.sort_index()


@dataclass(frozen=True)
class CustomerData:
    machines: pd.DataFrame
    telemetry: pd.DataFrame
    events: pd.DataFrame
    notes: pd.DataFrame
    work_orders: pd.DataFrame
    documents: pd.DataFrame
    incidents: pd.DataFrame

    def machine(self, machine_id: str) -> pd.Series:
        hit = self.machines[self.machines.machine_id == machine_id]
        if hit.empty:
            raise KeyError(f"unknown machine_id {machine_id!r}")
        return hit.iloc[0]

    def incident(self, incident_id: str) -> pd.Series:
        hit = self.incidents[self.incidents.incident_id == incident_id]
        if hit.empty:
            raise KeyError(f"unknown incident_id {incident_id!r}")
        return hit.iloc[0]

    def current_documents(self) -> pd.DataFrame:
        return self.documents[self.documents.lifecycle_status == "current"]


@lru_cache(maxsize=1)
def load_customer_data(path: str | None = None) -> CustomerData:
    xl = pd.ExcelFile(path or WORKBOOK)
    read = lambda name: pd.read_excel(xl, sheet_name=name)  # noqa: E731
    tel = read("Telemetry")
    tel["ts"] = _ts(tel["timestamp_utc"])
    ev = read("Events")
    ev["ts"] = _ts(ev["event_time_utc"])
    notes = read("Technician_Notes")
    notes["ts"] = _ts(notes["created_at_utc"])
    wo = read("Maintenance")
    wo["completed_at"] = _ts(wo["completed_at_utc"])
    inc = read("Visible_Incidents")
    inc["opened_at"] = _ts(inc["opened_at_utc"])
    return CustomerData(
        machines=read("Machine_Master"), telemetry=tel, events=ev, notes=notes,
        work_orders=_mark_duplicates(wo), documents=read("Manuals_SOPs"), incidents=inc,
    )
