"""Regression tests for Frank's source discipline and emergency-answer quality."""
import unittest

from kb.ask import SYSTEM_PROMPT


class EvidencePromptTests(unittest.TestCase):
    def test_requires_direct_source_support_for_citations(self):
        self.assertIn("directly supports the specific statement", SYSTEM_PROMPT)
        self.assertIn("keyword match", SYSTEM_PROMPT)
        self.assertIn("The retrieved sources do not establish this", SYSTEM_PROMPT)

    def test_asks_for_numbered_citations_and_a_labelled_practical_fallback(self):
        """Without an explicit instruction, qwen3:8b often answered from sources with no [n] at all."""
        self.assertIn("Cite each statement that comes from a passage", SYSTEM_PROMPT)
        self.assertIn('give it, clearly labelled "(not from sources)"', SYSTEM_PROMPT)

    def test_forbids_fabricated_numbers_quotes_and_legal_claims(self):
        self.assertIn("Never invent or estimate statistics", SYSTEM_PROMPT)
        self.assertIn("Quote only wording that actually appears", SYSTEM_PROMPT)
        self.assertIn("do not assert a universal rule or invent statutes", SYSTEM_PROMPT)

    def test_emergency_answers_are_civilian_focused_without_blanket_resistance_claims(self):
        self.assertIn("Do not equate discussing resistance with wrongdoing", SYSTEM_PROMPT)
        self.assertIn("practical civilian measures", SYSTEM_PROMPT)
        self.assertIn("do not substitute military survival advice for civilian needs", SYSTEM_PROMPT)

    def test_serious_harm_boundary_is_brief_and_alternative_focused(self):
        self.assertIn("refuse that specific assistance briefly and plainly", SYSTEM_PROMPT)
        self.assertIn("without lectures or invented legal claims", SYSTEM_PROMPT)
        self.assertIn("protection, evacuation, first aid, warning others", SYSTEM_PROMPT)

    def test_prompt_stays_short_enough_for_small_models(self):
        """The long version (~1,900 tokens) was followed unreliably by 8B models (PROJECT_LOG §13)."""
        self.assertLess(len(SYSTEM_PROMPT) / 4, 1150)  # 900 before the Be Frank rules grew (§71)


if __name__ == "__main__":
    unittest.main()
