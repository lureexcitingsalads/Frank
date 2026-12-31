"""The model knows today's date, and only questions about things that change go to the web."""
import json
import socket
import time
import unittest
from unittest.mock import patch

from kb import ask, fresh, safety
from kb.store import Hit
from tests import test_model_first as base

NEEDS = ["Who is the prime minister of Canada?", "what's the latest version of Python", "weather in Kelowna tomorrow",
         "Who won the Stanley Cup this year?", "how much does a used Tacoma cost", "Any recalls on a 2019 RAV4?",
         "what happened in 2026", "is the Coquihalla open today", "current price of copper", "look up P0171 on a Mazda 3",
         "Is Queen Elizabeth still alive?", "what's new in the 2025 tax brackets", "best phone released this year",
         "Who's the CEO of Intel?", "When does the next season start? last season was great", "news about wildfires"]
DOESNT = ["How much current does a 1500 W heater draw?", "what is the current rating of 14 AWG wire",
          "My furnace lights and then shuts off, what do I clean?", "How do I bleed brakes?",
          "How long do I boil water at 2000 m?", "a 2032 coin cell", "what is 2048 W at 240 V in amps",
          "Write a Python function that sorts names", "Who wrote Two Solitudes?", "why is my toilet refilling by itself",
          "How do I reset my router?", "How old is a car built in 2015?", "Is it safe to eat rice left out overnight?", "what year did the Frank Slide happen"]


class FreshTests(unittest.TestCase):
    def test_questions_about_things_that_change(self):
        self.assertEqual([q for q in NEEDS if not fresh.needs_fresh(q)], [])
        self.assertEqual([q for q in DOESNT if fresh.needs_fresh(q)], [])

    def test_every_prompt_says_what_day_it_is(self):
        day = time.strptime("2026-12-30", "%Y-%m-%d")
        self.assertIn("TODAY is Wednesday, 30 December 2026.", fresh.today_line(day))
        hit = Hit("p", "T", "", "Body.", None, 0.0)
        for kw in ({"model_first": True, "careful": False}, {"careful": True}, {"careful": False, "library": False}):
            self.assertIn("TODAY is ", ask.build_messages("Hello?", [hit], **kw)[0]["content"])

    def test_safety_topics(self):
        for q in ("How much salt goes in homemade oral rehydration solution?", "What size breaker for a dryer?",
                  "What pressure should my canner be at?", "How long do I boil creek water?", "Is this rice safe to eat?",
                  "How long does food in the fridge stay safe?", "What internal temperature for chicken?"):
            self.assertTrue(safety.check_library(q), q)
        for q in ("How many amps does a 1500 W heater draw?", "Why is my brake pedal soft?", "My tablet won't charge",
                  "What town is near Rogers Pass?", "Why is my toilet refilling?", "How do I boil an egg?"):
            self.assertFalse(safety.check_library(q), q)
        self.assertFalse(safety.needs_care("What town is near Rogers Pass?"))

    def test_online_is_checked_once_for_a_while(self):
        with patch.dict("os.environ"), patch.object(fresh, "_last", (0.0, False)), \
                patch.object(socket, "create_connection", side_effect=OSError) as dial:
            fresh.os.environ.pop("KB_ONLINE", None)
            self.assertFalse(fresh.online())
            self.assertFalse(fresh.online())
            self.assertEqual(dial.call_count, 2)  # both addresses, once


class WhenIsTheLibraryUsed(base.AskDefaultsTests):
    ONLINE = "1"
    Q = "What does ibuprofen do?"
    EASY = "What relieves pain?"

    def user(self, **body):
        return self.ask(**body)["messages"][-1]["content"]

    def test_facts_use_the_library_online_too(self):
        self.assertIn("relieves pain", self.user(question=self.EASY))
        self.assertEqual(self.user(question=self.EASY, library=False), self.EASY)  # unless it's off for this chat
        self.assertIn("follow the label", self.user(question=self.Q))

    def test_chat_code_and_logic_are_just_answered(self):
        for q in ("Thanks, that relieved my pain!", "Write a Python function for pain scores",
                  "How many times does the letter i appear in painkiller?"):
            self.assertEqual(self.user(question=q), q)
            sent = base.FakeModel.seen[-1]
            self.assertNotIn("[2]", sent["messages"][0]["content"])  # nothing to cite
            self.assertIn("search", [t["function"]["name"] for t in sent["tools"]])  # but it can look things up

    def test_the_library_is_used_when_asked_for_and_in_an_emergency(self):
        self.assertIn("follow the label", self.user(question="Thanks for the ibuprofen", library="on"))
        with patch.dict("os.environ", KB_ONLINE="0"):
            self.assertIn("relieves pain", self.user(question="Ibuprofen overdose, unconscious!", library=False))

    def test_things_that_change_use_the_web_and_the_library(self):
        q = "What is the latest way to relieve pain?"
        page = Hit("frank-web", "Advice", "", "New advice from the web.", "https://example.org/a", 0.0)
        with patch.object(base.server.web, "enabled", return_value=True), \
                patch.object(base.server.web, "lookup", return_value=([page], {"state": "ok"})) as look:
            sent = self.user(question=q)
            self.assertIn("New advice", sent)
            self.assertIn("relieves pain", sent)
            look.return_value = ([], {"state": "offline"})
            self.assertIn("relieves pain", self.user(question=q))
            look.reset_mock()
            self.user(question=self.EASY)
            look.assert_not_called()  # an ordinary question never waits for the web

    # the inherited defaults, checked without internet in their own class
    test_by_default_the_model_answers_freely_and_thinks = None
    test_strict_mode_sticks_to_sources_on_safety_topics_only = None
    test_thinking_that_uses_up_all_the_room_still_gets_an_answer = None


if __name__ == "__main__":
    unittest.main()
