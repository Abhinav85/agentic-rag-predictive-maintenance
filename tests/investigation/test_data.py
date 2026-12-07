import unittest

import pandas as pd

from investigation.data import load_customer_data


class CustomerDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load_customer_data()

    def test_all_timestamps_parse_including_us_format(self):
        tel = self.d.telemetry
        self.assertFalse(tel["ts"].isna().any())
        row = tel[tel.telemetry_id == "T-001-0031"].iloc[0]  # stored as "10/22/2026 00:00"
        self.assertEqual(row.ts, pd.Timestamp("2026-10-22 00:00"))

    def test_missing_values_stay_missing(self):
        tel = self.d.telemetry
        self.assertTrue(tel["vibration_mm_s"].isna().any())

    def test_duplicate_work_orders_are_marked_not_dropped(self):
        wo = self.d.work_orders
        dup = wo[wo.work_order_id == "WO-DUP-007"].iloc[0]
        self.assertTrue(dup.is_duplicate)
        self.assertEqual(dup.duplicate_of, "WO-2026017")
        self.assertIn("WO-DUP-007", set(wo.work_order_id))

    def test_duplicate_alarm_events_are_marked_not_dropped(self):
        ev = self.d.events
        dup = ev[ev.event_id == "EV-0417"].iloc[0]  # same machine, time, code, text as EV-0044
        self.assertTrue(dup.is_duplicate)
        self.assertEqual(dup.duplicate_of, "EV-0044")
        self.assertFalse(ev[ev.event_id == "EV-0044"].iloc[0].is_duplicate)
        self.assertEqual(int(ev.is_duplicate.sum()), 4)  # EV-0417..EV-0420

    def test_obsolete_documents_excluded_from_current(self):
        ids = set(self.d.current_documents().document_id)
        self.assertNotIn("DOC-002", ids)
        self.assertIn("DOC-001", ids)

    def test_machine_lookup_rejects_unknown_ids(self):
        with self.assertRaises(KeyError):
            self.d.machine("M09")  # demo-style ID must not be remapped
