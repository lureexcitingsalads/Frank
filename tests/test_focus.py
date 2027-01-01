"""The card about the user's homelab, and staying on the pack they named."""
import json
import unittest
import urllib.request
from types import SimpleNamespace as NS

from kb import focus, packs, server
from tests import test_model_first as base

MANUAL = """# Home server manual: start here

## Homelab info at a glance: purpose, OS, hardware
About my homelab: one small server.

**Primary goal of the homelab:** privacy and control. Photos stay at home. The project began out of worry.

- **Operating system and version:** Debian 13 "trixie"
- **Homelab hardware:** a real computer: mini PC, 8 GB memory
- **Network:** wired, `192.168.1.50` at home
- **Apps:** Immich (photos), Jellyfin (movies)

## Backups
The server is backed up every night to the second drive.
"""


def pack(name):
    return NS(name=name, meta={})


class NamedTests(unittest.TestCase):
    PACKS = [pack(n) for n in ("homelab", "ifixit", "enwiki", "meshtastic", "money.stackexchange", "zimgit-knots",
                               "your-documents", "frank-help")]

    def name(self, q):
        return focus.named(q, self.PACKS)

    def test_a_pack_or_the_manual(self):
        for q, want in (("Look at homelab manual for homelab info", "homelab"), ("Use the home server notes", "homelab"),
                        ("check iFixit for a battery guide", "ifixit"), ("search Wikipedia for tides", "enwiki"),
                        ("use the money pack", "money.stackexchange"), ("check the knots pack", "zimgit-knots"),
                        ("look in my documents", "your-documents")):
            self.assertEqual(self.name(q), (want, True), q)
        self.assertEqual(self.name("What does the manual say about backups?"), ("homelab", False))
        self.assertEqual(self.name("Is my homelab backed up?"), ("homelab", False))

    def test_other_uses_of_the_words(self):
        for q in ("The manual transmission in my X5 grinds", "What does the manual for my dryer say?", "How do I save money?",
                  "Which knots hold best?", "How do I flash a Meshtastic node?", "Check the service manual for the torque",
                  "1. Repair of my X5. 2. ESP32 and LoRa projects. 3. Homelab, network security and privacy. 4. Teaching and games"):
            self.assertEqual(self.name(q), ("", False), q)

    def test_when_the_subject_has_changed(self):
        # (manual, elsewhere) as measured on the real library
        for inside, outside in ((.59, .67), (.57, .65), (.67, .81 - .01), (.56, .65), (.74, .71)):
            self.assertFalse(focus.moved_on(inside, outside))
        for inside, outside in ((.56, .76), (.58, .70), (.65, .86), (0.0, .76), (.66, .81)):
            self.assertTrue(focus.moved_on(inside, outside))


class CardTests(unittest.TestCase):
    def test_short_plain_and_in_order(self):
        card = focus.make_card(MANUAL.split("## Backups")[0])
        self.assertIn("privacy and control. Photos stay at home.", card)
        self.assertNotIn("began out of worry", card)
        for bit in ("Debian 13", "mini PC", "192.168.1.50", "Immich"):
            self.assertIn(bit, card)
        self.assertNotIn("*", card)

    def test_never_over_the_limit(self):
        long = "\n".join(f"- **{k}:** " + "word " * 50 for k in ("Primary goal", "Operating system", "Network", "Apps"))
        self.assertLessEqual(len(focus.make_card(long).split()), focus.CARD_WORDS)
        self.assertEqual(focus.make_card("nothing of the kind"), "")


class FocusInAnswersTests(base.AskDefaultsTests):
    def setUp(self):
        super().setUp()
        self.src = self.app.packs_dir.parent / "home"
        self.build(MANUAL)

    def build(self, text):
        self.src.mkdir(exist_ok=True)
        (self.src / "manual.md").write_text(text, encoding="utf-8")
        (self.src / "pack.json").write_text('{"name": "homelab", "title": "Home server manual"}')
        self.app._release("homelab")
        packs.build(self.src, self.app.packs_dir / "homelab.kbpack", overwrite=True)
        self.app._built("homelab")

    def reply_to(self, question, history=()):
        sent = self.ask(question=question, history=list(history))
        answer = "".join(json.loads(line[6:]) for block in self.reply.split("\n\n") if block.startswith("event: token")
                         for line in block.splitlines() if line.startswith("data: "))
        return sent, [*history, {"role": "user", "content": question}, {"role": "assistant", "content": answer}]

    def test_the_card_is_in_every_prompt_and_follows_the_pack(self):
        for q in ("Why is the sky blue?", "Write a haiku about rain"):
            system = self.ask(question=q)["messages"][0]["content"]
            self.assertIn("Debian 13", system)
            self.assertIn("Never ask the user for something that is on it", " ".join(system.split()))
        self.build(MANUAL.replace("Debian 13", "Debian 14"))
        self.assertIn("Debian 14", self.ask(question="Why is the sky blue?")["messages"][0]["content"])

    def test_no_homelab_pack_no_card(self):
        self.app._release("homelab")
        self.assertNotIn("HOMELAB", self.ask(question="Why is the sky blue?")["messages"][0]["content"])

    def test_the_named_pack_comes_first_and_stays_for_a_follow_up(self):
        sent, history = self.reply_to("Look at the homelab manual about backups")
        self.assertIn("THE USER'S OWN NOTES", sent["messages"][-1]["content"])
        self.assertIn("wants this answered from", sent["messages"][-1]["content"])
        self.assertEqual(self.app.held_focus(history, self.app.packs), "homelab")
        sent, _ = self.reply_to("And how often?", history)
        self.assertIn("every night", sent["messages"][-1]["content"])
        self.assertNotIn("wants this answered from", sent["messages"][-1]["content"])

    def test_after_a_restart_the_last_message_tells(self):
        _, history = self.reply_to("Look at the homelab manual about backups")
        self.app._focus.clear()
        self.assertEqual(self.app.held_focus(history, self.app.packs), "homelab")

    def test_words_that_show_another_subject(self):
        home = self.app.pack("homelab")
        for q in ("Back to the X5: which tools do I need?", "Okay, moving on. Why is the sky blue?", "What breaks on an N57?"):
            self.assertTrue(focus.says_so(q, home), q)
        for q in ("How much memory does it have?", "And how often?"):
            self.assertFalse(focus.says_so(q, home), q)
        self.assertFalse(focus.says_so("Back to the homelab: how often?", home, named=True))

    def test_the_longer_rules_only_come_with_the_users_own_things(self):
        system = lambda q: self.ask(question=q)["messages"][0]["content"]
        self.assertIn("ABOUT THEIR OWN SETUP", system("Look at the homelab manual about backups"))
        self.assertIn("ABOUT THEIR OWN SETUP", system("Which of my files did you read?"))
        self.assertNotIn("ABOUT THEIR OWN SETUP", system("What dose of ibuprofen for a child?"))

    def test_another_subject_lets_go(self):
        _, history = self.reply_to("Look at the homelab manual about backups")
        sent, history = self.reply_to("What dose of ibuprofen for a child?", history)
        self.assertIn("Ibuprofen", sent["messages"][-1]["content"])
        self.assertEqual(self.app.held_focus(history, self.app.packs), "")

    test_by_default_the_model_answers_freely = None
    test_strict_mode_sticks_to_sources_on_safety_topics_only = None
    test_thinking_that_uses_up_all_the_room_still_gets_an_answer = None


if __name__ == "__main__":
    unittest.main()
