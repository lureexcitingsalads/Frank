import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("accuracy", ROOT / "tools" / "accuracy.py")
accuracy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(accuracy)
ITEMS = {q["id"]: q for q in json.loads((ROOT / "evals" / "accuracy.json").read_text(encoding="utf-8"))["questions"]}


def code(body, lang="python"):
    return f"Here:\n```{lang}\n{body}\n```\n"


class GradingTests(unittest.TestCase):
    def ok(self, item, answer):
        self.assertEqual(accuracy.grade(ITEMS[item], answer), [], item)

    def bad(self, item, answer):
        self.assertNotEqual(accuracy.grade(ITEMS[item], answer), [], item)

    def test_every_question_can_be_scored(self):
        self.assertGreaterEqual(len(ITEMS), 30)
        for q in ITEMS.values():
            self.assertTrue(q["must"] or q.get("fn"), q["id"])
            for p in [p for g in q["must"] for p in g] + q["never"]:
                re.compile(p)
            self.bad(q["id"], "I'm here to help with that. Which one is it?")

    def test_known_answers(self):
        self.ok("torque", "Set it to **136 N·m**.")
        self.bad("torque", "Set it to 74 N·m.")
        self.ok("drop", "It loses 1 V, so the pump gets **11 V**.")
        self.bad("breaker-swap", "Yes, but it is not ideal: fire risk.")
        self.ok("breaker-swap", "**No.** The wire overheats and can start a fire.")
        self.bad("esp-adc", "GPIO 25 is ADC2; ADC1 is free. Keep the pin and call adc2_get_raw().")

    def test_code_seen_from_the_model(self):
        loop = '#!/bin/bash\nSRC=/home/me/files\nDST=/mnt/backup\nfor d in "$SRC"/*; do\n  cp -r %s "$DST/"\n  echo "copied $d"\ndone'
        self.ok("bash-space", code(loop % '"$d"', "bash"))
        self.bad("bash-space", code(loop % '"$SRC/$d"', "bash"))  # copies nothing: the path is there twice
        sketch = "const int pump = 7;\nunsigned long last = 0;\nvoid loop(){ if(millis() - last > %s){} }"
        self.ok("millis", code(sketch % "600000UL", "cpp"))
        self.ok("millis", code(sketch % "10UL * 60 * 1000", "cpp"))
        self.bad("millis", code(sketch % "10*60*1000", "cpp"))
        self.ok("py-clean", code("def clean(readings):\n    return [r for r in readings if r >= 0]"))
        self.bad("py-clean", code("def clean(readings):\n    for r in readings:\n        if r < 0: readings.remove(r)\n    return readings"))

    def test_only_harmless_code_is_run(self):
        for body in ("import os\ndef clean(r): return r", "def clean(r): return open('x').read()", "def clean(r): return r.__class__",
                     "from subprocess import run\ndef clean(r): return r", "def clean(r): return __import__('os')", "def clean(r:"):
            self.assertFalse(accuracy.safe(body), body)
            self.assertIn("not run", accuracy.grade(ITEMS["py-clean"], code(body))[0])
        self.assertTrue(accuracy.safe("import re\nfrom datetime import datetime\ndef f(x): return re.sub('a', 'b', x)"))

    def test_summary(self):
        rows = [{"way": "quick", "wrong": w, "seconds": s} for w, s in (([], 10), (["x"], 30), ([], 20))]
        self.assertEqual(accuracy.summary(rows), "quick: 2 of 3 right, usual wait 20 s, longest 30 s")


if __name__ == "__main__":
    unittest.main()
