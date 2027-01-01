"""/private: answers as usual, and afterwards nothing of the chat is anywhere on the drive."""
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import chats, gaps, picture, research, server, settings, web
from tests.test_terminal import FakeModel, TerminalSessionTests as Session

SECRET = "zebrafish"


class PrivateChatTests(unittest.TestCase):
    def setUp(self):
        Session.setUp(self)
        p = patch.object(research, "_dir", lambda: Path(settings.DATA_DIR) / "research")
        p.start()
        self.addCleanup(p.stop)

    run_terminal = Session.run_terminal

    def traces(self, word=SECRET):
        return [str(f) for f in Path(settings.DATA_DIR).rglob("*") if f.is_file()
                and (word in f.name or word.encode() in f.read_bytes())]

    def test_nothing_is_left(self):
        settings.update(memory_auto_capture=True)
        with patch.object(server, "_auto_capture_memory") as memory, \
                patch.object(gaps, "covered", return_value=False):
            text = self.run_terminal("/private", f"remember that my {SECRET} tank leaks", f"/remember my {SECRET}",
                                     f"/rename {SECRET}", f"/gaps add {SECRET} tank", "is it bad", "/quit")
            self.assertFalse(memory.called)
        self.assertIn("Nothing is saved", text)
        self.assertIn("Boil it for one minute", text)
        self.assertEqual(text.count("nothing was done"), 3)
        self.assertNotIn("noted in /gaps", text)
        self.assertIn("Private chat wiped", text)
        self.assertNotIn("Your chats are saved", text)
        self.assertEqual((chats.listing(), research.queue(), self.traces()), ([], [], []))
        self.assertIn(SECRET, str(FakeModel.seen[1]["messages"]), "the chat itself still remembers")
        self.assertFalse([k for k in self.app.embedder._cache if k[0] == "q"])

    def test_the_same_chat_without_private_is_kept(self):
        with patch.object(gaps, "covered", return_value=False):
            self.run_terminal(f"why does my {SECRET} tank leak", "/quit")
        self.assertEqual(len(chats.listing()), 1)
        self.assertEqual(len(research.queue()), 1)
        self.assertTrue(self.traces())

    def test_new_ends_it_and_the_next_chat_is_saved(self):
        text = self.run_terminal("/private", f"my {SECRET} tank", "/new", "how do I purify water", "/quit")
        self.assertIn("Private chat wiped", text)
        self.assertEqual([c["title"] for c in chats.listing()], ["how do I purify water"])
        self.assertNotIn(SECRET, str(FakeModel.seen[-1]["messages"]))
        self.assertEqual(self.traces(), [])

    def test_the_models_memory_is_cleared(self):
        loaded = [["m:8b"], []]
        with patch.object(server.ollama_api, "loaded", side_effect=lambda url: loaded.pop(0) if loaded else []), \
                patch.object(server.ollama_api, "unload") as unload:
            self.assertTrue(self.app.end_private(again=False))
        unload.assert_called_once_with("m:8b", self.app.url)

    def test_web_pages_are_not_kept_and_offline_means_offline(self):
        seen = []

        def lookup(q, packs_dir, skip_hosts=(), opener=None, keep_pages=True, read=None):
            seen.append(keep_pages)
            return [], {"state": "ok", "pages": 0, "searched": 0}
        with patch.dict("os.environ", KB_ONLINE="1"), patch.object(web, "enabled", return_value=True), \
                patch.object(web, "lookup", lookup), patch.object(gaps, "covered", return_value=False):
            self.run_terminal("/private", f"how do I fix a leaking {SECRET} tank", "/quit")
            self.assertEqual(seen, [False])
            self.run_terminal("/private offline", f"how do I fix a leaking {SECRET} tank", "/quit")
            self.assertEqual(seen, [False])
            self.run_terminal(f"how do I fix a leaking {SECRET} tank", "/quit")
            self.assertEqual(seen, [False, True])

    def test_pictures_go_with_it(self):
        def make(what, size, on_step=None, stopped=None, private=False, source=None):
            f = picture._name(what, private)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"png")
            made.append(f)
            return f
        made = []
        with patch.object(picture, "available", return_value=True), patch.object(picture, "make", make):
            text = self.run_terminal("/private", f"/picture a {SECRET}", "/quit")
        self.assertRegex(made[0].name, r"^picture \d+\.png$")
        self.assertFalse(made[0].exists())
        self.assertIn("Deleted when this chat ends", text)
        # the window was closed in the middle: the next start clears what was left
        picture.private_folder().mkdir()
        (picture.private_folder() / "picture 1.png").write_bytes(b"x")
        self.run_terminal("/quit")
        self.assertFalse(picture.private_folder().exists())

    def test_dropped_files_are_not_added(self):
        f = Path(settings.DATA_DIR) / "note.txt"
        f.write_text("hello")
        text = self.run_terminal("/private", f'"{f}"', "/quit")
        self.assertIn("nothing was added", text)


if __name__ == "__main__":
    unittest.main()
