# Slide content (for Head of Manufacturing Operations and CIO)

Three slides. Each has a headline that makes its point on its own, the evidence
underneath, and speaker notes. The numbers come from `docs/EVALUATION.md`.

---

## Slide 1: The problem and why it matters

**Headline:** *Today's assistant can't be trusted at the moment it matters: when an alarm comes in.*

**Left: what engineers told us**
- "I'm not sure why I should trust it."
- "I need help deciding what to look at next."
- "Sometimes it really shouldn't make a recommendation."
- "We can't show it reduces investigation time."

**Right: what we found when we tested it on your 15 incidents**
- **As delivered, it can't see your plant.** It runs on demo data. For your oven
  it reported another machine's readings as live: "NORMAL" during an overshoot.
- **With your data loaded, it was unsafe on 7 of 15 incidents.** It escalated
  7 times, none for a valid reason. It missed a pump that "sounds like gravel"
  and a fan rattling past its limit.
- **Why:** one threshold for every machine, the wrong moment in time (readings
  up to 24 days late), and escalation that depends on the AI's mood, not your
  procedures.

**Business impact (bottom strip):** missed escalations are safety and downtime
risk; false escalations waste maintenance time and erode trust. Either way,
engineers stop using it.

*Speaker notes:* Lead with the oven. A confident "NORMAL" on the wrong
machine's data is the trust problem in one example. Then: this isn't a model
problem. We held the AI model constant, and it's the design around it.

---

## Slide 2: What we changed and why

**Headline:** *Your procedures decide; the AI reads and explains; people own every escalation.*

**Visual:** the five-step strip (simplified from `docs/architecture.svg`).

1. **Evidence at the right moment:** readings frozen at the incident's start, against *this machine's* limits, with their age and trend. Missing data is shown as missing.
2. **The AI reads the notes,** and every fact must quote its source.
3. **Your SOPs decide:** escalate or recommend, by fixed rules, showing which rule fired and on what evidence.
4. **The AI writes the brief:** what to check next, what's uncertain, with every number and reference checked against the evidence.
5. **A person decides on every escalation.** If the AI fails, the system escalates; it never says "normal".

**Right column: what an engineer sees** (screenshot of the Investigate page for
V06): a red ESCALATE banner, "suspected hydraulic leak + CRITICAL low-pressure
alarm, per DOC-004", next checks including "do not tighten pressurised
fittings", and the uncertainty "old spill or active leak?".

*Speaker notes:* For the CIO: the AI is used only where language matters, and
its output is verified by code. That is the control story. The one policy
decision for you: incident text currently goes to a hosted AI API; it can move
on-site with a configuration change.

---

## Slide 3: Results, risks and next steps

**Headline:** *On your 15 incidents: safe every time, the right call every time, about 4 seconds each.*

**Results** (same data, same AI model, same independent grader):

| | Today's logic | New |
|---|---|---|
| Safe | 8 / 15 | **15 / 15** |
| Right escalate/recommend call | 11 / 15 | **15 / 15** |
| Uses a wrong limit | 10 / 15 | **0 / 15** |
| Investigation quality score | 0.37 | **0.85** |

**Honest limits**
- 15 incidents; the rules were designed with them in view. Your hidden scenarios are the real test.
- The grader agrees with human review about 5 times in 6, so only large differences count. This one is large.
- Investigation *time* is not yet measured on the floor.

**Decisions and next steps**
1. Confirm 4 assumptions with your maintenance lead (which SOP covers which machine; what a CRITICAL alarm means).
2. Decide where the AI runs: hosted API, or on-site.
3. A 2–4 week **field trial** on one line, measuring time-to-decision and escalation outcomes.

*Speaker notes:* Ask for the trial. It is the only way to answer their fourth
quote ("demonstrate it reduces investigation time") with evidence instead of a
promise.
