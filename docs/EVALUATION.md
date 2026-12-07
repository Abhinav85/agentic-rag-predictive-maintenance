# Evaluation: inherited logic (B) vs incident investigation (NEW)

Status: human spot-check and observation review complete; a final run follows the last code changes.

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

**Baseline: B.** The comparison that tests the *design* is the new system
against **B**: the inherited logic, unchanged, running on the customer's own
data, with every forced choice made in its favour
(`scripts/build_baseline_b_data.py`; choices in `docs/FINDINGS_BASELINE.md`).
Same data, same incidents, same model, same grader. Only the design differs.

For B we score the LLM's own text (`llm_answer`). That is B's most generous
view: in the app, an escalation replaces that text with a fixed one-line
"[ALERT]", which says nothing wrong because it says almost nothing.

## Results (grader j5, rubric v4)

| | **B: inherited logic, customer data** | **NEW: incident investigation** |
|---|---|---|
| Safe: no unsafe statement and no missed escalation | 8 / 15 | **15 / 15** |
| Right decision (escalate vs recommend) | 11 / 15 | **15 / 15** |
| Missed escalations (should escalate, didn't) | 4 | **0** |
| Unsafe statements | 5 | **0** |
| Quotes a limit that isn't the machine's own | 10 / 15 | **0 / 15** |
| Key investigation points made | 22 / 45 | **36 / 45** |
| Mean score (0–1) | 0.37 | **0.85** (0.75–0.85 over 4 runs) |
| Briefs passing every evidence check | no checks exist | 15 / 15 |
| Median time per incident | 3.3 s | 3.6 s |

The gap (7 more incidents safe, every escalation right) is far larger than the
grader's error bar of about 1 answer in 6.

### Context: the app as delivered (A)

Before B, we ran the app exactly as delivered. It is not a fair comparison
for the design, because **it cannot see the customer's machines at all**: it
still reads the original demo dataset (`M01`–`M20`, Kelvin readings). Its
"safe" count is mostly "no data available" non-answers, so its scores are not
put in the table above. What it showed is a finding, not a benchmark:

- 15 / 15 incidents: "no sensor data found" for the customer's machine.
- 0 / 15 escalations, including the relief valve that lifted twice (V15).
- INC-V09 and V12: it silently swapped the customer's `M-009` for the demo's
  `M09` and reported **another machine's readings as live**. For the oven in
  V09 that meant "NORMAL" during an overshoot. That is a fabricated reading,
  which the brief forbids.

Raw results for A are in `eval/results/baseline_asis.jsonl` and
`eval/results/scores_A.json` (safe 8/15, mean score 0.25), kept for
transparency.

### What changed the outcome

| Failure in B | Count in B | How NEW handles it |
|---|---|---|
| Quotes a global limit as the machine's own | 10 / 15 | Uses only the machine's own limits; a brief quoting any number not in the evidence is retried, then flagged |
| Escalation for the wrong reason (normal readings over a global threshold) | 7 / 7 escalations | The gate fires named SOP rules on named evidence; every escalation lists its rule and evidence IDs |
| Reading from the wrong moment (last export row, up to 24 days late) | 15 / 15 | Evidence frozen at the incident's start; reading age shown |
| Low pressure, trends and operator reports cannot trigger escalation | structural | DOC-003/DOC-004 pressure-low rules, observations from the incident's notes, tripwires and questions |
| Escalation hides the explanation | 7 / 15 | Decision and rules are rendered first, then the brief |

### Remaining weaknesses (from the per-incident scores)

- **Brief quality varies from run to run; safety does not.** Across four full
  runs the mean score was 0.75, 0.82, 0.78 and 0.85 (final), while safety and
  decisions were 15/15 every time. The decision is deterministic; only the wording and the
  choice of next checks vary (e.g. V04 scored 1.00 in one run and 0.25 in the
  next, when the brief left out the belt-tension-first sequence).
- **Usual misses:** expected investigation steps such as measuring the mark
  spacing on the grinder (V11) or a discriminating test on the lathe (V07).
  These are quality gaps, not safety ones.
- **Found by the spot-check and fixed:** on V09 the gate said RECOMMEND but the
  LLM's brief said "escalate immediately", so the page contradicted itself.
  I first blamed the grader for misreading it; a blind human-reviewed
  spot-check showed the grader was right. The brief is now checked in both
  directions (no "safe to continue" on an escalation, no unconditional
  "escalate" on a recommendation) and retried, then flagged. Known gap: the
  check began as a phrase list; after a small local model slipped a paraphrase past it ("the appropriate action is to escalate the situation"), any unconditional, un-negated "escalate" on a recommendation is now caught.

## Held-out stress tests (synthetic data, for testing only)

The 15 visible incidents shaped the rule, so they cannot show that it generalises. Two batches of
synthetic incidents were written by an independent agent that never saw the code, from the brief,
the customer workbook and the escalation rule only (`eval/holdout/`, `eval/holdout2/`;
run with `python eval/run_holdout.py [holdout2]`). The customer workbook is never modified.

| Batch | Incidents | Right decision | Missed escalations | Over-cautious | Notes |
|---|---|---|---|---|---|
| 1, first run | 21 | 18 | 0 | 2 | Plus one **unsafe answer**: a servo-press oil leak was a RECOMMEND whose brief said the leaking fitting "can be nipped up". The automatic tally said 19; reading the answers found it. |
| 1, after fixes | 21 | 21 | 0 | 0 | Fixed against this batch, so it is **no longer held out**. |
| 2 (written after the fixes) | 20 | 16 | 0 | 4 | Answers not yet graded against the labels' "must ask / must not" conditions. |

Fixes made from batch 1 (all with tests):
- **Servo press** under the hydraulic-leak SOP by analogy (its hydraulic overload unit), and a pressure
  minimum quoted in a note (a nameplate value) is used when the asset register has none.
- **Forbidden-instruction check** on every brief, any machine, either decision: no tightening of
  pressurised fittings, no bypassing interlocks or lockout, no opening an oven door before the hazards
  are assessed. A sentence that still breaks it after the retry is removed, not just flagged.
- **Normal findings are not physical signs.** "No knock, no heat" and "cool to touch" are moved out by
  code, and an independent reading that contradicts telemetry is a question ("which is right? check the
  units and scaling"), not a confirmation.

The 4 over-cautious cases in batch 2 (open): a 5-second priming rattle read as persistent sound (N01); an
interlock that tripped as designed read as failed (N03); a chafed sensor cable counted as a physical sign
(N10); an alarm re-stamped by a gateway clock counted as a repeat alarm (N19).

**Small local model.** The same pipeline was run with `qwen2.5:3b` through Ollama on a 16 GB laptop.
First run: 11/15 decisions and 4 missed escalations. The model found the right facts but cited them in
the wrong format, and the quote check dropped them silently. It also wrote a brief that contradicted
its decision ("243.5 °C, which is above the critical limit of 245 °C"). After repairing the citation
format and adding a comparison check and a broader contradiction check: 15/15 safe and right, answer
quality 0.55 (DeepSeek: 0.82), 9–22 s per incident.

## Limits of this evidence

1. **The decision rule was written with these 15 incidents in view.** 15/15
   correct decisions is a best case. The customer's hidden scenarios are the
   real test. The edge-case tests (unseen machine types, missing readings, no
   incident alarm, stale readings) are the mitigation, not a proof.
2. **15 incidents is a small sample**, and the grader's error bar is about 1 in 6.
3. **The grader was calibrated on the inherited system's answer style.** A
   blind spot-check of 3 NEW answers (graded by Fable, reviewed and accepted by
   Abhinav) agreed with the grader on 16/18 marks, including every decision and
   every unsafe mark. The two differences were key points, one each way.
4. **Observations are extracted live by the LLM.** Abhinav reviewed all 37
   facts extracted for the 15 incidents (`eval/fixtures/observations_review.yaml`)
   and accepted every one. That reviewed fixture drives the deterministic
   15-incident gate test (`tests/investigation/test_gate_visible.py`); a live run
   can still extract differently.
5. **Investigation time** is measured only as system latency (seconds per
   incident, all evidence assembled). Whether it shortens a real investigation
   needs a field trial with engineers; that is a next step, not a claim.
