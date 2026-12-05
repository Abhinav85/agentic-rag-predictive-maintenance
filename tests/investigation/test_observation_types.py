import unittest

from investigation.observations import Fact, IndependentReading, Observations


class ObservationTypeTests(unittest.TestCase):
    def test_scalars_are_lowercased(self):
        o = Observations(ok=True, abnormal_sound="Yes", leak=" SUSPECTED ", smoke="NO",
                         interlock_failed="Yes", machine_state="Isolated")
        self.assertEqual((o.abnormal_sound, o.leak, o.smoke, o.interlock_failed, o.machine_state),
                         ("yes", "suspected", "no", "yes", "isolated"))

    def test_values_outside_the_allowed_set_become_unknown(self):
        # Review I4: "active" or "maybe" must not fail open by being silently ignored as a non-match.
        o = Observations(ok=True, abnormal_sound="loud", leak="active", smoke="maybe",
                         interlock_failed="tripped", machine_state="idle")
        self.assertEqual((o.abnormal_sound, o.leak, o.smoke, o.interlock_failed, o.machine_state),
                         ("unknown",) * 5)

    def test_non_string_scalars_become_unknown(self):
        o = Observations(ok=True, abnormal_sound=None, leak=1, smoke=float("nan"))
        self.assertEqual((o.abnormal_sound, o.leak, o.smoke), ("unknown",) * 3)

    def test_ok_is_true_only_for_a_real_true(self):
        for value in ("false", "true", 1, None, "yes"):
            self.assertIs(Observations(ok=value).ok, False, value)
        self.assertIs(Observations(ok=True).ok, True)

    def test_defaults(self):
        o = Observations(ok=True)
        self.assertEqual(o.interlock_failed, "unknown")
        self.assertEqual(o.independent_readings, [])

    def test_independent_reading_holds_a_quoted_number(self):
        r = IndependentReading(sensor="vibration_mm_s", value=9.4, quote="handheld reads 9.4 mm/s",
                               source_id="N-010")
        o = Observations(ok=True, independent_readings=[r], physical_signs=[Fact("rattle", "rattle", "OPERATOR")])
        self.assertEqual(o.independent_readings[0].value, 9.4)

    def test_independent_reading_sensor_aliases_map_to_pack_sensor_names(self):
        self.assertEqual(IndependentReading("Vibration", 9.4, "q", "N-1").sensor, "vibration_mm_s")
        self.assertEqual(IndependentReading("temperature", 250, "q", "N-1").sensor, "temperature_c")
        self.assertEqual(IndependentReading("pressure", 1.1, "q", "N-1").sensor, "pressure_bar")
        self.assertEqual(IndependentReading("temperature_c", "250", "q", "N-1").value, 250.0)


if __name__ == "__main__":
    unittest.main()
