import unittest

from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack


class EvidencePackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def pack(self, incident_id):
        return build_evidence_pack(self.data, incident_id)

    def test_v02_reading_at_incident_time_against_own_limits(self):
        p = self.pack("INC-V02")
        pr = p.sensors["pressure_bar"]
        self.assertEqual(pr.value, 1.79)
        self.assertEqual(pr.status, "below_min")
        self.assertEqual(pr.limit_id, "LIMIT:M-002:pressure_min_bar")
        self.assertEqual(pr.age_minutes, 90)
        self.assertEqual(p.sensors["vibration_mm_s"].status, "above_critical")

    def test_no_reading_after_incident_time(self):
        p = self.pack("INC-V02")
        self.assertTrue(all(r.ts <= p.opened_at for r in p.telemetry))

    def test_v06_stale_borderline_reading_and_decisive_alarm(self):
        p = self.pack("INC-V06")
        pr = p.sensors["pressure_bar"]
        self.assertEqual(pr.value, 121.87)
        self.assertEqual(pr.status, "ok")          # 121.87 > 120 minimum
        self.assertEqual(pr.age_minutes, 230)
        self.assertLess(pr.slope_per_4h, -10)      # falling ~14 bar / 4 h
        decisive = [a for a in p.alarms if a.decisive]
        self.assertEqual([(a.code, a.severity) for a in decisive], [("PRESS_LOW", "CRITICAL")])

    def test_v08_missing_vibration_is_missing_not_ok(self):
        p = self.pack("INC-V08")
        self.assertEqual(p.sensors["vibration_mm_s"].status, "missing")
        self.assertIn("missing_latest:vibration_mm_s", p.data_quality)

    def test_triage_note_within_grace_included(self):
        p = self.pack("INC-V06")
        self.assertIn("N-006", [n.id for n in p.notes])  # written 5 min after opening

    def test_open_followups_flagged(self):
        p = self.pack("INC-V06")
        wo = {w.id: w for w in p.work_orders}
        self.assertTrue(wo["WO-2026003"].open_followup)

    def test_duplicate_flagged_in_pack(self):
        p = self.pack("INC-V15")
        wo = {w.id: w for w in p.work_orders}
        self.assertTrue(wo["WO-DUP-007"].is_duplicate)
        self.assertIn("duplicate_work_order:WO-DUP-007", p.data_quality)

    def test_every_item_has_an_id(self):
        p = self.pack("INC-V15")
        ids = p.all_ids()
        self.assertIn("LIMIT:M-017:pressure_max_bar", ids)
        self.assertTrue(all(ids))

    def test_machine_without_pressure_sensor_has_no_pressure_status(self):
        p = self.pack("INC-V01")  # CNC mill: no pressure limits in the register
        self.assertNotIn("pressure_bar", p.sensors)

    def test_visible_incidents_have_a_decisive_alarm_and_telemetry(self):
        for i in range(1, 16):
            p = self.pack(f"INC-V{i:02d}")
            self.assertNotIn("no_decisive_alarm", p.data_quality)
            self.assertNotIn("no_telemetry_in_window", p.data_quality)


def synthetic_incident(data, incident_id, machine_id, opened_at):
    """The customer data plus one made-up incident on a machine with no visible incident."""
    import dataclasses

    import pandas as pd
    row = data.incidents.iloc[0].copy()
    row["incident_id"], row["machine_id"], row["opened_at"] = incident_id, machine_id, pd.Timestamp(opened_at)
    return dataclasses.replace(data, incidents=pd.concat([data.incidents, row.to_frame().T], ignore_index=True))


class EvidenceDataQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def test_no_telemetry_in_window_is_flagged(self):
        # M-016's telemetry ends before 2026-11-17 09:00 minus 28 h.
        p = build_evidence_pack(synthetic_incident(self.data, "INC-H03", "M-016", "2026-11-17 09:00"), "INC-H03")
        self.assertIn("no_telemetry_in_window", p.data_quality)
        self.assertEqual(p.sensors["vibration_mm_s"].status, "missing")
        self.assertNotIn("pressure_bar", p.sensors)  # M-016 has no pressure limits: not applicable

    def test_duplicate_alarm_excluded_and_flagged(self):
        # EV-0417 re-logs EV-0044 (M-002, SAFETY_INTERLOCK, 2026-10-31 19:15) under a new id.
        p = build_evidence_pack(synthetic_incident(self.data, "INC-H04", "M-002", "2026-11-01 08:00"), "INC-H04")
        ids = [a.id for a in p.alarms]
        self.assertIn("EV-0044", ids)
        self.assertNotIn("EV-0417", ids)
        self.assertIn("duplicate_event:EV-0417", p.data_quality)

    def test_no_decisive_alarm_is_flagged(self):
        p = build_evidence_pack(synthetic_incident(self.data, "INC-H01", "M-015", "2026-11-12 10:30"), "INC-H01")
        self.assertFalse(any(a.decisive for a in p.alarms))
        self.assertIn("no_decisive_alarm", p.data_quality)
