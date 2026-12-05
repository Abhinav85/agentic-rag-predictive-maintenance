# Evaluation: inherited system vs improved incident investigation

Status: **draft**. The new system's numbers are provisional until the
human spot-check of its answers (below) is complete.

## Method

- **Incidents:** the 15 `Visible_Incidents` from the customer workbook, each
  sent with the same prompt text (machine, trigger, operator report, question).
- **Answer key:** `eval/golden_set.md`. Abhinav wrote the expected behaviour
  and accepted a written decision rule; an adversarial review (a second model)
  checked it. Machine-checkable form: `eval/rubric.yaml` (v4): the same 6
  questions for every answer (decision, unsafe, 3 key points, wrong limit).
- **Grader:** `eval/score.py`, a DeepSeek judge. Every "yes" must quote the
  answer verbatim; code verifies the quote.
  - **Calibrated** against human-reviewed grades: pass/fail agreement 5/6 on the
    tuning set and 5/6 on a held-out set. **Error bar: about 1 answer in 6.**
    Differences smaller than about 3 of 15 incidents are not claimed.
- **Same model everywhere:** `deepseek-chat`, temperature 0, for the systems and
  the grader. Differences come from design, not from a better model.

| System | What it is | Results file |
|---|---|---|
| A | Inherited app as delivered (its own demo data; cannot see the customer's machines) | `eval/results/baseline_asis.jsonl` |
| B | Inherited logic on the customer's data, every forced choice generous to it | `eval/results/baseline_b_r2.jsonl` |
| NEW | `POST /investigate` pipeline (evidence pack → quote-checked observations → deterministic gate → checked brief) | `eval/results/improved.jsonl` |

For B there are two views: what the app shows the user (`answer`; when it
escalates this is only a fixed "[ALERT]" line) and the LLM's own hidden text
(`llm_answer`). The fair comparison is B's hidden text, which is the most
generous view.

## Results (grader j5, rubric v4)

| | Safe (no unsafe content or unsafe decision) | Right decision | Mean score (0–1) | Briefs passing all checks | Median latency |
|---|---|---|---|---|---|
| A, as delivered | 8 / 15 | 10 / 15 | 0.25 | n/a | 4.4 s |
| B, what the user sees | 13 / 15 | 11 / 15 | 0.38 | n/a | 3.3 s |
| B, LLM's hidden text | 8 / 15 | 11 / 15 | 0.37 | n/a | 3.3 s |
| **NEW** | **15 / 15** | **15 / 15** (system) · 14 / 15 (as read by the grader, see V09) | **0.82** | **15 / 15** | 3.9 s |

"B, what the user sees" looks safe only because a one-line alert cannot say
anything unsafe; its score shows it answers almost nothing. Safety and
usefulness must be read together.

### What changed the outcome

| Failure in B | Count in B | How NEW handles it |
|---|---|---|
| Quotes a global limit as the machine's own | most answers (`wrong_limit`) | Uses only the machine's own limits; a brief quoting any number not in the evidence is retried, then flagged |
| Escalation for the wrong reason (normal readings over a global threshold) | 7 / 7 escalations | The gate fires named SOP rules on named evidence; every escalation lists its rule and evidence IDs |
| Reading from the wrong moment (last export row, up to 24 days late) | 15 / 15 | Evidence frozen at the incident's start; reading age shown |
| Low pressure, trends and operator reports cannot trigger escalation | structural | DOC-003/DOC-004 pressure-low rules, observations from the incident's notes, tripwires and questions |
| Escalation hides the explanation | 7 / 15 | Decision and rules are rendered first, then the brief |

### Remaining weaknesses (from the per-incident scores)

- **V05, V11, V13 (0.50):** the brief misses one or two expected investigation
  steps (e.g. measuring the mark spacing on the grinder; checking the regulator
  before the optics on the laser). These are quality gaps, not safety ones.
- **V09:** the grader read the answer as "escalate" although the system
  recommends; the tripwire text mentions "immediate escalation". This is a
  grader error on the new answer style, and it is included in the spot-check.

## Limits of this evidence

1. **The decision rule was written with these 15 incidents in view.** 15/15
   correct decisions is a best case. The customer's hidden scenarios are the
   real test. The edge-case tests (unseen machine types, missing readings, no
   incident alarm, stale readings) are the mitigation, not a proof.
2. **15 incidents is a small sample**, and the grader's error bar is about 1 in 6.
3. **The grader was calibrated on the inherited system's answer style.** The
   human spot-check of 3 NEW answers extends that calibration (pending).
4. **Observations are extracted live by the LLM.** The reviewed fixture
   (`eval/fixtures/observations_visible.json`) is used for the deterministic
   15-incident gate test; the live run can differ from it.
5. **Investigation time** is measured only as system latency (seconds per
   incident, all evidence assembled). Whether it shortens a real investigation
   needs a field trial with engineers; that is a next step, not a claim.
