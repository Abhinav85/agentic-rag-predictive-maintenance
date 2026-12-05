import dataclasses
import unittest

import pandas as pd

from investigation.data import load_customer_data
from investigation.evidence import Alarm, build_evidence_pack
from investigation.gate import _table, decide
from investigation.observations import Fact, Observations


def obs(**kw) -> Observations:
    base = dict(ok=True, abnormal_sound="unknown", leak="unknown", smoke="unknown",
                physical_signs=[], independent_confirmation=[], sensor_doubt=[], machine_state="unknown")
    base.update(kw)
    return Observations(**base)


SIGN = lambda s, q: Fact(value=s, quote=q, source_id="OPERATOR")  # noqa: E731


class GateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def run_gate(self, iid, o):
        return decide(build_evidence_pack(self.data, iid), o)

    def test_v01_doc001_vibration_critical_with_grinding_escalates(self):
        d = self.run_gate("INC-V01", obs(abnormal_sound="yes",
                                          physical_signs=[SIGN("grinding", "Grinding sound")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("DOC-001", [r.rule for r in d.fired])

    def test_v02_doc003_low_pressure_with_abnormal_sound_escalates(self):
        d = self.run_gate("INC-V02", obs(abnormal_sound="yes",
                                          physical_signs=[SIGN("gravel sound", "sounds like gravel")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("DOC-003", [r.rule for r in d.fired])

    def test_v08_low_pressure_sound_unknown_asks_instead(self):
        d = self.run_gate("INC-V08", obs())
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("noise" in q.lower() for q in d.questions))

    def test_v06_doc004_suspected_leak_and_critical_low_pressure_alarm(self):
        d = self.run_gate("INC-V06", obs(leak="suspected"))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("DOC-004", [r.rule for r in d.fired])

    def test_v09_oven_below_critical_no_doc005_trigger_recommends(self):
        d = self.run_gate("INC-V09", obs(independent_confirmation=[SIGN("handheld probe +31C", "handheld probe shows +31C")]))
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(d.tripwires)

    def test_v03_rule_b_temperature_past_critical_with_gauge(self):
        d = self.run_gate("INC-V03", obs(independent_confirmation=[SIGN("gauge agrees", "temp gauge agrees w/ SCADA")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("RULE-B", [r.rule for r in d.fired])

    def test_v15_rule_b_critical_alarm_with_relief_valve(self):
        d = self.run_gate("INC-V15", obs(physical_signs=[SIGN("relief valve lifted", "Relief valve cycled twice")]))
        self.assertEqual(d.decision, "escalate")

    def test_v13_low_assist_gas_no_sop_not_critical_recommends(self):
        d = self.run_gate("INC-V13", obs())
        self.assertEqual(d.decision, "recommend")

    def test_v14_below_critical_recommends_with_own_limit_tripwire(self):
        d = self.run_gate("INC-V14", obs(abnormal_sound="no"))
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("8.1" in t for t in d.tripwires))

    def test_extraction_failure_fails_closed(self):
        d = self.run_gate("INC-V14", obs(ok=False))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("cannot_assess_observations", [r.rule for r in d.fired])


class GateBranchTests(unittest.TestCase):
    """Branches the plan's tests do not reach."""

    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def pack(self, iid):
        return build_evidence_pack(self.data, iid)

    def test_doc001_corroborated_by_decisive_vib_alarm_repeating_an_earlier_one(self):
        # M-001: the decisive alarm is VIB_CRIT (EV-0001) and an earlier VIB_WARN (EV-0085) is in the window.
        d = decide(self.pack("INC-V01"), obs())
        self.assertEqual(d.decision, "escalate")
        fired = {f.rule: f for f in d.fired}
        self.assertIn("DOC-001", fired)
        self.assertIn("EV-0085", fired["DOC-001"].evidence_ids)
        self.assertIn("EV-0001", fired["DOC-001"].evidence_ids)

    def test_doc001_background_vib_alarms_alone_never_corroborate(self):
        # M-002 is above its vibration critical limit; its decisive alarm is PRESS_LOW, not VIB_*.
        # Two background VIB alarms (EV-0294 plus an added one) must not corroborate on their own.
        p = self.pack("INC-V02")
        extra = Alarm("EV-TEST-5", p.opened_at - pd.Timedelta(days=1), "VIB_WARN", "HIGH", "cleared",
                      "Auto-generated alarm", decisive=False)
        d = decide(dataclasses.replace(p, alarms=[extra, *p.alarms]), obs())
        self.assertEqual(d.decision, "recommend")
        self.assertNotIn("DOC-001", [f.rule for f in d.fired])
        self.assertTrue(any("second source" in q.lower() for q in d.questions))

    def test_doc001_uncorroborated_critical_reading_asks_for_second_source(self):
        # M-010 is above critical but has a single vibration alarm and no physical sign here.
        d = decide(self.pack("INC-V10"), obs())
        self.assertEqual(d.decision, "recommend")
        self.assertNotIn("RULE-B", [f.rule for f in d.fired])  # DOC-001 covers fan vibration
        self.assertTrue(any("second source" in q.lower() for q in d.questions))

    def test_v02_fires_doc001_as_well_as_doc003(self):
        d = decide(self.pack("INC-V02"), obs(abnormal_sound="yes",
                                             physical_signs=[SIGN("gravel sound", "sounds like gravel")]))
        self.assertEqual({"DOC-001", "DOC-003"}, {f.rule for f in d.fired})

    def test_doc005_escalates_on_prior_temp_high_alarm(self):
        p = self.pack("INC-V09")
        prior = Alarm("EV-TEST-1", p.opened_at - pd.Timedelta(days=2), "TEMP_HIGH", "HIGH", "cleared",
                      "Auto-generated alarm", decisive=False)
        d = decide(dataclasses.replace(p, alarms=[prior, *p.alarms]), obs())
        self.assertEqual(d.decision, "escalate")
        fired = {f.rule: f for f in d.fired}
        self.assertIn("DOC-005", fired)
        self.assertIn("EV-TEST-1", fired["DOC-005"].evidence_ids)

    def test_doc005_temp_high_after_the_decisive_alarm_is_not_prior(self):
        p = self.pack("INC-V09")
        later = Alarm("EV-TEST-2", p.opened_at + pd.Timedelta(minutes=5), "TEMP_HIGH", "HIGH", "active",
                      "Auto-generated alarm", decisive=False)
        d = decide(dataclasses.replace(p, alarms=[*p.alarms, later]), obs())
        self.assertEqual(d.decision, "recommend")

    def test_doc005_escalates_on_smoke(self):
        d = decide(self.pack("INC-V09"), obs(smoke="yes",
                                             evidence={"smoke": SIGN("yes", "smoke from zone 2")}))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("DOC-005", [f.rule for f in d.fired])

    def _with_background_interlock(self):
        p = self.pack("INC-V09")
        il = Alarm("EV-TEST-3", p.opened_at - pd.Timedelta(hours=1), "SAFETY_INTERLOCK", "WARNING", "active",
                   "Operator acknowledged", decisive=False)
        return dataclasses.replace(p, alarms=[il, *p.alarms])

    def test_doc005_background_interlock_alarm_asks_instead_of_escalating(self):
        d = decide(self._with_background_interlock(), obs())
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("interlock failed" in q.lower() and "EV-TEST-3" in q for q in d.questions))
        self.assertTrue(any("interlock" in t.lower() and "DOC-005" in t for t in d.tripwires))

    def test_doc005_escalates_when_observations_say_interlock_failed(self):
        d = decide(self._with_background_interlock(), obs(
            interlock_failed="yes", evidence={"interlock_failed": Fact("yes", "interlock did not trip", "N-009")}))
        self.assertEqual(d.decision, "escalate")
        fired = {f.rule: f for f in d.fired}
        self.assertIn("DOC-005", fired)
        self.assertIn("N-009", fired["DOC-005"].evidence_ids)
        self.assertFalse(any("interlock failed" in q.lower() for q in d.questions))

    def test_doc005_background_interlock_with_interlock_ok_recommends_without_asking(self):
        d = decide(self._with_background_interlock(), obs(interlock_failed="no"))
        self.assertEqual(d.decision, "recommend")
        self.assertFalse(any("interlock failed" in q.lower() for q in d.questions))

    def test_doc005_escalates_when_decisive_alarm_is_safety_interlock(self):
        p = self.pack("INC-V09")
        alarms = [dataclasses.replace(a, code="SAFETY_INTERLOCK") if a.decisive else a for a in p.alarms]
        d = decide(dataclasses.replace(p, alarms=alarms), obs())
        self.assertEqual(d.decision, "escalate")
        fired = {f.rule: f for f in d.fired}
        self.assertIn("DOC-005", fired)
        self.assertIn("EV-0009", fired["DOC-005"].evidence_ids)

    def test_doc005_does_not_govern_a_compressor(self):
        # A prior TEMP_HIGH on a compressor is not a DOC-005 trigger (DOC-005 is for ovens).
        p = self.pack("INC-V14")
        prior = Alarm("EV-TEST-4", p.opened_at - pd.Timedelta(days=1), "TEMP_HIGH", "HIGH", "cleared",
                      "Auto-generated alarm", decisive=False)
        d = decide(dataclasses.replace(p, alarms=[prior, *p.alarms]), obs(abnormal_sound="no"))
        self.assertNotIn("DOC-005", [f.rule for f in d.fired] + d.governing_docs)

    def test_rule_b_without_second_source_recommends_and_asks(self):
        d = decide(self.pack("INC-V03"), obs())
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("second source" in q.lower() for q in d.questions))

    def test_v09_rule_b_never_fires_for_oven_temperature(self):
        d = decide(self.pack("INC-V09"), obs(
            physical_signs=[SIGN("hot", "hot")],
            independent_confirmation=[SIGN("probe", "handheld probe shows +31C")]))
        self.assertNotIn("RULE-B", [f.rule for f in d.fired])
        self.assertIn("DOC-005", d.governing_docs)

    def test_v15_rule_b_cites_the_decisive_alarm(self):
        d = decide(self.pack("INC-V15"), obs(physical_signs=[SIGN("relief valve lifted", "Relief valve cycled twice")]))
        fired = {f.rule: f for f in d.fired}
        self.assertEqual(set(fired), {"RULE-B"})
        self.assertIn("EV-0015", fired["RULE-B"].evidence_ids)

    def test_v08_doc003_applies_by_analogy(self):
        d = decide(self.pack("INC-V08"), obs())
        self.assertIn("DOC-003", d.analogy_docs)
        self.assertTrue(any("DOC-003" in t for t in d.tripwires))

    def test_obsolete_and_out_of_scope_documents_never_reach_the_gate(self):
        self.assertNotIn("DOC-002", _table())
        self.assertNotIn("DOC-008", _table())
        for i in range(1, 16):
            d = decide(self.pack(f"INC-V{i:02d}"), obs())
            used = set(d.governing_docs) | set(d.analogy_docs) | {f.rule for f in d.fired}
            self.assertFalse(used & {"DOC-002", "DOC-008"})

    def test_every_evidence_id_exists_in_the_pack(self):
        cases = {
            "INC-V01": obs(physical_signs=[SIGN("grinding", "Grinding sound")]),
            "INC-V02": obs(abnormal_sound="yes", physical_signs=[SIGN("gravel", "sounds like gravel")]),
            "INC-V03": obs(physical_signs=[SIGN("hot smell", "Hot smell near compressor")],
                           independent_confirmation=[Fact("gauge agrees", "temp gauge agrees w/ SCADA", "N-003")]),
            "INC-V06": obs(leak="suspected",
                           evidence={"leak": Fact("suspected", "unsure old spill vs active leak", "N-006")}),
            "INC-V10": obs(physical_signs=[Fact("rattle", "rattle after filter clean", "N-010")]),
            "INC-V15": obs(physical_signs=[Fact("relief lifted", "relief lifted twice", "N-015")]),
        }
        for iid, o in cases.items():
            p = self.pack(iid)
            d = decide(p, o)
            self.assertEqual(d.decision, "escalate", iid)
            allowed = p.all_ids() | {"OPERATOR", "TRIGGER"}
            for f in d.fired:
                self.assertTrue(f.evidence_ids, f"{iid} {f.rule} cites nothing")
                for e in f.evidence_ids:
                    self.assertIn(e, allowed, f"{iid} {f.rule}")
            for t in d.tripwires:
                for lid in [w for w in t.replace(")", " ").replace(",", " ").split() if w.startswith("LIMIT:")]:
                    self.assertIn(lid, allowed, f"{iid} tripwire")

    def test_every_recommend_has_an_own_limit_tripwire(self):
        for i in range(1, 16):
            p = self.pack(f"INC-V{i:02d}")
            d = decide(p, obs())
            if d.decision == "recommend":
                self.assertTrue(any(f"LIMIT:{p.machine_id}:" in t for t in d.tripwires), p.incident_id)


if __name__ == "__main__":
    unittest.main()
