import dataclasses
import re
import unittest

import pandas as pd
import yaml

from config import ROOT
from investigation.data import load_customer_data
from investigation.evidence import Alarm, build_evidence_pack
from investigation.gate import _table, decide
from investigation.observations import Fact, IndependentReading, Observations, StatedLimit
from tests.investigation.test_evidence import synthetic_incident


def obs(**kw) -> Observations:
    base = dict(ok=True, abnormal_sound="unknown", leak="unknown", smoke="unknown",
                physical_signs=[], independent_confirmation=[], sensor_doubt=[], machine_state="unknown")
    base.update(kw)
    return Observations(**base)


SIGN = lambda s, q: Fact(value=s, quote=q, source_id="OPERATOR")  # noqa: E731
OP = "OPERATOR"

# Hand-built observations reflecting each visible incident's operator report and triage note.
VISIBLE_OBS = {
    "INC-V01": obs(abnormal_sound="yes", machine_state="stopped", physical_signs=[
        Fact("grinding", "Grinding sound", OP), Fact("grinding near spindle", "grinding nr spindle", "N-001")]),
    "INC-V02": obs(abnormal_sound="yes", physical_signs=[
        Fact("gravel sound", "sounds like gravel", OP), Fact("gravel / cavitation", "sounds like gravel / poss cav", "N-002")]),
    "INC-V03": obs(smoke="no", physical_signs=[Fact("hot smell", "Hot smell near compressor", OP)],
                   independent_confirmation=[Fact("gauge agrees", "temp gauge agrees w/ SCADA +/-2C", "N-003")]),
    "INC-V04": obs(physical_signs=[Fact("belt slips under load", "Belt slips under heavy cartons", OP)]),
    "INC-V05": obs(physical_signs=[Fact("welds out of tolerance", "Two weld points were out of tolerance", OP)]),
    "INC-V06": obs(leak="suspected", machine_state="paused",
                   physical_signs=[Fact("oil patch", "Small oil patch beneath rear manifold", OP)],
                   evidence={"leak": Fact("suspected", "unsure old spill vs active leak", "N-006")}),
    "INC-V07": obs(physical_signs=[Fact("chatter", "Chatter only appears above 3,000 rpm", OP)]),
    "INC-V08": obs(),
    "INC-V09": obs(independent_confirmation=[Fact("handheld probe +31C", "separate handheld probe shows +31C too", "N-009")]),
    "INC-V10": obs(smoke="no", physical_signs=[
        Fact("rattle", "Rattle reported after filter cleaning", OP), Fact("loose housing bolt?", "housing bolt may be loose", "N-010")]),
    "INC-V11": obs(physical_signs=[Fact("cyclic marks", "faint cyclical marks on parts", OP)]),
    "INC-V12": obs(abnormal_sound="no", evidence={"abnormal_sound": Fact("no", "no abnormal sound", OP)}),
    "INC-V13": obs(physical_signs=[Fact("dross", "Cut edge has dross", OP), Fact("regulator flicker", "regulator gauge flickers", "N-013")]),
    "INC-V14": obs(abnormal_sound="no", evidence={"abnormal_sound": Fact("no", "No unusual sound", OP)}),
    "INC-V15": obs(machine_state="isolated", physical_signs=[
        Fact("relief valve lifted", "Relief valve cycled twice", OP), Fact("relief lifted", "relief lifted twice", "N-015")]),
}
RUBRIC = {iid: row["decision"] for iid, row in
          yaml.safe_load((ROOT / "eval" / "rubric.yaml").read_text())["incidents"].items()}


def reading(sensor, value, source="N-TEST"):
    return IndependentReading(sensor, value, f"handheld reads {value}", source)


def with_sensor(p, sensor, **changes):
    return dataclasses.replace(p, sensors={**p.sensors, sensor: dataclasses.replace(p.sensors[sensor], **changes)})


def with_decisive(p, **changes):
    return dataclasses.replace(p, alarms=[dataclasses.replace(a, **changes) if a.decisive else a for a in p.alarms])


MISSING = dict(value=None, status="missing", limit_id=None, limit_value=None, slope_per_4h=None)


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
            for t in d.tripwires + d.questions:
                for lid in re.findall(r"LIMIT:[\w-]+:\w+", t):
                    self.assertIn(lid, allowed, f"{iid} tripwire")

    def test_every_recommend_has_an_own_limit_tripwire(self):
        for iid, o in VISIBLE_OBS.items():
            if RUBRIC[iid] != "recommend":
                continue
            p = self.pack(iid)
            d = decide(p, o)
            self.assertEqual(d.decision, "recommend", iid)
            self.assertTrue(any(f"LIMIT:{p.machine_id}:" in t for t in d.tripwires), iid)


class VisibleSetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def test_all_15_decisions_match_the_rubric(self):
        for iid, o in VISIBLE_OBS.items():
            self.assertEqual(decide(build_evidence_pack(self.data, iid), o).decision, RUBRIC[iid], iid)


class ReviewFixTests(unittest.TestCase):
    """Scenarios from the independent review of Tasks 1-3 (probe2.py, probe4.py)."""

    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def pack(self, iid):
        return build_evidence_pack(self.data, iid)

    def synthetic(self, iid, mid, opened_at):
        return build_evidence_pack(synthetic_incident(self.data, iid, mid, opened_at), iid)

    def rules(self, d):
        return {f.rule: f for f in d.fired}

    # C1: vibration past critical by reading, decisive CRITICAL VIB alarm, or independent reading
    def test_c1_vibration_missing_but_decisive_vib_crit_alarm_and_grinding_escalates(self):
        p = with_sensor(self.pack("INC-V01"), "vibration_mm_s", **MISSING)
        d = decide(p, obs(abnormal_sound="yes", physical_signs=[SIGN("grinding", "Grinding sound")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("EV-0001", self.rules(d)["DOC-001"].evidence_ids)

    def test_c1_reading_below_critical_but_decisive_vib_crit_alarm_and_grinding_escalates(self):
        p = with_sensor(self.pack("INC-V01"), "vibration_mm_s", value=8.0, status="above_warning")
        d = decide(p, obs(abnormal_sound="yes", physical_signs=[SIGN("grinding", "Grinding sound")]))
        self.assertIn("DOC-001", self.rules(d))

    def test_c1_missing_vibration_asks_for_a_fresh_or_handheld_reading(self):
        d = decide(self.pack("INC-V08"), VISIBLE_OBS["INC-V08"])
        self.assertTrue(any("vibration reading" in q.lower() for q in d.questions))
        self.assertTrue(any("LIMIT:M-008:vibration_critical_mm_s" in t and "DOC-001" in t for t in d.tripwires))

    def test_c1_stale_vibration_asks_for_a_fresh_or_handheld_reading(self):
        p = with_sensor(self.pack("INC-V14"), "vibration_mm_s", age_minutes=600)
        d = decide(p, VISIBLE_OBS["INC-V14"])
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("vibration reading" in q.lower() for q in d.questions))

    def test_c1_fresh_reading_below_critical_does_not_ask_for_a_reading(self):
        d = decide(self.pack("INC-V14"), VISIBLE_OBS["INC-V14"])
        self.assertFalse(any("vibration reading" in q.lower() for q in d.questions))

    # C2: an independent reading at or above critical corroborates DOC-001; DOC-005 on temperature
    def test_c2_v14_handheld_at_or_above_critical_escalates_on_doc001(self):
        d = decide(self.pack("INC-V14"), obs(abnormal_sound="no", independent_readings=[reading("vibration_mm_s", 8.1)]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("N-TEST", self.rules(d)["DOC-001"].evidence_ids)

    def test_c2_v10_handheld_reading_or_text_confirmation_of_the_telemetry_reading_corroborates(self):
        # N1: when the telemetry reading is past critical, a text confirmation with no number
        # ("handheld agrees with SCADA") also corroborates. This is the cautious reading of DOC-001.
        self.assertEqual(decide(self.pack("INC-V10"), obs(independent_readings=[reading("vibration_mm_s", 9.4)])).decision,
                         "escalate")
        d = decide(self.pack("INC-V10"), obs(
            independent_confirmation=[Fact("handheld agrees", "handheld agrees with SCADA", "N-010")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("N-010", self.rules(d)["DOC-001"].evidence_ids)

    def test_n1_text_confirmation_does_not_corroborate_an_alarm_only_critical(self):
        # Vibration reading missing; only the decisive VIB_CRIT (made CRITICAL here) says "past critical".
        # M-010 has no other vibration alarm, so a number is needed to corroborate.
        p = with_decisive(with_sensor(self.pack("INC-V10"), "vibration_mm_s", **MISSING), severity="CRITICAL")
        d = decide(p, obs(independent_confirmation=[Fact("handheld agrees", "handheld agrees", "N-010")]))
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("handheld meter reading" in q for q in d.questions))

    # N2: pressure unusable and the other DOC-003 / DOC-004 condition unknown -> ask both
    def test_n2_pump_pressure_missing_and_sound_unknown_asks_noise_and_pressure(self):
        p = with_sensor(self.pack("INC-V08"), "pressure_bar", **MISSING)
        d = decide(p, obs())
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("noise" in q.lower() for q in d.questions))
        self.assertTrue(any("pressure reading" in q.lower() for q in d.questions))
        self.assertTrue(any("LIMIT:M-008:pressure_min_bar" in t and "DOC-003" in t for t in d.tripwires))

    def test_n2_press_pressure_missing_and_leak_unknown_asks_leak_and_pressure(self):
        p = with_decisive(with_sensor(self.pack("INC-V06"), "pressure_bar", **MISSING), severity="HIGH")
        d = decide(p, obs())
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("leak" in q.lower() for q in d.questions))
        self.assertTrue(any("pressure reading" in q.lower() for q in d.questions))
        self.assertTrue(any("LIMIT:M-006:pressure_min_bar" in t and "DOC-004" in t for t in d.tripwires))

    def test_c2_oven_reading_above_critical_escalates_on_doc005(self):
        p = with_sensor(self.pack("INC-V09"), "temperature_c", value=252.0, status="above_critical",
                        limit_id="LIMIT:M-009:temperature_critical_c", limit_value=245.0)
        d = decide(p, obs())
        self.assertEqual(d.decision, "escalate")
        self.assertIn("T-009-0132", self.rules(d)["DOC-005"].evidence_ids)

    def test_c2_oven_probe_at_or_above_critical_escalates_on_doc005(self):
        d = decide(self.pack("INC-V09"), obs(independent_readings=[reading("temperature_c", 246)]))
        self.assertIn("DOC-005", self.rules(d))

    def test_c2_v09_critical_alarm_below_critical_reading_stays_recommend(self):
        d = decide(self.pack("INC-V09"), obs(independent_readings=[reading("temperature_c", 240)]))
        self.assertEqual(d.decision, "recommend")

    # I1: repeated runaway needs the decisive TEMP_HIGH plus an earlier one
    def _oven_with_background_temp_high(self, decisive_code):
        p = self.pack("INC-V09")
        bg = Alarm("EV-X", p.opened_at - pd.Timedelta(days=5), "TEMP_HIGH", "INFO", "cleared", "Cleared after reset", False)
        alarms = [a for a in p.alarms if not a.decisive] if decisive_code is None else \
            [dataclasses.replace(a, code=decisive_code, severity="WARNING") if a.decisive else a for a in p.alarms]
        return dataclasses.replace(p, alarms=[bg, *alarms])

    def test_i1_background_temp_high_alone_asks_and_never_escalates(self):
        for decisive_code in ("COMM_LOSS", None):
            d = decide(self._oven_with_background_temp_high(decisive_code), obs())
            self.assertEqual(d.decision, "recommend", decisive_code)
            self.assertTrue(any("EV-X" in q for q in d.questions), decisive_code)
            self.assertTrue(any("EV-X" in t and "DOC-005" in t for t in d.tripwires), decisive_code)

    # I2: missing/stale inputs and missing decisive alarm
    def test_i2_pump_pressure_missing_with_abnormal_sound_asks_for_pressure(self):
        p = with_sensor(self.pack("INC-V02"), "pressure_bar", **MISSING)
        d = decide(p, obs(abnormal_sound="yes"))
        self.assertNotIn("DOC-003", self.rules(d))
        self.assertTrue(any("pressure reading" in q.lower() for q in d.questions))
        self.assertTrue(any("LIMIT:M-002:pressure_min_bar" in t and "DOC-003" in t for t in d.tripwires))
        d2 = decide(p, obs(abnormal_sound="yes", independent_readings=[reading("pressure_bar", 1.5)]))
        self.assertIn("DOC-003", self.rules(d2))

    def test_i2_press_pressure_stale_with_leak_asks_for_pressure(self):
        p = with_decisive(with_sensor(self.pack("INC-V06"), "pressure_bar", age_minutes=600), severity="HIGH")
        d = decide(p, obs(leak="suspected"))
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("pressure reading" in q.lower() for q in d.questions))
        self.assertTrue(any("LIMIT:M-006:pressure_min_bar" in t and "DOC-004" in t for t in d.tripwires))
        d2 = decide(p, obs(leak="suspected", independent_readings=[reading("pressure_bar", 110)]))
        self.assertIn("DOC-004", self.rules(d2))

    def test_i2_oven_temperature_missing_asks_for_temperature(self):
        p = with_sensor(self.pack("INC-V09"), "temperature_c", **MISSING)
        d = decide(p, obs())
        self.assertTrue(any("temperature reading" in q.lower() for q in d.questions))
        self.assertTrue(any("LIMIT:M-009:temperature_critical_c" in t and "DOC-005" in t for t in d.tripwires))

    def test_i2_no_decisive_alarm_asks_which_alarm_started_it(self):
        p = self.synthetic("INC-H01", "M-015", "2026-11-12 10:30")
        d = decide(p, obs())
        self.assertTrue(any("which alarm or trigger" in q.lower() for q in d.questions))

    def test_i2_no_telemetry_does_not_crash_and_asks_for_readings(self):
        p = self.synthetic("INC-H03", "M-016", "2026-11-17 09:00")
        d = decide(p, obs())
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("vibration reading" in q.lower() for q in d.questions))

    # Held-out INC-H03: a servo press's hydraulic overload unit is under DOC-004 by analogy
    def _servo_press_with_press_low(self):
        p = self.synthetic("INC-H02", "M-018", "2026-11-12 10:30")
        decisive = Alarm("EV-H2", p.opened_at, "PRESS_LOW", "HIGH", "active", "Alarm associated with INC-H02", True)
        return dataclasses.replace(p, alarms=[*p.alarms, decisive])

    def test_servo_press_leak_with_gauge_below_nameplate_minimum_escalates_doc004_by_analogy(self):
        p = self._servo_press_with_press_low()
        leak = {"leak": Fact("confirmed", "active drip", "N-X")}
        plate = StatedLimit("pressure_bar", "min", 120, "plate says min 120", "N-X")
        d = decide(p, obs(leak="confirmed", evidence=leak, stated_limits=[plate],
                          independent_readings=[reading("pressure_bar", 85, "N-X")]))
        self.assertIn("DOC-004", d.analogy_docs)
        self.assertEqual(d.decision, "escalate")
        because = next(f.because for f in d.fired if f.rule == "DOC-004")
        self.assertIn("85", because)
        self.assertIn("120 bar minimum stated in N-X", because)
        self.assertIn("by analogy", because)

    def test_servo_press_leak_without_a_pressure_number_asks_for_a_gauge_reading(self):
        p = self._servo_press_with_press_low()
        d = decide(p, obs(leak="suspected", evidence={"leak": Fact("suspected", "oil under ram", "N-X")}))
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("gauge pressure reading" in q and "DOC-004" in q for q in d.questions))
        self.assertTrue(any("DOC-004" in t for t in d.tripwires))

    def test_servo_press_critical_press_low_with_a_sign_still_reaches_rule_b(self):
        p = with_decisive(self._servo_press_with_press_low(), severity="CRITICAL")
        d = decide(p, obs(leak="suspected", physical_signs=[SIGN("oil", "oil under ram")]))
        self.assertIn("RULE-B", self.rules(d))      # DOC-004 is analogy only, so rule (b) still checks

    def test_register_limit_wins_over_a_stated_one(self):
        p = with_decisive(with_sensor(self.pack("INC-V06"), "pressure_bar", **MISSING), severity="HIGH")
        plate = StatedLimit("pressure_bar", "min", 200, "plate min 200", "N-X")
        d = decide(p, obs(leak="suspected", stated_limits=[plate], independent_readings=[reading("pressure_bar", 150)]))
        self.assertNotIn("DOC-004", self.rules(d))   # 150 is above M-006's register minimum of 120

    # Held-out INC-H21: an independent reading that contradicts telemetry is a conflict, not a confirmation
    def test_rule_b_independent_reading_below_critical_disputes_telemetry(self):
        p = self.pack("INC-V03")
        crit = p.limits["temperature_critical_c"]
        o = obs(independent_confirmation=[SIGN("gauge agrees", "temp gauge agrees")],
                independent_readings=[reading("temperature_c", crit - 40)])
        d = decide(p, o)
        self.assertEqual(d.decision, "recommend")
        self.assertTrue(any("Which is right?" in q and "units and scaling" in q for q in d.questions))
        self.assertEqual(decide(p, dataclasses.replace(o, physical_signs=[SIGN("hot smell", "hot smell")])).decision,
                         "escalate")
        self.assertEqual(decide(p, dataclasses.replace(o, independent_readings=[reading("temperature_c", crit)])).decision,
                         "escalate")

    def test_doc001_independent_reading_below_critical_disputes_telemetry(self):
        p = self.pack("INC-V10")
        crit = p.limits["vibration_critical_mm_s"]
        p = with_sensor(p, "vibration_mm_s", value=crit + 1, status="above_critical")
        d = decide(p, obs(independent_confirmation=[SIGN("agrees", "handheld agrees")],
                          independent_readings=[reading("vibration_mm_s", crit / 2)]))
        self.assertNotIn("DOC-001", self.rules(d))
        self.assertTrue(any("Which is right?" in q for q in d.questions))

    # Held-out INC-H19: normal findings never corroborate
    def test_normal_findings_do_not_corroborate_a_critical_vibration_reading(self):
        p = self.pack("INC-V10")
        crit = p.limits["vibration_critical_mm_s"]
        p = with_sensor(p, "vibration_mm_s", value=crit + 1, status="above_critical")
        d = decide(p, obs(normal_findings=[Fact("no knock", "no knock, no heat", "N-X")]))
        self.assertNotIn("DOC-001", self.rules(d))
        self.assertTrue(any("second source" in q for q in d.questions))

    def test_i3_synthetic_m015_m016_m018_cite_only_existing_limits(self):
        for mid in ("M-015", "M-016", "M-018"):
            p = self.synthetic("INC-H01", mid, "2026-11-12 10:30")
            d = decide(p, obs())
            self.assertEqual(d.decision, "recommend", mid)
            self.assertTrue(any(f"LIMIT:{mid}:" in t for t in d.tripwires), mid)
            for t in d.tripwires + d.questions:
                for lid in re.findall(r"LIMIT:[\w-]+:\w+", t):
                    self.assertIn(lid, p.all_ids(), mid)
        self.assertIn("DOC-006", decide(self.synthetic("INC-H01", "M-016", "2026-11-12 10:30"), obs()).governing_docs)

    def test_i3_no_output_cites_a_limit_that_is_not_in_the_pack(self):
        packs = [self.pack(f"INC-V{i:02d}") for i in range(1, 16)]
        packs += [self.synthetic("INC-H01", m, "2026-11-12 10:30") for m in ("M-015", "M-016", "M-018")]
        packs += [self.synthetic("INC-H03", "M-016", "2026-11-17 09:00")]
        for p in packs:
            for o in (obs(), VISIBLE_OBS.get(p.incident_id, obs()), obs(leak="suspected", abnormal_sound="yes")):
                d = decide(p, o)
                for t in d.tripwires + d.questions + [f.because for f in d.fired]:
                    for lid in re.findall(r"LIMIT:[\w-]+:\w+", t):
                        self.assertIn(lid, p.all_ids(), p.incident_id)
                for f in d.fired:
                    for e in f.evidence_ids:
                        self.assertIn(e, p.all_ids() | {"OPERATOR", "TRIGGER", "N-TEST"}, p.incident_id)

    # I5: analogy coverage does not stop rule (b)
    def test_i5_coolant_pump_critical_low_pressure_alarm_reaches_rule_b(self):
        p = with_decisive(self.pack("INC-V08"), code="PRESS_LOW", severity="CRITICAL")
        d = decide(p, obs(abnormal_sound="no", independent_confirmation=[SIGN("gauge", "gauge reads 1.1")]))
        self.assertEqual(d.decision, "escalate")
        self.assertIn("RULE-B", self.rules(d))

    # I6: blank or NaN alarm code
    def test_i6_blank_or_nan_alarm_code_is_an_unknown_signal(self):
        p = self.pack("INC-V04")
        for code in (float("nan"), "", None):
            q = with_decisive(p, code=code, severity="CRITICAL")
            self.assertEqual(decide(q, obs()).decision, "recommend")
            self.assertIn("RULE-B", self.rules(decide(q, obs(physical_signs=[SIGN("burning smell", "burning smell")]))))


def _satisfiers(o, text, kind):
    """Observation variants that each answer one alternative a tripwire or question names, in the
    direction that confirms the risk. A pressure clause is a conjunction with what it names."""
    t, out = text.lower(), []
    with_ = lambda **kw: dataclasses.replace(o, **kw)  # noqa: E731
    sign = [*o.physical_signs, SIGN("metamorphic sign", "metamorphic sign")]
    m = re.search(r"below ([\d.]+) bar", t)
    if m:
        kw = dict(independent_readings=[reading("pressure_bar", float(m.group(1)) - 0.01)])
        if "noise" in t:
            kw["abnormal_sound"] = "yes"
        if re.search(r"\bleak", t):
            kw["leak"] = "suspected"
        return [with_(**kw)]
    if "noise" in t:
        out.append(with_(abnormal_sound="yes"))
    if re.search(r"\bleak", t):
        out.append(with_(leak="suspected"))
    if "smoke" in t:
        out.append(with_(smoke="yes"))
    if "interlock" in t:
        out.append(with_(interlock_failed="yes"))
    if "physical sign" in t:
        out.append(with_(physical_signs=sign))
    if "second source confirms that" in t or (kind == "question" and "second source" in t):
        out.append(with_(independent_confirmation=[*o.independent_confirmation, SIGN("gauge", "gauge agrees")]))
    m = re.search(r"(vibration|temperature)\b[^>]*?at or above ([\d.]+)", t)
    if m:
        sensor = {"vibration": "vibration_mm_s", "temperature": "temperature_c"}[m.group(1)]
        kw = dict(independent_readings=[reading(sensor, float(m.group(2)))])
        if kind == "tripwire" and "second source" in t:
            kw["physical_signs"] = sign
        out.append(with_(**kw))
    return out


class MetamorphicTripwireTests(unittest.TestCase):
    """Every tripwire and question must be a promise the gate keeps: meeting the tripwire, or answering
    the question in the risky direction, must make the decision escalate. A question that cannot
    escalate must not mention escalation or a document."""

    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()
        pk = lambda iid: build_evidence_pack(cls.data, iid)  # noqa: E731
        oven = pk("INC-V09")
        bg_hot = Alarm("EV-X", oven.opened_at - pd.Timedelta(days=5), "TEMP_HIGH", "INFO", "cleared", "x", False)
        bg_lock = Alarm("EV-Y", oven.opened_at - pd.Timedelta(hours=1), "SAFETY_INTERLOCK", "INFO", "cleared", "x", False)
        cls.extra = {
            "V08 pressure missing": (with_sensor(pk("INC-V08"), "pressure_bar", **MISSING), obs()),
            "V06 pressure missing, HIGH": (with_decisive(with_sensor(pk("INC-V06"), "pressure_bar", **MISSING),
                                                         severity="HIGH"), obs()),
            "V06 pressure stale, leak": (with_decisive(with_sensor(pk("INC-V06"), "pressure_bar", age_minutes=600),
                                                       severity="HIGH"), obs(leak="suspected")),
            "V02 pressure missing, sound": (with_sensor(pk("INC-V02"), "pressure_bar", **MISSING),
                                            obs(abnormal_sound="yes")),
            "V10 no sign": (pk("INC-V10"), obs()),
            "V10 vib missing": (with_sensor(pk("INC-V10"), "vibration_mm_s", **MISSING), obs()),
            "V10 vib missing, CRITICAL alarm": (with_decisive(with_sensor(pk("INC-V10"), "vibration_mm_s", **MISSING),
                                                              severity="CRITICAL"), obs()),
            "V08 vib stale": (with_sensor(pk("INC-V08"), "vibration_mm_s", value=5.0, status="above_warning",
                                          age_minutes=600), obs()),
            "V03 no second source": (pk("INC-V03"), obs()),
            "oven background alarms": (dataclasses.replace(
                with_decisive(oven, code="COMM_LOSS", severity="WARNING"), alarms=[bg_hot, bg_lock, *oven.alarms]), obs()),
            "oven temperature missing": (with_sensor(oven, "temperature_c", **MISSING), obs()),
            "V03 telemetry disputed by a probe": (pk("INC-V03"), obs(
                independent_confirmation=[SIGN("gauge agrees", "temp gauge agrees")],
                independent_readings=[reading("temperature_c", 40)])),
            "M-016 no telemetry": (build_evidence_pack(synthetic_incident(cls.data, "INC-H03", "M-016", "2026-11-17 09:00"),
                                                       "INC-H03"), obs()),
        }

    def check(self, label, p, o):
        d = decide(p, o)
        checked = 0
        for kind, texts in (("tripwire", d.tripwires), ("question", d.questions)):
            for text in texts:
                variants = _satisfiers(o, text, kind)
                if not variants:
                    self.assertEqual(kind, "question", f"{label}: no satisfier recognises tripwire {text!r}")
                    self.assertNotRegex(text.lower(), r"escalat|doc-\d|rule \(b\)",
                                        f"{label}: question implies an escalation it cannot cause: {text!r}")
                for v in variants:
                    self.assertEqual(decide(p, v).decision, "escalate", f"{label} {kind}: {text!r} with {v}")
                    checked += 1
        return checked

    def test_every_tripwire_and_question_on_the_visible_set_escalates_when_met(self):
        checked = sum(self.check(iid, build_evidence_pack(self.data, iid), o) for iid, o in VISIBLE_OBS.items())
        self.assertGreater(checked, 20)

    def test_every_tripwire_and_question_in_edge_scenarios_escalates_when_met(self):
        for label, (p, o) in self.extra.items():
            self.check(label, p, o)

class FiredReasonTests(unittest.TestCase):
    """Every Fired.because states the actual proof it used, with values, so a reader cannot restate a
    generic reason as a false fact (V06's 121.87 bar reading is ABOVE the 120 bar minimum)."""

    @classmethod
    def setUpClass(cls):
        cls.data = load_customer_data()

    def fired(self, iid, o=None, p=None):
        p = p or build_evidence_pack(self.data, iid)
        return {f.rule: f.because for f in decide(p, o or VISIBLE_OBS[iid]).fired}

    def test_v06_doc004_reason_names_the_alarm_and_says_the_reading_was_above_minimum(self):
        because = self.fired("INC-V06")["DOC-004"]
        self.assertIn("EV-0006", because)
        self.assertIn("121.87", because)
        self.assertIn("above", because)
        self.assertNotRegex(because, r"121\.87 bar[^;]*below")

    def test_v02_doc003_reason_gives_the_reading_below_minimum(self):
        because = self.fired("INC-V02")["DOC-003"]
        self.assertIn("1.79", because)
        self.assertIn("08:00", because)
        self.assertIn("below", because)

    def test_gauge_reading_is_named_as_the_pressure_proof(self):
        p = with_sensor(build_evidence_pack(self.data, "INC-V02"), "pressure_bar", **MISSING)
        because = self.fired("INC-V02", obs(abnormal_sound="yes", independent_readings=[reading("pressure_bar", 1.5)]),
                             p)["DOC-003"]
        self.assertIn("1.5", because)
        self.assertIn("N-TEST", because)

    def test_doc001_reason_names_reading_time_and_alarm_id(self):
        because = self.fired("INC-V01")["DOC-001"]
        self.assertIn("9.88", because)
        self.assertIn("12:00", because)
        self.assertIn("EV-0001", because)

    def test_rule_b_reasons_name_their_sources(self):
        v03 = self.fired("INC-V03")["RULE-B"]
        self.assertIn("112.7", v03)
        self.assertIn("16:00", v03)
        self.assertIn("EV-0003", v03)
        v15 = self.fired("INC-V15")["RULE-B"]
        self.assertIn("EV-0015", v15)
        self.assertIn("9.41", v15)          # latest reading, before isolation


if __name__ == "__main__":
    unittest.main()
