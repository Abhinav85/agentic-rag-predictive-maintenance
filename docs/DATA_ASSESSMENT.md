# Data assessment

Source: `Factory_Maintenance_Synthetic_Data_Candidate.xlsx`, kept unmodified as
`data/customer/workbook.xlsx`. The workbook holds 18 machines; 30 days of
telemetry at a 4-hour cadence (2026-10-17 to 2026-11-15); 420 events; 128 work
orders; 68 technician notes; 8 documents; and 15 visible incidents. It has no
answer labels.

**Principle:** never change a supplied value. Derived columns sit next to the
originals, problems are flagged instead of cleaned away, and the system treats
"missing" as unknown, never as normal.

## Issues found and how the solution handles them

| Issue | What we found | How it is handled | Where |
|---|---|---|---|
| **One global threshold vs machine limits** | `Data_Overview` says: use the machine-specific thresholds. The inherited app used one global set, in Kelvin, built for different demo machines. | Every check uses the machine's own warning, critical, min and max limits from `Machine_Master`. Each limit carries an ID (`LIMIT:M-006:pressure_min_bar`) that answers must cite. | `evidence.py` |
| **Missing sensor readings** | 57 vibration, 56 temperature and 55 rpm values are missing. | A missing latest value is reported as **missing** and flagged (`missing_latest:<sensor>`). The gate asks for a fresh or handheld reading and never treats the gap as normal. The inherited code read NaN as "within safe thresholds". | `evidence.py`, `gate.py` |
| **"Not applicable" vs "missing"** | 1,651 pressure blanks. 1,620 of them are on the 9 machines with no pressure sensor (no pressure limits in the register); only 31 are genuinely missing. | No pressure status at all for machines without pressure limits; a genuine gap is reported as missing. | `evidence.py` |
| **Mixed timestamp formats** | 28 telemetry rows use `MM/DD/YYYY HH:MM`; the rest use ISO. | Parsed month-first; any timestamp that fails to parse raises an error, so no row is silently dropped. We checked that every machine keeps a clean 4-hour cadence after parsing (3,222 of 3,222 gaps are 4 h). | `data.py` |
| **Reading quality flags** | 140 SUSPECT and 25 UNKNOWN readings. | Kept, and flagged in the evidence pack's data-quality list for the engineer. They are not yet used by the gate (backlog). | `evidence.py` |
| **Duplicate records** | 8 near-duplicate work orders (`WO-DUP-*`): the same action within minutes, imported from another source. 4 alarm events (EV-0417 to EV-0420) are exact copies of EV-0041 to EV-0044 under new ids; an independent audit found these after the first draft. | Both kinds are marked `is_duplicate` and linked to the original, never deleted. Duplicate alarms are left out of the evidence pack and flagged (`duplicate_event:<id>`), so a re-logged alarm can never count as a "repeat alarm" for DOC-001. | `data.py`, `evidence.py` |
| **Obsolete documentation** | DOC-002, a 2022 vibration guide ("below 10 mm/s may be accepted"), superseded by DOC-001. | Never shown to the decision or the brief: the gate reads only a reviewed applicability table of current documents. It matters because 3 incidents have vibration between 9 and 10 mm/s (two of them above their own critical limit), where DOC-002 would wrongly reassure. | `sop_applicability.yaml`, `data.py` |
| **Irrelevant documentation** | DOC-008, office compressed-air energy tips, marked "current". | Not in the applicability table, so it can never govern a production machine. Baseline B retrieved it for the nitrogen compressor. | `sop_applicability.yaml` |
| **Sparse history** | Mild. Telemetry is complete (180 readings per machine) and every machine has 17–32 events. But M-001, M-007 and M-013 have 4 work orders against up to 11 (M-013 has 3 after removing a duplicate, the last on 2026-09-05). M-013 has a single note, and no machine has work orders before July 2026. | The evidence pack shows exactly what exists for the machine, and the brief states uncertainty where history is thin. No decision depends on a long history. | `evidence.py`, `brief.py` |
| **Incomplete maintenance history** | 124 of 128 work orders have no technician comment; outcomes "monitor" or "follow-up required" are often never closed. | Open follow-ups are flagged (`open_followup`) because they are often the likely cause (e.g. the unresolved seal kit on the leaking press, V06). | `evidence.py` |
| **Noisy, background alarms** | 420 events; 43 carry an incident ID but only 15 are the incident's own alarm ("Alarm associated with INC-Vxx"); 8 are "active" although their text says "Cleared after reset". | Only the incident's own alarm can decide an escalation. Other alarms are shown as context. Background alarms can prompt a question but never escalate on their own. | `evidence.py`, `gate.py` |
| **Abbreviated, free-text notes** | 68 notes across 4 channels (voice transcripts, mobile, CMMS, email), e.g. "grinding nr spindle, vib worse >3k rpm. stopped cyc." | Read by the LLM, but every fact must carry a verbatim quote that code finds in the note. Current-state facts (sound, leak, smoke, signs) may come only from this incident's own notes; old notes count only for sensor doubts. | `observations.py` |
| **Stale observations** | Routine-round notes weeks old ("no unusual noise", 30 Sep) would otherwise read as current. | Excluded from current-state facts (above). Found during development, when such a note gave the leaking press a "no noise" observation. | `observations.py` |
| **Sensor reliability doubts** | 5 notes say "reading differs from handheld; sensor check reqd". | Extracted as `sensor_doubt` and surfaced in the brief's uncertainties. | `observations.py`, `brief.py` |
| **Conflicting evidence** | Examples: V09's operator reports a 6-minute overshoot while telemetry climbed for 16 h. V12's note says vibration is normal while the sensor is above warning. V14's lubrication records conflict ("due 3 Nov" vs lubrications in Sep and Oct). | The brief must state conflicts as uncertainties (the prompt instruction is tested). The golden set scores whether it does. | `brief.py`, `eval/golden_set.md` |
| **Stale readings at decision time** | At an incident's start, the latest reading is between 15 and 230 minutes old. | Every reading shows its age. The gate counts a reading older than 4 h as stale and asks for a fresh one. A fresher alarm can outrank an older borderline reading (V06). | `evidence.py`, `gate.py` |
| **Inconsistent units** | None found in the customer data, although the brief lists them (the workbook's own Read_Me does not). An independent audit checked every sensor per machine and per source system against unit-switch ratios (in/s, °F, K, psi, Hz), the machine limits, and the downtime and cost fields. The only unit mismatch was between the customer's data and the inherited app's Kelvin demo data. | Customer units throughout; the demo data is used only by the unchanged `/chat` path. | — |

## What is assumed, not known

These go to the customer as questions (also in `eval/golden_set.md` §3):

- **Which SOP covers which machine type** (`investigation/sop_applicability.yaml`):
  - Are the coolant (M-008) and transfer (M-014) pumps centrifugal? DOC-003 is applied to them "by analogy".
  - Does the servo press (M-018) have a hydraulic overload unit? We apply DOC-004 to it by analogy. (The first version assumed it was electric and left it out; a held-out test case with an oil leak on that unit showed this was unsafe.)
- **Does a PLC CRITICAL alarm mean the same as exceeding the register's critical limit?** We assume yes.
- **Are the "active but cleared" alarms real, or export noise?**
- **When does the engineer use the tool?** At the first alarm, or during triage once notes exist? We count notes and alarms up to 15 minutes after the incident opened.

## Additional data we created

No supplied record was added, removed or changed.

| What | Why | How | Used for |
|---|---|---|---|
| `data/customer/*.csv`, `global_thresholds.json` | To run the **inherited** logic on the customer's data (baseline B) | Reshaped from the workbook by `scripts/build_baseline_b_data.py`. Values are identical; only the format changes. The one forced choice (one global threshold set) is the fleet median of the machines' critical limits, the most neutral option. | Evaluation (baseline B) only |
| `eval/golden_set.md`, `eval/rubric.yaml` | The workbook has no answer labels | Expected behaviour per incident, written by Abhinav from the SOPs and the evidence; reviewed adversarially | Evaluation |
| `eval/fixtures/observations_visible.json` | A fixed, reviewed input so the gate's 15-incident test is repeatable | LLM-extracted from the incidents' notes; all 37 facts reviewed and accepted by Abhinav (`observations_review.yaml`) | Testing |
| Synthetic incidents in unit tests (M-015, M-016, M-018; missing or stale readings; no incident alarm) | The 15 visible incidents never exercise these cases, and hidden scenarios might | Built in test code from real packs with `dataclasses.replace` | Testing only; never shown as customer data |
