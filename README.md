# ForgeIQ: incident investigation for maintenance engineers

> **Starter commit:** `484bee438926104520f5fb16a34cd08f760e9e07` (Ameer-pasha/agentic-rag-predictive-maintenance)
> **Final commit:** recorded at submission
>
> Brownfield fork. The inherited chat agent, dashboard and retrieval still work as before (original README: [`docs/ORIGINAL_README.md`](docs/ORIGINAL_README.md)). This work adds an **Investigate** path beside them.

**In one line:** an engineer picks an incident and gets a decision (**escalate**
or **recommend**) made by the customer's own SOP rules from evidence frozen at
the incident's start. The decision comes with the rule and evidence that made it, what to
check next, what is uncertain, and which answer would change the decision. On
the customer's 15 incidents it is **safe on 15/15**, against **8/15** for the
inherited logic on the same data.

| Read next | |
|---|---|
| How it was evaluated | [`docs/EVALUATION.md`](docs/EVALUATION.md) |
| Architecture and trust boundaries | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Data quality | [`docs/DATA_ASSESSMENT.md`](docs/DATA_ASSESSMENT.md) |
| What AI did vs what I decided | [`AI_USAGE.md`](AI_USAGE.md) |
| Customer slides (3) | [`docs/slides/`](docs/slides/) |
| Demo (≤ 3 min) | [`demo/`](demo/) |

---

## 1. Problem interpretation

The customer's own words define the problem:

| They said | What it means in practice |
|---|---|
| "Sometimes it gives me useful answers, but I am not sure why I should trust them." | Every claim must show its evidence and use **this machine's** limits, from the right moment. Nothing may be fabricated. |
| "I can already look at machine information. I need help determining what I should look at next." | The value is **the next step**, not a data dump. |
| "Sometimes I want a recommendation. Sometimes the system really should not make one." | Some cases must **escalate to a person**, by a rule the customer recognises, not by model mood. |
| "We … cannot demonstrate that it reduces investigation time or improves maintenance outcomes." | We must **measure**, against the system they already have. |

So the problem I chose to solve is the decision moment: **when an alarm comes
in, should this be escalated, and if not, what exactly should the engineer
check next, and why?** That decision has to be right, explained, and
consistent with the plant's own procedures.

## 2. Assumptions

Stated, so the customer can correct them. The details are in `eval/golden_set.md` §3 and `docs/DATA_ASSESSMENT.md`.

1. **The escalation rule** (`eval/golden_set.md` §1). Escalate when either:
   - (a) a current SOP's must-escalate condition is literally met; or
   - (b) no SOP covers the situation, and the machine is past a critical limit, confirmed by a second source.

   Otherwise recommend, always with an "escalate if…" tripwire.
2. **A PLC CRITICAL alarm counts as "past a critical limit"**, the same as exceeding the asset register's critical value.
3. **Which SOP covers which machine type** is a reviewed table (`investigation/sop_applicability.yaml`):
   - the coolant and transfer pumps get the centrifugal-pump SOP *by analogy*;
   - the servo press gets the hydraulic-leak SOP *by analogy*, for its hydraulic overload unit. My first version assumed it was electric and left it out; an independent held-out test (§8) showed that was unsafe.
4. **The tool is used during triage:** notes and alarms written up to 15 minutes after the incident opened count as evidence.
5. **Only the incident's own alarm can decide an escalation.** The many background alarms are context.
6. **A hosted LLM is acceptable.** Incident text is sent to the DeepSeek API, unlike the local-only prototype. This needs customer sign-off. The provider is a configuration change (`providers.py`).

## 3. What I found in the existing system

Full detail with `file:line` references: [`docs/FINDINGS_BASELINE.md`](docs/FINDINGS_BASELINE.md).

- **It cannot see the customer's plant.** It runs on its own demo data (`M01`–`M20`, Kelvin). Asked about the customer's 15 incidents, it found no data for any of them.
- **It fabricated a reading.** For the oven (`M-009`) it silently used the demo machine `M09` and reported **"NORMAL"** during a temperature overshoot.
- **With the customer's data loaded (baseline B), the logic itself fails:**
  - **One global threshold for every machine.** A press at 180 bar, normal for its 120–220 bar range, "breached" a global 7 bar limit.
  - **The "current" reading is the last row of the file**, up to 24 days after the incident.
  - **A missing value reads as normal.** NaN > limit is false.
  - **Escalation fires only if the LLM happens to call the sensor tool.** Operator reports, notes and SOPs can never trigger it, and low pressure and trends never can.
  - **The result:** it raised 7 escalations, none for a valid reason, and its escalation flag missed 2 of the 6 incidents that needed one (the gravel-sounding pump, V02, and the rattling fan, V10).
- **When it escalates, the user loses the explanation.** The app replaces the LLM's reasoning with a fixed one-line "[ALERT]".
- **No way to measure outcomes.** Evaluation was 2 RAGAS cases, scored by the same small model.

## 4. What I chose to improve

One vertical slice, the **investigation decision**, built so that code decides and the LLM explains:

1. **Evidence pack, frozen at the incident's start.**
   - The machine's own limits, reading age and trend.
   - Missing values reported as missing, never "ok".
   - Duplicate work orders and re-logged duplicate alarms flagged, never double-counted.
   - Obsolete and irrelevant documents excluded.
2. **The LLM reads the operator report and notes,** but every fact must quote its source, and code checks the quote. Facts about the machine's current state come only from this incident's notes.
3. **A deterministic decision gate** implements the customer's SOPs and the rule above. It produces escalate or recommend, the rule that fired and its evidence, questions to ask when evidence is missing, and tripwires.
4. **The LLM writes the brief** from the evidence and the SOP *text*. Code checks it: citations must exist, numbers must appear in the evidence, and it may not contradict the decision in either direction. A failed check retries once, then shows a warning.
5. **Fail closed.** If the LLM is down or unreadable, the system escalates with the evidence; it never says "normal".
6. **An Investigate page** (`#/investigate`): the decision first, then readings against own limits, next checks, uncertainties and data-quality flags.
7. **An evaluation that can be trusted:**
   - an answer key with an explicit rule;
   - a fair baseline;
   - a calibrated grader, with its error bar reported.

## 5. What I deliberately did not address

- **Rewriting `/chat`, the dashboard or Chroma ingestion.** They are untouched (brownfield); fixing the investigation decision mattered more.
- **Traditional ML or failure prediction.** There are no outcome labels (15 incidents), so a model could not be evaluated.
- **Retrieval for the new path.** The evidence is keyed by machine and time, so exact filters beat semantic search. Eight SOPs fit in a reviewed table.
- **Live streaming telemetry, auth, multi-site, writing work orders back to the CMMS.**
- **UI polish.** The page is functional.

## 6. Architecture and design decisions

![Architecture](docs/architecture.svg)

Green = deterministic code · orange = LLM (DeepSeek, external) · blue = people.
The full rationale, trust boundaries and failure modes are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

| Decision | Why | Trade-off |
|---|---|---|
| A fixed pipeline, not an agent | The steps are always the same; in the baseline, letting the LLM choose tools made escalation depend on luck | Less flexible for open questions, which the `/chat` agent still covers |
| A deterministic gate for escalate/recommend | It is a safety decision: it must be repeatable, explainable and the customer's own policy | Rules can't cover what they don't anticipate. Mitigated by rule (b), questions, tripwires and failing closed. |
| LLM only for reading free text and writing, with every output verified | Language is where LLMs help; verification makes their failures visible | Two LLM calls per investigation, plus up to one retry |
| A hosted DeepSeek model, held constant across baseline and new system | Local models were too heavy for development; a constant model makes the comparison about design | Incident text leaves the site (assumption 6) |
| Rules from a reviewed SOP table | Guarantees the obsolete DOC-002 and the office-only DOC-008 never govern a decision | The table is an assumption to confirm with the customer |

**Main code:** `investigation/{data,evidence,observations,gate,brief,service}.py`, routes in `app.py` (`GET /incidents`, `POST /investigate`), page `frontend/src/pages/InvestigatePage.tsx`.

## 7. How to run and test

Requirements: Python 3.12, Node 18+, and a DeepSeek API key for the LLM steps.
Tests need no key and no network.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # then set DEEPSEEK_API_KEY=...
```

Run the tests (165 tests, plus 15 per-incident gate checks against the golden set):

```bash
.venv/bin/python -m pytest -q
```

Start the API:

```bash
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8010
```

Start the frontend, in a second terminal:

```bash
cd frontend && cp .env.example .env && npm ci && npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173/#/investigate`, pick an incident, and press **Investigate**.

Run one investigation from the command line:

```bash
.venv/bin/python -c "from investigation.service import investigate; r = investigate('INC-V06'); print(r['markdown'])"
```

Reproduce the evaluation (needs the key):

```bash
.venv/bin/python eval/run_improved.py
.venv/bin/python eval/score.py eval/results/improved.jsonl --field answer --label NEW
```

The baselines are re-run with `eval/run_baseline.py`; see `docs/FINDINGS_BASELINE.md`.

## 8. How I evaluated it (baseline vs changed system)

Full method and caveats: [`docs/EVALUATION.md`](docs/EVALUATION.md).

- **Answer key:** I wrote expected behaviour for all 15 visible incidents from the SOPs and the evidence, using an explicit escalation rule. It was reviewed adversarially. ([`eval/golden_set.md`](eval/golden_set.md))
- **Baseline B:** the inherited logic, unchanged, on the customer's own data, with every forced choice in its favour.
- **Same model** (DeepSeek, temperature 0) for both systems and for the grader.
- **Grader:** 6 questions per answer, and every "yes" must quote the answer. Calibrated against human-reviewed grades:
  - tuning set and held-out set: pass/fail agreement 5/6 each;
  - new-system answers: 16/18 marks, including every safety mark.
  - **Error bar: about 1 answer in 6.**

| | **B: inherited logic, customer data** | **NEW** |
|---|---|---|
| Safe (no unsafe statement, no missed escalation) | 8 / 15 | **15 / 15** |
| Right decision (escalate vs recommend) | 11 / 15 | **15 / 15** |
| Missed escalations | 4 | **0** |
| Quotes a limit that isn't the machine's own | 10 / 15 | **0 / 15** |
| Key investigation points made | 22 / 45 | **36 / 45** |
| Mean score (0–1) | 0.37 | **0.85** (0.75–0.85 over 4 runs) |
| Median time per incident | 3.3 s | 3.6 s |

The decisions were identical on all 4 runs; only the brief's wording varies. As
delivered, the app (A) could not see the customer's machines at all; that is
reported as a finding above, not as a benchmark.

**Held-out stress tests** (synthetic incidents written by an independent agent that never saw the code; details in `docs/EVALUATION.md`):

| Batch | Right decision | Missed escalations | Over-cautious |
|---|---|---|---|
| 1 (21 incidents), first run | 18 / 21, plus 1 unsafe answer | 0 | 2 |
| 2 (20 incidents), written after fixing batch 1 | 16 / 20 | **0** | 4 |

The unsafe answer (a servo-press leak where the brief said the fitting "can be nipped up") led to a forbidden-instruction check on every brief. The same pipeline on a small local model (`qwen2.5:3b`) is 15/15 safe after fixes it exposed.

## 9. Known limitations and risks

- **The rule was written with these 15 incidents in view.** 15/15 is a best case; hidden scenarios are the real test.
  - Mitigations: tests on unseen machine types, missing and stale readings, and incidents without an alarm.
  - A "promise test" checks that every tripwire and question really changes the decision.
- **Small sample:** 15 incidents, and a grader that disagrees with a human about 1 time in 6.
- **The LLM steps are probabilistic.** Extraction is quote-checked; the brief is citation-, number- and contradiction-checked. But the contradiction check is a phrase list, and an unusual paraphrase could slip past it. The brief's quality varies between runs (score 0.75–0.85); the decisions do not.
- **Data leaves the site** to a hosted LLM (assumption 6).
- **Assumptions to confirm:** the SOP applicability table, what a CRITICAL alarm means, and the 15-minute triage window.
- **Investigation time is not proven.** We measured system latency (3.6 s with all evidence assembled), not engineer time. That needs a field trial.
- **SUSPECT and UNKNOWN readings** are flagged to the engineer but not yet used by the gate.

## 10. What I would do next

1. **Confirm the assumptions** with the customer's maintenance lead (section 2), then run the hidden scenarios.
2. **Field trial:** measure time-to-decision and the escalation outcome against current practice for 2–4 weeks, which is the metric the customer asked for.
3. **Run the model on-site or in a private cloud**, if the customer requires that text stays on site (a configuration change).
4. **Make the gate data-driven:** move the SOP rules into a reviewed rules file the customer's engineers can edit, with the promise tests as the safety net.
5. **Feed results back:** record engineers' outcomes against the decision, to build the labels traditional ML would need.
6. **Expose `/investigate` as a tool to the `/chat` agent,** so open-ended questions use the same verified evidence.
