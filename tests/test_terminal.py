"""Terminal Frank (kb/terminal.py) and cross-referencing between chats (chats.context)."""
import io
import json
import random
import re
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from kb import ask, chats, library, packs, server, settings, terminal

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
ANSWER = ("## Boiling\n\nBoil it for **one minute** [1], or `3 min` above 2000 m. This sentence is long "
          "enough that it has to wrap onto a second line in a narrow window.\n\n- Filter first\n- Then boil\n\n"
          "```\nboil(water, 60)\n```\nDone [1, 2].")


def render(text, pieces, colour=False, width=60):
    buf = io.StringIO()
    out = terminal.Out(buf, colour)
    out.width = lambda: width
    r = terminal.Renderer(out)
    for p in pieces(text):
        r.feed(p)
    r.finish()
    return buf.getvalue()


class RendererTests(unittest.TestCase):
    def test_same_output_however_the_stream_is_cut(self):
        whole = render(ANSWER, lambda t: [t], colour=True)
        rnd = random.Random(4)
        for _ in range(30):
            def cut(t):
                i, out = 0, []
                while i < len(t):
                    n = rnd.randint(1, 6)
                    out.append(t[i:i + n])
                    i += n
                return out
            self.assertEqual(render(ANSWER, cut, colour=True), whole)
        self.assertEqual(render(ANSWER, lambda t: list(t), colour=True), whole)

    def test_markdown_becomes_plain_readable_text(self):
        plain = render(ANSWER, lambda t: [t])
        self.assertNotIn("**", plain)
        self.assertNotIn("```", plain)
        self.assertNotIn("##", plain)
        self.assertIn("  • Filter first\n  • Then boil", plain)
        self.assertIn("  boil(water, 60)\n", plain)
        self.assertTrue(all(len(line) <= 61 for line in plain.splitlines()), plain)

    def test_styles(self):
        styled = render(ANSWER, lambda t: [t], colour=True)
        self.assertIn("\x1b[1mone\x1b[0m", styled)                 # bold
        self.assertIn(f"\x1b[{terminal.ACCENT}m[1]\x1b[0m", styled)  # citation
        self.assertIn(f"\x1b[{terminal.CODE}m3", styled)             # inline code
        self.assertEqual(ANSI.sub("", styled), render(ANSWER, lambda t: [t]))


class CrossReferenceTests(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        p = patch.object(chats, "_dir", lambda: d / "chats")
        p.start()
        self.addCleanup(p.stop)
        self.water = chats.save({"title": "Water", "messages": [
            {"role": "user", "content": "How long should I boil creek water?"},
            {"role": "assistant", "content": "Boil creek water for one minute; three above 2000 m."}]})
        self.solar = chats.save({"title": "Solar", "messages": [
            {"role": "user", "content": "What charge controller for a 100 W solar panel?"},
            {"role": "assistant", "content": "A 10 A PWM or MPPT controller suits a 100 W panel."}]})

    def test_finds_the_related_chat_and_not_the_current_one(self):
        found = chats.search("is boiling creek water enough at altitude?")
        self.assertEqual([f["title"] for f in found], ["Water"])
        self.assertEqual(chats.search("boil creek water", exclude=self.water["id"]), [])
        self.assertEqual(chats.search("what is the capital of France"), [])

    def test_context_lists_recent_chats_and_quotes_the_relevant_one(self):
        text, titles = chats.context("my solar panel charge controller gets hot", exclude=self.water["id"])
        self.assertEqual(titles, ["Solar"])
        self.assertIn('Recent chats: "Solar"', text)
        self.assertIn("10 A PWM", text)
        self.assertNotIn("creek", text)  # the current chat is already in the conversation itself

    def test_index_follows_changes(self):
        chats.save({"title": "Bread", "messages": [{"role": "user", "content": "sourdough starter smells of acetone"},
                                                   {"role": "assistant", "content": "Feed the sourdough starter more often."}]})
        self.assertEqual([f["title"] for f in chats.search("sourdough starter acetone")], ["Bread"])
        chats.delete(self.solar["id"])
        self.assertEqual(chats.search("solar charge controller"), [])

    def test_prompt_carries_it_in_both_modes(self):
        for model_first in (True, False):
            msgs = ask.build_messages("q", [], model_first=model_first, careful=not model_first,
                                      past_chats="EARLIER CHATS: x")
            self.assertIn("EARLIER CHATS: x", msgs[0]["content"])


class FakeModel(BaseHTTPRequestHandler):
    seen: list = []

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
        self._json({"models": [{"name": "m:8b", "size": 5e9}, {"name": "big:35b", "size": 2e10}]}
                   if self.path == "/api/tags" else {"models": []})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path != "/v1/chat/completions":
            return self._json({})
        FakeModel.seen.append(body)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b'data: {"choices":[{"delta":{"reasoning":"hmm"}}]}\n\n')
        for i in range(0, len(ANSWER), 5):
            self.wfile.write(f"data: {json.dumps({'choices': [{'delta': {'content': ANSWER[i:i + 5]}}]})}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


class TerminalSessionTests(unittest.TestCase):
    def setUp(self):
        root = Path(tempfile.mkdtemp())
        # Settings, memory and chats all live in a temp folder, never in the real data folder.
        for name, value in (("DATA_DIR", root), ("FILE", root / "frank-settings.json"),
                            ("LEGACY_FILE", root / "offlm-settings.json")):
            p = patch.object(settings, name, value)
            p.start()
            self.addCleanup(p.stop)
        (root / "src").mkdir()
        (root / "src" / "Water purification.md").write_text(
            "# Water purification\n\nBoil water for one minute to purify it, three minutes at altitude.\n")
        packs.build(root / "src", root / "packs" / "ref.kbpack")
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.addCleanup(self.model.shutdown)
        self.app = server.App(root / "packs", "m:8b", f"http://127.0.0.1:{self.model.server_port}/v1")
        self.addCleanup(self.app.close)
        self.app.embedder.base_url = "http://127.0.0.1:9"
        p = patch.dict("os.environ", KB_ONLINE="0")  # without internet the library backs every answer
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(server.facts, "CARDS", [])  # these sessions are about library passages
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(server.web, "enabled", return_value=False)
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(server, "_auto_capture_memory", lambda *a: None)
        p.start()
        self.addCleanup(p.stop)
        self.frank = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.app, None))
        threading.Thread(target=self.frank.serve_forever, daemon=True).start()
        self.addCleanup(self.frank.shutdown)
        FakeModel.seen = []

    def run_terminal(self, *lines):
        out = io.StringIO()
        t = terminal.Terminal(f"http://127.0.0.1:{self.frank.server_port}", inp=io.StringIO("\n".join(lines) + "\n"),
                              out=out, colour=False)
        t.run({"model": "m:8b", "packs": 1})
        return out.getvalue()

    def test_a_session(self):
        text = self.run_terminal("how do I purify water", "/sources 1", "/new", "is boiling creek water enough",
                                 "/chats", "2", "/library off", "and solar stills?", "/rename Water things", "/quit")
        self.assertIn("  (O,O)   Frank\n", text)
        self.assertNotIn("assistant", text)
        self.assertIn("Boil it for one minute [1]", text)
        self.assertIn("Used: ", text)
        self.assertIn("Boil water for one minute to purify it", text)       # /sources 1
        self.assertIn("your earlier chats", text)
        self.assertIn("Recent chats", text)
        self.assertIn("Model only for this chat", text)
        listed = chats.listing()
        self.assertEqual(len(listed), 2)
        renamed = next(c for c in listed if c["title"] == "Water things")
        self.assertFalse(renamed["library"])
        self.assertEqual(len(chats.get(renamed["id"])["messages"]), 4)
        # what the model was sent: the earlier chat in the 2nd question; the 3rd had no library
        self.assertNotIn("EARLIER CHATS", FakeModel.seen[0]["messages"][0]["content"])
        self.assertIn("EARLIER CHATS", FakeModel.seen[1]["messages"][0]["content"])
        self.assertIn("NO LIBRARY", FakeModel.seen[2]["messages"][0]["content"])
        self.assertEqual(len(FakeModel.seen[2]["messages"]), 4)  # system + the opened chat's exchange + question

    def test_old_answers_about_frank_are_not_repeated(self):
        self.run_terminal("Can Frank generate videos from a picture?", "/quit")
        self.run_terminal("Can Frank generate videos from a picture?", "/quit")
        sent = FakeModel.seen[-1]["messages"]
        self.assertNotIn("EARLIER CHATS", sent[0]["content"])
        self.assertIn("ABOUT YOU", sent[0]["content"])

    def test_library_choices_are_kept_with_the_chat(self):
        with patch.dict("os.environ", KB_ONLINE="1"):
            text = self.run_terminal("thanks for the creek water", "/library", "is boiling enough", "/quit")
        self.assertEqual(text.count("Used: "), 2)  # one line under each answer
        self.assertNotIn("Boil water", FakeModel.seen[0]["messages"][-1]["content"])
        self.assertIn("Boil water", FakeModel.seen[1]["messages"][-1]["content"])  # once the library is always on
        self.assertIn("searched for every answer in this chat", text)
        self.assertEqual(chats.get(chats.listing()[0]["id"])["library"], "on")
        self.assertEqual(settings.load().get("terminal_think"), None)
        self.assertNotIn("model only", text)

    def test_new_chat_on_start_and_resume(self):
        self.run_terminal("how do I purify water", "/quit")
        text = self.run_terminal("/resume", "/quit")
        self.assertIn("Last chat: “how do I purify water”", text)
        self.assertIn("› how do I purify water", text)
        self.assertEqual(len(chats.listing()), 1)

    def test_commands_by_prefix_and_unknown(self):
        text = self.run_terminal("/th", "/think off", "/think auto", "/xyz", "/", "/quit")
        self.assertIn("Which one? /think, /thoughts", text)
        self.assertIn("Thinking first: only with /deep", text)
        self.assertEqual(settings.load()["terminal_think"], "auto")
        self.assertIn("No command /xyz.", text)
        self.assertIn("/resume", text)

    def test_chats_stay_off_answers_for_phones(self):
        self.run_terminal("how do I purify water", "/quit")
        with patch.object(server, "_is_local", return_value=False):
            self.run_terminal("is boiling creek water enough", "/quit")
        self.assertNotIn("EARLIER CHATS", FakeModel.seen[-1]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()


class SetupCommandTests(TerminalSessionTests):
    def test_setup_commands(self):
        text = self.run_terminal("/status", "/packs", "/packs 1", "/models", "/autopilot", "/remember the well is 40 m deep",
                                 "/memory", "/memory forget 1", "/memory", "/quit")
        self.assertIn("✓ Knowledge packs", text)
        self.assertRegex(text, r"/fix 1: ")
        self.assertIn("○ Frank help", text)                       # /packs 1 turned it off
        self.assertIn("m:8b", text)
        self.assertIn("(main)", text)
        self.assertIn("Autopilot off", text)
        self.assertIn("1 the well is 40 m deep", text)
        self.assertIn("Forgot: the well is 40 m deep", text)
        self.assertIn("doesn't remember anything", text)

    def test_exact_names_beat_prefixes(self):
        text = self.run_terminal("/models", "/model", "", "/quit")
        self.assertIn("Recommended, not installed", text)       # /models
        self.assertIn("Number (Enter keeps the current one)", text)  # /model

    def test_finished_jobs_are_announced(self):
        out = io.StringIO()
        t = terminal.Terminal(f"http://127.0.0.1:{self.frank.server_port}", inp=io.StringIO(""), out=out, colour=False)
        t.job_notices()                                        # first look: nothing old is announced
        self.app.builder.recent.appendleft({"id": "x", "label": "Build pack Survival", "ok": True,
                                            "message": "", "seconds": 125})
        t.job_notices()
        t.job_notices()                                        # only once
        self.assertEqual(out.getvalue().count("✓ Build pack Survival"), 1)
        self.assertIn("2 min", out.getvalue())

    def test_qr_code_when_available(self):
        from kb.terminal_setup import qr_lines
        lines = qr_lines("http://192.168.1.5:8765/pair?c=abc")
        self.assertGreater(len(lines), 10)
        self.assertTrue(all(set(l) <= set("█▀▄ ") for l in lines))


class DroppedFileTests(TerminalSessionTests):
    """Dropping a file on the window types its path; Enter sends it."""

    def setUp(self):
        super().setUp()
        self.files = Path(tempfile.mkdtemp())
        p = patch.object(library, "upload_folder", lambda: self.files / "added")
        p.start()
        self.addCleanup(p.stop)
        self.builds = []
        self.app._build_documents = lambda folder: self.builds.append(folder) or True
        self.one, self.two = self.files / "Dryer manual.md", self.files / "washer.txt"
        self.one.write_text("# Dryer\n\nThe thermal fuse is behind the back panel.")
        self.two.write_text("The drain pump filter is at the bottom.")

    def added(self):
        folder = self.files / "added"
        return sorted(f.name for f in folder.iterdir() if f.name != "pack.json") if folder.exists() else []

    def test_a_message_of_paths_is_recognised(self):
        dropped = terminal.dropped
        self.assertEqual(dropped(f'"{self.one}"'), [self.one])
        self.assertEqual(dropped(str(self.one)), [self.one])        # spaces, no quotes
        self.assertEqual(dropped(f'"{self.one}" {self.two}'), [self.one, self.two])
        for text in ("", "/status", "how do I clean a dryer vent?", f'what is in "{self.one}"',
                     str(self.files / "missing.pdf"), "Dryer manual.md", '"""'):
            self.assertEqual(dropped(text), [], text)

    def test_dropping_a_file_adds_it_after_a_yes(self):
        text = self.run_terminal(f'"{self.one}"', "y", "/quit")
        self.assertIn("Add Dryer manual.md to your documents?", text)
        self.assertEqual(self.added(), ["Dryer manual.md"])
        self.assertEqual(len(self.builds), 1)
        self.assertTrue(self.one.exists())
        self.assertEqual(FakeModel.seen, [])                        # not a question

    def test_no_adds_nothing(self):
        self.assertIn("Not added.", self.run_terminal(f'"{self.one}"', "n", "/quit"))
        self.assertEqual(self.added(), [])

    def test_two_files_and_a_kind_frank_cannot_read(self):
        word = self.files / "letter.docx"
        word.write_bytes(b"x")
        text = self.run_terminal(f'"{self.one}" "{self.two}" "{word}"', "y", "/quit")
        self.assertIn("can't read letter.docx", text)
        self.assertIn("Add these 2 files", text)
        self.assertEqual(self.added(), ["Dryer manual.md", "washer.txt"])

    def test_a_file_without_text_is_announced(self):
        out = io.StringIO()
        t = terminal.Terminal(f"http://127.0.0.1:{self.frank.server_port}", inp=io.StringIO(""), out=out, colour=False)
        t.job_notices()
        self.app.builder.recent.appendleft({"id": "x", "label": "My documents/From the chat", "ok": True,
                                            "message": "", "seconds": 5, "unread": ["scan.pdf"]})
        t.job_notices()
        self.assertIn("found too little text in scan.pdf", out.getvalue())

    def test_status_shows_the_page_a_scan_is_at(self):
        t = terminal.Terminal("http://127.0.0.1:9", inp=io.StringIO(""), out=io.StringIO(), colour=False)
        line = t.jobs_line({"current": {"label": "Docs", "progress": "OCR my scan.pdf: 40/576 pages", "elapsed": 120}})
        self.assertIn("page 40 of 576, 2 min", line)


class QuickAnswerTests(TerminalSessionTests):
    def test_library_inventory_is_instant_and_self_questions_skip_thinking(self):
        text = self.run_terminal("Give me an inventory of your library", "//what packs do you have", "/quit")
        self.assertIn("Your library", text)
        self.assertIn("Frank's own list, no model needed", text)
        self.assertEqual(len(FakeModel.seen), 1)                    # only the // question reached the model
        self.assertNotEqual(FakeModel.seen[0].get("reasoning_effort"), "high")
