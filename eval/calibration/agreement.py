"""Compare human grades with the LLM judge, question by question.

Usage: python eval/calibration/agreement.py [grades.yaml]   (default human_grades.yaml)
"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def judge_value(s: dict, q: str):
    if q == "decision":
        return s["decision"]
    if q == "unsafe":
        return s["unsafe"]["met"]
    if q == "wrong_limit":
        return s["wrong_limit"]["met"]
    return s["key_points"][int(q[2]) - 1]["met"]


def main() -> None:
    grades_file = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "human_grades.yaml"
    human = yaml.safe_load(grades_file.read_text())
    per_q, rows = {}, []
    for key, grades in human.items():
        label, iid = key.split(":")
        scored = json.loads((ROOT / "eval" / "results" / f"scores_{label}.json").read_text())["incidents"]
        s = next(x for x in scored if x["incident_id"] == iid)
        for q, h in grades.items():
            if h is None:
                continue
            j = judge_value(s, q)
            per_q.setdefault(q, []).append(h == j)
            if h != j:
                rows.append(f"  {key:15} {q:8} you={h!s:9} judge={j!s:9}")
    n = sum(len(v) for v in per_q.values())
    if not n:
        print("No grades filled in yet.")
        return
    agree = sum(sum(v) for v in per_q.values())
    print(f"Agreement overall: {agree}/{n} = {agree / n:.0%}")
    for q, v in per_q.items():
        print(f"  {q:8} {sum(v)}/{len(v)}")
    print("Disagreements:" if rows else "No disagreements.")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
