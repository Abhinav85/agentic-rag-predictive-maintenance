# Slide content (for the Head of Manufacturing Operations and the CIO)

Plain-text copy of `forgeiq-investigation.pptx`, with speaker notes. All
numbers come from `docs/EVALUATION.md`.

---

## Slide 1: The current assistant can't be trusted when an alarm comes in

Four rows. Each engineer quote sits next to the finding that answers it.

| What your engineers said | What we found when we tested it |
|---|---|
| "I'm not sure why I should trust it." | **0 of 18** of your machines it can see. It uses old demo data. For your oven, it showed another machine's data and said "NORMAL". |
| "I need help deciding what to look at next." | **15 of 15** answers used readings from the wrong time. Even with your data loaded, it read data from after the alarm, up to 24 days later. |
| "Sometimes it really shouldn't make a recommendation." | **0 of 7** warnings it raised were for a real reason. It missed 2 incidents that needed one. 7 of 15 answers were unsafe. |
| "We can't show it reduces investigation time." | **2** test questions were all it had. There was no way to check if answers were right, or if they saved time. |

**Why it matters:** Missed warnings put people and machines at risk. False warnings waste your team's time. Either way, engineers stop using it.

*Speaker notes:*
- Start with the oven. The tool said NORMAL using another machine's data. That is the trust problem in one example.
- Then: even with your own data loaded, it gave an unsafe answer on 7 of 15 incidents.
- The AI model is not the problem; we used the same model in the new system.
- The problem is how the tool was built: one limit for every machine, old readings, and warnings that depend on luck.

---

## Slide 2: Your rules make the decision. AI only reads and explains.

1. **Collect the facts** (rules). Readings from the time of the alarm, against this machine's own limits.
2. **AI reads the notes** (AI). Every fact must match the exact words in the note.
3. **Your rules decide** (rules). Escalate or not, and which rule said so.
4. **AI writes a summary** (AI). What to check next. Every number is checked.
5. **A person decides** (people). Every escalation goes to a qualified engineer.

**Safety checks**
- The system checks everything the AI writes before showing it.
- If the AI stops working, the system escalates. It never says "all fine".
- One choice for you: notes are sent to an outside AI service. We can move it on-site.

**Picture:** what the engineer sees for a leaking press. The summary also says "do not tighten fittings under pressure", taken from your procedure.

*Speaker notes:*
- For operations: the decision now follows your own procedures, and it shows which rule was used.
- For IT: the AI only reads notes and writes the summary. The system checks everything it writes.
- If the AI is down, the system escalates instead of guessing.
- One choice for you: notes go to an outside AI service today. We can run it on-site instead.

---

## Slide 3: On your 15 incidents, the new system was safe every time

| | Today | New |
|---|---|---|
| Safe answers | 8 / 15 | **15 / 15** |
| Right call to escalate or not | 11 / 15 | **15 / 15** |
| Answers using a wrong limit | 10 / 15 | **0 / 15** |
| Quality score (out of 1) | 0.37 | **0.85** |

Both were tested the same way: same data, same AI model, same scoring. Our
scoring agrees with a human reviewer about 5 times out of 6. This gap is much
bigger than that.

**What we don't know yet**
- We tested 15 incidents, and we wrote the rules while looking at them. New incidents are the real test.
- We have not yet measured how much time it saves on the floor.

**What we need from you**
1. Check 4 assumptions with your maintenance lead, such as which procedure covers which machine.
2. Choose where the AI runs: an outside service, or on-site.
3. Approve a 2–4 week trial on one production line to measure time saved.

*Speaker notes:*
- Both systems used the same 15 incidents, the same data, the same AI model and the same scoring, so the difference comes from the design.
- We ran it four times. The decisions were the same every time; only the wording of the summary changed (score 0.75 to 0.85).
- Be open about the limits: only 15 incidents, and the rules were written while looking at them.
- End by asking for the trial. It is the only way to prove time saved.
