"""Hand-kept tool lists: looked in online, only for their own topics, judged like every other page."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import research, toollists
from test_research import FakeWeb

LIST = """# Awesome
## Contents
- [Calendar](https://example.org/x)
## Calendar & Contacts
- [Davis](https://github.com/tchapi/davis) - Admin for a calendar server. ([Demo](https://demo.example)) `MIT` `Docker`
- [Radi](https://radi.example) - Calendar and contact server. ([Source Code](https://github.com/Kozea/Radi.git)) `GPL`
## Recipes
* [Mealie](https://mealie.example/) ![star](https://img.example/s) - Recipe manager. ([Source Code](https://github.com/m/mealie))
"""
README = ("# Davis\n[![badge](https://b.example/x.svg)](https://ci.example)\n<p align=\"center\"><img src=\"x.png\"></p>\n"
          "A calendar server you run yourself. See [the docs](https://d.example).\n## Install\n```\n# start it\ndocker compose up\n```\n" + "More about the calendar. " * 20)
RAW = f"https://{toollists.HOST}/"


class ToolListTests(unittest.TestCase):
    def test_a_list_is_only_for_its_own_topics(self):
        for q, name in (("What can I run on my server instead of Google Calendar?", "Self Hosted"), ("How do I flash an ESP32?", "ESP"),
                        ("What tool scans my network for open ports?", "Pentest"), ("Which tools detect intrusion on a home network?", "Blue Team")):
            self.assertIn(name, [x["name"] for x in toollists.about(q)], q)
        for q in ("How do I bleed my brakes?", "How do I treat a tick bite?", "My dryer runs but doesn't heat", "What is the capital of Spain?",
                  "How do I can beans?", "How do I make bread without yeast?"):
            self.assertEqual(toollists.about(q), [], q)

    def test_entries(self):
        got = toollists.entries(LIST)
        self.assertEqual([(e["name"], e["section"], e["repo"]) for e in got], [
            ("Davis", "Calendar & Contacts", "tchapi/davis"), ("Radi", "Calendar & Contacts", "Kozea/Radi"), ("Mealie", "Recipes", "m/mealie")])
        self.assertEqual(got[0]["about"], "Admin for a calendar server.")

    def test_a_page_keeps_its_commands_and_loses_its_badges(self):
        secs = dict(toollists.sections(README))
        self.assertIn("# start it\ndocker compose up", secs["Install"])
        self.assertNotIn("badge", str(secs))
        self.assertIn("See the docs.", secs["Davis"])

    def look(self, question, pages, helps="true"):
        with tempfile.TemporaryDirectory() as tmp, patch.object(research, "_dir", lambda: Path(tmp)), \
                patch.object(research.time, "sleep", lambda s: None), \
                patch.object(research, "sites", lambda: [s for s in research.SITES if s["kind"] == "lists"]):
            research.add(question)
            web, kept, prompts = FakeWeb(pages), [], []

            def ask(prompt):
                prompts.append(prompt)
                return '{"searches": ["calendar"]}' if "search phrases" in prompt else '{"helps": %s, "reason": "r"}' % helps
            research.run(log=lambda *_: None, opener=web, ask=ask, save=lambda page, q, text: kept.append(page))
            return web.requested, kept, prompts

    def test_the_night_look_up_uses_them_and_the_model_still_judges(self):
        pages = {RAW + "awesome-selfhosted": LIST, RAW + "tchapi/davis": README}
        asked, kept, prompts = self.look("What can I run on my server instead of Google Calendar?", pages)
        self.assertEqual([p["title"] for p in kept], ["Tools for Calendar & Contacts (Self Hosted list)", "Davis"])
        self.assertNotIn("Mealie", kept[0]["text"])
        self.assertTrue(all(u.startswith(RAW) and "oogle" not in u for u in asked))  # the question stays here
        self.assertNotIn("a product", prompts[1])
        self.assertEqual(self.look("What can I run on my server instead of Google Calendar?", pages, "false")[1], [])

    def test_other_questions_never_reach_them(self):
        asked, kept, _ = self.look("How do I bleed my brakes?", {RAW: LIST})
        self.assertEqual((asked, kept), ([], []))


if __name__ == "__main__":
    unittest.main()
