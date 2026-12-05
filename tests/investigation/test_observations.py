import json
import unittest

import pandas as pd
from types import SimpleNamespace

from investigation.data import load_customer_data
from investigation.evidence import Note
from investigation.evidence import build_evidence_pack
from investigation.observations import extract_observations


class StubLLM:
    def __init__(self, replies):
        self.replies = list(replies)

    def invoke(self, _msg):
        class R:  # mimic a LangChain message
            content = self.replies.pop(0)
        return R()


def _pack_with(text, notes=()):
    """A tiny pack-like object: only the fields the extractor reads."""
    """notes: (id, text) are incident-linked; (id, text, False) is a historical note."""
    return SimpleNamespace(operator_report=text, trigger="alarm raised", opened_at=pd.Timestamp("2026-10-02 09:00"),
                           notes=[Note(id=n[0], ts=pd.Timestamp("2026-10-01 08:00"), author="tech", text=n[1],
                                       incident_linked=n[2] if len(n) > 2 else True) for n in notes])


def _reading(sensor, value, quote):
    return json.dumps({"independent_readings": [
        {"sensor": sensor, "value": value, "quote": quote, "source_id": "OPERATOR"}]})


class ObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = build_evidence_pack(load_customer_data(), "INC-V02")

    def test_quoted_value_kept(self):
        reply = json.dumps({"abnormal_sound": {"value": "yes", "quote": "sounds like gravel", "source_id": "OPERATOR"},
                            "physical_signs": [{"value": "gravel sound", "quote": "sounds like gravel", "source_id": "OPERATOR"}]})
        o = extract_observations(self.pack, StubLLM([reply]))
        self.assertTrue(o.ok)
        self.assertEqual(o.abnormal_sound, "yes")
        self.assertEqual(len(o.physical_signs), 1)

    def test_unquoted_value_dropped_to_unknown(self):
        reply = json.dumps({"abnormal_sound": {"value": "yes", "quote": "loud bang heard", "source_id": "OPERATOR"},
                            "leak": {"value": "confirmed", "quote": "oil everywhere", "source_id": "N-002"}})
        o = extract_observations(self.pack, StubLLM([reply]))
        self.assertEqual(o.abnormal_sound, "unknown")
        self.assertEqual(o.leak, "unknown")

    def test_reading_without_its_number_in_the_quote_is_dropped(self):
        reply = json.dumps({
            "interlock_failed": {"value": "Yes", "quote": "no such text", "source_id": "OPERATOR"},
            "independent_readings": [
                {"sensor": "vibration_mm_s", "value": 9.4, "quote": "sounds like gravel", "source_id": "OPERATOR"}]})
        o = extract_observations(self.pack, StubLLM([reply]))
        self.assertEqual(o.interlock_failed, "unknown")      # quote not found
        self.assertEqual(o.independent_readings, [])         # 9.4 is not in the quote

    def test_bad_json_fails_closed(self):
        o = extract_observations(self.pack, StubLLM(["not json", "still not", "nope"]))
        self.assertFalse(o.ok)

    def test_thousands_separator(self):
        p = _pack_with("Handheld tachometer shows 1,450 rpm at the spindle.")
        o = extract_observations(p, StubLLM([_reading("rpm", 1450, "tachometer shows 1,450 rpm")]))
        self.assertEqual([(r.sensor, r.value) for r in o.independent_readings], [("rpm", 1450.0)])

    def test_relative_value_is_not_an_absolute_reading(self):
        p = _pack_with("Probe reads +31C over target on the housing.")
        o = extract_observations(p, StubLLM([_reading("temperature_c", 31, "Probe reads +31C")]))
        self.assertEqual(o.independent_readings, [])

    def test_relative_wording_is_not_an_absolute_reading(self):
        p = _pack_with("Probe reads 31C above target on the housing.")
        o = extract_observations(p, StubLLM([_reading("temperature_c", 31, "Probe reads 31C above target")]))
        self.assertEqual(o.independent_readings, [])

    def test_absolute_reading_kept(self):
        p = _pack_with("Handheld probe reads 92.5 C on the housing.")
        o = extract_observations(p, StubLLM([_reading("temperature", 92.5, "probe reads 92.5 C")]))
        self.assertEqual([(r.sensor, r.value) for r in o.independent_readings], [("temperature_c", 92.5)])

    def test_unexpected_scalar_value_becomes_unknown(self):
        p = _pack_with("The machine is active and humming.")
        reply = json.dumps({"machine_state": {"value": "active", "quote": "machine is active", "source_id": "OPERATOR"}})
        o = extract_observations(p, StubLLM([reply]))
        self.assertTrue(o.ok)
        self.assertEqual(o.machine_state, "unknown")
        self.assertNotIn("machine_state", o.evidence)

    def test_note_source_and_code_fences(self):
        p = _pack_with("All quiet.", notes=[("N-9", "Smoke seen near the motor.")])
        reply = "```json\n" + json.dumps({"smoke": {"value": "yes", "quote": "Smoke seen", "source_id": "N-9"}}) + "\n```"
        o = extract_observations(p, StubLLM([reply]))
        self.assertEqual(o.smoke, "yes")
        self.assertEqual(o.evidence["smoke"].source_id, "N-9")

    def test_recovers_after_bad_reply(self):
        p = _pack_with("Smoke from motor.")
        reply = json.dumps({"smoke": {"value": "yes", "quote": "Smoke from motor", "source_id": "OPERATOR"}})
        o = extract_observations(p, StubLLM(["oops", reply]))
        self.assertTrue(o.ok)
        self.assertEqual(o.smoke, "yes")

    def test_current_state_from_historical_note_dropped(self):
        p = _pack_with("Press paused.", notes=[("N-5", "routine round - no unusual noise", False)])
        reply = json.dumps({
            "abnormal_sound": {"value": "no", "quote": "no unusual noise", "source_id": "N-5"},
            "physical_signs": [{"value": "noise", "quote": "no unusual noise", "source_id": "N-5"}],
            "independent_confirmation": [{"value": "x", "quote": "no unusual noise", "source_id": "N-5"}]})
        o = extract_observations(p, StubLLM([reply]))
        self.assertEqual(o.abnormal_sound, "unknown")
        self.assertNotIn("abnormal_sound", o.evidence)
        self.assertEqual(o.physical_signs, [])
        self.assertEqual(o.independent_confirmation, [])

    def test_reading_from_historical_note_dropped(self):
        p = _pack_with("Press paused.", notes=[("N-5", "gauge showed 92 C", False)])
        reply = json.dumps({"independent_readings": [
            {"sensor": "temperature_c", "value": 92, "quote": "gauge showed 92 C", "source_id": "N-5"}]})
        self.assertEqual(extract_observations(p, StubLLM([reply])).independent_readings, [])

    def test_sensor_doubt_from_historical_note_kept(self):
        p = _pack_with("Press paused.", notes=[("N-5", "reading differs from handheld", False)])
        reply = json.dumps({"sensor_doubt": [
            {"value": "differs", "quote": "reading differs from handheld", "source_id": "N-5"}]})
        o = extract_observations(p, StubLLM([reply]))
        self.assertEqual([f.source_id for f in o.sensor_doubt], ["N-5"])

    def test_prompt_groups_incident_and_history(self):
        p = _pack_with("Press paused.", notes=[("N-1", "now note"), ("N-5", "old note", False)])
        seen = []

        class Spy(StubLLM):
            def invoke(self, msg):
                seen.append(msg)
                return super().invoke(msg)
        extract_observations(p, Spy(["{}"]))
        text = seen[0]
        self.assertLess(text.index("INCIDENT (current)"), text.index("MACHINE HISTORY (past notes"))
        self.assertLess(text.index("[N-1"), text.index("MACHINE HISTORY (past notes"))
        self.assertGreater(text.index("[N-5"), text.index("MACHINE HISTORY (past notes"))
        self.assertIn("2026-10-01", text)


if __name__ == "__main__":
    unittest.main()
