"""Run the improved investigation pipeline on the 15 visible incidents.

Same JSONL format as eval/run_baseline.py, so eval/score.py grades it the same
way. `answer` is the rendered markdown, i.e. exactly what the engineer sees.

Usage: python eval/run_improved.py [output name]   (default improved.jsonl)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from investigation.data import load_customer_data  # noqa: E402
from investigation.service import investigate  # noqa: E402

OUT = ROOT / "eval" / "results" / (sys.argv[1] if len(sys.argv) > 1 else "improved.jsonl")


def main() -> None:
    data = load_customer_data()
    with OUT.open("w") as fh:
        for inc in data.incidents.itertuples():
            r = investigate(inc.incident_id)
            d, b = r["decision"], r["brief"]
            # Same prompt text as the baselines, so the grader sees identical incidents.
            prompt = (f"Machine {inc.machine_id}. Alarm/trigger: {inc.trigger}. "
                      f"Operator report: {inc.operator_report} Question: {inc.customer_question}")
            fh.write(json.dumps({
                "incident_id": inc.incident_id, "machine_id": inc.machine_id, "prompt": prompt,
                "answer": r["markdown"], "escalate": d.decision == "escalate",
                "rules": [f.rule for f in d.fired], "questions": d.questions,
                "verified": b.verified, "problems": b.problems,
                "observations_ok": r["observations"].ok, "latency_s": r["latency_ms"] / 1000,
            }) + "\n")
            print(f"{inc.incident_id} {d.decision:9} {','.join(f.rule for f in d.fired) or '-':22} "
                  f"{'verified' if b.verified else 'UNVERIFIED'} {r['latency_ms']}ms", flush=True)


if __name__ == "__main__":
    main()
