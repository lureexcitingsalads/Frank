"""Overnight work's hard limits (kb/night.py), enforced outside the model."""
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import night, ollama_api, research, server
from test_research import ResearchTests

TWO_AM = time.struct_time((2026, 12, 31, 2, 0, 0, 3, 365, 0))
SEVEN_AM = time.struct_time((2026, 12, 31, 7, 0, 0, 3, 365, 0))


def judging_ask(prompt):
    if "search phrases" in prompt:
        return '{"searches": ["tick removal"]}'
    return '{"helps": true, "reason": "explains removal"}'


class BudgetTests(unittest.TestCase):
    def budget(self, **kw):
        now = [1000.0]
        kw.setdefault("local", lambda t: TWO_AM)
        b = night.Budget(clock=lambda: now[0], **kw)
        return b, now

    def test_model_calls_and_fetches_are_capped(self):
        b, _ = self.budget(model_calls=2, fetches=1)
        b.model_call(); b.model_call()
        with self.assertRaises(night.StopNight):
            b.model_call()
        b2, _ = self.budget(fetches=1)
        b2.fetch("www.ready.gov")
        with self.assertRaises(night.StopNight):
            b2.fetch("www.ready.gov")
        self.assertIn("www.ready.gov", b2.summary())

    def test_it_stops_in_the_morning_and_after_the_time_limit(self):
        b, _ = self.budget(local=lambda t: SEVEN_AM)
        with self.assertRaises(night.StopNight):
            b.check()
        b, now = self.budget(minutes=30)
        b.check()
        now[0] += 31 * 60
        with self.assertRaises(night.StopNight):
            b.check()
        self.assertIn("30-minute limit", b.summary())

    def test_it_steps_aside_when_you_use_frank(self):
        b, now = self.budget(last_activity=lambda: 1000.0 - 60)  # a question a minute ago
        with self.assertRaises(night.StopNight) as e:
            b.check()
        self.assertIn("using Frank", str(e.exception))

    def test_run_now_by_hand_has_no_clock_limits_but_still_counts_calls(self):
        b, _ = self.budget(automatic=False, local=lambda t: SEVEN_AM, last_activity=lambda: 1000.0, model_calls=1)
        b.check()  # 7 a.m. and you're active: fine, you pressed the button
        b.model_call()
        with self.assertRaises(night.StopNight):
            b.model_call()

    def test_a_limit_cannot_be_swallowed_as_an_ordinary_error(self):
        self.assertFalse(issubclass(night.StopNight, Exception))


class PrivacyTests(unittest.TestCase):
    def test_names_places_and_numbers_never_leave_the_pc(self):
        q = "How do I purify creek water near Chilliwack for my son Liam, age 6?"
        self.assertEqual(night.clean_phrase("water purification Chilliwack 6 year old Liam", q),
                         "water purification year old")
        self.assertEqual(night.clean_phrase("Tick bite (first aid)!", "How do I get a tick off my kid?"),
                         "tick bite first aid")


class ResearchUnderLimitsTests(unittest.TestCase):
    """Real research against the fake web from test_research, with tight limits."""
    setUp = ResearchTests.setUp
    web = ResearchTests.web

    def test_the_model_call_limit_stops_research_even_inside_its_error_handlers(self):
        for q in ("How do I remove a tick?", "How do I get a tick off my dog?", "Tick removal for kids?"):
            research.add(q)
        budget = night.Budget(automatic=False, model_calls=1)
        ok, msg = research.run(log=lambda *_: None, opener=self.web(), ask=judging_ask, budget=budget)
        self.assertTrue(ok)
        self.assertIn("Stopped for tonight", msg)
        self.assertIn("limit of 1 model calls", msg)
        self.assertEqual(budget.calls, 1)
        self.assertEqual(len(research.queue()), 3)  # nothing was half-done and dropped
        self.assertIn("Limits used: 1/1 model calls", "\n".join(research.last_run()["lines"]))

    def test_the_fetch_limit_stops_research(self):
        research.add("How do I remove a tick?")
        budget = night.Budget(automatic=False, fetches=2)
        ok, msg = research.run(log=lambda *_: None, opener=self.web(), ask=judging_ask, budget=budget)
        self.assertIn("limit of 2 page fetches", msg)
        self.assertEqual(budget.fetched, 2)

    def test_overnight_research_stops_when_you_ask_a_question(self):
        research.add("How do I remove a tick?")
        budget = night.Budget(automatic=True, local=lambda t: TWO_AM, last_activity=time.time)
        ok, msg = research.run(log=lambda *_: None, opener=self.web(), ask=judging_ask, budget=budget)
        self.assertIn("using Frank", msg)
        self.assertEqual(budget.fetched, 0)

    def test_found_pages_still_wait_for_your_approval(self):
        research.add("How do I remove a tick?")
        research.run(log=lambda *_: None, opener=self.web(), ask=judging_ask, budget=night.Budget(automatic=False))
        self.assertTrue(research.pending())
        self.assertFalse(research.approved())


class NightModelTests(unittest.TestCase):
    def test_overnight_work_uses_the_same_model_as_answers(self):
        import tempfile
        installed = [{"name": "small:8b", "size": "5.0 GB"}, {"name": "big:35b", "size": "21.2 GB"}]
        app = server.App(Path(tempfile.mkdtemp()) / "packs", "small:8b", "http://127.0.0.1:9/v1")
        self.addCleanup(app.close)
        with patch.object(ollama_api, "models", return_value=installed), \
             patch.object(app, "models", return_value=["small:8b", "big:35b"]), \
             patch.object(server.settings, "load", return_value={}):
            self.assertEqual(app.night_model(), "small:8b")
            self.assertEqual(app._local_ask(overnight=True).model, "small:8b")
            self.assertEqual(app._local_ask().model, "small:8b")


if __name__ == "__main__":
    unittest.main()
