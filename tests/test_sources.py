"""Passages have to answer the question, answers are compared with them, and the pages that helped are kept."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import facts, research, route, server, sources, web
from tests import test_model_first as base
from tests.test_gaps import hit


class FittingTests(unittest.TestCase):
    HITS = [hit("garage doors", title="A"), hit("carbon monoxide", title="B")]

    def fit(self, reply):
        with patch.object(sources, "_ask", return_value=reply):
            return sources.fitting("Generator in the garage?", self.HITS, "m", "u")

    def test_only_the_passages_that_help(self):
        helps, search = self.fit({"help": [2, 7], "search": "generator carbon monoxide"})
        self.assertEqual([h.title for h in helps], ["B"])
        self.assertEqual(search, "generator carbon monoxide")
        self.assertEqual(self.fit({"help": []})[0], [])

    def test_no_usable_reply_changes_nothing(self):
        for reply in ({}, {"help": "all"}, {"help": None}):
            self.assertIsNone(self.fit(reply)[0])


class CheckTests(unittest.TestCase):
    ANSWER = "Tighten the bolt to 80 Nm and wait 10 minutes."

    def check(self, reply, really=True):
        with patch.object(sources, "_ask", side_effect=[reply, *[{"contradict": really}] * 3]):
            return sources.check("q", self.ANSWER, [hit("65 Nm")], "m", "u")

    def test_a_conflict_is_asked_about_twice_and_must_be_in_both_texts(self):
        one = lambda a, s: {"conflicts": [{"answer": a, "source": 1, "says": s}], "unsourced": []}
        self.assertEqual(self.check(one("80 Nm", "65 Nm"), really=False)["conflicts"], [])
        self.assertEqual(self.check(one("80 Nm", "80 Nm is not listed anywhere"))["conflicts"], [])
        self.assertEqual(self.check(one("never do this at home", "65 Nm"))["conflicts"][0]["answer"], self.ANSWER)
        self.assertEqual(self.check(one("never do this at home", "65 Nm"), really=False)["conflicts"], [])

    def test_figures_that_matter(self):
        for text in ("Torque it to 165-175 lb-ft", "about 30 psi", "give 200 mg", "heat to 180 °C", "80 Nm"):
            self.assertTrue(sources.risky_figures(text), text)
        for text in ("It takes 2 hours", "in 2013", "5 bars of soap", "a 27 mm socket"):
            self.assertFalse(sources.risky_figures(text), text)

    def test_conflicts_and_figures_without_a_source(self):
        found = self.check({"conflicts": [{"answer": "80 Nm", "source": 1, "says": "65 Nm"}], "unsourced": ["wait 10 minutes"]})
        text = " ".join(sources.lines(found))
        for bit in ("80 Nm", "65 Nm", "[1]", "10 minutes"):
            self.assertIn(bit, text)

    def test_made_up_findings_are_dropped(self):
        found = self.check({"conflicts": [{"answer": "x", "source": 9, "says": "y"}, {"answer": "x"}, "z"],
                            "unsourced": ["torque 120 Nm", "be careful", 5]})
        self.assertEqual(found, {"conflicts": [], "unsourced": []})
        self.assertEqual(sources.lines(found), [])

    def test_not_checked_says_nothing(self):
        self.assertEqual(self.check({}), {})


class SourcesInAnswersTests(base.AskDefaultsTests):
    ONLINE = "1"

    def setUp(self):
        super().setUp()
        p = patch.object(research, "add", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def fitting(self, *names):
        return patch.object(sources, "fitting", side_effect=lambda q, hits, *a: ([h for h in hits if h.title in names], "better words"))

    def test_a_passage_that_does_not_help_is_left_out_and_the_web_is_asked(self):
        asked, page = [], {"url": "http://x/Good", "title": "Good", "site": "x", "text": "t", "sections": [("", "t")]}
        good, bad = hit("good page", pack="frank-web", title="Good"), hit("bad page", pack="frank-web", title="Bad")

        def lookup(q, *a, read=None, **k):
            asked.append(q)
            read += [(page, q, "t"), ({**page, "url": "http://x/Bad"}, q, "t")]
            return [good, bad], {"state": "ok"}
        with self.fitting("Good"), patch.object(server.web, "enabled", return_value=True), \
                patch.object(server.web, "lookup", side_effect=lookup), patch.object(server.web, "save") as save:
            sent = self.ask(question="How does ibuprofen relieve pain?")["messages"][-1]["content"]
        self.assertEqual(asked, ["better words"])
        self.assertIn("good page", sent)
        self.assertNotIn("bad page", sent)
        self.assertNotIn("Ibuprofen relieves pain", sent)
        self.assertEqual([c.args[1]["url"] for c in save.call_args_list], ["http://x/Good"])

    def test_a_private_chat_saves_no_page(self):
        good = hit("good page", pack="frank-web", title="Good")
        with self.fitting("Good"), patch.object(server.web, "enabled", return_value=True), \
                patch.object(server.web, "lookup", side_effect=lambda q, *a, read=None, **k: (read.append(({"url": "http://x/Good"}, q, "t")), ([good], {"state": "ok"}))[1]), \
                patch.object(server.web, "save") as save:
            self.ask(question="How does ibuprofen relieve pain?", private=True)
        save.assert_not_called()

    def test_without_a_verdict_the_passages_stay(self):
        with patch.object(sources, "_ask", return_value={}):
            sent = self.ask(question="How does ibuprofen relieve pain?")
        self.assertIn("Ibuprofen relieves pain", sent["messages"][-1]["content"])

    def test_the_comparison_comes_after_the_answer(self):
        with patch.object(sources, "worth_checking", return_value=True), \
                patch.object(sources, "check", return_value={"conflicts": [{"answer": "a", "source": 1, "says": "b"}], "unsourced": []}):
            self.ask(question="How does ibuprofen relieve pain?")
        self.assertLess(self.reply.rindex("event: token"), self.reply.index("event: checking"))
        self.assertIn("Check this", self.reply)
        self.assertIn("compared with its sources", self.reply)

    test_by_default_the_model_answers_freely = None
    test_strict_mode_sticks_to_sources_on_safety_topics_only = None
    test_thinking_that_uses_up_all_the_room_still_gets_an_answer = None


class SavedByItselfTests(unittest.TestCase):
    def test_a_page_from_the_nightly_look_up_is_marked(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(web, "_records_dir", return_value=Path(tmp) / "pages"):
            page = {"url": "https://x.org/a", "title": "A", "site": "x.org", "text": "t", "sections": [("", "some text")]}
            web.save(tmp, page, "q", "t", by="research")
            self.assertEqual(web.saved()[0]["by"], "research")


class CardTests(unittest.TestCase):
    def titles(self, q):
        return " ".join(c["title"] for c in facts.matching(q))

    def test_the_classic_killers(self):
        for q, want in (("Is it a bad idea to run a generator in my garage with the door open?", "carbon monoxide"),
                        ("Is it ok to warm up my truck in the garage?", "carbon monoxide"),
                        ("Can I plug my generator into the dryer outlet?", "into the house"),
                        ("Can I mix bleach and ammonia?", "Mixing bleach"), ("grease fire on the stove, help", "Grease")):
            self.assertIn(want, self.titles(q), q)

    def test_not_on_ordinary_questions(self):
        for q in ("How do I change the oil in my Honda generator?", "How do I replace a car engine mount in my garage?",
                  "How do I use the heater inside my car?", "How do I wash white shirts with bleach?",
                  "What oil should I use in a cast iron pan?"):
            self.assertEqual(self.titles(q), "", q)

    def test_a_model_name_is_not_a_sum(self):
        self.assertEqual(route.kind("What are common causes of boost leaks on my E70 X5 diesel?"), "fact")
        for q in ("What is 12 x 5?", "what is 12x15?"):
            self.assertEqual(route.kind(q), "logic", q)


if __name__ == "__main__":
    unittest.main()
