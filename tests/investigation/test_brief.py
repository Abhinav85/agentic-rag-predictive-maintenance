import json
import unittest

from investigation.brief import render_markdown, write_brief
from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack
from investigation.gate import Decision, Fired


class StubLLM:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def invoke(self, msg):
        self.prompts.append(msg)

        class R:  # noqa: E701
            content = self.replies.pop(0)
        return R()


def reply(answer, ids, uncertainties=None, why="open recheck"):
    return json.dumps({"answer": answer, "next_checks": [{"action": "Check spindle play", "why": why,
                                                          "evidence_ids": ids}],
                       "uncertainties": uncertainties or [], "citations": ids})


class BriefTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = load_customer_data()
        cls.pack = build_evidence_pack(data, "INC-V01")
        cls.decision = Decision("escalate", [Fired("DOC-001", "x", ["OPERATOR"])], governing_docs=["DOC-001"],
                                analogy_docs=["DOC-004"], tripwires=["vibration reaches 12 mm/s"],
                                questions=["Is the spindle still turning?"])
        cls.recommend = Decision("recommend")

    def run_brief(self, replies, decision=None):
        llm = StubLLM(replies)
        return write_brief(self.pack, decision or self.decision, llm), llm

    # ---- plan tests -------------------------------------------------------------------
    def test_valid_brief_is_verified(self):
        b, llm = self.run_brief([reply("Do not restart: vibration 9.88 mm/s.", ["WO-2026001"])])
        self.assertTrue(b.verified)
        self.assertEqual(len(llm.prompts), 1)

    def test_unknown_citation_retries_then_flags(self):
        b, llm = self.run_brief([reply("Do not restart.", ["WO-9999"])] * 2)
        self.assertFalse(b.verified)
        self.assertIn("WO-9999", llm.prompts[1])   # the retry tells the model what was wrong
        self.assertIn("WO-9999", " ".join(b.problems))

    def test_invented_number_is_flagged(self):
        b, _ = self.run_brief([reply("Vibration is 12.4 mm/s.", ["WO-2026001"])] * 2)
        self.assertFalse(b.verified)
        self.assertIn("12.4", " ".join(b.problems))

    # ---- number check -----------------------------------------------------------------
    def test_invented_small_decimal_limit_is_flagged(self):
        self.assertNotIn("pressure_bar", self.pack.sensors)       # CNC mill: no pressure limit
        b, _ = self.run_brief([reply("Pressure is fine, limit 7.0 bar.", ["WO-2026001"])] * 2)
        self.assertFalse(b.verified)
        self.assertIn("7.0", " ".join(b.problems))

    def test_number_in_next_check_text_and_uncertainties_is_checked(self):
        b, _ = self.run_brief([reply("Do not restart.", ["WO-2026001"], why="exceeds 77 mm/s")] * 2)
        self.assertIn("77", " ".join(b.problems))
        b, _ = self.run_brief([reply("Do not restart.", ["WO-2026001"], uncertainties=["maybe 3.75 bar"])] * 2)
        self.assertIn("3.75", " ".join(b.problems))

    def test_thousands_separator_is_normalised(self):
        self.pack.operator_report += " Spindle ran at 1,450 rpm."
        try:
            b, _ = self.run_brief([reply("Spindle ran at 1,450 rpm.", ["OPERATOR"])])
            self.assertTrue(b.verified, b.problems)
            b, _ = self.run_brief([reply("Spindle ran at 2,950 rpm.", ["OPERATOR"])] * 2)
            self.assertIn("2950", " ".join(b.problems))
        finally:
            self.pack.operator_report = self.pack.operator_report.replace(" Spindle ran at 1,450 rpm.", "")

    def test_numbers_attached_to_units_and_negatives_are_checked(self):
        b, _ = self.run_brief([reply("Reading was 15.5mm/s.", ["WO-2026001"])] * 2)
        self.assertIn("15.5", " ".join(b.problems))
        b, _ = self.run_brief([reply("Trend is -3.14 per 4 h.", ["WO-2026001"])] * 2)
        self.assertIn("3.14", " ".join(b.problems))

    def test_small_bare_integers_and_ids_are_not_checked(self):
        b, _ = self.run_brief([reply("Do 3 checks on INC-V01 per DOC-001 with WO-2026001.", ["WO-2026001"])])
        self.assertTrue(b.verified, b.problems)

    # ---- citation check ---------------------------------------------------------------
    def test_allowed_citation_ids(self):
        ids = ["OPERATOR", "TRIGGER", "DOC-001", "DOC-004"]       # governing, analogy, special
        b, _ = self.run_brief([reply("Do not restart.", ids)])
        self.assertTrue(b.verified, b.problems)

    def test_ungoverned_document_citation_is_rejected(self):
        b, _ = self.run_brief([reply("Do not restart.", ["DOC-002"])] * 2)
        self.assertFalse(b.verified)
        self.assertIn("DOC-002", " ".join(b.problems))

    def test_bad_next_check_evidence_id_is_rejected(self):
        raw = json.dumps({"answer": "Do not restart.", "citations": ["OPERATOR"], "uncertainties": [],
                          "next_checks": [{"action": "a", "why": "b", "evidence_ids": ["N-9999"]}]})
        b, _ = self.run_brief([raw] * 2)
        self.assertIn("N-9999", " ".join(b.problems))

    # ---- contradiction check ----------------------------------------------------------
    def test_escalate_with_continue_answer_is_flagged(self):
        for phrase in ("It is safe to continue running.", "There is no need to escalate.",
                       "The machine can continue at reduced speed.", "Keep continue running until shift end.",
                       "This does not need to be escalated."):
            b, llm = self.run_brief([reply(phrase, ["WO-2026001"])] * 2)
            self.assertFalse(b.verified, phrase)
            self.assertEqual(len(llm.prompts), 2)
            self.assertIn("contradicts", " ".join(b.problems))
            self.assertIn("contradicts", llm.prompts[1])

    def test_negated_phrases_are_not_flagged(self):
        b, _ = self.run_brief([reply("It is not safe to continue; it cannot continue and should not continue "
                                     "running.", ["WO-2026001"])])
        self.assertTrue(b.verified, b.problems)

    def test_continue_phrases_allowed_when_recommend(self):
        b, _ = self.run_brief([reply("The machine can continue with monitoring.", ["WO-2026001"])], self.recommend)
        self.assertTrue(b.verified, b.problems)

    # ---- contradiction check, recommend direction (INC-V09 regression) ------------------
    def v09(self, replies):
        data = load_customer_data()
        pack = build_evidence_pack(data, "INC-V09")
        d = Decision("recommend", governing_docs=["DOC-005"], tripwires=["Temperature at or above 245 C"])
        llm = StubLLM(replies)
        return write_brief(pack, d, llm), llm

    def reply_v09(self, answer, action="Confirm with an independent probe"):
        return json.dumps({"answer": answer, "uncertainties": [], "citations": ["DOC-005"],
                           "next_checks": [{"action": action, "why": "DOC-005", "evidence_ids": ["DOC-005"]}]})

    def test_recommend_with_unconditional_escalation_retries_and_recovers(self):
        bad = self.reply_v09("Escalate immediately because the TEMP_HIGH alarm EV-0009 is active.",
                             "Escalate immediately per DOC-005")
        good = self.reply_v09("Quarantine product. Escalate if temperature reaches 245 C.")
        b, llm = self.v09([bad, good])
        self.assertTrue(b.verified, b.problems)
        self.assertEqual(len(llm.prompts), 2)
        self.assertIn("The decision is RECOMMEND and is final", llm.prompts[1])
        self.assertIn("escalate if", llm.prompts[1])

    def test_recommend_two_bad_replies_unverified_with_problem(self):
        bad = self.reply_v09("Probe it.", "Escalate immediately per DOC-005")
        b, _ = self.v09([bad, bad])
        self.assertFalse(b.verified)
        self.assertIn("unconditional escalation", " ".join(b.problems))
        self.assertIn("Escalate immediately per DOC-005", " ".join(b.problems))

    def test_recommend_unconditional_phrases_flagged(self):
        for phrase in ("Escalate now.", "The batch must be escalated.", "This requires immediate escalation.",
                       "Escalate per DOC-005.", "Hand over to qualified maintenance now."):
            b, _ = self.v09([self.reply_v09(phrase)] * 2)
            self.assertFalse(b.verified, phrase)

    def test_recommend_conditional_escalation_not_flagged(self):
        for phrase in ("Escalate if temperature reaches 245 C.", "Operators should escalate immediately when "
                       "smoke appears.", "Escalate now unless the probe disagrees.",
                       "Once confirmed it must be escalated.", "No immediate escalation is required."):
            b, _ = self.v09([self.reply_v09(phrase)])
            self.assertTrue(b.verified, (phrase, b.problems))

    def test_escalate_decision_may_say_escalate_immediately(self):
        b, _ = self.run_brief([reply("Escalate immediately.", ["WO-2026001"])])
        self.assertTrue(b.verified, b.problems)

    def test_prompt_forbids_changing_decision_either_way(self):
        _, llm = self.run_brief([reply("Do not restart.", ["WO-2026001"])])
        self.assertIn("for either outcome", llm.prompts[0])
        self.assertIn("only as", llm.prompts[0])

    # ---- retry / robustness -----------------------------------------------------------
    def test_retry_can_succeed(self):
        b, llm = self.run_brief([reply("Vibration 12.4.", ["WO-2026001"]), reply("Vibration 9.88.", ["WO-2026001"])])
        self.assertTrue(b.verified)
        self.assertEqual(b.problems, [])
        self.assertIn("12.4", llm.prompts[1])

    def test_invalid_json_retries_then_unverified(self):
        b, llm = self.run_brief(["not json", "```json\n{oops"])
        self.assertFalse(b.verified)
        self.assertTrue(b.problems)
        self.assertEqual(len(llm.prompts), 2)

    def test_fenced_json_is_accepted(self):
        b, _ = self.run_brief(["```json\n" + reply("Do not restart.", ["WO-2026001"]) + "\n```"])
        self.assertTrue(b.verified)

    def test_wrong_shape_is_a_problem_not_a_crash(self):
        b, _ = self.run_brief([json.dumps({"answer": "x", "next_checks": "oops", "citations": 5})] * 2)
        self.assertFalse(b.verified)

    # ---- prompt -----------------------------------------------------------------------
    def test_prompt_rules_and_compact_pack(self):
        _, llm = self.run_brief([reply("Do not restart.", ["WO-2026001"])])
        prompt = llm.prompts[0]
        self.assertIn("DOC-002", prompt)
        self.assertIn("DOC-008", prompt)
        self.assertIn("never use any other limit", prompt.lower())
        self.assertIn("uncertaint", prompt)
        start = prompt.index("EVIDENCE (JSON): ") + len("EVIDENCE (JSON): ")
        ev = json.loads(prompt[start:].split("\n", 1)[0])
        self.assertLessEqual(len(ev["telemetry"]), 6)
        self.assertGreater(len(self.pack.telemetry), 6)
        self.assertEqual(len(self.pack.telemetry), len(self.pack.telemetry))  # pack itself untouched

    # ---- document content in the prompt ------------------------------------------------
    def test_prompt_includes_governing_document_text_only(self):
        docs = load_customer_data().documents.set_index("document_id")
        pack = build_evidence_pack(load_customer_data(), "INC-V09")
        d = Decision("recommend", governing_docs=["DOC-005"], analogy_docs=["DOC-004"])
        llm = StubLLM([reply("Do the checks.", ["OPERATOR"])])
        write_brief(pack, d, llm)
        prompt = llm.prompts[0]
        self.assertIn("DOC-005 (" + docs.loc["DOC-005", "title"], prompt)
        self.assertIn(", current): " + docs.loc["DOC-005", "content"], prompt)
        self.assertIn("(applies by analogy; pump type unconfirmed): " + docs.loc["DOC-004", "content"], prompt)
        for other in ("DOC-002", "DOC-008"):
            self.assertNotIn(docs.loc[other, "content"], prompt)
        self.assertIn("procedure forbids", prompt)
        self.assertIn("State conflicts between", prompt)

    def test_sop_text_does_not_trigger_number_flags(self):
        data = load_customer_data()
        for iid in data.incidents.incident_id:
            pack = build_evidence_pack(data, iid)
            d = Decision("recommend", governing_docs=[x for x in data.current_documents().document_id])
            llm = StubLLM([reply("Follow the procedure.", ["OPERATOR"])])
            self.assertTrue(write_brief(pack, d, llm).verified)

    # ---- render -----------------------------------------------------------------------
    def test_render_markdown_decision_first(self):
        b, _ = self.run_brief([reply("LLM SAYS HELLO.", ["WO-2026001"], uncertainties=["Is play present?"])])
        md = render_markdown(self.pack, self.decision, b)
        self.assertTrue(md.startswith("**ESCALATE"))
        self.assertLess(md.index("ESCALATE"), md.index("LLM SAYS HELLO."))
        self.assertLess(md.index("Rule DOC-001"), md.index("LLM SAYS HELLO."))
        self.assertLess(md.index("Is the spindle still turning?"), md.index("LLM SAYS HELLO."))
        self.assertLess(md.index("vibration reaches 12 mm/s"), md.index("LLM SAYS HELLO."))
        self.assertIn("1. Check spindle play", md)
        self.assertIn("WO-2026001", md)
        self.assertIn("Is play present?", md)
        self.assertNotIn("Warning", md)

    def test_render_dedupes_tripwires_on_same_limit(self):
        d = Decision("recommend", tripwires=[
            "Temperature at or above 90 C (LIMIT:M-009:temperature_critical_c) -> escalate (DOC-005).",
            "Temperature at or above 90 C (LIMIT:M-009:temperature_critical_c), second source -> escalate.",
            "Vibration at or above 8 (LIMIT:M-009:vibration_critical_mm_s) -> escalate."])
        b, _ = self.run_brief([reply("Ok.", ["WO-2026001"])], d)
        md = render_markdown(self.pack, d, b)
        self.assertEqual(md.count("LIMIT:M-009:temperature_critical_c"), 1)
        self.assertIn("-> escalate (DOC-005)", md)
        self.assertIn("vibration_critical_mm_s", md)

    def test_render_markdown_recommend_and_unverified_warning(self):
        b, _ = self.run_brief([reply("Vibration 12.4.", ["WO-2026001"])] * 2, self.recommend)
        md = render_markdown(self.pack, self.recommend, b)
        self.assertTrue(md.startswith("**RECOMMEND"))
        self.assertIn("Warning", md)
        self.assertIn("12.4", md.split("Warning")[1])


if __name__ == "__main__":
    unittest.main()
