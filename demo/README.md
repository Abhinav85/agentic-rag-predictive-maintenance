# Demo (3 minutes or less)

Recording: `demo/forgeiq-investigate.mp4` (added at submission).

## Before you record

Start the API and the website, each in its own terminal:

```bash
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8010
```

```bash
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173
```

Then:

1. Open `http://127.0.0.1:5173/#/investigate`.
2. Run V06, V14 and V09 once before you start recording, so the AI answers come back fast.
3. Keep these tabs ready: the README results table, `docs/FINDINGS_BASELINE.md`, `docs/EVALUATION.md` and `docs/ARCHITECTURE.md`.

## What to show and what to say

### 0:00–0:20 · README results table

> "The customer had a maintenance assistant that engineers didn't trust. I tested it on their 15 real incidents. Then I rebuilt the part that decides what to do, and tested both versions the same way."

### 0:20–0:50 · `docs/FINDINGS_BASELINE.md`

Point to the oven line (V09), then the baseline B table.

> "First, the old tool couldn't see their machines at all. For the oven, it showed another machine's data and said 'NORMAL'.
>
> Then I loaded their real data into the old tool. It still gave an unsafe answer on 7 of 15 incidents. It used one limit for every machine. It read data from the wrong day. And whether it raised a warning was down to luck."

### 0:50–1:35 · Investigate page, INC-V06 (leaking press)

Pick INC-V06 and press Investigate.

> "This is the new version. The decision comes first, and it comes from the plant's own rules. Here it says escalate.
>
> It tells you why. There's a possible oil leak, and the alarm says pressure is critically low. It is also honest about the numbers. The last reading, 121.87 bar, was still just above the 120 limit. So the alarm is the real evidence.
>
> Below that, it lists what to check next. One step comes straight from their procedure: don't tighten fittings while they're under pressure. And it flags what we don't know yet: is this an old spill or a new leak?"

### 1:35–2:10 · INC-V14 (vibration slowly rising)

Pick INC-V14 and press Investigate.

> "Not everything should be escalated. Here, vibration is 7.31 and going up by about 1 every 4 hours. This pump's limit is 8.1, so we're not there yet.
>
> It says: check it with a handheld meter first. And it tells you exactly when to escalate: if vibration reaches 8.1.
>
> That promise is tested. A test creates exactly that situation and checks the system really does escalate."

### 2:10–2:40 · `docs/EVALUATION.md` results table

> "Here's the result. Same data, same AI model, same scoring for both versions.
>
> The new version gave a safe answer on all 15 incidents. The old one managed 8. It made the right call to escalate or not every time, and it never used the wrong limit.
>
> I ran it four times. The decisions were the same every time. Only the wording changed."

### 2:40–3:00 · `docs/ARCHITECTURE.md` diagram

> "In short: the rules make the decision. The AI only reads the notes and writes the summary. The system checks everything the AI writes. And if the AI fails, it escalates instead of guessing.
>
> What we don't know yet: we only had 15 incidents. Measuring the time it saves needs a trial on the factory floor. That's the next step."

## If the AI is slow or down during recording

- Show `eval/results/improved.jsonl`. It holds the answers from the final run.
- You can also show what happens with no AI. Remove the API key and run an incident. The page still shows the readings against the machine's limits, and it escalates instead of saying "all fine".
