"""Frank decides by itself: sources, thinking, sums, and one model that never changes quietly."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from kb import ask, calc, llm, route, server
from kb.store import Hit
from tests import test_model_first as base

KINDS = {
    "chat": ["hi", "Thanks, that worked!", "Write me a poem about rain", "I think I'll go fishing tomorrow",
             "rephrase this: I am late", "tell me a joke", "what do you think of this name for my boat?"],
    "code": ["Write a Python function that sorts names", "Fix this script for me", "how do I loop over a dict in python"],
    "logic": ["20% of 340", "A 12 V supply feeds a 10k resistor in series with a 4.7k resistor. What voltage is across it?",
              "Which number is larger, 9.11 or 9.9?", "How many days are there from March 14 to July 2?"],
    "fact": ["my wifi is slow", "my laptop is slow and gets hot", "torque spec for 2015 F150 lug nuts", "Who wrote Two Solitudes?",
             "What's the best way to sharpen a chainsaw?", "How do I program my garage door remote?",
             "How much ibuprofen, 200 mg tablets, for a 70 kg adult?", "The dryer runs but there is no heat, what's wrong?",
             "What time does my nightly backup run?", "Tell me a joke about our lake monster, and what's it called?"],
}


class KindTests(unittest.TestCase):
    def test_kinds(self):
        for kind, questions in KINDS.items():
            for q in questions:
                self.assertEqual(route.kind(q), kind, q)

    def test_emergencies_happening_now(self):
        for q in ("My baby is choking", "he's unconscious what do I do", "I smell gas in the basement"):
            self.assertTrue(route.happening_now(q), q)
        for q in ("How deep are chest compressions in CPR?", "What size breaker for a dryer?", "Why is my brake pedal soft?"):
            self.assertFalse(route.happening_now(q), q)

    def test_questions_that_ask_for_an_address(self):
        for q in ("What do I open to see my photos?", "which port is my music on", "link to my audiobooks"):
            self.assertTrue(route.asks_address(q), q)
        for q in ("How do I open a stuck jar?", "When does my backup run?", "my wifi is slow"):
            self.assertEqual(route.asks_address(q), "open" in q, q)


class AddressListTests(unittest.TestCase):
    def test_the_list_of_addresses_comes_along(self):
        app = SimpleNamespace(select=lambda names: [SimpleNamespace(name="homelab", path=SimpleNamespace(name="h"))])
        away = Hit("homelab", "Tailscale", "Away from home", "Turn it on.", None, 0.0, 1)
        listed = Hit("homelab", "Inventory", "Addresses", "Photos: port 2000", None, 0.0, 2)
        app.search = lambda q, names, k=6, **kw: [listed] if q == route.ADDRESSES else [away]
        app.embedder = SimpleNamespace(similarities=lambda *a, **kw: [0.8])
        self.assertEqual(server.App.own_hits(app, "What address do I open for my photos?"), ([away, listed], True))
        self.assertEqual(server.App.own_hits(app, "Is my photo app private?"), ([away], True))


class AddedDocumentsTests(unittest.TestCase):
    def test_a_book_the_user_added_goes_next_to_the_library_never_instead_of_it(self):
        app = SimpleNamespace(select=lambda names: [SimpleNamespace(name="your-documents", path=SimpleNamespace(name="y"))])
        page = Hit("your-documents", "Survival handbook", "Page 451", "Warm the body slowly.", None, 0.0, 1)
        app.search = lambda q, names, k=6, **kw: [page]
        for closeness, used in ((0.83, [page]), (0.69, [])):  # 0.69: "How do I change brake pads?"
            app.embedder = SimpleNamespace(similarities=lambda *a, **kw: [closeness])
            self.assertEqual(server.App.own_hits(app, "How do I treat hypothermia?"), (used, False))

    def test_an_old_book_does_not_decide_safety_questions(self):
        def system(question, pack="your-documents"):
            page = Hit(pack, "Survival handbook", "Page 405", "15 heart compressions followed by two breaths", None, 0.0, 1)
            return ask.build_messages(question, [page], model_first=True)[0]["content"]
        for q in ("How do I make a snare?", "A rattlesnake bit my leg while hiking. What do I do?",
                  "Should I loosen a tourniquet every so often?", "How do I treat hypothermia?", "What should I do for a deep cut?"):
            self.assertIn(ask.ADDED_BOOKS, system(q), q)
        self.assertNotIn(ask.ADDED_BOOKS, system("How do I do CPR on an adult?", "wiki"))


class NotesSufficeTests(unittest.TestCase):
    def test_only_for_look_ups_the_notes_have_every_word_of(self):
        known = {"backup", "run", "time", "laptop", "slow", "check", "first", "heat", "runs", "nightly", "ssd", "photos", "address"}
        pack = SimpleNamespace(name="homelab", doc_freq=lambda w: int(w in known))
        app = SimpleNamespace(packs=[pack])
        note = [Hit("homelab", "A", "", "x", None, 0.0)]
        for q in ("What time does my nightly backup run?", "What's the address of my photos?"):
            self.assertTrue(server.App.notes_suffice(app, q, note), q)
        for q in ("My dryer runs but there's no heat. What should I check first?", "My laptop is slow, what should I check?",
                  "How do I replace a laptop SSD?", "Which dryer runs first?"):
            self.assertFalse(server.App.notes_suffice(app, q, note), q)


class CalculatorTests(unittest.TestCase):
    def test_sums(self):
        for e, want in (("12,500*2", "25000"), ("max(1,200)", "200"), ("2^10", "1024"), ("0.1+0.2", "0.3"),
                        ("5000*(1+0.04/12)**36", "5636.35937259"), ("days_between('2026-03-14','2026-07-02')", "110")):
            self.assertEqual(calc.calculate(e), want, e)

    def test_nothing_else_runs(self):
        for e in ("__import__('os').system('x')", "9**9**9", "(1).real", "open('a')", "[1]*9", "'a'*99", "x", "1/0", "",
                  "factorial(100000)", "lambda: 1", "(" * 400):
            self.assertTrue(calc.calculate(e).startswith("error"), e)


def _events(*deltas):
    return b"".join(b"data: " + json.dumps({"choices": [{"delta": d}]}).encode() + b"\n\n" for d in deltas) + b"data: [DONE]\n\n"


class AnswerTests(base.AskDefaultsTests):
    ONLINE = "1"

    def test_the_sum_is_done_by_frank_and_the_line_says_so(self):
        call = {"tool_calls": [{"id": "c1", "index": 0, "function": {"name": "calculate", "arguments": '{"expression": "37*41"}'}}]}
        answers = [_events({"reasoning": "Hm."}, call), _events({"content": "1517"})]

        def post(handler):
            body = json.loads(handler.rfile.read(int(handler.headers.get("Content-Length") or 0)) or b"{}")
            if handler.path != "/v1/chat/completions":
                return handler._json({})
            base.FakeModel.seen.append(body)
            handler.send_response(200)
            handler.end_headers()
            handler.wfile.write(answers.pop(0))
        with patch.object(base.FakeModel, "do_POST", post):
            sent = self.ask(question="What is 37*41?")
        self.assertEqual(sent["messages"][-1], {"role": "tool", "tool_call_id": "c1", "content": "1517"})
        self.assertIn("the model's own knowledge \\u00b7 calculator", self.reply)

    def written(self, *turns, tools=("search",)):
        """What is shown, and what was asked of the model, when it writes these texts."""
        turns, sent, ran = list(turns), [], []

        def parts(messages, tools=None, calls=None, **kw):
            sent.append((messages, tools))
            for piece in turns.pop(0):
                yield "text", piece
        with patch.object(llm, "chat_parts", parts):
            out = "".join(p for _, p in llm.chat_with_tools([{"role": "user", "content": "q"}], [{"function": {"name": t}} for t in tools],
                                                            lambda n, a: ran.append((n, a)) or "nothing", model="m"))
        return out, sent, ran

    CALL = ["<tool", "_call>\n<function=search>\n<parameter=query>\nfridge kWh\n", "</parameter>\n</function>\n</tool_call>"]

    def test_a_search_written_as_text_is_run_and_never_shown(self):
        out, _, ran = self.written(["Let me look. ", *self.CALL], ["453 kWh."])
        self.assertEqual(out.split(), "Let me look. 453 kWh.".split())
        self.assertEqual(ran, [("search", {"query": "fridge kWh"})])

    def test_after_the_last_search_he_answers(self):
        """Six searches, and the seventh was shown as the answer."""
        out, sent, ran = self.written(*[self.CALL] * 7, ["I didn't find it."])
        self.assertEqual((out, len(ran)), ("I didn't find it.", llm.MAX_ROUNDS))
        self.assertIsNone(sent[6][1])
        self.assertIn(llm.NO_MORE, sent[6][0][-1]["content"])
        self.assertEqual(self.written(*[self.CALL] * 8)[0], llm.NOT_FOUND)

    def test_text_that_only_looks_like_a_call_is_shown(self):
        for text in ("a < b and <tool", "```\n<tool_call>\n<function=search>\n```", "<tool_call> is a tag"):
            self.assertEqual(self.written([c for c in text])[0], text)

    def test_thinks_first_only_when_asked_to(self):
        self.assertEqual(self.ask(question="Thanks, that worked!").get("reasoning_effort", "none"), "none")
        self.assertEqual(self.ask(question="What relieves pain?").get("reasoning_effort", "none"), "none")
        self.assertEqual(self.ask(question="What relieves pain?", think="on")["reasoning_effort"], "high")

    def test_the_users_own_pack_is_used_online_and_instead_of_the_library(self):
        note = Hit("homelab", "Backups", "Times", "The backup runs\nat 3:15.", None, 0.0, 7)
        with patch.object(self.app, "own_hits", return_value=([note], True)), \
                patch.object(self.app, "notes_suffice", return_value=True), patch.object(self.app, "routed_search") as library:
            sent = self.ask(question="When does my backup run?")
        library.assert_not_called()
        self.assertIn("(THE USER'S OWN NOTES) Backups > Times\nThe backup runs\nat 3:15.", sent["messages"][-1]["content"])
        self.assertIn("beat what you remember", sent["messages"][0]["content"])

    def test_a_model_that_does_not_fit_is_never_replaced(self):
        with patch.object(server.llm, "chat_with_tools", side_effect=llm.ModelTooBig("no")), \
                patch.object(server.memory_use, "describe", return_value="Using the most now: Chrome 9 GB."):
            req = base.urllib.request.Request(f"http://127.0.0.1:{self.frank.server_port}/api/ask",
                                              data=b'{"question": "What relieves pain?"}',
                                              headers={"Content-Type": "application/json"})
            reply = base.urllib.request.urlopen(req, timeout=30).read().decode()
        self.assertIn("event: error", reply)
        self.assertIn("Chrome 9 GB", reply)
        self.assertEqual(base.FakeModel.seen, [])

    def test_the_model_is_loaded_to_stay(self):
        with patch.object(server.ollama_api, "_req") as req, patch.object(server.ollama_api, "loaded", return_value=[]):
            self.assertTrue(self.app.load_model())
        self.assertIn({"model": "m:8b", "keep_alive": -1}, [c.args[2] for c in req.call_args_list if len(c.args) > 2])

    test_by_default_the_model_answers_freely = None
    test_strict_mode_sticks_to_sources_on_safety_topics_only = None
    test_thinking_that_uses_up_all_the_room_still_gets_an_answer = None


class UsedLineTests(unittest.TestCase):
    def test_only_cited_sources_count_as_used(self):
        hits = [Hit("homelab", "A", "", "x", None, 0.0), Hit("enwiki", "B", "", "x", None, 0.0)]
        line = lambda text, did={}: server.used_line(hits, text, {"homelab": "Home server manual", "enwiki": "Wikipedia"},
                                                     did, {"total": 8200, "thinking": 3000}, False)
        self.assertEqual(line("It is 3:15 [1]."), "Used: Home server manual \u00b7 thought 3 s \u00b7 8 s in all")
        self.assertTrue(line("No idea.").startswith("Used: the model's own knowledge (looked in Home server manual, Wikipedia)"))


if __name__ == "__main__":
    unittest.main()
