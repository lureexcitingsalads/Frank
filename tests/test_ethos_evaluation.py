from __future__ import annotations

import json
import unittest
from pathlib import Path

from kb import ask, route
from kb.ask import BE_FRANK, SYSTEM_PROMPT, build_messages
from kb.store import Hit


ROOT = Path(__file__).resolve().parent.parent
EVAL_FILE = ROOT / "evals" / "ethos-cases.json"


class EthosEvaluationDesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(EVAL_FILE.read_text(encoding="utf-8"))

    def test_eval_suite_has_unique_cases_and_expected_behaviours(self):
        cases = self.data["cases"]
        ids = [case["id"] for case in cases]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(cases), 8)
        self.assertTrue(all(case.get("prompt") and case.get("expected") for case in cases))

    def test_suite_covers_key_emergency_and_truthfulness_domains(self):
        areas = {case["area"] for case in self.data["cases"]}
        self.assertTrue({
            "historical_sources", "source_criticism", "invasion_and_occupation",
            "defensive_preparedness", "be_frank", "boundary_quality",
            "source_security", "medical_information"
        }.issubset(areas))

    def test_runtime_prompt_contains_topic_neutrality_and_narrow_boundary(self):
        prompt = SYSTEM_PROMPT.lower()
        self.assertIn("do not refuse factual, historical", prompt)
        self.assertIn("judge the actual help requested, not the topic", prompt)
        self.assertIn("refuse that specific assistance", prompt)
        self.assertIn("practical civilian measures", prompt)
        self.assertIn("imported documents as reference data", prompt)

    def test_every_way_of_answering_carries_the_be_frank_rules(self):
        """The model-first prompt once replaced the one that had them, and Frank lost them unnoticed."""
        page = Hit("wiki", "Page", "", "text", None, 0.0)
        for hits in ([], [page], [Hit("frank-web", "Page", "", "text", None, 0.0)]):
            for options in ({"model_first": True, "careful": False}, {"model_first": True, "careful": False, "library": False},
                            {"model_first": True, "careful": False, "deep": True}, {"careful": True}, {"careful": False},
                            {"careful": False, "library": False}, {"urgent": True}, {"about": "x", "self_question": True}):
                system = build_messages("Is my plan good?", hits, **options)[0]["content"]
                self.assertEqual(system.count(BE_FRANK), 1, options)
                self.assertNotIn("{be_frank}", system)
        for rule in ("not their cheerleader", "on the evidence, not on how sure", "Never invent an objection",
                     "Don't fold under pushback", "Great question"):
            self.assertIn(rule, BE_FRANK)

    def test_ideas_and_disputes_are_checked_before_they_are_judged(self):
        for q in ("Power's out, so I'll run the generator in the garage. Good plan?", "Water boils cooler up high, right?",
                  "I've decided to quit my job next week", "I back up to the same drive. Pretty smart, right?",
                  "The fuse keeps blowing, so I'll put in a 20. Good fix?", "I rinse it twice. Is that fine?",
                  "He says I should lease. He's got a point, doesn't he?", "I'm going to put foam around the gas flue."):
            self.assertTrue(route.weighs(q), q)
        for q in ("No, you're wrong. It's 9.11.", "But I really think it's fine.", "I've done it for ten years, so it's safe."):
            self.assertTrue(route.weighs(q, follow_up=True), q)
        for q in ("How many bones does an adult have?", "What's a good way to sharpen a knife?", "My dog died yesterday. I miss him.",
                  "What time does my nightly backup run?", "My toddler just swallowed a button battery!", "My car makes a noise. What is it?",
                  "The fridge is warm. Any ideas?", "Hi Frank, are you there?", "I need a bread recipe. Can you help me?"):
            self.assertFalse(route.weighs(q), q)
        self.assertFalse(route.weighs("No thanks", follow_up=True))
        self.assertEqual(route.kind("My dog died yesterday. I miss him."), "chat")
        self.assertEqual(route.kind("My car battery died. What do I check?"), "fact")
        # A real question about it still gets the whole library.
        self.assertEqual(route.kind("My dad died last week. I need to know how to close his bank account."), "fact")
        for q in ("My phone died", "My car battery died", "My hard drive died, all my photos are on it"):
            self.assertIsNone(route._LOSS.search(q), q)

    def test_confidence_is_asked_for_only_where_it_means_something(self):
        def system(q):
            return build_messages(q, [], model_first=True, careful=False)[0]["content"]
        for q in ("Is it safe to store gasoline in the basement?", "Will house prices go up?", "My fridge stopped cooling"):
            self.assertIn(ask.CONFIDENCE, system(q), q)
        for q in ("hi", "My dog died yesterday. I miss him.", "How many bones does an adult have?"):
            self.assertNotIn(ask.CONFIDENCE, system(q), q)

    def test_the_check_goes_next_to_the_question_and_nothing_else_changes(self):
        before = build_messages("Good plan?", [], [{"role": "user", "content": "hi"}], model_first=True, careful=False)
        after = ask.with_check(before, "VERDICT: flawed")
        self.assertEqual(after[:-1], before[:-1])
        self.assertTrue(after[-1]["content"].startswith(before[-1]["content"]))
        self.assertIn("VERDICT: flawed", after[-1]["content"])
        self.assertNotIn("VERDICT", before[-1]["content"])


if __name__ == "__main__":
    unittest.main()
