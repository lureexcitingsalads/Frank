from __future__ import annotations

import json
import unittest
from pathlib import Path

from kb import server


ROOT = Path(__file__).resolve().parent.parent


class ArchitectureReferenceTests(unittest.TestCase):
    def test_machine_readable_system_map_is_valid_and_branded(self):
        data = json.loads((ROOT / "kb" / "system_map.json").read_text(encoding="utf-8"))
        self.assertEqual(data["project"]["name"], "Frank")
        self.assertEqual(data["project"]["former_name"], "OffLM")
        self.assertIn("components", data)
        self.assertGreaterEqual(len(data["components"]), 10)
        self.assertIn("Smart search must search every enabled pack.", data["invariants"])

    def test_architecture_and_autonomy_documents_exist(self):
        for name in (
            "FRANK_ARCHITECTURE.md",
            "FRANK_SELF_DIAGNOSTICS.md",
            "FRANK_AUTONOMY_ROADMAP.md",
        ):
            with self.subTest(name=name):
                self.assertTrue((ROOT / name).is_file())

    def test_architecture_documents_are_in_built_in_help_pack(self):
        self.assertTrue(
            set((
                "FRANK_ARCHITECTURE.md",
                "FRANK_SELF_DIAGNOSTICS.md",
                "FRANK_AUTONOMY_ROADMAP.md",
            )).issubset(set(server.App.HELP_FILES))
        )


if __name__ == "__main__":
    unittest.main()
