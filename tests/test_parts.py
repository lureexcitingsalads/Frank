import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import parts, settings, terminal

SIZE = "size: 40 x 20 x 5\npieces: 1\nholes: 0"
WRONG = "```openscad\nwrong();\n```"
BLOCK = "Here:\n```openscad\ncube([40, 20, 5]);\n```\nDone."


def stl(path: Path, boxes, skip: int = 0):
    """A binary .stl of boxes, each (x, y, z, width, depth, height); ``skip`` leaves triangles out."""
    faces = []
    for x, y, z, w, d, h in boxes:
        p = [(x + w * (i & 1), y + d * (i >> 1 & 1), z + h * (i >> 2 & 1)) for i in range(8)]
        for a, b, c, e in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
            faces += [(p[a], p[b], p[c]), (p[a], p[c], p[e])]
    faces = faces[skip:]
    path.write_bytes(b"\0" * 80 + struct.pack("<I", len(faces)) + b"".join(
        struct.pack("<12fH", 0, 0, 0, *(n for corner in f for n in corner), 0) for f in faces))


class PartCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        for name, value in (("DATA_ROOT", self.root), ("DATA_DIR", self.root), ("FILE", self.root / "frank-settings.json"),
                            ("LEGACY_FILE", self.root / "offlm-settings.json")):
            p = patch.object(settings, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.ran = []
        for p in (patch.object(parts, "available", return_value=True), patch.object(parts, "_openscad", self.openscad)):
            p.start()
            self.addCleanup(p.stop)

    def openscad(self, args, stopped=lambda: False):
        """Stands in for OpenSCAD: a design with "bad" in it fails, any other is a 40 x 20 x 5 box."""
        self.ran.append(args)
        out, code = Path(args[args.index("-o") + 1]), Path(args[-1]).read_text(encoding="utf-8")
        if "bad" in code:
            return 0, "WARNING: Ignoring unknown module 'bad' in file x.scad, line 1\n"
        stl(out, [(0, 0, 0, 40, 20, 7 if "wrong" in code else 5)]) if out.suffix == ".stl" else out.write_bytes(b"png")
        return 0, "Geometries in cache: 1\n"

    def files(self):
        return sorted(p.suffix for p in (self.root / "Parts").iterdir())


class MeasureTests(PartCase):
    def test_size_volume_and_pieces_come_from_the_file(self):
        f = self.root / "x.stl"
        stl(f, [(0, 0, 0, 40, 20, 5), (50, 0, 0, 10, 10, 2)])
        shape = parts.measure(f)
        self.assertEqual((shape.size, shape.pieces, shape.closed, shape.holes), ((60, 20, 5), 2, True, 0))
        self.assertAlmostEqual(shape.volume, 4200, places=2)
        self.assertEqual(shape.words(), "60 × 20 × 5 mm, 2 separate pieces")
        stl(f, [(0, 0, 0, 40, 20, 5)], skip=1)
        self.assertFalse(parts.measure(f).closed)
        stl(f, [])
        with self.assertRaises(parts.Failed):
            parts.measure(f)


class MakeTests(PartCase):
    def make(self, *replies, **kw):
        self.asked, self.thought, left = [], [], [kw.pop("size", SIZE), *replies]

        def write(messages, think):
            self.asked.append(messages)
            self.thought.append(think)
            return left.pop(0)
        return parts.make("a 40 x 20 x 5 plate", write, **kw)

    def test_a_part_that_measures_right_is_done(self):
        path, code, shape, differs = self.make(BLOCK)
        self.assertRegex(path.name, r"^\d{4}-\d\d-\d\d a 40 x 20 x 5 plate\.stl$")
        self.assertEqual((code, shape.size, self.files()), ("cube([40, 20, 5]);", (40, 20, 5), [".png", ".scad", ".stl"]))
        self.assertEqual(differs, "")

    def test_the_numbers_are_worked_out_without_the_design_and_compared_here(self):
        _, code, _, differs = self.make(WRONG, BLOCK)
        self.assertEqual(len(self.asked[0]), 2)
        self.assertEqual(self.thought, [True, False, False])
        self.assertIn("It measures 40 × 20 × 7 mm, but the request adds up to 5 × 20 × 40 mm", self.asked[2][-1]["content"])
        self.assertEqual((code, differs), ("cube([40, 20, 5]);", ""))

    def test_arguing_in_the_comments_means_think_first(self):
        doubt = "```\n" + "// So the side is at y = 30? No, that would make it wider.\n" * 15 + "wrong();\n```"
        _, code, _, _ = self.make(doubt, BLOCK)
        self.assertEqual((code, self.thought), ("cube([40, 20, 5]);", [True, False, True]))

    def test_a_difference_that_stays_is_told(self):
        for replies in ((WRONG, WRONG, SIZE, "KEEP"), (WRONG, WRONG, SIZE, WRONG, WRONG),
                        (WRONG, "```\nbad();\n```", SIZE, *["```\nbad();\n```"] * 2)):
            self.assertIn("40 × 20 × 7", self.make(*replies)[3])
            self.assertEqual(self.thought, [True, False, False, True, True, False][:len(replies) + 1])
        self.assertEqual(self.make(WRONG, size="size: ? x ? x 5\npieces: 1")[3], "", "open measurements aren't compared")

    def test_a_sum_that_was_wrong_is_worked_out_again(self):
        _, code, _, differs = self.make(BLOCK, BLOCK, SIZE + "\nvolume: 40*20*5", size="size: 40 x 20 x 5\nvolume: 40*20*2")
        self.assertEqual((code, differs), ("cube([40, 20, 5]);", ""))
        self.assertEqual(self.asked[3], self.asked[0])
        self.assertIn("It has 4.00 cm³ of material, but the request adds up to 1.60 cm³.", self.asked[2][-1]["content"])

    def test_fractions_of_an_inch(self):
        for text, want in (("2 x 1 x 1/4 inch", "2 x 1 x 0.25 inch"), ('a 1 1/2" pipe', 'a 1.5" pipe'), ("1-3/8 in", "1.375 in"),
                           ("a 1/4-20 bolt", "a 1/4-20 bolt"), ("on 12/31/2026", "on 12/31/2026")):
            self.assertEqual(parts.decimals(text), want)

    def test_reading_the_numbers(self):
        self.assertEqual(parts.read_numbers("Size: 50.8 x 25.4 × 6.35 mm\nPieces: 2\nholes: ?"),
                         {"size": [6.35, 25.4, 50.8], "pieces": 2})
        self.assertAlmostEqual(parts.read_numbers("size: 40 x 40 x 12\nvolume: pi/4*(40^2*12 - 36^2*10) mm³")["volume"], 4900.9, places=1)
        self.assertNotIn("volume", parts.read_numbers("size: 10 x 10 x 10\nvolume: 10*10*20"), "more than fits in the size")
        for text in ("?", "9**9**9", "__import__('os')", "(1", "2/0", "length*3", "1e400", "sqrt(-1)", "(-8)^0.5", ""):
            self.assertIsNone(parts.work_out(text), text)
        self.assertEqual(parts.work_out("2×3² − sqrt(4) = 16"), 16)
        self.assertEqual(parts.difference({"volume": 4000}, parts.Shape((40, 20, 5), 3970, 1, True)), "")
        self.assertEqual(parts.difference({"volume": 4000}, parts.Shape((40, 20, 5), 3900, 1, True)),
                         "It has 3.90 cm³ of material, but the request adds up to 4.00 cm³.")
        shape = parts.Shape((60, 20, 5), 1, 2, True, 1)
        self.assertEqual(parts.difference({"size": [5, 20, 60.1], "pieces": 2, "holes": 1}, shape), "")
        self.assertEqual(parts.difference({"size": [5, 20, 30], "pieces": 2}, shape), "")
        self.assertEqual(parts.difference({"pieces": 1, "holes": 4}, shape),
                         "It came out as 2 separate pieces instead of 1. It has 1 hole that goes right through instead of 4.")

    def test_a_warning_goes_back_to_the_model(self):
        # OpenSCAD leaves out what it doesn't know and carries on, so a warning means something is missing.
        _, code, _, _ = self.make("```\nbad();\n```", BLOCK)
        self.assertIn("unknown module 'bad'", self.asked[2][-1]["content"])
        self.assertEqual(code, "cube([40, 20, 5]);")

    def test_a_model_that_repeats_itself_is_cut_off(self):
        line = "// the width is the width of the plate plus the width of the wall\n"
        self.assertTrue(parts.stuck("cube(1);\n" + line * 60))
        self.assertFalse(parts.stuck("".join(f"translate([{n}, 0, 0]) cylinder(d = {n + 2}, h = 9);\n" for n in range(90))))

    def test_nothing_is_left_when_it_fails_or_is_stopped(self):
        with self.assertRaisesRegex(parts.Failed, "unknown module"):
            self.make(*["```\nbad();\n```"] * parts.TRIES)
        self.assertEqual(self.files(), [])
        with self.assertRaises(parts.Stopped):
            self.make(WRONG, BLOCK, stopped=lambda: len(self.asked) == 3)
        self.assertEqual(self.files(), [])

    def test_a_change_keeps_the_old_part(self):
        self.make(BLOCK)
        self.make(BLOCK, code="cube(1);", change="5 mm taller")
        self.assertIn("5 mm taller", self.asked[0][1]["content"])
        self.assertIn("cube(1);", self.asked[1][2]["content"])
        self.assertIn("5 mm taller", self.asked[1][3]["content"])
        self.assertEqual(len(self.files()), 6)

    def test_a_private_part_stays_out_of_the_parts_folder(self):
        path, *_ = self.make(BLOCK, private=True)
        self.assertEqual(path.parent, self.root / "private pictures")
        self.assertNotIn("plate", path.name)
        self.assertFalse((self.root / "Parts").exists())


class AskedTests(unittest.TestCase):
    def test_plain_requests(self):
        self.assertEqual(parts.asked_for("Design a 3D printed bracket for a 20 mm pipe."), "bracket for a 20 mm pipe")
        self.assertEqual(parts.asked_for("can you make me a 3d model of a 30 mm knob?"), "a 30 mm knob")
        for text in ("How do I design a 3D printed bracket?", "make a 3D printer", "What is 3D printing?",
                     "design a bracket", "make a 3d printer enclosure list"):
            self.assertIsNone(parts.asked_for(text), text)


class CommandTests(PartCase):
    def test_part_then_change(self):
        out, sent = io.StringIO(), []
        t = terminal.Terminal("http://127.0.0.1:9", inp=io.StringIO(), out=out, colour=False)

        def answer(req, timeout):
            sent.append(json.loads(req.data))
            reply = SIZE if len(sent) % 2 else BLOCK
            return io.BytesIO(f"event: token\ndata: {json.dumps(reply)}\n\nevent: done\ndata: {{}}\n\n".encode())
        with patch.object(terminal.urllib.request, "urlopen", answer):
            for line in ("/part change taller", "/part", "/part a 40 x 20 x 5 plate", "/part change", "/part change taller"):
                self.assertTrue(t.command(line))
        text = out.getvalue()
        for words in ("No part to change yet", "Say what to make", "plate.stl", "It measures 40 × 20 × 5 mm.",
                      "Say what to change", "taller.stl"):
            self.assertIn(words, text)
        self.assertEqual([s["think"] for s in sent], [True, False] * 2)
        self.assertIn("taller", sent[3]["messages"][-1]["content"])

    def test_the_thinking_is_on_screen_unless_turned_off(self):
        def answer(req, timeout):
            return io.BytesIO("".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in (
                ("routed", {}), ("think", "\nFirst the "), ("think", "walls."), ("token", "Two mm."), ("done", {}))).encode())
        for use in (lambda t: t.ask("How thick?"), lambda t: t.design([], True, lambda s: None, lambda: False, [])):
            for line, shown in (("/thoughts on", True), ("/thoughts off", False)):
                out = io.StringIO()
                t = terminal.Terminal("http://127.0.0.1:9", inp=io.StringIO(), out=out, colour=False)
                t.command(line)
                with patch.object(terminal.urllib.request, "urlopen", answer), patch.object(t, "save"):
                    use(t)
                self.assertEqual("  First the walls.\n" in out.getvalue(), shown, out.getvalue())
        self.assertIs(settings.load()["terminal_thoughts"], False)
        t.command("/thoughts")
        self.assertIn("without visible thinking", out.getvalue())

    def test_endless_thinking_is_cut_off(self):
        t, sent = terminal.Terminal("http://127.0.0.1:9", inp=io.StringIO(), out=io.StringIO(), colour=False), []

        def answer(req, timeout):
            sent.append(json.loads(req.data)["think"])
            event = ("think", "round and round " * 50) if sent[-1] else ("token", "done")
            return io.BytesIO(f"event: {event[0]}\ndata: {json.dumps(event[1])}\n\n".encode() * (99 if sent[-1] else 1))
        with patch.object(terminal.urllib.request, "urlopen", answer):
            self.assertEqual(t.design([], True, lambda s: None, lambda: False, []), "done")
        self.assertEqual(sent, [True, False])


if __name__ == "__main__":
    unittest.main()
