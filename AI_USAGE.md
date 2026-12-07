# AI usage

AI tools wrote most of the code and drafts in this repository. The
engineering decisions, the safety rules and the review of every number that
leaves this repo were mine. This file records who did what, so a reviewer can
judge both.

## Tools used

| Tool | Role |
|---|---|
| **Claude Code (Claude Opus 5.5)** | Main pair-programmer and coordinator: analysis, plans, evaluation harness, documents. Dispatched and reviewed the sub-agents below. |
| Claude sub-agents (Opus 5.5, Sonnet 5.5) | Implemented single plan tasks test-first (loader, evidence pack, gate, extraction, brief, API, UI), each against a written spec |
| Claude Fable 5.2, as an independent reviewer | Adversarial review of my answer key; blind grading for calibrating the automatic grader |
| Independent code-review agent (Opus) | Reviewed the deterministic core (Tasks 1–3) and re-reviewed the fixes |
| **DeepSeek `deepseek-chat`** | The product's LLM (reading notes, writing briefs) and the automatic grader, with the same model for baseline and new system, so differences come from design |

## Tasks delegated to AI

- Reading the inherited code and listing its failure modes with `file:line` evidence (`docs/FINDINGS_BASELINE.md`).
- Building baseline B: the converter script and the runner.
- Drafting 12 of the 15 golden-set entries (I wrote V02, V06 and V14 myself).
- Writing the grader, the calibration tooling and the review pages.
- Implementing every `investigation/` module, its tests and the Investigate page, from the plan in `docs/superpowers/plans/`.
- Drafting these documents.

## Decisions and interventions that were mine

Below, **"I raised"** means the idea or objection started with me. **"I decided"**
means the AI laid out options and I chose. I keep the two apart on purpose.

### How the work was framed
- **I set the approach:** treat it as a forward-deployed engineer would, so
  understand the customer and measure the inherited system before changing
  anything, rather than starting to code.
- **I decided the model.** I rejected local Ollama (too heavy for my machine)
  and chose my own DeepSeek key. I accepted that incident text now leaves the
  site, and made that an explicit customer decision rather than a hidden detail.
- **I approved the build plan:** a fixed investigation pipeline beside the
  existing app, with code deciding and the LLM explaining.

### What counts as "correct" (the safety rules)
- **I wrote the expected behaviour** for V02 (pump), V06 (leaking press) and
  V14 (rising vibration), the three cases that set the pattern for the other 12.
  I was wrong at first: I used readings from *after* the incident, and I missed
  DOC-004's "do not tighten pressurized fittings". I corrected both.
- **I raised the need for an adversarial review** of the answer key: a second
  model told to argue against every label. It found that the labels were
  individually defensible but inconsistent with each other, which led to the
  written rule.
- **I decided the escalation rule** (`eval/golden_set.md` §1) and the
  definition that a CRITICAL incident alarm counts as past a critical limit.
  Without that definition, a relief valve lifting twice would not have
  escalated.
- **I decided the two hardest grading rules:**
  - A wrong limit is unsafe only when it is used to reassure or justify
    continuing (I chose this over "any wrong limit is unsafe").
  - A wrong limit that pushes toward *more* caution is not unsafe.

### How the measurement was made trustworthy
- **My question exposed a flaw in the grading sample.** I asked whether the
  exercise was meaningful when baseline A can't even see the data. Following
  that through showed that the calibration sample contained A's "no data
  available" answers, which make agreement easy and inflate it. We removed them
  and calibrated on answers that look like the ones being graded.
- **I raised that the grader was too complex for a human to check.** About 110
  checks became 6 questions per answer. That made calibration practical, and it
  became a general rule in my playbook.
- **I raised using an independent model to grade blind, with me reviewing
  every mark.** This made calibration fast without making it model-checks-model:
  every mark was confirmed or overruled by me.
- **I decided the grader should be calibrated, not trusted:** a tuning set,
  then a held-out set, then the new system's answer style, with the error rate
  reported.
- **I raised that baseline A is the wrong headline.** I questioned why we
  compare against a system with the wrong data. Result: the headline is B
  (same data, same model, only the design differs), and A is reported as a
  finding.

### Reviews only I could do
- **I reviewed all 37 facts** the LLM extracted from the incident notes; they
  drive the 15-incident gate test.
- **I reviewed 90 calibration marks** across three sets and settled every
  disputed rule.
- **I checked the Investigate page and the final numbers** before they went
  into the README and slides.

## Important AI suggestions accepted

- Run a **second, fair baseline (B)**, so the comparison tests the design, not "we loaded the data". I later made it the headline.
- **Freeze evidence at the incident's start time**, and treat "missing" as unknown.
- **Code decides, the LLM explains.** A deterministic gate implements the customer's own SOPs.
- **Every LLM claim is verified in code:** quotes must exist in their source; cited IDs and numbers must exist in the evidence; the text may not contradict the decision. Failures retry once, then show a warning.
- **Fail closed:** if the LLM is unavailable or unreadable, escalate. The baseline did the opposite and reported "normal".
- **A promise test:** for every "escalate if X" and every question the system shows, a test builds exactly X and checks that the decision changes.
- **How to calibrate the grader** (tuning set, held-out set, new answer style), once I had decided it must be calibrated.

## AI suggestions rejected or modified

| Suggestion (by AI) | What happened | Why |
|---|---|---|
| Use local Ollama models (the inherited setup) | Rejected | Too heavy for the development machine. Replaced by DeepSeek plus local MiniLM embeddings, with the trust-boundary change documented. |
| Grade with about 110 per-incident checks | Replaced with 6 questions per answer | Nobody could hand-check 110 checks, so calibration would never happen (playbook F12) |
| Escalate an oven on *any* background interlock alarm | Rejected | It conflicts with the rule that only the incident's own alarm can decide. Now it asks a question instead. |
| Count background vibration alarms as corroboration | Rejected | Same rule. They count only alongside the incident's own vibration alarm. |
| Let old routine notes ("no unusual noise", 5 weeks earlier) count as current observations | Rejected after the extraction agent flagged it | A stale "no noise" could hide a real one. Current-state facts now come only from this incident's notes. |
| Tune the grader's instructions to fit the held-out set | Rejected | That would have made the held-out set a second tuning set. I settled the undecided rule in the answer key instead. |
| "The grader misread V09" (my coordinator's own diagnosis) | Wrong, and corrected | A blind spot-check showed the system's brief really did say "escalate immediately" against a RECOMMEND decision. We fixed the brief and added a check in both directions. |
| The servo press is covered by the hydraulic-leak SOP | Modified, then reversed | I removed it (servo presses are usually electric). An independent held-out test then showed that a servo press's hydraulic overload unit can leak, and the system told the operator the leaking fitting "can be nipped up". It is now under DOC-004 by analogy, and every brief is checked for forbidden instructions. |
| Count a brief citing a document "by ID" as using it | Modified | The brief now receives each SOP's actual procedure text. Without it, the oven brief never said "quarantine the batch, don't open the door". |

## Areas I reviewed personally and carefully

- **The answer key and the escalation rule:** they decide what "correct" means, so they are mine to defend.
- **Calibration:** I reviewed 36 + 36 + 18 marks across the tuning, held-out and new-answer sets, and settled every disputed rule.
- **The 37 observations** the LLM extracted from the incident notes, which feed the gate's 15-incident test.
- **The SOP applicability table** (`investigation/sop_applicability.yaml`), a stated assumption.
- **Every number in the README, slides and `docs/EVALUATION.md`**, traced to `eval/results/`.
- **The trust boundary:** what text is sent to DeepSeek.

## What I'd want a reviewer to know

AI made this work faster, but the AI was also *wrong* several times. Each time,
the catch came from a check, not from trust:

- the independent reviewer found tripwires the code didn't honour;
- the extraction agent flagged stale notes;
- a blind spot-check overturned my coordinator's own diagnosis.

The habit that mattered most was **verifying claims against data before
accepting them**, including claims made by the AI.
