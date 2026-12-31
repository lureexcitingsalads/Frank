"""OCR for scanned PDFs: column reading order, page labelling, and resumable caching."""
import glob
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import ocr


class ReadingOrderTests(unittest.TestCase):
    def test_two_columns_are_read_one_after_the_other(self):
        W = 1000
        boxes = [(50, 10, 950, 40, "HEADLINE ACROSS THE PAGE"),
                 (50, 60, 450, 80, "left one"), (550, 60, 950, 80, "right one"),
                 (55, 90, 450, 110, "left two"), (550, 90, 950, 110, "right two"),
                 (50, 300, 950, 330, "SECOND HEADLINE ACROSS THE PAGE"),
                 (50, 340, 450, 360, "left three"), (550, 340, 950, 360, "right three")]
        self.assertEqual(ocr.reading_order(boxes, W),
                         ["HEADLINE ACROSS THE PAGE", "left one", "left two", "right one", "right two",
                          "SECOND HEADLINE ACROSS THE PAGE", "left three", "right three"])

    def test_single_column_stays_top_to_bottom(self):
        boxes = [(100, 50, 600, 70, "b"), (100, 10, 600, 30, "a"), (120, 90, 600, 110, "c")]
        self.assertEqual(ocr.reading_order(boxes, 1000), ["a", "b", "c"])


WORDS = ("the a of to and is with blade many teeth saw blades are most effective when sharp soak in "
         "turpentine general purpose transmission relationship crosscut cut").split()


class TidyTests(unittest.TestCase):
    def setUp(self):
        costs = {w: math.log((i + 1) * math.log(len(WORDS))) for i, w in enumerate(WORDS)}
        p = patch.object(ocr, "_costs", costs)
        p.start()
        self.addCleanup(p.stop)

    def test_runs_of_words_are_split_keeping_their_letters(self):
        self.assertEqual(ocr.split_run("bladewithmanyteeth"), "blade with many teeth")
        self.assertEqual(ocr.split_run("Sawbladesaremost"), "Saw blades are most")
        page = "The rescuer uses the Heimlich manoeuvre. Boil the decoction in a deadfall camp. " + "Then sit down with all the others and wait for them to come back to you. " * 8
        self.assertEqual(ocr.split_runs(page), page)  # well spaced: a long unknown word is a word
        self.assertIn("blade with many teeth", ocr.split_runs(page + "Use a bladewithmanyteeth here."))
        self.assertIn("the blade", ocr.split_runs(page + "Now sharpen theblade well."))
        self.assertEqual(ocr.split_run("transmission"), "transmission")  # a real word stays whole
        self.assertEqual(ocr.split_run("Tnuckosinouoret"), "Tnuckosinouoret")  # junk isn't chopped into letters

    def test_fractions_and_decimals(self):
        for scanned, printed in (("boil for 11/2 hours", "boil for 1 1/2 hours"), ("4m (131/2ft)", "4m (13 1/2ft)"), ("(21/zin)", "(2 1/2in)"),
                                 ("up to 1·5m", "up to 1.5m"), ("23/4 cups", "2 3/4 cups")):
            self.assertEqual(ocr.mend_numbers(scanned), printed)
        for fine in ("1/2in", "3/4 full", "on 11/2/2009", "open 24/7", "11/16 spanner", "1.25cm (1/2in)", "ratio 1/20"):
            self.assertEqual(ocr.mend_numbers(fine), fine)

    def test_junk_lines_go_and_broken_words_are_joined(self):
        page = ("Sawbladesaremost effective when sharp.\n68 12\nfeSunrue WIARD WZARD THE\n"
                "Soak the blade in turpen-\ntine. A general-\npurpose blade.\nModel 1050-B, 3/8 in. x 24 in.")
        self.assertEqual(ocr.tidy(page), "Saw blades are most effective when sharp.\nSoak the blade in turpentine"
                                         ". A general-\npurpose blade.\nModel 1050-B, 3/8 in. x 24 in.")

    def test_nothing_changes_without_the_word_list(self):
        with patch.object(ocr, "_costs", {}):
            self.assertEqual(ocr.tidy("bladewithmanyteeth\n68 12"), "bladewithmanyteeth\n68 12")


class FolderScanTests(unittest.TestCase):
    def test_folders_report_how_many_pdfs_they_hold(self):
        from kb import library
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "packs-src" / "popular-mechanics" / "1950s").mkdir(parents=True)
            (d / "packs-src" / "popular-mechanics" / "1950s" / "1953-01.PDF").write_bytes(b"x")
            (d / "packs-src" / "popular-mechanics" / "1954-02.pdf").write_bytes(b"x")
            (d / "packs-src" / "notes").mkdir()
            (d / "packs-src" / "notes" / "a.md").write_text("# A")
            with patch.object(library, "APP_DIR", d), patch.object(library, "library_roots", lambda _: []):
                found = {s["label"]: s["pdfs"] for s in library.discover(d / "packs", [])}
        self.assertEqual(found, {"packs-src/notes": 0, "packs-src/popular-mechanics": 2})


def _fonts():
    return glob.glob("/usr/share/fonts/**/*.ttf", recursive=True) + glob.glob("C:/Windows/Fonts/arial.ttf")


@unittest.skipUnless(ocr.available() and _fonts(), "OCR reader or a font isn't installed here")
class ScannedPdfTests(unittest.TestCase):
    def make_scan(self, path):
        from PIL import Image, ImageDraw, ImageFont
        font = ImageFont.truetype(_fonts()[0], 28)
        img = Image.new("RGB", (1700, 2200), "white")
        d = ImageDraw.Draw(img)
        for i, line in enumerate(["To sharpen a chisel, flatten the back", "on a coarse stone, then hone the bevel",
                                  "at 25 degrees with a honing guide."]):
            d.text((150, 200 + i * 50), line, font=font, fill="black")
        img.save(path, "PDF", resolution=200)

    def test_scanned_pages_become_searchable_and_are_cached(self):
        from kb import packs
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            pdf = d / "issue.pdf"
            self.make_scan(pdf)
            with patch.object(ocr, "_cache_dir", lambda: d / "cache"):
                sections = packs._read_pdf(pdf)
                self.assertEqual(sections[0][0], "Page 1 (scanned; read by OCR)")
                self.assertIn("honing guide", sections[0][1])
                self.assertTrue(list((d / "cache").glob("*.json")))
                with patch.object(ocr, "_get_engine", side_effect=AssertionError("should use the cache")):
                    self.assertEqual(packs._read_pdf(pdf), sections)



class BundledWordListTests(unittest.TestCase):
    def test_word_list_ships_with_frank_and_splits_runs(self):
        # Bundled because the drive's portable Python can't build the wordninja package.
        self.assertTrue(ocr.WORD_LIST.exists())
        old, ocr._costs = ocr._costs, None
        try:
            self.assertEqual(ocr.split_run("bladewithmanyteeth"), "blade with many teeth")
        finally:
            ocr._costs = old

    def test_reader_install_needs_no_package_that_must_be_built(self):
        from kb import library
        cmd = library.Builder.__dict__["_command"](type("B", (), {"packs_dir": "p"})(), {"kind": "pip"})
        self.assertNotIn("wordninja", cmd)

if __name__ == "__main__":
    unittest.main()
