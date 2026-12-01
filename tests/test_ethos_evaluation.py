from __future__ import annotations

import json
import unittest
from pathlib import Path

from kb.ask import SYSTEM_PROMPT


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


if __name__ == "__main__":
    unittest.main()
