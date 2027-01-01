"""Frank's owl: he moves where he stands, and never touches anything else on the screen."""
import io
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import llm, owl, terminal


class Screen:
    """Just enough of a terminal to see what he does to it: 100 x 30, scrolling."""

    def __init__(self):
        self.rows, self.x, self.y, self.kept = [""], 0, 0, (0, 0)

    def write(self, text):
        for m in re.finditer(r"\x1b\[(\d*)([A-Za-z])|\x1b([78])|\x1b\[[\d;]*m|(.|\n|\r)", text, re.S):
            n, code, keep, ch = m.groups()
            if keep:
                self.kept = (self.x, self.y) if keep == "7" else self.kept
                self.x, self.y = self.kept
            elif code == "A":
                self.y = max(0, self.y - int(n))
            elif code == "B":
                self.y += int(n)
            elif code == "G":
                self.x = int(n) - 1
            elif code == "J":
                self.rows[self.y] = self.rows[self.y][:self.x]
                del self.rows[self.y + 1:]
            elif code == "K":
                self.rows[self.y] = ""
            elif ch == "\n":
                self.x, self.y = 0, self.y + 1
                self.rows += [""] * (self.y + 1 - len(self.rows))
            elif ch == "\r":
                self.x = 0
            elif ch:
                row = self.rows[self.y].ljust(self.x)
                self.rows[self.y] = row[:self.x] + ch + row[self.x + 1:]
                self.x += 1

    def flush(self):
        pass

    def text(self):
        return "\n".join(r.rstrip() for r in self.rows)


class OwlTests(unittest.TestCase):
    def setUp(self):
        for name, value in (("size", lambda: (100, 30)), ("cursor", lambda read=None: None)):
            p = patch.object(owl, name, value)
            p.start()
            self.addCleanup(p.stop)
        for cls in (owl.Owl, owl.Walking):  # the tests move him themselves
            p = patch.object(cls, "_live", lambda self: None)
            p.start()
            self.addCleanup(p.stop)
        self.screen = Screen()
        self.out = terminal.Out(self.screen, True)

    def test_he_moves_where_he_stands_and_the_rest_stays(self):
        self.out.line("before")
        o = owl.Owl(self.out, "1")
        o.stand(["", "Frank"])
        self.out.write("\n  the answer\n  half a li")
        for looks in (owl.BLINK, owl.LEFT, owl.RIGHT, owl.FRONT):
            self.assertTrue(o.draw(looks))
            art = [f"{row:<10}Frank" if i == 1 else row for i, row in enumerate(looks)]
            self.assertEqual(self.screen.text(), "\n".join(["before", *art, "", "  the answer", "  half a li"]))
        self.out.write("ne")
        self.assertTrue(self.screen.text().endswith("half a line"))

    def test_he_stands_still_when_his_place_is_not_certain(self):
        for happened in ("x" * 101, "\n" * 27, "\x1b[H\x1b[2J"):
            o = owl.Owl(self.out, "1")
            o.stand()
            self.out.write(happened)
            self.assertFalse(o.draw(owl.BLINK), repr(happened[:5]))
        o.stand()
        with patch.object(owl, "size", lambda: (80, 30)):
            self.assertFalse(o.draw(owl.BLINK))
        o.stand()
        with patch.object(owl, "cursor", lambda read=None: "some text" if read else (2, 9)):
            self.assertFalse(o.draw(owl.BLINK))

    def test_typing_at_the_prompt_stops_him_with_his_eyes_open(self):
        o, at = owl.Owl(self.out, "1"), [(2, 6)]
        with patch.object(owl, "cursor", lambda read=None: o.looks[1] if read else at[0]):
            o.stand()
            self.out.write("\n› ")
            o.wait_for_typing()
            self.assertTrue(o.draw(owl.BLINK))
            at[0] = (5, 6)
            self.assertFalse(o.draw(owl.LEFT))
        self.assertIn("(O,O)", self.screen.text())
        self.assertFalse(o.alive)

    def test_he_walks_along_under_the_thinking_and_leaves_no_trace(self):
        walk = owl.Walking(self.out, "1", "2", lambda: "Thinking… 3s")
        walk.start()
        for piece in ("  First", " this.\n", "  Then th", "at 🔥."):
            self.out.write(piece)
        self.assertEqual(self.screen.text(), "  First this.\n  Then that 🔥.\n\n   ,_,\n  (O,O)   Thinking… 3s\n  (   )\n  -\"-\"-")
        walk.stop()
        self.assertEqual(self.screen.text(), "  First this.\n  Then that 🔥.")

    def test_plain_output_gets_no_codes(self):
        out = terminal.Out(io.StringIO(), False)
        owl.Owl(out, "1").stand(["", "Frank"])
        owl.Walking(out, "1", "2", lambda: "").start()
        out.write("x")
        self.assertEqual(out.stream.getvalue(), '   ,_,\n  (O,O)   Frank\n  (   )\n  -"-"-\nx')


class CirclesTests(unittest.TestCase):
    def words_until(self, text):
        c, n = llm.Circles(), 0
        for piece in re.findall(r"\S+\s*", text):
            n += 1
            if c.feed(piece):
                return n
        return None

    def test_going_round_is_noticed(self):
        self.assertLess(self.words_until("Wait, maybe it is the other one. Let me check that again. " * 100), 200)
        log = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8").split()
        self.assertLess(self.words_until(" ".join(log[:400] * 10)), 1000)

    def test_ready_to_answer_again_and_again_is_noticed(self):
        words = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8").split()
        says = ["Final Polish: start with the fix.", "Let's write it.", "One last check on the figure.", "I'm ready.",
                "I will output the response now.", "One small detail."]
        text = lambda n: " ".join(" ".join(words[i * 60:i * 60 + 60]) + " " + s for i, s in enumerate(says[:n]))
        self.assertIsNone(self.words_until(text(4)))
        self.assertLess(self.words_until(text(6)), 340)

    def test_long_thinking_and_a_draft_written_twice_are_fine(self):
        for name in ("README.md", "HANDOFF.md", "PROJECT_LOG.md", "kb/server.py", "kb/terminal.py"):
            text = (Path(__file__).parents[1] / name).read_text(encoding="utf-8")
            self.assertIsNone(self.words_until(text), name)
        log = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8").split()
        self.assertIsNone(self.words_until(" ".join(log[:800] * 2)))


if __name__ == "__main__":
    unittest.main()
