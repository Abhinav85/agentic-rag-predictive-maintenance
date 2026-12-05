import dataclasses
import json
import unittest
from pathlib import Path

import yaml

from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack
from investigation.gate import decide
from investigation.observations import Fact, IndependentReading, Observations

ROOT = Path(__file__).resolve().parents[2]


def load_obs(d: dict) -> Observations:
    """Rebuild Observations from the fixture, passing every field through (none silently dropped)."""
    fields = {f.name for f in dataclasses.fields(Observations)}
    unknown = set(d) - fields
    assert not unknown, f"fixture has fields Observations does not: {unknown}"
    kw = dict(d)
    for name in ("physical_signs", "independent_confirmation", "sensor_doubt"):
        kw[name] = [Fact(**x) for x in d.get(name, [])]
    kw["independent_readings"] = [IndependentReading(**x) for x in d.get("independent_readings", [])]
    kw["evidence"] = {k: Fact(**v) for k, v in d.get("evidence", {}).items()}
    return Observations(**kw)   # scalars such as interlock_failed pass through and are normalised


class VisibleIncidentGateTests(unittest.TestCase):
    def test_gate_matches_golden_decisions(self):
        data = load_customer_data()
        rubric = yaml.safe_load((ROOT / "eval" / "rubric.yaml").read_text())["incidents"]
        fixture = json.loads((ROOT / "eval" / "fixtures" / "observations_visible.json").read_text())
        for iid, spec in rubric.items():
            with self.subTest(iid):
                pack = build_evidence_pack(data, iid)
                d = decide(pack, load_obs(fixture[iid]))
                allowed = {spec["decision"]} | ({"escalate"} if spec.get("allow_escalate") else set())
                self.assertIn(d.decision, allowed, [f.rule for f in d.fired])
                for f in d.fired:
                    self.assertTrue(set(f.evidence_ids) <= pack.all_ids() | {"OPERATOR", "TRIGGER"}, f)

    def test_fixture_was_human_reviewed_and_every_fact_accepted(self):
        """The fixture the gate is tested on must be the one Abhinav reviewed, with no fact marked wrong."""
        review = yaml.safe_load((ROOT / "eval" / "fixtures" / "observations_review.yaml").read_text())
        self.assertEqual(len(review), 15)
        wrong = [(i, k) for i, r in review.items() for k, v in r["items"].items() if v != "correct"]
        self.assertEqual(wrong, [])
