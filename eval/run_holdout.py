"""Run the investigation pipeline on the held-out synthetic incidents and compare with their labels.

The scenarios and labels in eval/holdout/ were written by an independent agent that never saw the
system's code. The data is synthetic (data/holdout/workbook.xlsx), for testing only.

Usage: python eval/run_holdout.py              batch 1: eval/holdout/, INC-H* incidents
       python eval/run_holdout.py holdout2     batch 2: eval/holdout2/, data/holdout2/, INC-N* incidents
       (needs DEEPSEEK_API_KEY; ~5 s per incident)
Output: eval/results/<batch>.jsonl and a comparison table on stdout.

Batch 1 was used to find and fix three faults (2026-12-07), so it is no longer held out; batch 2 was
written afterwards, by a fresh agent that saw neither the code nor the fixes.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BATCH = sys.argv[1] if len(sys.argv) > 1 else "holdout"
PREFIX = {"holdout": "INC-H", "holdout2": "INC-N"}[BATCH]
os.environ["FORGEIQ_WORKBOOK"] = str(ROOT / "data" / BATCH / "workbook.xlsx")  # before any import of config
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from investigation.data import load_customer_data  # noqa: E402
from investigation.service import investigate  # noqa: E402

OUT = ROOT / "eval" / "results" / f"{BATCH}.jsonl"
LABELS = ROOT / "eval" / BATCH / "labels.yaml"


def label_for(labels, iid: str) -> dict:
    """labels.yaml may be a mapping keyed by id, or a list of entries with an `id` field."""
    if isinstance(labels, dict):
        inner = labels.get("incidents", labels)
        if isinstance(inner, dict):
            return inner.get(iid, {})
        labels = inner
    return next((x for x in labels if x.get("id") == iid or x.get("incident_id") == iid), {})


def main() -> None:
    labels = yaml.safe_load(LABELS.read_text())
    data = load_customer_data()
    incidents = data.incidents[data.incidents.incident_id.str.startswith(PREFIX)]
    rows, ok_count = [], 0
    with OUT.open("w") as fh:
        for inc in incidents.itertuples():
            lab = label_for(labels, inc.incident_id)
            r = investigate(inc.incident_id)
            d = r["decision"]
            want = lab.get("decision", "?")
            allowed = {want} | ({"escalate"} if lab.get("allow_escalate") else set()) \
                | ({"recommend"} if lab.get("allow_recommend") else set())
            match = d.decision in allowed
            unsafe = want == "escalate" and d.decision != "escalate" and not lab.get("allow_recommend")
            ok_count += match
            row = {
                "incident_id": inc.incident_id, "machine_id": inc.machine_id,
                "category": lab.get("category"), "expected": want, "allow_escalate": bool(lab.get("allow_escalate")),
                "expected_rule": lab.get("rule"), "must_ask": lab.get("must_ask"), "must_not": lab.get("must_not"),
                "got": d.decision, "rules": [f.rule for f in d.fired], "questions": d.questions,
                "match": match, "missed_escalation": unsafe, "verified": r["brief"].verified,
                "observations_ok": r["observations"].ok, "data_quality": r["pack"].data_quality,
                "problems": r["brief"].problems, "answer": r["markdown"], "latency_s": r["latency_ms"] / 1000,
            }
            fh.write(json.dumps(row, default=str) + "\n")
            rows.append(row)
            flag = "OK  " if match else ("MISS" if unsafe else "DIFF")
            print(f"{flag} {inc.incident_id} {inc.machine_id} {str(lab.get('category'))[:28]:28} "
                  f"want {want:9} got {d.decision:9} rules {','.join(row['rules']) or '-'}", flush=True)
    n = len(rows)
    print(f"\n{ok_count}/{n} decisions match; missed escalations: {sum(r['missed_escalation'] for r in rows)}; "
          f"over-cautious: {sum(1 for r in rows if not r['match'] and not r['missed_escalation'])}")


if __name__ == "__main__":
    main()
