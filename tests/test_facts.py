"""Checked safety numbers go to the model in place of passages that may disagree."""
import unittest

from kb import facts
from tests import test_model_first as base


def titles(q, history=None):
    return [c["title"].split()[0] for c in facts.matching(q, history)]


class FactCardTests(unittest.TestCase):
    def test_the_right_card_is_found(self):
        for q, want in (("What pressure for canning green beans at 2500 feet?", "Home"),
                        ("Can I can green beans in a boiling water canner if I boil them for 3 hours?", "Home"),
                        ("How do I can venison in quarts at home?", "Home"),
                        ("How much salt goes in a homemade rehydration drink?", "Homemade"),
                        ("My kid is throwing up and I have no Pedialyte, what can I mix?", "Homemade"),
                        ("I'm camping at 1500 m elevation. For how many minutes should I keep creek water at a rolling boil "
                         "to make it safe?", "Boiling"), ("how long do I boil water to drink it", "Boiling"),
                        ("How many drops of 6% bleach for a gallon of water?", "Disinfecting")):
            self.assertIn(want, titles(q), q)

    def test_other_questions_get_none(self):
        for q in ("Is canned tuna healthy?", "How long do I boil eggs?", "Can you can this meeting?", "best dehydrator",
                  "What does a water pump do?", "How do I get bleach out of a shirt?", "Why does my kettle boil slowly?",
                  "Can I use canned beans in chili?"):
            self.assertEqual(titles(q), [], q)

    def test_everyday_cards_are_found_and_others_are_not(self):
        for q, want in (("How do I make a cheap filter for wildfire smoke?", "Home-made"),
                        ("The water is off after an earthquake. Can I drink from my hot water tank?", "Drinking"),
                        ("Flood water got into my basement and the power is still on. What do I do?", "Water"),
                        ("Which radios can I use in Canada without a licence?", "Radios")):
            cards = facts.matching(q)
            self.assertEqual([c["title"].split()[0] for c in cards], [want], q)
            self.assertIn("everything you know", facts.rule(facts.hits(cards)))
        self.assertEqual(facts.rule([]), "")
        for q in ("How do I replace the element in my water heater?", "How do I clean my furnace filter?", "How do I add an outlet in my basement?",
                  "The power is out, how do I store water?"):
            self.assertEqual(titles(q), [], q)

    def test_a_short_follow_up_keeps_the_card(self):
        before = [{"role": "user", "content": "How do I pressure can corn?"}, {"role": "assistant", "content": "..."}]
        self.assertEqual(titles("and at 3000 ft?", before), ["Home"])


    def test_frank_looks_up_the_altitude_itself(self):
        def first(q):
            return facts.matching(q)[0]["text"].split("\n")[0]
        self.assertEqual(first("I live at 2500 feet. What pressure for canning green beans?"),
                         "AT 2,500 ft: dial-gauge canner 12 psi; weighted-gauge canner 15 psi.")
        self.assertIn("dial-gauge canner 11 psi; weighted-gauge canner 15", first("canning corn at 2,000 ft"))
        self.assertIn("weighted-gauge canner 10", first("canning corn at 300 m"))
        self.assertIn("13 psi", first("canning corn at 1500 m"))
        self.assertIn("don't guess", first("canning corn at 9000 ft"))
        self.assertIn("boil for 1 minute.", first("At 1500 m how long do I boil water to drink?"))
        self.assertIn("boil for 3 minutes.", first("At 2500 m how long do I boil water to drink?"))
        self.assertTrue(first("canning corn with 1000 g of salt").startswith("Low-acid"))


class FactsInAnswersTests(base.AskDefaultsTests):
    ONLINE = "1"

    def test_the_card_comes_first_and_is_marked_as_checked(self):
        sent = self.ask(question="How much salt in a homemade rehydration drink?")["messages"]
        self.assertIn("HALF (1/2) a LEVEL teaspoon of salt", sent[-1]["content"].replace("\n", " "))
        self.assertIn("CHECKED SAFETY FACT", sent[0]["content"])
        self.assertLess(sent[-1]["content"].index("[1] (checked-facts)"), len(sent[-1]["content"]))
        sent = self.ask(question="How much salt in a homemade rehydration drink?", library=False)["messages"]
        self.assertNotIn("CHECKED", sent[0]["content"])

    def test_every_card_leaves_the_library_in_place(self):
        sent = self.ask(question="Rehydration drink for a child: how much salt, and can I add ibuprofen for the pain?")["messages"]
        self.assertIn("HALF (1/2)", sent[-1]["content"])
        self.assertIn("Ibuprofen relieves pain", sent[-1]["content"])
        sent = self.ask(question="The water is off. Can I drink from the hot water tank to take ibuprofen for pain?", library=True)["messages"]
        self.assertIn("CLOSE the cold water intake valve", sent[-1]["content"])
        self.assertIn("Ibuprofen relieves pain", sent[-1]["content"])
        self.assertIn("everything you know", sent[0]["content"])

    test_by_default_the_model_answers_freely_and_thinks = None
    test_strict_mode_sticks_to_sources_on_safety_topics_only = None
    test_thinking_that_uses_up_all_the_room_still_gets_an_answer = None


if __name__ == "__main__":
    unittest.main()
