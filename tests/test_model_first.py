"""Model first (default): the model answers as itself; the library is backup reference."""
import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from kb import ask, packs, server
from kb.store import Hit


class MessagesTests(unittest.TestCase):
    def test_question_first_then_the_library_as_reference(self):
        hits = [Hit("survival", "Water purification", "", "Boil water for one minute.", None, 0.0)]
        msgs = ask.build_messages("How do I purify water?", hits, model_first=True, careful=False)
        self.assertIn("backup reference, not limits", msgs[0]["content"])
        self.assertNotIn("CAREFUL MODE", msgs[0]["content"])
        user = msgs[-1]["content"]
        self.assertTrue(user.startswith("How do I purify water?"))
        self.assertLess(user.index("How do I purify"), user.index("[1] (survival) Water purification"))

    def test_no_reference_block_when_nothing_matched(self):
        msgs = ask.build_messages("What's a good name for a dog?", [], model_first=True, careful=False)
        self.assertEqual(msgs[-1]["content"], "What's a good name for a dog?")


class FakeModel(BaseHTTPRequestHandler):
    seen: list = []
    only_thinks = False

    def log_message(self, *a):
        pass

    def _json(self, o):
        b = json.dumps(o).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._json({"models": [{"name": "m:8b", "size": 5e9}]} if self.path == "/api/tags" else {"models": []})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path != "/v1/chat/completions":
            return self._json({})
        FakeModel.seen.append(body)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if FakeModel.only_thinks and body.get("reasoning_effort") == "high":
            # Thought until its memory was full: no answer, finish_reason "length" (seen on real models).
            return self.wfile.write(b'data: {"choices":[{"delta":{"reasoning":"Wait, again. "}}]}\n\n' * FakeModel.only_thinks +
                                    b'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\ndata: [DONE]\n\n')
        self.wfile.write(b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n')


class AskDefaultsTests(unittest.TestCase):
    ONLINE = "0"  # without internet the library backs every answer

    def setUp(self):
        p = patch.dict("os.environ", KB_ONLINE=self.ONLINE)
        p.start()
        self.addCleanup(p.stop)
        root = Path(tempfile.mkdtemp())
        for name, value in (("DATA_DIR", root), ("FILE", root / "frank-settings.json"),
                            ("LEGACY_FILE", root / "offlm-settings.json")):
            p = patch.object(server.settings, name, value)
            p.start()
            self.addCleanup(p.stop)
        (root / "src").mkdir()
        (root / "src" / "Ibuprofen.md").write_text("# Ibuprofen\n\nIbuprofen relieves pain. Children's doses "
                                                   "depend on weight: follow the label or ask a pharmacist.\n")
        packs.build(root / "src", root / "packs" / "ref.kbpack")
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.addCleanup(self.model.shutdown)
        url = f"http://127.0.0.1:{self.model.server_port}"
        self.app = server.App(root / "packs", "m:8b", url + "/v1")
        self.addCleanup(self.app.close)
        self.app.embedder.base_url = "http://127.0.0.1:9"  # no embedding model: keyword search
        self.frank = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.app, None))
        threading.Thread(target=self.frank.serve_forever, daemon=True).start()
        self.addCleanup(self.frank.shutdown)
        FakeModel.seen = []
        p = patch.object(server.web, "enabled", return_value=False)
        p.start()
        self.addCleanup(p.stop)

    def ask(self, **body):
        req = urllib.request.Request(f"http://127.0.0.1:{self.frank.server_port}/api/ask",
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            self.reply = r.read().decode()
        return FakeModel.seen[-1]

    def test_by_default_the_model_answers_freely(self):
        sent = self.ask(question="What dose of ibuprofen for a child?")
        self.assertIn("backup reference, not limits", sent["messages"][0]["content"])
        self.assertNotIn("temperature", sent)            # the model's own setting, as in plain Ollama
        self.assertNotEqual(sent.get("reasoning_effort"), "high")  # thinking first only when asked for
        self.assertIn("Ibuprofen", sent["messages"][-1]["content"])  # the library still backs it up

    def test_strict_mode_sticks_to_sources_on_safety_topics_only(self):
        sent = self.ask(question="What dose of ibuprofen for a child?", strict=True)
        self.assertIn("CAREFUL MODE", sent["messages"][0]["content"])
        self.assertEqual(sent["temperature"], 0.2)
        sent = self.ask(question="Write a haiku about rain", strict=True)
        self.assertIn("Answer like a knowledgeable expert", sent["messages"][0]["content"])

    def test_thinking_that_uses_up_all_the_room_still_gets_an_answer(self):
        with patch.object(FakeModel, "only_thinks", True):
            sent = self.ask(question="What dose of ibuprofen for a child?", think="on")
        self.assertEqual(len(FakeModel.seen), 2)
        self.assertNotEqual(sent.get("reasoning_effort"), "high")  # the second try doesn't think
        self.assertIn("event: token", self.reply)
        self.assertIn("used up all the room", self.reply)
        self.assertIn("Wait, again.", sent["messages"][-1]["content"])  # its notes go along
        FakeModel.seen.clear()
        with patch.object(FakeModel, "only_thinks", 5000):
            sent = self.ask(question="What dose of ibuprofen for a child?", think="on")
        self.assertEqual(len(FakeModel.seen), 2)
        self.assertNotEqual(sent.get("reasoning_effort"), "high")
        self.assertIn("going in circles", self.reply)
        self.assertLess(self.reply.count("event: think"), 200)
        self.assertIn("event: token", self.reply)
        self.assertIn('"think": false', self.reply)


if __name__ == "__main__":
    unittest.main()
