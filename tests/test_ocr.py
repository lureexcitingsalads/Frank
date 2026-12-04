"""OCR for scanned PDFs: column reading order, page labelling, and resumable caching."""
import glob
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


if __name__ == "__main__":
    unittest.main()
