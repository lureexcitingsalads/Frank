"""Follow-up questions keep the conversation's topic in the library search."""
import tempfile
import unittest
from pathlib import Path

from kb import packs as packs_mod, router, server

BURNS = [{"role": "user", "content": "How do I treat a burn?"},
         {"role": "assistant", "content": "Cool it under running water for 20 minutes."}]


class FollowupDetectionTests(unittest.TestCase):
    def test_follow_ups_borrow_the_earlier_question(self):
        for q in ("What about for a baby?", "How long should I do it?", "and blisters?", "why?",
                  "Is that safe for kids?", "Tell me more"):
            self.assertEqual(router.followup_context(q, BURNS), "How do I treat a burn?", q)

    def test_fresh_questions_stand_alone(self):
        for q in ("How do I start a fire with a ferro rod and cotton balls",
                  "What is the best way to store rice long term",
                  "How do I solder a wire to a circuit board pad"):
            self.assertEqual(router.followup_context(q, BURNS), "", q)
        self.assertEqual(router.followup_context("What about for a baby?", []), "")

    def test_a_chain_of_short_follow_ups_keeps_the_original_topic(self):
        history = BURNS + [{"role": "user", "content": "what about babies?"},
                           {"role": "assistant", "content": "See a doctor."}]
        ctx = router.followup_context("how often?", history)
        self.assertIn("burn", ctx)
        self.assertIn("babies", ctx)


class ClarifyAndMeaningTests(unittest.TestCase):
    def test_clarifying_questions_about_the_answer_are_follow_ups(self):
        for q in ("What do you mean by running water versus a bowl of cold water?",
                  "Can you explain step 3 in more detail please",
                  "You said 20 minutes, is longer better for a large area?",
                  "How do I do the second one without a sink in the house?"):
            self.assertEqual(router.followup_context(q, BURNS), "How do I treat a burn?", q)

    def test_how_do_i_follow_up_without_telltale_words_uses_the_meaning_check(self):
        q = "How do I stop the blistering from getting worse"
        self.assertEqual(router.followup_context(q, BURNS), "")  # no meaning model: can't tell
        self.assertEqual(router.followup_context(q, BURNS, related=lambda a, b: 0.71), "How do I treat a burn?")
        self.assertEqual(router.followup_context(q, BURNS, related=lambda a, b: 0.35), "")
        self.assertEqual(router.followup_context(q, BURNS, related=lambda a, b: None), "")  # model offline

    def test_the_buttons_override_the_guess(self):
        q = "How do I solder a wire to a circuit board pad"
        self.assertEqual(router.followup_context(q, BURNS, force=True), "How do I treat a burn?")
        self.assertEqual(router.followup_context("what about babies?", BURNS, force=False), "")


class FollowupSearchTests(unittest.TestCase):
    def test_follow_up_finds_the_topic_not_just_the_new_words(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "src").mkdir()
            (d / "src" / "burns.md").write_text(
                "# Burns\n\nCool a burn under running water. For a baby with a burn, always see a doctor; "
                "burns on infants are serious.\n", encoding="utf-8")
            (d / "src" / "sleep.md").write_text(
                "# Baby sleep\n\nA baby should sleep on its back in a crib. Baby sleep baby crib baby.\n",
                encoding="utf-8")
            (d / "src" / "fire.md").write_text(
                "# Campfire\n\nBuild a fire ring away from tents.\n", encoding="utf-8")
            packs_mod.build(str(d / "src"), str(d / "packs" / "health.kbpack"))
            app = server.App(d / "packs", "m", "http://127.0.0.1:9/v1")
            try:
                hits, info = app.routed_search("What about for a baby?", None, "m", auto=False,
                                               history=BURNS, search_mode="smart")
                self.assertEqual(hits[0].title, "Burns")
                self.assertIn("burn", info["followup"])
                fresh, info = app.routed_search("What about for a baby?", None, "m", auto=False,
                                                search_mode="smart")
                self.assertNotIn("followup", info)
            finally:
                app.close()


if __name__ == "__main__":
    unittest.main()
