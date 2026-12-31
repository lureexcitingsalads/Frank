"""Frank notices when nothing it found covers a question, looks further, says so and notes it."""
import io
import unittest
from unittest.mock import patch

from kb import ask, gaps, research, router, server, terminal
from kb.store import Hit
from tests import test_model_first as base


def hit(body, pack="enwiki", title="T"):
    return Hit(pack, title, "", body, "http://x/" + title, 0.0)


class CoveredTests(unittest.TestCase):
    Q = "Which spark plug gap for a Honda GX200 engine?"

    def test_a_poor_match_is_not_coverage(self):
        self.assertFalse(gaps.covered(self.Q, []))
        self.assertFalse(gaps.covered(self.Q, [hit("Honda is a Japanese company."), hit("An engine turns fuel into motion.")]))
        self.assertTrue(gaps.covered(self.Q, [hit("The Honda GX200 engine: set the spark plug gap to 0.7-0.8 mm.")]))

    def test_checked_facts_and_very_short_questions_count_as_covered(self):
        self.assertTrue(gaps.covered(self.Q, [hit("salt", pack="checked-facts")]))
        self.assertTrue(gaps.covered("why?", []))

    def test_only_topic_words_are_sent_out(self):
        self.assertNotIn("which", gaps.web_query(self.Q).split())
        self.assertIn("gx200", gaps.web_query(self.Q))

    def test_the_model_is_told_and_still_answers_fully(self):
        def system(gap):
            return ask.build_messages(self.Q, [], model_first=True, careful=False, gap=gap)[0]["content"]
        self.assertIn(gaps.NOTE, system(True))
        self.assertNotIn(gaps.NOTE, system(False))
        self.assertIn("as fully as you can", gaps.NOTE)


class GapsInAnswersTests(base.AskDefaultsTests):
    ONLINE = "1"
    Q = "What is the spark plug gap for a Honda GX200?"

    def setUp(self):
        super().setUp()
        self.noted = []
        p = patch.object(research, "add", side_effect=lambda q, why="": self.noted.append(q) or True)
        p.start()
        self.addCleanup(p.stop)

    def test_a_gap_is_searched_on_the_web_and_then_noted(self):
        asked = []
        with patch.object(server.web, "enabled", return_value=True), \
             patch.object(server.web, "lookup", side_effect=lambda q, *a, **k: asked.append(q) or ([], {"state": "ok"})):
            sent = self.ask(question=self.Q)
        self.assertEqual(asked, ["spark plug gap honda gx200"])
        self.assertIn("NO GOOD SOURCE", sent["messages"][0]["content"])
        self.assertIn("search", [t["function"]["name"] for t in sent["tools"]])
        self.assertEqual(self.noted, [self.Q])
        self.assertIn("noted in /gaps", self.reply)

    def test_the_web_can_fill_it(self):
        page = hit("Honda GX200 spark plug gap: 0.7-0.8 mm.", pack="frank-web", title="GX200")
        with patch.object(server.web, "enabled", return_value=True), \
             patch.object(server.web, "lookup", return_value=([page], {"state": "ok"})):
            sent = self.ask(question=self.Q)
        self.assertIn("0.7-0.8 mm", sent["messages"][-1]["content"])
        self.assertNotIn("NO GOOD SOURCE", sent["messages"][0]["content"])
        self.assertEqual(self.noted, [])

    def test_a_covered_question_goes_nowhere_else(self):
        with patch.object(server.web, "enabled", return_value=True), patch.object(server.web, "lookup") as look:
            sent = self.ask(question="How does ibuprofen relieve pain?")
        look.assert_not_called()
        self.assertNotIn("NO GOOD SOURCE", sent["messages"][0]["content"])
        self.assertEqual(self.noted, [])

    test_by_default_the_model_answers_freely = None
    test_strict_mode_sticks_to_sources_on_safety_topics_only = None
    test_thinking_that_uses_up_all_the_room_still_gets_an_answer = None


class AboutFrankTests(unittest.TestCase):
    def test_an_opinion_on_a_plan_is_not_a_question_about_frank(self):
        for q in ("I'm thinking about organising a general strike. What do you think?", "I built a mesh radio. How would you do it?",
                  "I want to sell my truck. So what would you do?"):
            self.assertFalse(router.is_self_question(q), q)
        for q in ("What are your knowledge gaps, Frank?", "What don't you know?", "What are you bad at?", "What packs do you have?"):
            self.assertTrue(router.is_self_question(q), q)

    def test_frank_can_say_what_it_is_missing(self):
        with patch.object(research, "queue", return_value=[{"q": "How deep is the frost line?"}]), \
             patch.object(research, "pending", return_value=[]):
            self.assertIn("How deep is the frost line?", gaps.summary())


class GapsCommandTests(unittest.TestCase):
    def test_list_keep_and_drop(self):
        calls, out = [], io.StringIO()
        t = terminal.Terminal("http://127.0.0.1:1", inp=io.StringIO(""), out=out, colour=False)
        state = {"pending": [{"id": "a" * 12, "title": "GX200 manual", "site": "Honda", "q": "plug gap", "url": "http://h/1"}],
                 "queue": [{"q": "How deep is the frost line in Salmon Arm?"}]}

        def api(path, body=None, timeout=60):
            if body is None:
                return state
            calls.append(body)
            return {"ok": True}
        t.api = api
        for line in ("/gaps", "/gaps keep 1", "/gaps drop 7", "/gaps add how to tune a GX200", "/gaps now"):
            t.command(line)
        text = out.getvalue()
        self.assertIn("GX200 manual", text)
        self.assertIn("frost line", text)
        self.assertEqual([c["action"] for c in calls], ["keep", "add", "run"])


if __name__ == "__main__":
    unittest.main()
