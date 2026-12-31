import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from kb import chunking, mineru, ocr, packs

TABLE = "| Wind | Force (N) |\n| --- | --- |\n"


class CleanTests(unittest.TestCase):
    def test_pictures_go_and_tables_become_rows(self):
        text = mineru.clean("Hot\\~ water\n\n![](data:image/webp;base64,UklGRiLSAABXRUJQ)\n\n<table><tr><td>Category</td>"
                            "<td colspan=2>Force &amp; load</td></tr><tr><td>1</td><td>704</td></tr></table>")
        self.assertNotIn("base64", text)
        self.assertNotIn("Ukl", text)
        self.assertIn("Hot~ water", text)
        self.assertIn("| Category | Force & load |\n| --- | --- |\n| 1 | 704 |", text)

    def test_formulas_become_plain_text(self):
        for tex, want in ((r"to $-56^{\circ}C\left(-81^{\circ}F\right)$ in", "to -56°C(-81°F) in"),
                          (r"$3 7 ^ { \circ } \mathrm { C }$", "37°C"), (r"$\frac{1}{2}$ cup", "1/2 cup"), ("$1 1 / 2$ hours", "11/2 hours"),
                          ("costs $5 or $6 each", "costs $5 or $6 each")):
            self.assertEqual(mineru.clean(tex), want)


class DroppedTests(unittest.TestCase):
    OTHER = ("All that is left should be\nboiled.\nPREPARING SHEEP-LIKE ANIMALS\n1 Split in two down the line of the\nspine.\n"
             "2 Remove rear leg through the ball and\njoint.\n225\nDo not attempt to skin a pig, gut it first")

    def test_steps_it_left_out_come_back_in_place(self):
        read = "## FOOD\n\nAll that is left should be boiled.\n\n## Pig\n\nDo not attempt to skin a pig, gut it first"
        text = mineru.with_dropped(read, self.OTHER)
        order = [text.index(x) for x in ("should be boiled", "PREPARING SHEEP", "Split in two", "rear leg", "joint.", "## Pig")]
        self.assertEqual(order, sorted(order))
        self.assertEqual(text.count("Do not attempt"), 1)

    def test_nothing_is_added_when_nothing_is_missing(self):
        read = "All that is left should be boiled.\n\nDo not attempt to skin a pig, gut it first"
        self.assertEqual(mineru.with_dropped(read, "All that is Ieft should beboiled.\n225\nDo not attempt to skin a pig,\ngut it first"), read)


class TablePageTests(unittest.TestCase):
    def test_only_number_heavy_pages_are_read_again(self):
        self.assertTrue(mineru.looks_like_table("Category " + " ".join(str(n) for n in range(40))))
        self.assertFalse(mineru.looks_like_table("In 1994 the 3 of us walked 20 km. " * 5 + "words and more " * 200))

    def test_a_version_that_lost_numbers_is_refused(self):
        plain = "wind force " + " ".join(str(n) for n in range(100, 140))
        good = TABLE + "\n".join(f"| wind | force {n} |" for n in range(100, 140))
        self.assertEqual(mineru.with_tables(plain, good), good)
        lost = good
        for n in range(105, 112):
            lost = lost.replace(str(n), "")
        self.assertIsNone(mineru.with_tables(plain, lost))
        self.assertIsNone(mineru.with_tables(plain, plain), "no table found: keep the plain text")

    def test_lines_it_dropped_come_back(self):
        numbers = " ".join(str(n) for n in range(100, 140))
        good = TABLE + "\n".join(f"| wind | force {n} |" for n in range(100, 140))
        text = mineru.with_tables(f"42\nStep 2: Estimate the load\nwind force {numbers}", good)
        self.assertTrue(text.startswith("Step 2: Estimate the load\n\n| Wind"), text[:80])

    def test_a_long_table_is_split_between_rows_and_keeps_its_header(self):
        chunks = chunking.chunk_text(TABLE + "\n".join(f"| speed {n} | {n * 7} |" for n in range(200)))
        self.assertGreater(len(chunks), 2)
        for c in chunks:
            self.assertTrue(c.startswith("| Wind | Force (N) |"), c[:60])
            self.assertTrue(all(line.endswith("|") for line in c.split("\n")))
        self.assertEqual(sum(c.count("| speed ") for c in chunks), 200)


class ReaderChoiceTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.pdf = Path(self.dir.name) / "scan.pdf"
        self.pdf.write_bytes(b"%PDF placeholder")
        for p in (patch.object(ocr, "_cache_dir", lambda: Path(self.dir.name) / "cache"),
                  patch.object(mineru, "available", return_value=True),
                  patch.object(ocr, "small_reader", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def reads(self, fail=()):
        def fake(path, pages, scanned, on_page):
            self.asked = list(pages)
            for n in pages:
                if n not in fail:
                    on_page(n, f"page {n} by MinerU")
            if set(pages) <= set(fail):
                raise RuntimeError("no memory")
        return patch.object(mineru, "read_pages", side_effect=fake)

    def test_mineru_reads_and_is_not_asked_twice(self):
        with self.reads():
            self.assertEqual(ocr.read_pages(self.pdf, [1, 2])[2], "page 2 by MinerU")
            ocr.read_pages(self.pdf, [1, 2, 3])
        self.assertEqual(self.asked, [3])

    def test_pages_the_small_reader_did_are_not_read_again(self):
        cache = Path(self.dir.name) / "cache"
        cache.mkdir()
        (cache / f"{ocr.file_key(self.pdf)}-{ocr.DPI}.json").write_text(json.dumps({"1": "Honing the bevel by hand"}))
        with self.reads():
            pages = ocr.read_pages(self.pdf, [1, 2])
        self.assertEqual(self.asked, [2])
        self.assertIn("Honing", pages[1])

    def test_the_small_reader_takes_over_when_mineru_fails(self):
        page = SimpleNamespace(render=lambda scale: SimpleNamespace(to_numpy=lambda: SimpleNamespace(shape=(100, 100))))
        pdf = SimpleNamespace(close=lambda: None, __getitem__=None)
        pdf = type("Pdf", (), {"__getitem__": lambda s, i: page, "close": lambda s: None})()
        engine = lambda image: ([([(0, 0), (50, 0), (50, 9), (0, 9)], "sharpen the chisel", 0.9)], None)
        with self.reads(fail=(1,)), patch.object(ocr, "small_reader", return_value=True), \
                patch.dict("sys.modules", pypdfium2=SimpleNamespace(PdfDocument=lambda p: pdf)), \
                patch.object(ocr, "_get_engine", return_value=engine):
            self.assertIn("sharpen the chisel", ocr.read_pages(self.pdf, [1])[1])
        with self.reads(), patch.object(ocr, "small_reader", return_value=True), \
                patch.dict("sys.modules", pypdfium2=SimpleNamespace(PdfDocument=lambda p: pdf)), \
                patch.object(ocr, "_get_engine", return_value=lambda image: (
                    [([(0, 0), (50, 0), (50, 9), (0, 9)], "always sharpen the chisel before use", 0.9)], None)):
            text = ocr.read_pages(self.pdf, [2])[2]
        self.assertIn("page 2 by MinerU", text)
        self.assertIn("always sharpen the chisel before use", text, "both readers do a new page")

    def test_a_table_page_with_text_is_rebuilt(self):
        numbers = " ".join(str(n) for n in range(100, 140))
        reader = SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda: "wind force " + numbers),
                                        SimpleNamespace(extract_text=lambda: "Plain words about a chisel. " * 5)])
        good = TABLE + "\n".join(f"| wind | force {n} |" for n in range(100, 140))
        with patch("pypdf.PdfReader", return_value=reader), \
                patch.object(mineru, "pages", return_value={1: good}) as asked:
            sections = packs._read_pdf(self.pdf)
        self.assertEqual(asked.call_args.args[1], [1])
        self.assertEqual(sections[0], ("Page 1", good))
        self.assertIn("chisel", sections[1][1])


class PrivacyTests(unittest.TestCase):
    def test_usage_reports_are_off_and_nothing_is_uploaded(self):
        env = mineru._env()
        self.assertEqual((env["MINERU_TELEMETRY_DISABLED"], env["HF_HUB_OFFLINE"]), ("1", "1"))
        self.assertNotIn("remote", mineru.WORKER.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
