from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from kb import packs
from kb.store import Pack


class PdfPageExtractionTests(unittest.TestCase):
    def _fake_reader(self, _path, strict=False):
        self.assertFalse(strict)
        return SimpleNamespace(pages=[
            SimpleNamespace(extract_text=lambda: "C15 engine oil pressure test procedure and specifications."),
            SimpleNamespace(extract_text=lambda: ""),
            SimpleNamespace(extract_text=lambda: "Fuel system inspection steps and measured pressure values."),
        ])

    def test_pdf_extraction_preserves_original_page_numbers(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "service-manual.pdf"
            path.write_bytes(b"%PDF placeholder")
            with patch("pypdf.PdfReader", side_effect=self._fake_reader):
                title, sections = packs.load_document(path)
        self.assertEqual(title, "Service Manual")
        self.assertEqual([section for section, _ in sections], ["Page 1", "Page 3"])
        self.assertIn("oil pressure", sections[0][1])
        self.assertIn("Fuel system", sections[1][1])

    def test_pdf_pack_search_results_retain_page_section(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "source"
            root.mkdir()
            (root / "manual.pdf").write_bytes(b"%PDF placeholder")
            out = Path(d) / "manual.kbpack"
            with patch("pypdf.PdfReader", side_effect=self._fake_reader):
                packs.build(str(root), str(out))
            pack = Pack(out)
            try:
                hits = pack.search("oil")
                self.assertTrue(hits)
                self.assertEqual(hits[0].section, "Page 1")
                self.assertEqual(hits[0].source, "manual.pdf")
            finally:
                pack.close()

    def test_scanned_only_pdf_is_reported_and_produces_no_sections(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "scan.pdf"
            path.write_bytes(b"%PDF placeholder")
            reader = SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda: "")])
            stderr = io.StringIO()
            with patch("pypdf.PdfReader", return_value=reader), contextlib.redirect_stderr(stderr):
                _, sections = packs.load_document(path)
        self.assertEqual(sections, [])
        self.assertIn("OCR was not performed", stderr.getvalue())
        self.assertIn("no searchable text extracted", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
