# Demo (≤ 3 minutes)

Recording: `demo/forgeiq-investigate.mp4` (added at submission).

## Setup before recording

Start these in separate terminals:

```bash
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8010
```

```bash
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173
```

Then open `http://127.0.0.1:5173/#/investigate`. Run V06, V14 and V09 once before recording, so the DeepSeek calls are warm.

## Script

| Time | Screen | Say |
|---|---|---|
| 0:00–0:20 | README headline and the results table | "The customer's maintenance assistant gave answers engineers couldn't trust. I tested it on their 15 incidents, rebuilt the decision step, and measured both systems the same way." |
| 0:20–0:50 | `docs/FINDINGS_BASELINE.md`: the oven V09 line and the baseline B table | "As delivered, it couldn't see their plant. For the oven, it reported another machine's data as NORMAL. With their data loaded, the same logic was unsafe on 7 of 15: one threshold for all machines, readings from the wrong day, and escalation that depends on the AI's mood." |
| 0:50–1:35 | Investigate page, **INC-V06** (leaking press) | "Here's the new path. The decision comes first, from the plant's own SOP: escalate. DOC-004 fired because of a suspected leak plus a CRITICAL low-pressure alarm. Notice it says the last reading, 121.87 bar, is still above the 120 minimum; the alarm is the real evidence. The checks include 'do not tighten pressurised fittings', straight from their SOP, and it flags the open question: old spill or active leak?" |
| 1:35–2:10 | **INC-V14** (rising vibration) | "Not everything should escalate. Vibration is 7.31, rising about 0.9 every 4 hours, below this pump's 8.1 critical limit. So it recommends: confirm with a handheld meter. And it states exactly what would escalate: 8.1 or above, confirmed. That's a tested promise: a test builds that exact situation and checks it escalates." |
| 2:10–2:40 | `docs/EVALUATION.md` results table | "Same data, same AI model, same calibrated grader: safe on 15 of 15 against 8, the right call on all 15, and no wrong limits. The decisions were identical on all four runs; only the wording varies." |
| 2:40–3:00 | `docs/ARCHITECTURE.md` diagram | "The design: code decides, the AI reads and explains, every AI claim is checked, and if the AI fails it escalates rather than guessing. The honest limits: 15 incidents, and a field trial is the next step to prove time saved." |

## Backup if the API is slow or unavailable

Show `eval/results/improved.jsonl` (the rendered answers from the final run).
The no-LLM behaviour is itself demoable: with the key unset, the page still
shows readings against limits and escalates (fails closed).
