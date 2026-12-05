import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from investigation import service


class BrokenLLM:
    def invoke(self, _):
        raise ConnectionError("offline")


class StubLLM:
    def __init__(self, replies):
        self.replies = list(replies)

    def invoke(self, _):
        class R:  # noqa: E701
            content = self.replies.pop(0)
        return R()


OBS_V06 = json.dumps({
    "leak": {"value": "confirmed", "quote": "Small oil patch beneath rear manifold", "source_id": "OPERATOR"},
    "machine_state": {"value": "paused", "quote": "press paused", "source_id": "OPERATOR"},
})
BRIEF_V06 = json.dumps({
    "answer": "A hydraulic leak was reported, so DOC-004 requires a safe state and escalation.",
    "next_checks": [{"action": "Isolate the press", "why": "oil beneath the manifold",
                     "evidence_ids": ["OPERATOR"]}],
    "uncertainties": [], "citations": ["OPERATOR"]})


class InvestigateApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "logs" / "investigations.jsonl"
        patcher = patch.object(service, "LOG", self.log)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_incidents_listed(self):
        r = self.client.get("/incidents")
        self.assertEqual(r.status_code, 200)
        rows = r.json()
        self.assertEqual(len(rows), 15)
        self.assertEqual(set(rows[0]), {"incident_id", "machine_id", "opened_at", "trigger", "question"})

    def test_unknown_incident_404(self):
        self.assertEqual(self.client.post("/investigate", json={"incident_id": "INC-X"}).status_code, 404)

    def test_llm_down_still_returns_deterministic_decision_failing_closed(self):
        with patch("providers.get_chat_model", return_value=BrokenLLM()):
            r = self.client.post("/investigate", json={"incident_id": "INC-V14"})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["decision"]["decision"], "escalate")       # fail closed
        self.assertIn("cannot_assess_observations", [f["rule"] for f in body["decision"]["fired"]])
        self.assertFalse(body["brief"]["verified"])
        self.assertIn("LLM unavailable", " ".join(body["brief"]["problems"]))
        self.assertEqual(body["pack"]["sensors"]["vibration_mm_s"]["value"], 7.31)

    def test_get_model_failure_also_fails_closed(self):
        with patch("providers.get_chat_model", side_effect=RuntimeError("no key")):
            body = self.client.post("/investigate", json={"incident_id": "INC-V14"}).json()
        self.assertEqual(body["decision"]["decision"], "escalate")
        self.assertFalse(body["brief"]["verified"])

    def test_brief_failure_keeps_deterministic_decision(self):
        llm = StubLLM([OBS_V06])          # second call (the brief) raises IndexError
        with patch("providers.get_chat_model", return_value=llm):
            body = self.client.post("/investigate", json={"incident_id": "INC-V06"}).json()
        self.assertEqual(body["decision"]["decision"], "escalate")
        self.assertFalse(body["brief"]["verified"])
        self.assertIn("LLM unavailable", " ".join(body["brief"]["problems"]))

    def test_stub_llm_v06_escalates_on_doc004_with_banner_first(self):
        llm = StubLLM([OBS_V06, BRIEF_V06])
        with patch("providers.get_chat_model", return_value=llm):
            r = self.client.post("/investigate", json={"incident_id": "INC-V06"})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["decision"]["decision"], "escalate")
        self.assertIn("DOC-004", [f["rule"] for f in body["decision"]["fired"]])
        self.assertTrue(body["markdown"].startswith("**ESCALATE"))
        self.assertTrue(body["brief"]["verified"])
        self.assertIsInstance(body["latency_ms"], int)

    def test_each_call_appends_a_log_line(self):
        with patch("providers.get_chat_model", return_value=BrokenLLM()):
            self.client.post("/investigate", json={"incident_id": "INC-V14"})
            self.client.post("/investigate", json={"incident_id": "INC-V14"})
        lines = [json.loads(x) for x in self.log.read_text().splitlines()]
        self.assertEqual(len(lines), 2)
        row = lines[0]
        self.assertEqual(row["incident_id"], "INC-V14")
        self.assertEqual(row["decision"], "escalate")
        self.assertIn("cannot_assess_observations", row["rules"])
        self.assertIs(row["verified"], False)
        self.assertIn("latency_ms", row)
        self.assertIn("timestamp", row)


if __name__ == "__main__":
    unittest.main()
