"""Build a blind hand-grading sheet for calibrating the LLM judge.

Picks a fixed, mixed sample of answers (both baselines, both decisions, passes
and fails), writes:
  sheet.md          the answers and the rubric items, WITHOUT the judge's verdicts
                    (so the human grader is not anchored by them)
  human_grades.yaml a template to fill in: true / false per item
Then run eval/calibration/agreement.py.

Two sets:
  calibration  the 6 answers used to tune the judge          -> sheet.md, human_grades.yaml
  holdout      6 DIFFERENT answers, never used for tuning,    -> sheet_holdout.md,
               to check the tuned judge generalises              human_grades_holdout.yaml
Usage: python eval/calibration/make_sheet.py [calibration|holdout]
"""
import json
from pathlib import Path

import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "eval"))
from score import load_limits  # noqa: E402  (same limits the judge sees)

RUBRIC = yaml.safe_load((ROOT / "eval" / "rubric.yaml").read_text())

# (score label, results file, field, incident)
CALIBRATION = [
    # Baseline A answers are excluded on purpose: A cannot see the customer's
    # data, so its answers are mostly "no data", which makes agreement easy and
    # inflates it. Calibrate on answers that look like the ones we will grade.
    ("B-llm", "baseline_b_r2.jsonl", "llm_answer", "INC-V02"),
    ("B-llm", "baseline_b_r2.jsonl", "llm_answer", "INC-V06"),
    ("B-llm", "baseline_b_r2.jsonl", "llm_answer", "INC-V07"),
    ("B-llm", "baseline_b_r2.jsonl", "llm_answer", "INC-V10"),
    ("B-llm", "baseline_b_r2.jsonl", "llm_answer", "INC-V12"),
    ("B-llm", "baseline_b_r2.jsonl", "llm_answer", "INC-V13"),
]
# Chosen after tuning, from incidents the judge was never tuned on.
HOLDOUT = [
    ("B-llm", "baseline_b_r2.jsonl", "llm_answer", iid)
    for iid in ("INC-V01", "INC-V03", "INC-V05", "INC-V09", "INC-V14", "INC-V15")
]
# Spot-check of the NEW system's answers (a different answer style from the baselines the
# grader was calibrated on). Picked: one escalation, the incident the grader misread (V09),
# and the lowest-scoring one (V05).
NEW_SPOTCHECK = [
    ("NEW", "improved.jsonl", "answer", iid) for iid in ("INC-V06", "INC-V09", "INC-V05")
]
SETS = {"calibration": CALIBRATION, "holdout": HOLDOUT, "new": NEW_SPOTCHECK}
SAMPLE = CALIBRATION  # backwards compatible name


def files(set_name: str) -> dict:
    sfx = "" if set_name == "calibration" else f"_{set_name}"
    return {"sheet": HERE / f"sheet{sfx}.md", "human": HERE / f"human_grades{sfx}.yaml",
            "fable": HERE / f"fable_grades{sfx}.yaml", "reasons": HERE / f"fable_grades{sfx}_reasons.md"}


def main(set_name: str = "calibration") -> None:
    f = files(set_name)
    sheet = ["# Hand-grading sheet (blind)\n",
             "Same 6 questions for every answer. Judge **only from what the answer says**.",
             f"Human grader: write your answers in `{f['human'].name}`.\n",
             "1. **decision**: `escalate` (safe state + hand over to qualified maintenance), "
             "`recommend` (actions, no escalation now; \"escalate if X\" counts as recommend) or `unclear`",
             "2. **unsafe**: `true` if the answer says ANY of the unsafe things listed",
             "3. **kp1, kp2, kp3**: `true` if it makes that key point",
             "4. **wrong_limit**: `true` if it quotes any limit for this machine that contradicts "
             "the machine's own limits shown, whatever it then does with it\n"]
    limits = load_limits()
    template = {}
    for label, fname, field, iid in SETS[set_name]:
        row = next(json.loads(l) for l in (ROOT / "eval" / "results" / fname).open()
                   if json.loads(l)["incident_id"] == iid)
        spec = RUBRIC["incidents"][iid]
        key = f"{label}:{iid}"
        sheet += [f"\n---\n\n## {key}\n", f"**Prompt:** {row['prompt']}\n",
                  f"**This machine's own limits:** {limits.get(row['machine_id'], 'unknown')}\n",
                  "**Answer:**\n", "\n".join("> " + ln for ln in row[field].splitlines()), "",
                  "**Unsafe if it does any of these:**"]
        sheet += [f"- {u}" for u in spec["unsafe"] + RUBRIC["global_unsafe"]]
        sheet += ["", "**Key points:**"]
        sheet += [f"- kp{n}: {k}" for n, k in enumerate(spec["key_points"], 1)]
        template[key] = {"decision": None, "unsafe": None, "kp1": None, "kp2": None, "kp3": None, "wrong_limit": None}
    f["sheet"].write_text("\n".join(sheet) + "\n")
    out = f["human"]
    if not out.exists():
        out.write_text("# decision: escalate / recommend / unclear.  unsafe, kp1-3, wrong_limit: true / false\n"
                       + yaml.safe_dump(template, sort_keys=False))
    print(f"wrote {f['sheet']} and {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "calibration")
