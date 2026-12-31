import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import picture, settings, terminal

# Stands in for the picture program: prints its kind of progress, then writes (or doesn't write) the file.
FAKE = """
import sys, time
out = sys.argv[sys.argv.index("-o") + 1]
print("|####   | 138/386 -   3.05GB/s", flush=True)
for n in (1, 2, 3):
    print(f"\\r |##  | {n}/3 -   2.76s/it - ETA 00:19", end="", flush=True); time.sleep(0.03)
MODE
"""


class PictureCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        for name, value in (("DATA_ROOT", self.root), ("DATA_DIR", self.root), ("FILE", self.root / "frank-settings.json"),
                            ("LEGACY_FILE", self.root / "offlm-settings.json")):
            p = patch.object(settings, name, value)
            p.start()
            self.addCleanup(p.stop)

    def program(self, mode="open(out, 'wb').write(b'png')"):
        real = picture._command
        script = FAKE.replace("MODE", mode)

        def command(*a):
            self.args = real(*a)
            return [sys.executable, "-c", script, *self.args[1:]]
        for p in (patch.object(picture, "available", return_value=True), patch.object(picture, "_command", command)):
            p.start()
            self.addCleanup(p.stop)


class RequestTests(unittest.TestCase):
    def test_size_is_an_option_not_a_word_in_the_description(self):
        self.assertEqual(picture.read_request("-wide a red truck"), ("wide", "a red truck"))
        self.assertEqual(picture.read_request("a red truck --tall"), ("tall", "a red truck"))
        self.assertEqual(picture.read_request("small dog in a wide field"), ("square", "small dog in a wide field"))
        self.assertEqual(picture.read_request("-small"), ("small", ""))


    def test_plain_requests_for_a_picture(self):
        for text, want in (("Draw me a picture of an old barn.", "an old barn"), ("can you make an image of a fox?", "a fox"),
                           ("Can you draw pictures?", ""), ("can you draw?", "")):
            self.assertEqual(picture.asked_for(text), want, text)
        for text in ("How do I make a picture frame?", "draw a wiring diagram for a relay", "Can you make a list?",
                     "how do I create an image of a disk", "make a script that draws a picture of a fox"):
            self.assertIsNone(picture.asked_for(text), text)


class MakeTests(PictureCase):
    def test_a_picture_is_saved_under_its_description(self):
        self.program()
        steps = []
        first = picture.make('A "red" truck: by/the lake', "wide", seed=7, on_step=lambda n, of: steps.append((n, of)))
        second = picture.make('A "red" truck: by/the lake')
        self.assertEqual(first.parent, self.root / "Pictures")
        self.assertRegex(first.name, r"^\d{4}-\d\d-\d\d A red truck by the lake\.png$")
        self.assertTrue(second.name.endswith("lake (2).png"), second.name)
        self.assertEqual(steps[-1], (3, 3))
        self.assertTrue(all(of == 3 for _, of in steps), "loading progress isn't drawing progress")
        self.assertEqual(len(list(first.parent.iterdir())), 2)

    def test_the_description_is_one_argument_whatever_it_contains(self):
        self.program()
        picture.make('x" -o C:/evil.png & del *', "square")
        self.assertEqual(self.args[-1], 'x" -o C:/evil.png & del *')
        self.assertEqual(self.args[-2], "-p")

    def test_stopping_and_failing_leave_no_file(self):
        self.program("time.sleep(30)")
        with self.assertRaises(picture.Stopped):
            picture.make("a truck", stopped=lambda: True)
        self.assertEqual(list((self.root / "Pictures").iterdir()), [])

    def test_the_reason_is_given_in_plain_words(self):
        self.program("print('CUDA error: out of memory'); sys.exit(1)")
        with self.assertRaisesRegex(RuntimeError, "enough free memory"):
            picture.make("a truck")

    def test_a_download_that_is_not_the_right_file_is_thrown_away(self):
        dest = self.root / "model.gguf"
        with patch.object(picture.urllib.request, "urlopen", return_value=io.BytesIO(b"something else")), \
                patch("builtins.print"), self.assertRaises(SystemExit):
            picture._fetch("https://example.org/x", dest, "0" * 64)
        self.assertEqual([p for p in self.root.iterdir() if "model" in p.name], [])


class CommandTests(PictureCase):
    def run_terminal(self, *lines):
        out = io.StringIO()
        t = terminal.Terminal("http://127.0.0.1:9", inp=io.StringIO(), out=out, colour=False)
        for line in lines:
            self.assertTrue(t.command(line))
        return out.getvalue()

    def test_draws_and_draws_again(self):
        self.program()
        text = self.run_terminal("/picture again", "/picture", "/picture -tall a lighthouse", "/picture again")
        self.assertIn("Nothing to draw again yet", text)
        self.assertIn("Say what to draw", text)
        self.assertIn("a lighthouse.png", text)
        self.assertIn("a lighthouse (2).png", text)
        self.assertEqual(self.args[self.args.index("-W") + 1], "768")

    def test_without_the_program_it_says_so(self):
        with patch.object(picture, "available", return_value=False):
            self.assertIn("aren't set up on this drive", self.run_terminal("/picture a truck"))


if __name__ == "__main__":
    unittest.main()
