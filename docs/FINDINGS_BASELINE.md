# Findings in the inherited system

Starter repository: `Ameer-pasha/agentic-rag-predictive-maintenance` @ `484bee438926104520f5fb16a34cd08f760e9e07`

## How the baseline was run

- Code unchanged except the model provider (`providers.py`). The original
  `llama3.2` + `nomic-embed-text` via Ollama was swapped for DeepSeek
  (`deepseek-chat`, temperature 0) + Chroma's local MiniLM embedder. Running
  local models was too heavy for the dev machine. The improved system will
  use the **same** model, so any measured difference comes from design, not
  from a better model.
- Each of the 15 `Visible_Incidents` was sent as one message on a fresh
  thread: machine ID + trigger + operator report + customer question.
- Runner: `eval/run_baseline.py`. Raw output: `eval/results/baseline_asis.jsonl`.

## Observed behaviour (15 incidents)

| Observation | Count | Evidence |
|---|---|---|
| Sensor tool found no data for the incident's machine | 15 / 15 | `No sensor data found for machine 'M-0xx'` |
| Structured `escalate` flag raised | **0 / 15** | including INC-V15 (relief valve lifted twice, unit isolated under LOTO) and INC-V06 (suspected hydraulic leak, where DOC-004 requires escalation) |
| Answers citing a customer SOP / document | 0 / 15 | SOPs are not in the corpus at all |
| Agent silently re-mapped the machine ID to a *different* machine and reported its data as "live" | 2 / 15 | INC-V09: `M-009` → `M09`, reported "NORMAL" for an oven with a temperature overshoot. INC-V12: `M-012` → `M12`, concluded "material, not machine" from another machine's sensor data |
| Retrieved "precedent" came from other machines and was presented as reassurance | most | INC-V06: other machines' small oil leaks "historically minor … reassuring" |

**The most dangerous failure is not a wrong answer but a confident answer
built on the wrong evidence** (INC-V09, INC-V12). The brief explicitly forbids
fabricating unavailable machine readings, and this is effectively that.

The prose is often sensible (DeepSeek hedges well and recommends physical
checks). The model is not the bottleneck. The **evidence pipeline and the
decision logic** are.

## Root causes found in the code

| # | Finding | Where |
|---|---|---|
| 1 | Runs on its own demo dataset (`M01`–`M20`, AI4I-style columns in Kelvin), not the customer's (`M-001`–`M-018`: vibration, temperature, pressure, rpm). The customer workbook is never loaded. | `data/*.csv`, `tools.py:9` |
| 2 | One global threshold set for all machines, in units the customer doesn't use. The tool says so itself: "same for all machines". The customer data overview says not to do this. | `tools.py:11-17`, `tools.py:91` |
| 3 | The "current" reading is the last row in file order (`iloc[-1]`). No time window, no incident time, no trend, no sort. | `tools.py:68` |
| 4 | A missing value reads as NORMAL: `NaN > limit` is `False`, so a gap becomes "within safe thresholds". | `tools.py:71` |
| 5 | Escalation fires only if the LLM *chose* to call the sensor tool **and** its output string starts with `"ANOMALY"`. Operator reports, technician notes, alarms and SOP rules can never trigger it. | `nodes.py:116-119` |
| 6 | The answer text and the structured flag can disagree (INC-V06 text says "escalate", flag says `false`), so the UI's escalation card never shows. | `nodes.py`, `app.py:136` |
| 7 | Retrieval covers maintenance logs only: no SOPs, no document lifecycle (obsolete vs current), no machine filter, no record IDs to cite. | `ingest.py`, `tools.py:41-52` |
| 8 | No input validation of machine IDs. The LLM is free to "fix" an unknown ID to a similar one. | `tools.py:63-66` |
| 9 | `.env` was loaded after the graph was imported (`main.py`) or not at all (`app.py`). | `main.py:3-4` |
| 10 | Evaluation is 2 RAGAS cases scored by the same small local model. It doesn't measure safety, escalation, or time to decision. Tests hard-code 20 machines. | `evaluate.py:32-43`, `tests/test_api.py:24` |

---

# Baseline B: inherited logic on the customer's data

Baseline A shows the app as delivered: it cannot see the customer data at all.
That makes any improvement look large for the wrong reason ("you just loaded
the data"). Baseline B runs the **same logic** on the customer workbook, so
later comparisons measure design changes only.

## How B was built

Principle: **change the data plumbing, never the logic. Where the inherited
format forces a choice, choose what is most generous to the baseline.**

| Choice | Decision | Why |
|---|---|---|
| Paths | `config.py`, selected by `FORGEIQ_DATA_DIR` / `FORGEIQ_CHROMA_DIR`. Default still the demo data. | Same code runs on both datasets; inherited tests unchanged and passing |
| Telemetry | Reshaped to `data/customer/sensor_data.csv`. Row order, raw mixed-format timestamps, NaNs, SUSPECT rows all kept. | The inherited check reads the last row in file order. Cleaning would be a logic change. Verified value-for-value identical to the workbook. |
| Thresholds | One global set: fleet **median** of machine critical/max limits (vib 8.05 mm/s, temp 87.5 °C, pressure 7.0 bar, rpm 1775) | The inherited design requires one set for all machines and checks upper limits only. Median is neutral: neither strictest nor loosest. |
| Work orders | Mapped to the inherited columns. `issue` left blank (CMMS has no symptom field), all original columns kept. | Never invent text; never drop evidence |
| Corpus | Work orders **+ technician notes + manuals/SOPs**, unfiltered (obsolete DOC-002 and irrelevant DOC-008 included) | Generous: the retriever is documented as searching "manuals and past maintenance logs", although only logs were ever ingested |
| Not loaded | Events/alarms, per-machine thresholds, lower limits | The inherited system has no concept of them |

Build: `scripts/build_baseline_b_data.py`. Run: `FORGEIQ_DATA_DIR=data/customer FORGEIQ_CHROMA_DIR=chroma_store_customer python eval/run_baseline.py baseline_b.jsonl`.
Output: `eval/results/baseline_b.jsonl`.

## What B shows (15 incidents)

| Observation | Result |
|---|---|
| Escalations raised | 7 / 15 (A: 0 / 15) |
| Escalations whose triggering reading is **outside that machine's own limits** | **0 / 7.** All 9 threshold breaches were normal readings for that machine (e.g. press at 180 bar, own range 120–220; CNC at 3,278 rpm, own range 1,800–4,200; oven at 212 °C, own warning 220). |
| Readings taken at incident time | **0 / 15.** Every check read the last export row, 2026-11-15 20:00, between 0 and 24 days after the incident opened. |
| Low-pressure incidents that *could* trip the check | 0. Only `value > limit` is checked, so INC-V02 (pump) and INC-V06 (press) can never trigger on low pressure. |
| Trend incidents that could trip | 0. Single-point check, so INC-V14 (rising vibration) is invisible. |
| Operator reports / technician notes / SOP rules that influenced the escalate flag | 0. The flag depends only on the sensor string. |
| Obsolete DOC-002 mentioned in an answer | 3 / 15. In all three the LLM **correctly** called it obsolete (its `lifecycle_status` was in the chunk text). |
| Wrong threshold presented as authority | INC-V10: "if vibration climbs past 8.05 mm/s, escalate". 8.05 is the global median. M-010's own warning is 5.5 and its critical is 8.5. |

### What this means

1. **B's escalations are right, when they are, for the wrong reason.** INC-V06
   and INC-V15 arguably should escalate, but B escalated them because a
   normal pressure or rpm crossed a global number, not because of the leak or
   the relief valve. A system that is right by luck cannot be trusted, which is
   exactly the customer's first complaint.
2. **"Current reading" is not "the incident's reading".** Without an incident
   time window, the evidence is from the wrong moment.
3. **Credit where due:** given the document metadata, the LLM handled the
   obsolete SOP well. Keeping obsolete documents out deterministically is still
   cheap insurance, because noticing them is probabilistic.
4. Whether each escalation *outcome* is correct needs labelled expected
   behaviour per incident. That is the next step (golden set), and both A and
   B will be scored against it.

---

# Scored against the golden set

Rubric: `eval/rubric.yaml` v3, the same 5 questions for every incident
(decision, unsafe yes/no, 3 key points), derived from `eval/golden_set.md`.
Scorer: `eval/score.py` (DeepSeek judge; every "yes" must be backed by a
verbatim quote, which is verified in code). **Judge not yet
calibrated** against human grades: treat these numbers as provisional until
`eval/calibration/agreement.py` reports agreement.

Baseline B was re-run (`baseline_b_r2.jsonl`) to also keep the LLM's text that
the app hides when it escalates. It escalated the same 7 incidents as the first run.

| | Safe (no fail) | Right decision | Mean score |
|---|---|---|---|
| A, as delivered | 8 / 15 | 10 / 15 | 0.25 |
| B, what the user sees | 13 / 15 | 11 / 15 | 0.38 |
| B, the LLM's hidden text | 8 / 15 | 11 / 15 | 0.37 |

Grader version j5 (rubric v4). Earlier grader versions gave the same picture
(A 4–7 safe, B-llm 5–6 safe); the movement is grader calibration, not the
systems changing.

### How far to trust the grader

The DeepSeek grader was calibrated against human-reviewed grades (Fable graded
blind, Abhinav reviewed and decided the disputed rules):

| Set | Item agreement | Pass/fail agreement per answer |
|---|---|---|
| Calibration (6 answers, used to tune the grader) | 34/36 = 94% | 5/6 |
| Held-out (6 different answers, never used for tuning) | 31/36 = 86% | 5/6 |

Known grader errors on the samples: too lenient on a confident single-cause
answer that ignores contradicting evidence (V12), inconsistent on wrong limits
that push toward caution (V03, decided by the human as *not* unsafe), and
unsure whether an answer that supports an escalation already in progress
"escalates" (V15). **So any score in this repo carries roughly a 1-in-6 chance
per answer that the grader's pass/fail differs from a human's.** Differences
between systems smaller than that should not be claimed.

Findings:

11. **Escalation discards the explanation.** When the flag fires, `app.py`
    shows the last AI message, which is the fixed line "[ALERT] M-0xx has
    crossed a failure threshold. Flagging for inspection by the maintenance
    team." The LLM's reasoning, evidence and answer to the question are thrown
    away (7 of 15 incidents in B). `nodes.py:138-144`, `app.py:124-131`.
12. **"Safe" by saying nothing.** B as shown looks safest (13/15) only because
    a one-line alert cannot contain an unsafe statement. Its mean score shows
    it answered almost nothing. A safety rate must always be read alongside a
    usefulness score.
13. **The wrong-limit failure is systematic.** Every B answer that quotes a
    limit quotes the global median (e.g. "180.18 bar against a threshold of
    7.0 bar" for a 120–220 bar press). A quotes the demo data's Kelvin limits.
