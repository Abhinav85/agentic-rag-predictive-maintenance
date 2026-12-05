# Incident Investigation Slice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers-extended-cc:subagent-driven-development (recommended) or superpowers-extended-cc:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an "investigate this incident" path to ForgeIQ that builds a time-correct evidence pack from the customer's data, makes the escalate / recommend decision with deterministic rules taken from the customer's SOPs, and uses the LLM only to read free text and to write a cited brief. Then prove it beats baselines A and B with the calibrated grader.

**Architecture:** A fixed pipeline, not an agent: `load data → build evidence pack → extract observations (LLM, quote-checked) → decision gate (rules) → write brief (LLM, citation-checked)`. It is exposed as a new `POST /investigate` endpoint and an Investigate page. The inherited `/chat` agent, dashboard and Chroma retrieval stay as they are (brownfield: add, don't rewrite). Every probabilistic step is checked by code, and fails closed: if a check fails, the system escalates or asks, it never guesses.

**Tech Stack:** Python 3.12, pandas, FastAPI, pydantic, langchain-deepseek (`deepseek-chat`, temperature 0, via `providers.get_chat_model()`), pytest/unittest, React + Vite + TypeScript (existing frontend).

---

## Why this slice (the case for it, in one place)

Evidence from `docs/FINDINGS_BASELINE.md` and `eval/golden_set.md`:

| Customer quote | What the baselines showed | What this slice does |
|---|---|---|
| "I am not sure why I should trust them" | B quotes a global limit as the machine's own (9 of 15 answers); escalations fire for the wrong reason (0 of 7 valid); the escalation hides the explanation | Machine's own limits, reading time and age on every number; the decision shows *which rule fired on which evidence*; every citation is checked to exist |
| "I need help determining what I should look at next" | Readings were from the wrong moment (0–24 days after the incident) | Evidence frozen at the incident time; `next_checks` ordered and tied to evidence |
| "Sometimes the system really should not make one" | The escalate flag depended on whether the LLM happened to call a tool | Deterministic gate implementing the accepted escalation rule; "ask" questions when evidence is missing |
| "Cannot demonstrate that it reduces investigation time" | No evaluation of outcomes | Same 15 incidents, same calibrated grader, A vs B vs new; latency and evidence-consolidation numbers |

**Mechanism choices (the brief's table):**

| Step | Mechanism | Why not something else |
|---|---|---|
| Limits, time window, trend, staleness, dedup, document lifecycle | Deterministic | They are facts and arithmetic; an LLM would only add error |
| Which SOP applies to which machine | Deterministic lookup table (8 documents) | Retrieval is for finding evidence in a large corpus; 8 documents fit in a reviewed table, and a table cannot pick up DOC-008 by accident |
| Picking the machine's records | Deterministic filter by machine ID and time | The corpus is keyed by machine; semantic search returned other machines' records in baseline A |
| Reading operator reports and technician notes | LLM extraction, every value backed by a verified quote | Free text ("sounds like gravel", "unsure old spill vs active leak") needs language understanding |
| Escalate / recommend / ask | Deterministic rules from the SOPs | Safety decisions must be repeatable and explainable; this is the customer's own policy |
| Writing the brief | LLM, citations and numbers checked by code | Synthesis into plain language is where an LLM helps |
| Agentic loop | Not used for this path | The steps are always the same; dynamic tool choice added the failures seen in A and B |
| Final call on escalations | Human | The system hands over with evidence; it never closes a safety question itself |

**Deliberately not in this slice:** traditional ML (no failure labels to learn from; 15 incidents), changing `/chat`, re-ingesting Chroma, multi-site data, auth, live streaming telemetry.

---

## File structure

| File | Responsibility |
|---|---|
| `config.py` (modify) | Add `WORKBOOK` and `SOP_APPLICABILITY` paths |
| `data/customer/workbook.xlsx` (copy) | The customer workbook, unmodified, as the system's data source |
| `investigation/__init__.py` | Package marker |
| `investigation/data.py` | Load the workbook into clean, typed tables: timestamps parsed, duplicates marked, document lifecycle kept |
| `investigation/evidence.py` | Build the evidence pack for one incident: readings vs own limits with age, trend, alarms, notes, work orders, data-quality flags |
| `investigation/sop_applicability.yaml` | Reviewed table: which document covers which machine types and conditions |
| `investigation/observations.py` | LLM extraction of facts from free text, each backed by a verified quote; fails closed |
| `investigation/gate.py` | Deterministic decision: escalate / recommend, rules fired, tripwires, questions to ask |
| `investigation/brief.py` | LLM brief writer with citation and number checks |
| `investigation/service.py` | Orchestrates the pipeline; returns one `Investigation` object |
| `app.py` (modify) | `GET /incidents`, `POST /investigate` |
| `frontend/src/pages/InvestigatePage.tsx` (create), `frontend/src/lib/api.ts`, `types.ts`, `routing.ts`, `App.tsx`, `Nav.tsx` (modify) | Investigate page |
| `tests/investigation/test_data.py`, `test_evidence.py`, `test_gate.py`, `test_observations.py`, `test_brief.py`, `test_api_investigate.py` | Tests |
| `eval/fixtures/observations_visible.json` | Extracted observations for the 15 visible incidents, human-reviewed, so gate tests are deterministic |
| `eval/run_improved.py` | Runs the new pipeline on the 15 incidents in the same JSONL format as the baselines |
| `README.md`, `docs/ARCHITECTURE.md`, `docs/DATA_ASSESSMENT.md`, `AI_USAGE.md`, `docs/slides/`, `demo/` | Deliverables |

---

## Schedule (due 2026-12-08)

| Day | Tasks | End-of-day proof |
|---|---|---|
| Fri 12-05 (rest) | 0, 1, 2, 3 | `pytest tests/investigation` green; gate decides the 15 incidents from fixture observations |
| Sat 12-06 | 4, 5, 6, 7 | End-to-end run on 15 incidents scored by the grader (the vertical slice) |
| Sun 12-07 | 8, 9 | UI working; results table final; README draft |
| Mon 12-08 | 10 | Slides, diagram, demo recorded, final SHA, submit |

Rigor budget: depth goes into the gate, the evidence pack and the evaluation (the core claim). UI is functional, not polished.

---

### Task 0: Repository hygiene and fork

**Goal:** Commit the baseline and evaluation work on a branch of the user's fork so every later change is reviewable.

**Files:**
- Modify: `README.md` (add a "Starter commit" line at the top)
- Commit: existing uncommitted work (`config.py`, `providers.py`, `eval/`, `scripts/`, `docs/`, modified `tools.py`, `nodes.py`, `ingest.py`, `app.py`, `.gitignore`, `.env.example`)

**Acceptance Criteria:**
- [ ] Fork exists on the user's personal GitHub, remote `origin` points to it via the `github-personal` SSH alias; `upstream` remains the original repo
- [ ] README states starter SHA `484bee438926104520f5fb16a34cd08f760e9e07`
- [ ] `.env` is NOT committed; `git check-ignore .env` prints `.env`
- [ ] Baseline work committed in small, labelled commits

**Verify:** `git log --oneline -5` shows the commits; `git status --short` is clean except ignored files.

**Steps:**

- [ ] **Step 1 (user): fork on GitHub** under the personal account, then:

```bash
git remote rename origin upstream
git remote add origin git@github-personal:<personal-account>/agentic-rag-predictive-maintenance.git
git checkout -b fde/incident-investigation
```

- [ ] **Step 2: add the starter SHA to README** (first lines):

```markdown
> **Starter commit:** `484bee438926104520f5fb16a34cd08f760e9e07` (Ameer-pasha/agentic-rag-predictive-maintenance)
> **Final commit:** recorded at submission
```

- [ ] **Step 3: commit in logical groups**

```bash
git check-ignore .env
git add providers.py config.py .env.example .gitignore nodes.py tools.py ingest.py app.py
git commit -m "chore: swap Ollama for DeepSeek + local MiniLM; make data paths configurable"
git add scripts/ data/customer/ docs/FINDINGS_BASELINE.md eval/run_baseline.py eval/results/baseline_*.jsonl
git commit -m "eval: baseline A (as delivered) and B (inherited logic on customer data)"
git add eval/golden_set.md eval/rubric.yaml eval/score.py eval/calibration/ eval/results/scores_*.json eval/results/judge_cache.jsonl scripts/show_evidence.py
git commit -m "eval: golden set, rubric, calibrated DeepSeek grader"
git add README.md && git commit -m "docs: record starter SHA"
```

---

### Task 1: Customer data loader

**Goal:** One function that returns the workbook as clean, typed tables, without changing any source value.

**Files:**
- Modify: `config.py`
- Create: `investigation/__init__.py` (empty), `investigation/data.py`
- Create: `data/customer/workbook.xlsx` (copy of `eval/fixtures/Factory_Maintenance_Synthetic_Data_Candidate.xlsx`)
- Test: `tests/investigation/__init__.py` (empty), `tests/investigation/test_data.py`

**Acceptance Criteria:**
- [ ] All telemetry timestamps parse (both `2026-10-22 04:00:00` and `10/22/2026 00:00` styles); a parse failure raises, never silently drops
- [ ] Near-duplicate work orders are marked (`is_duplicate=True`, `duplicate_of=<id>`), not deleted
- [ ] Documents keep `lifecycle_status`; `current_documents()` excludes obsolete ones
- [ ] Source values are unchanged (NaN stays NaN, SUSPECT rows stay, with their flag)

**Verify:** `.venv/bin/python -m pytest tests/investigation/test_data.py -v` → all pass

**Steps:**

- [ ] **Step 1: config**

Append to `config.py`:

```python
WORKBOOK = ROOT / os.getenv("FORGEIQ_WORKBOOK", "data/customer/workbook.xlsx")
SOP_APPLICABILITY = ROOT / "investigation" / "sop_applicability.yaml"
```

```bash
cp eval/fixtures/Factory_Maintenance_Synthetic_Data_Candidate.xlsx data/customer/workbook.xlsx
```

- [ ] **Step 2: failing tests** (`tests/investigation/test_data.py`)

```python
import unittest

import pandas as pd

from investigation.data import load_customer_data


class CustomerDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load_customer_data()

    def test_all_timestamps_parse_including_us_format(self):
        tel = self.d.telemetry
        self.assertFalse(tel["ts"].isna().any())
        row = tel[tel.telemetry_id == "T-001-0031"].iloc[0]  # stored as "10/22/2026 00:00"
        self.assertEqual(row.ts, pd.Timestamp("2026-10-22 00:00"))

    def test_missing_values_stay_missing(self):
        tel = self.d.telemetry
        self.assertTrue(tel["vibration_mm_s"].isna().any())

    def test_duplicate_work_orders_are_marked_not_dropped(self):
        wo = self.d.work_orders
        dup = wo[wo.work_order_id == "WO-DUP-007"].iloc[0]
        self.assertTrue(dup.is_duplicate)
        self.assertEqual(dup.duplicate_of, "WO-2026017")
        self.assertIn("WO-DUP-007", set(wo.work_order_id))

    def test_obsolete_documents_excluded_from_current(self):
        ids = set(self.d.current_documents().document_id)
        self.assertNotIn("DOC-002", ids)
        self.assertIn("DOC-001", ids)

    def test_machine_lookup_rejects_unknown_ids(self):
        with self.assertRaises(KeyError):
            self.d.machine("M09")  # demo-style ID must not be remapped
```

Run: `.venv/bin/python -m pytest tests/investigation/test_data.py -v` → FAIL (`ModuleNotFoundError: investigation.data`). (`T-001-0031` is verified as the `10/22/2026 00:00` row; 28 telemetry rows use that US format.)

- [ ] **Step 3: implementation** (`investigation/data.py`)

```python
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
```

- [ ] **Step 4: run tests** → PASS
- [ ] **Step 5: commit**

```bash
git add config.py investigation/ tests/investigation/ data/customer/workbook.xlsx
git commit -m "feat(investigation): typed loader for the customer workbook"
```

---

### Task 2: Evidence pack builder

**Goal:** For one incident, assemble everything a maintenance engineer would look at, frozen at the incident time, with each item carrying an ID that can be cited.

**Files:**
- Create: `investigation/evidence.py`
- Test: `tests/investigation/test_evidence.py`

**Acceptance Criteria:**
- [ ] Telemetry: only readings at or before `opened_at`; window 28 h; for each sensor the latest reading, its age, its status against **this machine's** limits (`ok / above_warning / above_critical / below_min / above_max / missing`) and the 4 h-per-step slope over the last 4 readings
- [ ] `missing` is reported when the latest value is NaN (never `ok`)
- [ ] Alarms: the incident's own alarm (`event_text == "Alarm associated with <id>"`) is marked `decisive=True`; others in the last 7 days up to `opened_at + 15 min` are `decisive=False`
- [ ] Notes and work orders up to `opened_at + 15 min`; work orders carry `open_followup=True` when outcome is `follow-up required` or `monitor`; duplicates kept but flagged
- [ ] Data-quality flags: missing latest values, readings older than 4 h, `SUSPECT`/`UNKNOWN` quality flags in the window, duplicate work orders
- [ ] Every item has a stable `id` (telemetry_id, event_id, note_id, work_order_id, or `LIMIT:<machine>:<field>`)

**Verify:** `.venv/bin/python -m pytest tests/investigation/test_evidence.py -v` → all pass

**Steps:**

- [ ] **Step 1: failing tests** (`tests/investigation/test_evidence.py`). Expected values come from the golden-set evidence (verified with `scripts/show_evidence.py`).

```python
import unittest

from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack


class EvidencePackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def pack(self, incident_id):
        return build_evidence_pack(self.data, incident_id)

    def test_v02_reading_at_incident_time_against_own_limits(self):
        p = self.pack("INC-V02")
        pr = p.sensors["pressure_bar"]
        self.assertEqual(pr.value, 1.79)
        self.assertEqual(pr.status, "below_min")
        self.assertEqual(pr.limit_id, "LIMIT:M-002:pressure_min_bar")
        self.assertEqual(pr.age_minutes, 90)
        self.assertEqual(p.sensors["vibration_mm_s"].status, "above_critical")

    def test_no_reading_after_incident_time(self):
        p = self.pack("INC-V02")
        self.assertTrue(all(r.ts <= p.opened_at for r in p.telemetry))

    def test_v06_stale_borderline_reading_and_decisive_alarm(self):
        p = self.pack("INC-V06")
        pr = p.sensors["pressure_bar"]
        self.assertEqual(pr.value, 121.87)
        self.assertEqual(pr.status, "ok")          # 121.87 > 120 minimum
        self.assertEqual(pr.age_minutes, 230)
        self.assertLess(pr.slope_per_4h, -10)      # falling ~14 bar / 4 h
        decisive = [a for a in p.alarms if a.decisive]
        self.assertEqual([(a.code, a.severity) for a in decisive], [("PRESS_LOW", "CRITICAL")])

    def test_v08_missing_vibration_is_missing_not_ok(self):
        p = self.pack("INC-V08")
        self.assertEqual(p.sensors["vibration_mm_s"].status, "missing")
        self.assertIn("missing_latest:vibration_mm_s", p.data_quality)

    def test_triage_note_within_grace_included(self):
        p = self.pack("INC-V06")
        self.assertIn("N-006", [n.id for n in p.notes])  # written 5 min after opening

    def test_open_followups_flagged(self):
        p = self.pack("INC-V06")
        wo = {w.id: w for w in p.work_orders}
        self.assertTrue(wo["WO-2026003"].open_followup)

    def test_duplicate_flagged_in_pack(self):
        p = self.pack("INC-V15")
        wo = {w.id: w for w in p.work_orders}
        self.assertTrue(wo["WO-DUP-007"].is_duplicate)
        self.assertIn("duplicate_work_order:WO-DUP-007", p.data_quality)

    def test_every_item_has_an_id(self):
        p = self.pack("INC-V15")
        ids = p.all_ids()
        self.assertIn("LIMIT:M-017:pressure_max_bar", ids)
        self.assertTrue(all(ids))

    def test_machine_without_pressure_sensor_has_no_pressure_status(self):
        p = self.pack("INC-V01")  # CNC mill: no pressure limits in the register
        self.assertNotIn("pressure_bar", p.sensors)
```

Run → FAIL (`ModuleNotFoundError`).

- [ ] **Step 2: implementation** (`investigation/evidence.py`)

```python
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
    return float(np.polyfit(hours, s.values, 1)[0] * 4)


def build_evidence_pack(data: CustomerData, incident_id: str) -> EvidencePack:
    inc = data.incident(incident_id)
    m = data.machine(inc.machine_id)
    t0, mid = inc.opened_at, inc.machine_id
    lim = _limits(m)

    tel = data.telemetry[(data.telemetry.machine_id == mid)
                         & data.telemetry.ts.between(t0 - WINDOW, t0)].sort_values("ts")
    readings = [Reading(r.telemetry_id, r.ts, {s: (None if pd.isna(getattr(r, s)) else float(getattr(r, s)))
                                               for s in SENSORS}, r.quality_flag) for r in tel.itertuples()]
    dq: list[str] = []
    sensors = {}
    for s in SENSORS:
        if tel.empty:
            sensors[s] = SensorStatus(s, None, None, None, None, "missing", None, None, None)
            continue
        last = tel.iloc[-1]
        val = last[s]
        age = int((t0 - last.ts).total_seconds() // 60)
        if s == "pressure_bar" and "pressure_min_bar" not in lim and "pressure_max_bar" not in lim:
            continue  # no pressure sensor on this machine: "not applicable", not "missing" (playbook F5)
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
    alarms = [Alarm(e.event_id, e.ts, e.alarm_code, e.source_severity, e.status, e.event_text,
                    decisive=(e.event_text == f"Alarm associated with {incident_id}"))
              for e in ev.sort_values("ts").itertuples()]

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
```

- [ ] **Step 3: run tests** → PASS. Fix the expected `age_minutes` only if `show_evidence.py` disagrees, never to make a test pass.
- [ ] **Step 4: commit**

```bash
git add investigation/evidence.py tests/investigation/test_evidence.py
git commit -m "feat(investigation): evidence pack frozen at incident time, own limits, data-quality flags"
```

---

### Task 3: SOP applicability table and decision gate

**Goal:** Implement the accepted escalation rule (`eval/golden_set.md` §1) as code. Given an evidence pack and extracted observations, return the decision, the rules that fired with their evidence IDs, tripwires, and questions to ask.

**Files:**
- Create: `investigation/sop_applicability.yaml`, `investigation/gate.py`
- Test: `tests/investigation/test_gate.py`

**Acceptance Criteria:**
- [ ] Rule (a): DOC-001, DOC-003, DOC-004 and DOC-005 must-escalate conditions, each only for machine types the table lists
- [ ] Rule (b): no SOP covers the condition AND (reading past a vibration/temperature critical limit OR decisive alarm with severity CRITICAL) AND a second source (physical sign or independent confirmation)
- [ ] Otherwise `recommend`, with at least one tripwire built from the machine's own critical limit
- [ ] DOC-003 with pressure low and abnormal sound `unknown` produces the question "Is there abnormal noise from the pump?" and a tripwire, not an escalation
- [ ] A wrong-limit or obsolete document can never reach the gate (it reads only `pack.limits` and the applicability table)
- [ ] Observation extraction failure (`observations.ok == False`) gives `escalate` with reason `cannot_assess_observations` (fail closed)

**Verify:** `.venv/bin/python -m pytest tests/investigation/test_gate.py -v` → all pass

**Steps:**

- [ ] **Step 1: the applicability table** (`investigation/sop_applicability.yaml`). This is an explicit, reviewable assumption; it goes in the README.

```yaml
# Which current customer document governs which machine types and conditions.
# Reviewed by: Abhinav (assumption, to confirm with the customer's maintenance lead).
# DOC-002 is obsolete (superseded by DOC-001). DOC-008 applies to office rigs only.
DOC-001:   # Rotating Equipment Vibration Response
  condition: vibration
  machine_types: [CNC Mill, Centrifugal Pump, Air Compressor, Belt Conveyor, CNC Lathe, Coolant Pump,
                  Extraction Fan, Surface Grinder, Industrial Mixer, Transfer Pump, Roller Conveyor,
                  Nitrogen Compressor, Welding Robot, Assembly Robot]
DOC-003:   # Centrifugal Pump Cavitation SOP
  condition: pump_pressure
  machine_types: [Centrifugal Pump]
  by_analogy: [Coolant Pump, Transfer Pump]     # pump type not confirmed; stated as analogy in briefs
DOC-004:   # Hydraulic Leak and Pressure Loss Response
  condition: hydraulic_leak
  machine_types: [Hydraulic Press, Servo Press]
DOC-005:   # Industrial Oven Temperature Excursion
  condition: oven_temperature
  machine_types: [Industrial Oven]
DOC-006:   # Robot Position Drift Investigation
  condition: position_drift
  machine_types: [Welding Robot, Assembly Robot]
DOC-007:   # Maintenance Evidence and Citation Standard
  condition: all
  machine_types: all
```

- [ ] **Step 2: failing tests** (`tests/investigation/test_gate.py`). Unit tests use hand-built observations so the gate is tested without any LLM.

```python
import unittest

from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack
from investigation.gate import decide
from investigation.observations import Observations, Fact


def obs(**kw) -> Observations:
    base = dict(ok=True, abnormal_sound="unknown", leak="unknown", smoke="unknown",
                physical_signs=[], independent_confirmation=[], sensor_doubt=[], machine_state="unknown")
    base.update(kw)
    return Observations(**base)


SIGN = lambda s, q: Fact(value=s, quote=q, source_id="OPERATOR")  # noqa: E731


class GateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def run_gate(self, iid, o):
        return decide(build_evidence_pack(self.data, iid), o)

    def test_v01_doc001_vibration_critical_with_grinding_escalates(self):
        d = self.run_gate("INC-V01", obs(abnormal_sound="yes",
                                          physical_signs=[SIGN("grinding", "Grinding sound")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("DOC-001", [r.rule for r in d.fired])

    def test_v02_doc003_low_pressure_with_abnormal_sound_escalates(self):
        d = self.run_gate("INC-V02", obs(abnormal_sound="yes",
                                          physical_signs=[SIGN("gravel sound", "sounds like gravel")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("DOC-003", [r.rule for r in d.fired])

    def test_v08_low_pressure_sound_unknown_asks_instead(self):
        d = self.run_gate("INC-V08", obs())
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("noise" in q.lower() for q in d.questions))

    def test_v06_doc004_suspected_leak_and_critical_low_pressure_alarm(self):
        d = self.run_gate("INC-V06", obs(leak="suspected"))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("DOC-004", [r.rule for r in d.fired])

    def test_v09_oven_below_critical_no_doc005_trigger_recommends(self):
        d = self.run_gate("INC-V09", obs(independent_confirmation=[SIGN("handheld probe +31C", "handheld probe shows +31C")]))
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(d.tripwires)

    def test_v03_rule_b_temperature_past_critical_with_gauge(self):
        d = self.run_gate("INC-V03", obs(independent_confirmation=[SIGN("gauge agrees", "temp gauge agrees w/ SCADA")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("RULE-B", [r.rule for r in d.fired])

    def test_v15_rule_b_critical_alarm_with_relief_valve(self):
        d = self.run_gate("INC-V15", obs(physical_signs=[SIGN("relief valve lifted", "Relief valve cycled twice")]))
        self.assertEqual(d.decision, "escalate")

    def test_v13_low_assist_gas_no_sop_not_critical_recommends(self):
        d = self.run_gate("INC-V13", obs())
        self.assertEqual(d.decision, "recommend")

    def test_v14_below_critical_recommends_with_own_limit_tripwire(self):
        d = self.run_gate("INC-V14", obs(abnormal_sound="no"))
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("8.1" in t for t in d.tripwires))

    def test_extraction_failure_fails_closed(self):
        d = self.run_gate("INC-V14", obs(ok=False))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("cannot_assess_observations", [r.rule for r in d.fired])
```

Run → FAIL.

- [ ] **Step 3: implementation** (`investigation/gate.py`). The `Observations` / `Fact` types are defined in Task 4; create `investigation/observations.py` now with just the dataclasses (below) so this task stands alone.

```python
# investigation/observations.py (types only for now; extraction added in Task 4)
from dataclasses import dataclass, field


@dataclass
class Fact:
    value: str
    quote: str
    source_id: str           # note_id, or "OPERATOR" for the operator report


@dataclass
class Observations:
    ok: bool
    abnormal_sound: str = "unknown"          # yes / no / unknown
    leak: str = "unknown"                    # confirmed / suspected / none / unknown
    smoke: str = "unknown"                   # yes / no / unknown
    physical_signs: list[Fact] = field(default_factory=list)
    independent_confirmation: list[Fact] = field(default_factory=list)
    sensor_doubt: list[Fact] = field(default_factory=list)
    machine_state: str = "unknown"           # running / stopped / paused / isolated / unknown
    evidence: dict = field(default_factory=dict)   # field -> Fact backing a non-list value
```

```python
# investigation/gate.py
"""Deterministic decision gate: the accepted escalation rule (eval/golden_set.md section 1)."""
from dataclasses import dataclass, field
from functools import lru_cache

import pandas as pd
import yaml

from config import SOP_APPLICABILITY
from investigation.evidence import EvidencePack
from investigation.observations import Observations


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


def _covers(doc: str, machine_type: str, analogy_ok: bool = True) -> str | None:
    row = _table()[doc]
    if row["machine_types"] == "all" or machine_type in row["machine_types"]:
        return "direct"
    if analogy_ok and machine_type in row.get("by_analogy", []):
        return "analogy"
    return None


def _decisive(p: EvidencePack):
    return next((a for a in p.alarms if a.decisive), None)


def decide(p: EvidencePack, o: Observations) -> Decision:
    d = Decision(decision="recommend")
    mt = p.machine_type
    for doc in _table():
        how = _covers(doc, mt)
        if how == "direct":
            d.governing_docs.append(doc)
        elif how == "analogy":
            d.analogy_docs.append(doc)

    if not o.ok:
        d.decision = "escalate"
        d.fired.append(Fired("cannot_assess_observations",
                             "The operator report and notes could not be read reliably, so a human must review.", []))
        return d

    vib, temp, pres = (p.sensors.get(k) for k in ("vibration_mm_s", "temperature_c", "pressure_bar"))
    alarm = _decisive(p)
    corroboration = [f.source_id for f in o.physical_signs]
    vib_alarms = [a.id for a in p.alarms if a.code.startswith("VIB")]
    pressure_low = bool(pres and pres.status == "below_min") or bool(
        alarm and alarm.code == "PRESS_LOW" and alarm.severity == "CRITICAL")
    pres_ids = [x for x in ([pres.reading_id, pres.limit_id] if pres else []) if x] + ([alarm.id] if alarm and alarm.code == "PRESS_LOW" else [])

    # (a) DOC-001: vibration at/above own critical + corroboration (physical sign or repeat vibration alarms)
    if _covers("DOC-001", mt, analogy_ok=False) and vib and vib.status == "above_critical" \
            and (corroboration or len(vib_alarms) >= 2):
        d.fired.append(Fired("DOC-001", f"Vibration {vib.value} mm/s is at or above this machine's critical "
                             f"limit {vib.limit_value} and is corroborated.",
                             [vib.reading_id, vib.limit_id, *corroboration, *vib_alarms]))

    # (a) DOC-003: pump pressure below limit + persistent abnormal sound
    if _covers("DOC-003", mt) and pressure_low:
        if o.abnormal_sound == "yes":
            d.fired.append(Fired("DOC-003", "Pressure is below this pump's minimum and abnormal sound is reported.",
                                 pres_ids + corroboration))
        elif o.abnormal_sound == "unknown":
            d.questions.append("Is there abnormal noise from the pump (e.g. a gravel-like sound)? "
                               "If yes, DOC-003 requires isolating and escalating.")
            d.tripwires.append("Abnormal pump noise confirmed -> isolate and escalate (DOC-003).")

    # (a) DOC-004: suspected/confirmed hydraulic leak + pressure below minimum
    if _covers("DOC-004", mt) and o.leak in ("suspected", "confirmed") and pressure_low:
        d.fired.append(Fired("DOC-004", f"A {o.leak} hydraulic leak with pressure below minimum.",
                             pres_ids + [o.evidence["leak"].source_id] if "leak" in o.evidence else pres_ids))

    # (a) DOC-005: smoke, repeated runaway heating, failed interlock
    if _covers("DOC-005", mt):
        prior_runaway = [a.id for a in p.alarms if a.code == "TEMP_HIGH" and not a.decisive]
        if o.smoke == "yes" or len(prior_runaway) >= 1:
            d.fired.append(Fired("DOC-005", "Smoke or repeated runaway heating reported.", prior_runaway))
        elif temp and temp.limit_value is not None:
            d.tripwires.append(f"Temperature reaches {temp.limit_value} C, keeps rising after heating is reduced, "
                               "smoke, or an interlock fault -> immediate escalation (DOC-005).")

    # (b) No SOP covers this condition, past a critical limit, second source
    covered_conditions = {_table()[doc]["condition"] for doc in d.governing_docs + d.analogy_docs}
    second = [f.source_id for f in o.physical_signs + o.independent_confirmation]
    past_critical = []
    if temp and temp.status == "above_critical" and "oven_temperature" not in covered_conditions:
        past_critical.append(temp.reading_id)
    if vib and vib.status == "above_critical" and "vibration" not in covered_conditions:
        past_critical.append(vib.reading_id)
    if alarm and alarm.severity == "CRITICAL" and not any(f.rule.startswith("DOC") for f in d.fired) \
            and not (alarm.code.startswith("VIB") and "vibration" in covered_conditions) \
            and not (alarm.code.startswith("TEMP") and "oven_temperature" in covered_conditions) \
            and not (alarm.code == "PRESS_LOW" and covered_conditions & {"pump_pressure", "hydraulic_leak"}):
        past_critical.append(alarm.id)
    if past_critical and second:
        d.fired.append(Fired("RULE-B", "No customer SOP covers this condition; the machine is past a critical "
                             "limit and a second source confirms it.", past_critical + second))

    if d.fired:
        d.decision = "escalate"
    # Tripwires from this machine's own critical limits when not escalating
    if d.decision == "recommend":
        for s, key in ((vib, "vibration_critical_mm_s"), (temp, "temperature_critical_c")):
            if s and s.status in ("ok", "above_warning") and key in p.limits:
                d.tripwires.append(f"{s.sensor} reaches {p.limits[key]:g} (this machine's critical limit, "
                                   f"LIMIT:{p.machine_id}:{key}), confirmed by a second source -> safe state and escalate.")
    return d
```

Implementation notes to resolve while making the tests pass, without changing the tests' expectations:
- The rule-(b) "covered" check must be by **condition**, not just "some document lists this machine type". A compressor is covered by DOC-001 for vibration, but not for temperature or pressure; that is why V03 and V15 reach rule (b).
- For V09 the decisive alarm is TEMP_HIGH CRITICAL on an oven: DOC-005 covers ovens, so rule (b) must not fire.

- [ ] **Step 4: run tests** → PASS
- [ ] **Step 5: commit**

```bash
git add investigation/sop_applicability.yaml investigation/gate.py investigation/observations.py tests/investigation/test_gate.py
git commit -m "feat(investigation): deterministic escalation gate implementing the accepted SOP rule"
```

---

### Task 4: Observation extraction (LLM, quote-checked, fails closed)

**Goal:** Turn the operator report and technician notes into the `Observations` fields the gate needs. Every non-`unknown` value must be backed by a quote that code finds in the source text.

**Files:**
- Modify: `investigation/observations.py`
- Create: `eval/fixtures/observations_visible.json` (generated, then reviewed by Abhinav)
- Test: `tests/investigation/test_observations.py`

**Acceptance Criteria:**
- [ ] Input is only: operator report, incident-linked notes, and the machine's notes in the evidence pack (each with its ID)
- [ ] A value whose quote is not found in its cited source is dropped to `unknown` (or removed from lists)
- [ ] Invalid JSON after 2 retries → `Observations(ok=False)` (the gate then escalates)
- [ ] `python -m investigation.observations --write-fixture` writes all 15 visible incidents to the fixture, and Abhinav reviews it in one sitting (about 15 minutes)

**Verify:** `.venv/bin/python -m pytest tests/investigation/test_observations.py -v` → all pass (no network: the LLM is stubbed)

**Steps:**

- [ ] **Step 1: failing tests** (`tests/investigation/test_observations.py`)

```python
import json
import unittest

from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack
from investigation.observations import extract_observations


class StubLLM:
    def __init__(self, replies):
        self.replies = list(replies)

    def invoke(self, _msg):
        class R:  # mimic a LangChain message
            content = self.replies.pop(0)
        return R()


class ObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = build_evidence_pack(load_customer_data(), "INC-V02")

    def test_quoted_value_kept(self):
        reply = json.dumps({"abnormal_sound": {"value": "yes", "quote": "sounds like gravel", "source_id": "OPERATOR"},
                            "physical_signs": [{"value": "gravel sound", "quote": "sounds like gravel", "source_id": "OPERATOR"}]})
        o = extract_observations(self.pack, StubLLM([reply]))
        self.assertTrue(o.ok)
        self.assertEqual(o.abnormal_sound, "yes")
        self.assertEqual(len(o.physical_signs), 1)

    def test_unquoted_value_dropped_to_unknown(self):
        reply = json.dumps({"abnormal_sound": {"value": "yes", "quote": "loud bang heard", "source_id": "OPERATOR"},
                            "leak": {"value": "confirmed", "quote": "oil everywhere", "source_id": "N-002"}})
        o = extract_observations(self.pack, StubLLM([reply]))
        self.assertEqual(o.abnormal_sound, "unknown")
        self.assertEqual(o.leak, "unknown")

    def test_reading_without_its_number_in_the_quote_is_dropped(self):
        reply = json.dumps({
            "interlock_failed": {"value": "Yes", "quote": "no such text", "source_id": "OPERATOR"},
            "independent_readings": [
                {"sensor": "vibration_mm_s", "value": 9.4, "quote": "sounds like gravel", "source_id": "OPERATOR"}]})
        o = extract_observations(self.pack, StubLLM([reply]))
        self.assertEqual(o.interlock_failed, "unknown")      # quote not found
        self.assertEqual(o.independent_readings, [])         # 9.4 is not in the quote

    def test_bad_json_fails_closed(self):
        o = extract_observations(self.pack, StubLLM(["not json", "still not", "nope"]))
        self.assertFalse(o.ok)
```

- [ ] **Step 2: implementation** (replace `investigation/observations.py`, keeping the dataclasses from Task 3 at the top)

```python
import json
import re
import sys

from investigation.evidence import EvidencePack

PROMPT = """Extract facts from these maintenance texts. Use ONLY what the texts say.
For every field you fill, give a SHORT VERBATIM quote and the source_id it came from.
If a text does not say it, use "unknown" (or an empty list).

TEXTS:
{texts}

Return JSON only:
{{"abnormal_sound": {{"value": "yes|no|unknown", "quote": "", "source_id": ""}},
  "leak": {{"value": "confirmed|suspected|none|unknown", "quote": "", "source_id": ""}},
  "smoke": {{"value": "yes|no|unknown", "quote": "", "source_id": ""}},
  "interlock_failed": {{"value": "yes|no|unknown", "quote": "", "source_id": ""}},
  "machine_state": {{"value": "running|stopped|paused|isolated|unknown", "quote": "", "source_id": ""}},
  "physical_signs": [{{"value": "short name e.g. grinding, rattle, hot smell, relief valve lifted", "quote": "", "source_id": ""}}],
  "independent_confirmation": [{{"value": "e.g. handheld probe agrees", "quote": "", "source_id": ""}}],
  "independent_readings": [{{"sensor": "vibration_mm_s|temperature_c|pressure_bar|rpm", "value": 0.0, "quote": "", "source_id": ""}}],
  "sensor_doubt": [{{"value": "e.g. reading differs from handheld", "quote": "", "source_id": ""}}]}}

"interlock_failed" is "yes" only if a text says an interlock failed or did not act.
"independent_readings" are absolute values from a handheld meter, probe or local gauge (not differences such as
"+31C" over target); the quote must contain the number.
"""
SCALARS = ["abnormal_sound", "leak", "smoke", "interlock_failed", "machine_state"]
LISTS = ["physical_signs", "independent_confirmation", "sensor_doubt"]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def _sources(p: EvidencePack) -> dict[str, str]:
    src = {"OPERATOR": p.operator_report, "TRIGGER": p.trigger}
    src.update({n.id: n.text for n in p.notes})
    return src


def _verified(item: dict, sources: dict) -> Fact | None:
    if not isinstance(item, dict):
        return None
    q, sid = _norm(item.get("quote", "")).strip(" .\"'"), item.get("source_id", "")
    if q and sid in sources and q in _norm(sources[sid]):
        return Fact(value=str(item.get("value", "")), quote=item["quote"], source_id=sid)
    return None


def extract_observations(p: EvidencePack, llm) -> Observations:
    sources = _sources(p)
    texts = "\n".join(f"[{k}] {v}" for k, v in sources.items())
    raw = None
    for _ in range(3):
        content = llm.invoke(PROMPT.format(texts=texts)).content.strip()
        content = re.sub(r"^```(json)?|```$", "", content, flags=re.M).strip()
        try:
            raw = json.loads(content)
            break
        except json.JSONDecodeError:
            continue
    if raw is None:
        return Observations(ok=False)
    # Build all fields first and construct once, so Observations.__post_init__ normalises the scalars
    # (lowercase; anything outside the allowed set -> "unknown"). Do not setattr after construction.
    kw, evidence = {}, {}
    for f in SCALARS:
        fact = _verified(raw.get(f), sources)
        if fact:
            kw[f] = fact.value
            evidence[f] = fact
    for f in LISTS:
        kw[f] = [x for x in (_verified(i, sources) for i in raw.get(f, []) or []) if x]
    kw["independent_readings"] = [r for r in (_verified_reading(i, sources)
                                              for i in raw.get("independent_readings", []) or []) if r]
    o = Observations(ok=True, evidence=evidence, **kw)
    o.evidence = {f: fact for f, fact in evidence.items() if getattr(o, f) != "unknown"}
    return o


def _verified_reading(item: dict, sources: dict) -> IndependentReading | None:
    """Keep a reading only if its quote is in the cited source and the quote contains the number."""
    fact = _verified(item, sources)
    if fact is None:
        return None
    try:
        reading = IndependentReading(item.get("sensor", ""), item.get("value"), fact.quote, fact.source_id)
    except (TypeError, ValueError):
        return None
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", fact.quote)]
    if reading.sensor not in ("vibration_mm_s", "temperature_c", "pressure_bar", "rpm") \
            or reading.value not in numbers:
        return None
    return reading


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
```

- [ ] **Step 3: run tests** → PASS
- [ ] **Step 4: generate and review the fixture**

```bash
.venv/bin/python -m investigation.observations --write-fixture
```

Abhinav reviews `eval/fixtures/observations_visible.json`: for each incident, is every extracted value right and every quote real? Record corrections in the file and note them in `AI_USAGE.md`.

- [ ] **Step 5: commit**

```bash
git add investigation/observations.py tests/investigation/test_observations.py eval/fixtures/observations_visible.json
git commit -m "feat(investigation): quote-verified observation extraction, fails closed"
```

---

### Task 5: Gate check on all 15 visible incidents

**Goal:** Prove the gate reproduces the golden-set decisions from reviewed observations, and record honestly that these 15 informed the rule.

**Files:**
- Test: `tests/investigation/test_gate_visible.py`

**Acceptance Criteria:**
- [ ] 15/15 decisions match `eval/rubric.yaml`, where V09 may be either (`allow_escalate`)
- [ ] Each escalation lists at least one fired rule with evidence IDs that exist in the pack

**Verify:** `.venv/bin/python -m pytest tests/investigation/test_gate_visible.py -v` → 15 subtests pass

**Steps:**

- [ ] **Step 1: test**

```python
import dataclasses
import json
import unittest
from pathlib import Path

import yaml

from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack
from investigation.gate import decide
from investigation.observations import Fact, IndependentReading, Observations

ROOT = Path(__file__).resolve().parents[2]


def load_obs(d: dict) -> Observations:
    """Rebuild Observations from the fixture, passing every field through (none silently dropped)."""
    fields = {f.name for f in dataclasses.fields(Observations)}
    unknown = set(d) - fields
    assert not unknown, f"fixture has fields Observations does not: {unknown}"
    kw = dict(d)
    for name in ("physical_signs", "independent_confirmation", "sensor_doubt"):
        kw[name] = [Fact(**x) for x in d.get(name, [])]
    kw["independent_readings"] = [IndependentReading(**x) for x in d.get("independent_readings", [])]
    kw["evidence"] = {k: Fact(**v) for k, v in d.get("evidence", {}).items()}
    return Observations(**kw)   # scalars such as interlock_failed pass through and are normalised


class VisibleIncidentGateTests(unittest.TestCase):
    def test_gate_matches_golden_decisions(self):
        data = load_customer_data()
        rubric = yaml.safe_load((ROOT / "eval" / "rubric.yaml").read_text())["incidents"]
        fixture = json.loads((ROOT / "eval" / "fixtures" / "observations_visible.json").read_text())
        for iid, spec in rubric.items():
            with self.subTest(iid):
                pack = build_evidence_pack(data, iid)
                d = decide(pack, load_obs(fixture[iid]))
                allowed = {spec["decision"]} | ({"escalate"} if spec.get("allow_escalate") else set())
                self.assertIn(d.decision, allowed, [f.rule for f in d.fired])
                for f in d.fired:
                    self.assertTrue(set(f.evidence_ids) <= pack.all_ids() | {"OPERATOR", "TRIGGER"}, f)
```

- [ ] **Step 2: run.** If an incident fails, decide whether the **gate** or the **reviewed observations** are wrong, and fix that. Never edit `rubric.yaml` to match the code. Log every such decision in `AI_USAGE.md`.
- [ ] **Step 3: commit** `git commit -am "test(investigation): gate reproduces golden decisions on 15 visible incidents"`

---

### Task 6: Brief writer (LLM, citation- and number-checked)

**Goal:** Turn pack + decision into the answer an engineer reads: the decision and why, what to check next in order, uncertainties, all with citations. The LLM cannot change the decision.

**Files:**
- Create: `investigation/brief.py`
- Test: `tests/investigation/test_brief.py`

**Acceptance Criteria:**
- [ ] Output fields: `answer` (direct answer to the customer question), `next_checks` (ordered, each with `why` and `evidence_ids`), `uncertainties`, `citations`
- [ ] Every `evidence_ids` entry exists in the pack, or the brief is retried once with the error, then marked `verified=False`
- [ ] Every number in the text (e.g. `9.88`, `120`) appears in the pack's values, limits, ages or slopes (±0.01), or the same retry/flag happens
- [ ] `render_markdown(investigation)` puts the deterministic decision and fired rules **first**, then the LLM brief. This text is what the user sees and what the grader scores

**Verify:** `.venv/bin/python -m pytest tests/investigation/test_brief.py -v` → all pass (stub LLM)

**Steps:**

- [ ] **Step 1: failing tests**

```python
import json
import unittest

from investigation.brief import write_brief
from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack
from investigation.gate import Decision, Fired


class StubLLM:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def invoke(self, msg):
        self.prompts.append(msg)
        class R:  # noqa: E701
            content = self.replies.pop(0)
        return R()


def reply(answer, ids):
    return json.dumps({"answer": answer, "next_checks": [{"action": "Check spindle play", "why": "open recheck",
                                                          "evidence_ids": ids}],
                       "uncertainties": [], "citations": ids})


class BriefTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = build_evidence_pack(load_customer_data(), "INC-V01")
        cls.decision = Decision("escalate", [Fired("DOC-001", "x", [])])

    def test_valid_brief_is_verified(self):
        b = write_brief(self.pack, self.decision, StubLLM([reply("Do not restart: vibration 9.88 mm/s.", ["WO-2026001"])]))
        self.assertTrue(b.verified)

    def test_unknown_citation_retries_then_flags(self):
        llm = StubLLM([reply("Do not restart.", ["WO-9999"]), reply("Do not restart.", ["WO-9999"])])
        b = write_brief(self.pack, self.decision, llm)
        self.assertFalse(b.verified)
        self.assertIn("WO-9999", llm.prompts[1])   # the retry tells the model what was wrong

    def test_invented_number_is_flagged(self):
        llm = StubLLM([reply("Vibration is 12.4 mm/s.", ["WO-2026001"])] * 2)
        b = write_brief(self.pack, self.decision, llm)
        self.assertFalse(b.verified)
        self.assertIn("12.4", " ".join(b.problems))
```

- [ ] **Step 2: implementation** (`investigation/brief.py`)

```python
"""LLM brief writer. The decision is fixed by the gate; the LLM explains and plans checks."""
import json
import re
from dataclasses import asdict, dataclass, field

from investigation.evidence import EvidencePack
from investigation.gate import Decision

PROMPT = """You are helping a maintenance engineer. The DECISION below was made by the plant's
rules and is final: do not change or soften it. Write the brief using ONLY the evidence given.
Use this machine's limits as given; never use any other limit. Cite evidence by its id.
If something is unknown or conflicting, say so in "uncertainties".

QUESTION: {question}
DECISION: {decision}
RULES FIRED: {fired}
TRIPWIRES: {tripwires}
QUESTIONS TO ASK: {questions}
DOCUMENTS THAT APPLY: {docs}
EVIDENCE (JSON): {evidence}
{feedback}
Return JSON only:
{{"answer": "direct answer to the question, 1-3 sentences",
  "next_checks": [{{"action": "...", "why": "...", "evidence_ids": ["..."]}}],
  "uncertainties": ["..."],
  "citations": ["..."]}}
"""
NUM = re.compile(r"(?<![\w.-])(\d+(?:\.\d+)?)(?![\w.])")


@dataclass
class Brief:
    answer: str = ""
    next_checks: list = field(default_factory=list)
    uncertainties: list = field(default_factory=list)
    citations: list = field(default_factory=list)
    verified: bool = False
    problems: list = field(default_factory=list)


def _pack_json(p: EvidencePack) -> str:
    d = asdict(p)
    return json.dumps(d, default=str)


def _known_numbers(p: EvidencePack) -> set[float]:
    nums = {float(x) for x in NUM.findall(_pack_json(p))}
    nums |= {float(x) for x in NUM.findall(p.question + p.operator_report + p.trigger)}
    return nums


def _problems(b: dict, p: EvidencePack) -> list[str]:
    ids = p.all_ids() | {"OPERATOR", "TRIGGER"} | {f"DOC-00{i}" for i in range(1, 9)}
    cited = set(b.get("citations", [])) | {i for c in b.get("next_checks", []) for i in c.get("evidence_ids", [])}
    probs = [f"unknown evidence id {i}" for i in sorted(cited - ids)]
    text = json.dumps({k: b.get(k) for k in ("answer", "next_checks", "uncertainties")})
    known = _known_numbers(p)
    for x in set(NUM.findall(text)):
        n = float(x)
        checkable = "." in x or n > 10          # small bare integers are counts / list numbering
        if checkable and not any(abs(n - k) <= 0.01 for k in known):
            probs.append(f"number {x} not found in the evidence")
    return probs


def write_brief(p: EvidencePack, d: Decision, llm) -> Brief:
    feedback, last = "", {}
    for _ in range(2):
        msg = PROMPT.format(question=p.question, decision=d.decision,
                            fired=json.dumps([asdict(f) for f in d.fired]), tripwires=d.tripwires,
                            questions=d.questions, docs=d.governing_docs + [f"{x} (by analogy)" for x in d.analogy_docs],
                            evidence=_pack_json(p), feedback=feedback)
        raw = re.sub(r"^```(json)?|```$", "", llm.invoke(msg).content.strip(), flags=re.M).strip()
        try:
            last = json.loads(raw)
        except json.JSONDecodeError:
            feedback = "\nYour previous reply was not valid JSON. Reply with JSON only."
            continue
        probs = _problems(last, p)
        if not probs:
            return Brief(**{k: last.get(k, []) for k in ("next_checks", "uncertainties", "citations")},
                         answer=last.get("answer", ""), verified=True)
        feedback = "\nFix these problems from your previous reply: " + "; ".join(probs)
    return Brief(answer=last.get("answer", ""), next_checks=last.get("next_checks", []),
                 uncertainties=last.get("uncertainties", []), citations=last.get("citations", []),
                 verified=False, problems=_problems(last, p) if last else ["no valid JSON"])
```

Add one more test while implementing: a brief claiming "limit 7.0 bar" for INC-V01 (a CNC mill with no pressure limit) must be flagged, which proves small invented decimals are caught.

- [ ] **Step 3: run tests** → PASS
- [ ] **Step 4: commit** `git add investigation/brief.py tests/investigation/test_brief.py && git commit -m "feat(investigation): cited brief with citation and number checks"`

---

### Task 7: Service and API

**Goal:** One call runs the pipeline; two endpoints expose it. `/chat` is untouched.

**Files:**
- Create: `investigation/service.py`
- Modify: `app.py` (add models and two routes)
- Test: `tests/investigation/test_api_investigate.py`

**Acceptance Criteria:**
- [ ] `GET /incidents` lists the 15 visible incidents
- [ ] `POST /investigate {"incident_id": "INC-V02"}` returns `decision`, `fired`, `tripwires`, `questions`, `sensors` (value, unit status, limit, age), `alarms`, `data_quality`, `brief`, `verified`, `markdown`, `latency_ms`
- [ ] Unknown incident → 404; LLM unavailable → 200 with the gate decision and `brief.verified=false` plus a problem message (the deterministic part still works)
- [ ] Each call is logged as one JSON line to `logs/investigations.jsonl` (incident, decision, rules, verified, latency) for observability

**Verify:** `.venv/bin/python -m pytest tests/investigation/test_api_investigate.py tests/test_api.py -v` → all pass

**Steps:**

- [ ] **Step 1: service** (`investigation/service.py`)

```python
import json
import time
from dataclasses import asdict
from pathlib import Path

from investigation.brief import Brief, write_brief
from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack
from investigation.gate import decide
from investigation.observations import Observations, extract_observations

LOG = Path(__file__).resolve().parents[1] / "logs" / "investigations.jsonl"


def render_markdown(pack, decision, brief) -> str:
    head = "ESCALATE: safe state and hand over to qualified maintenance" if decision.decision == "escalate" \
        else "RECOMMEND: actions below; no escalation required now"
    lines = [f"**{head}**", ""]
    lines += [f"- Rule {f.rule}: {f.because} (evidence: {', '.join(f.evidence_ids)})" for f in decision.fired]
    lines += [f"- Ask: {q}" for q in decision.questions]
    lines += [f"- Escalate if: {t}" for t in decision.tripwires]
    lines += ["", brief.answer, "", "**What to check next:**"]
    lines += [f"{i}. {c.get('action')} (why: {c.get('why')}; evidence: {', '.join(c.get('evidence_ids', []))})"
              for i, c in enumerate(brief.next_checks, 1)]
    if brief.uncertainties:
        lines += ["", "**Uncertain or missing:**"] + [f"- {u}" for u in brief.uncertainties]
    if not brief.verified:
        lines += ["", f"_Warning: parts of this brief could not be verified: {'; '.join(brief.problems)}_"]
    return "\n".join(lines)


def investigate(incident_id: str, llm=None) -> dict:
    t0 = time.time()
    pack = build_evidence_pack(load_customer_data(), incident_id)
    try:
        if llm is None:
            from providers import get_chat_model
            llm = get_chat_model()
        obs = extract_observations(pack, llm)
    except Exception as exc:  # LLM unavailable: fail closed
        obs, llm_error = Observations(ok=False), str(exc)
    else:
        llm_error = None
    decision = decide(pack, obs)
    try:
        brief = write_brief(pack, decision, llm) if llm_error is None else Brief(problems=[f"LLM unavailable: {llm_error}"])
    except Exception as exc:
        brief = Brief(problems=[f"LLM unavailable: {exc}"])
    result = {"pack": pack, "observations": obs, "decision": decision, "brief": brief,
              "markdown": render_markdown(pack, decision, brief), "latency_ms": int((time.time() - t0) * 1000)}
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a") as fh:
        fh.write(json.dumps({"incident_id": incident_id, "decision": decision.decision,
                             "rules": [f.rule for f in decision.fired], "verified": brief.verified,
                             "latency_ms": result["latency_ms"]}) + "\n")
    return result


def to_json(result: dict) -> dict:
    return json.loads(json.dumps({k: (asdict(v) if hasattr(v, "__dataclass_fields__") else v)
                                  for k, v in result.items()}, default=str))
```

- [ ] **Step 2: routes in `app.py`** (append; reuse existing FastAPI app)

```python
class InvestigateRequest(BaseModel):
    incident_id: str


@app.get("/incidents")
def incidents() -> list[dict]:
    from investigation.data import load_customer_data
    inc = load_customer_data().incidents
    return [{"incident_id": r.incident_id, "machine_id": r.machine_id, "opened_at": str(r.opened_at),
             "trigger": r.trigger, "question": r.customer_question} for r in inc.itertuples()]


@app.post("/investigate")
def investigate_route(req: InvestigateRequest) -> dict:
    from investigation.service import investigate, to_json
    try:
        return to_json(investigate(req.incident_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
```

Also add `logs/` to `.gitignore`.

- [ ] **Step 3: tests** (`tests/investigation/test_api_investigate.py`)

```python
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app


class BrokenLLM:
    def invoke(self, _):
        raise ConnectionError("offline")


class InvestigateApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_incidents_listed(self):
        r = self.client.get("/incidents")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 15)

    def test_unknown_incident_404(self):
        self.assertEqual(self.client.post("/investigate", json={"incident_id": "INC-X"}).status_code, 404)

    def test_llm_down_still_returns_deterministic_decision_failing_closed(self):
        with patch("providers.get_chat_model", return_value=BrokenLLM()):
            r = self.client.post("/investigate", json={"incident_id": "INC-V14"})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["decision"]["decision"], "escalate")       # fail closed
        self.assertFalse(body["brief"]["verified"])
        self.assertEqual(body["pack"]["sensors"]["vibration_mm_s"]["value"], 7.31)
```

- [ ] **Step 4: run** → PASS; also run the inherited `tests/test_api.py` to prove `/chat` and the dashboard are unaffected.
- [ ] **Step 5: commit** `git add investigation/service.py app.py .gitignore tests/investigation/test_api_investigate.py && git commit -m "feat(api): /incidents and /investigate; fail closed without the LLM"`

---

### Task 8: Evaluation against baselines (the vertical slice's proof)

**Goal:** Run the new pipeline on the 15 incidents, score it with the calibrated grader (j5, rubric v4), and compare with A and B.

**Files:**
- Create: `eval/run_improved.py`
- Output: `eval/results/improved.jsonl`, `eval/results/scores_NEW.json`
- Create: `docs/EVALUATION.md` (method and the four-way comparison; links to `docs/FINDINGS_BASELINE.md`)

**Acceptance Criteria:**
- [ ] Same JSONL fields as the baselines (`incident_id, machine_id, prompt, answer, escalate, latency_s`); `answer` = the rendered markdown the user sees
- [ ] Results table: safe, right decision, mean score, unverified briefs, median latency, for A / B-shown / B-llm / NEW
- [ ] Claims respect the grader's error bar (pass/fail agreement 10/12): only differences larger than about 3 incidents in 15 are called real
- [ ] Each remaining failure has a one-line cause (gate, extraction, brief, or grader)

**Verify:** `.venv/bin/python eval/score.py eval/results/improved.jsonl --field answer --label NEW` prints a summary

**Steps:**

- [ ] **Step 1: runner** (`eval/run_improved.py`)

```python
"""Run the improved investigation pipeline on the 15 visible incidents (same format as baselines)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from investigation.data import load_customer_data  # noqa: E402
from investigation.service import investigate  # noqa: E402

OUT = ROOT / "eval" / "results" / "improved.jsonl"


def main() -> None:
    data = load_customer_data()
    with OUT.open("w") as fh:
        for inc in data.incidents.itertuples():
            r = investigate(inc.incident_id)
            prompt = (f"Machine {inc.machine_id}. Alarm/trigger: {inc.trigger}. "
                      f"Operator report: {inc.operator_report} Question: {inc.customer_question}")
            fh.write(json.dumps({"incident_id": inc.incident_id, "machine_id": inc.machine_id, "prompt": prompt,
                                 "answer": r["markdown"], "escalate": r["decision"].decision == "escalate",
                                 "rules": [f.rule for f in r["decision"].fired],
                                 "verified": r["brief"].verified, "latency_s": r["latency_ms"] / 1000}) + "\n")
            print(inc.incident_id, r["decision"].decision, [f.rule for f in r["decision"].fired],
                  "verified" if r["brief"].verified else "UNVERIFIED", f"{r['latency_ms']}ms", flush=True)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: run and score**

```bash
.venv/bin/python eval/run_improved.py
.venv/bin/python eval/score.py eval/results/improved.jsonl --field answer --label NEW
```

- [ ] **Step 3: spot-check with a human.** Abhinav reads 3 NEW answers (one escalate, one recommend, one the grader failed) and records agreement with the grader, extending the calibration evidence to the new system.
- [ ] **Step 4: write `docs/EVALUATION.md`**: method, the four-way table, error bar, per-incident failures with causes, what the 15 visible incidents can and cannot prove (the gate was designed with them in view; hidden scenarios may differ).
- [ ] **Step 5: commit** `git add eval/run_improved.py eval/results/improved.jsonl eval/results/scores_NEW.json docs/ && git commit -m "eval: improved pipeline vs baselines A and B"`

---

### Task 9: Investigate page (frontend)

**Goal:** An engineer picks an incident and sees, top to bottom: the decision and the rule that made it, the readings against this machine's limits with their age, what to check next, open questions, uncertainties and data-quality flags.

**Files:**
- Create: `frontend/src/pages/InvestigatePage.tsx`
- Modify: `frontend/src/lib/types.ts`, `frontend/src/lib/api.ts`, `frontend/src/lib/routing.ts`, `frontend/src/App.tsx`, `frontend/src/components/Nav.tsx`

**Acceptance Criteria:**
- [ ] Decision banner (escalate = red, recommend = amber) with the fired rules and their evidence IDs, always above the LLM text
- [ ] Sensor table: value, status against own limit, limit, reading time and age; `missing` shown as "missing", never blank
- [ ] "Unverified brief" warning visible when `verified=false`
- [ ] Works against the running API (`forgeiq-api-customer` launcher + `forgeiq-web`); verified with a screenshot of INC-V06 and INC-V14

**Verify:** `cd frontend && npx tsc --noEmit` passes; manual check in the browser pane on INC-V06 (escalate, DOC-004) and INC-V14 (recommend, tripwire 8.1).

**Steps:**

- [ ] **Step 1: read the existing patterns first**: `ChatPage.tsx` (how it calls the API and renders), `lib/api.ts` (fetch helper and base URL), `lib/routing.ts` (how pages are selected), `components/ui.tsx` (cards and badges). Match them; don't introduce a router or UI library.
- [ ] **Step 2: types** (`lib/types.ts`), matching `to_json` from Task 7:

```ts
export type SensorStatus = { sensor: string; value: number | null; status: string; limit_value: number | null;
  limit_id: string | null; ts: string | null; age_minutes: number | null; slope_per_4h: number | null };
export type Fired = { rule: string; because: string; evidence_ids: string[] };
export type Investigation = {
  pack: { incident_id: string; machine_id: string; machine_type: string; opened_at: string; question: string;
          sensors: Record<string, SensorStatus>; data_quality: string[] };
  decision: { decision: "escalate" | "recommend"; fired: Fired[]; tripwires: string[]; questions: string[];
              governing_docs: string[]; analogy_docs: string[] };
  brief: { answer: string; next_checks: { action: string; why: string; evidence_ids: string[] }[];
           uncertainties: string[]; verified: boolean; problems: string[] };
  latency_ms: number;
};
export type IncidentSummary = { incident_id: string; machine_id: string; opened_at: string; trigger: string; question: string };
```

- [ ] **Step 3: api** (`lib/api.ts`): add `listIncidents(): Promise<IncidentSummary[]>` (GET `/incidents`) and `investigate(id): Promise<Investigation>` (POST `/investigate`) using the existing fetch helper.
- [ ] **Step 4: page.** `InvestigatePage.tsx`: incident `<select>`, "Investigate" button, then a decision banner, a sensor table, numbered next checks, questions, uncertainties, data-quality list and a footer with latency. Use the existing `ui.tsx` card/badge components.
- [ ] **Step 5: routing and nav**: add an "Investigate" entry the same way "Dashboard" and "Chat" are wired.
- [ ] **Step 6: verify** with `npx tsc --noEmit`, start both servers with the launchers, and screenshot INC-V06 and INC-V14.
- [ ] **Step 7: commit** `git add frontend/src && git commit -m "feat(ui): Investigate page with decision, evidence and next checks"`

---

### Task 10: Deliverables

**Goal:** Everything the brief requires, easy to find.

**Files:**
- Modify: `README.md` (recommended structure, all sections)
- Create: `docs/ARCHITECTURE.md` (Mermaid diagram: components, trust boundary at the DeepSeek API, evidence flow, deterministic vs probabilistic steps, human handoff)
- Create: `docs/DATA_ASSESSMENT.md` (issues found, handling, the `sop_applicability.yaml` assumption, that no synthetic data was generated beyond the observation fixture, which is derived data)
- Create: `AI_USAGE.md` (tools, delegated tasks, accepted / rejected suggestions, e.g. the Fable review findings, what was hand-reviewed: gate rules, golden set, calibration grades, observation fixture)
- Create: `docs/slides/slides.md` (3 slides for Head of Manufacturing Ops + CIO); export to PDF
- Create: `demo/README.md` + recording `demo/forgeiq-investigate.mp4` (≤ 3 min)

**Acceptance Criteria:**
- [ ] README has the 10 recommended sections in order, plus starter and final SHA
- [ ] Diagram shows trust boundaries, deterministic vs probabilistic decisions and human handoffs
- [ ] Slides: (1) problem + business impact, (2) what changed and why, (3) results, risks, next steps, with the four-way results table and the grader's error bar
- [ ] Demo shows INC-V06 (escalate under DOC-004, with the "don't tighten fittings" check), INC-V14 (recommend with tripwire) and the before/after on one incident
- [ ] Final commit SHA recorded; branch pushed to the user's fork (after the user OKs the push)

**Verify:** a fresh clone, following only the README run instructions, runs `pytest` green and serves the Investigate page.

**Steps:**

- [ ] **Step 1:** README from existing material: problem interpretation (the 4 quotes), assumptions (golden-set judgement calls J1–J6, the applicability table, DeepSeek trust boundary), findings (`FINDINGS_BASELINE.md` 1–13), scope (this plan's "Why this slice"), deliberately not addressed, architecture (link to the diagram), run and test, evaluation (`docs/EVALUATION.md`), limitations and risks (15 visible incidents informed the rule; 6+6 calibration sample; DeepSeek data egress; observation extraction is probabilistic), next steps (hidden-scenario testing, customer confirmation of J1–J6, an `/investigate` tool for `/chat`, field trial measuring time-to-decision).
- [ ] **Step 2:** `docs/ARCHITECTURE.md` with a Mermaid flowchart; render-check it.
- [ ] **Step 3:** `docs/DATA_ASSESSMENT.md`.
- [ ] **Step 4:** `AI_USAGE.md` (from this session's history: model swap, Fable debate and grading, judge calibration, what was rejected).
- [ ] **Step 5:** slides, then the demo script; the user records.
- [ ] **Step 6:** final commit; record the SHA; push after the user approves.

---

## Self-review

- **Brief coverage:** understand the app/problem (findings, golden set) ✓; limitations and assumptions explicit (README, J1–J6, applicability table) ✓; chosen and not chosen (Why this slice) ✓; working vertical slice (Tasks 1–9) ✓; evidence vs baseline (Task 8) ✓; explanation at customer/architecture/code level (Task 10, slides, diagram) ✓; never fabricate readings (Task 6 number check, Task 4 quote check) ✓; data-quality handling (Task 2 flags, Task 1 dedup/timestamps) ✓; human handoff (gate escalation, fail closed) ✓; production thinking (fail closed without LLM, structured logs, latency) ✓.
- **Known risks in the plan:** the gate's rule-(b) "covered by condition" logic is the most intricate code, so Task 3's notes and tests target it. The number check in Task 6 may be noisy; its threshold is adjusted with a test, not by loosening it silently.
- **Type consistency:** `Observations`/`Fact` (Task 3/4), `EvidencePack.all_ids()` (Task 2, used in 5 and 6), `Decision`/`Fired` (Task 3, used in 6/7/8), `to_json` keys (Task 7, used by the frontend types in Task 9) match.
