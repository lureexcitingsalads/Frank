"""Dropping a document on the chat adds it to the trusted library; other websites can't use Frank's API."""
import importlib
import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import packs, server


class RequestOriginTests(unittest.TestCase):
    def test_only_this_pcs_own_addresses_are_answered(self):
        for h in ("localhost", "127.0.0.1", "", "megadon", "192.168.1.20", "::1", "100.108.29.115",
                  "megadon.tail1234.ts.net", "frank.local"):
            self.assertTrue(server.known_host(h), h)
        for h in ("evil.example.com", "localhost.evil.com"):  # DNS rebinding
            self.assertFalse(server.known_host(h), h)
        self.assertTrue(server.known_host("frank.mydomain.org", extra=["frank.mydomain.org"]))

    def test_other_websites_cannot_send_commands(self):
        ok = server.same_site
        self.assertTrue(ok("localhost:8765", "http://localhost:8765", "same-origin"))
        self.assertTrue(ok("localhost:8765", None, None))  # scripts and curl
        self.assertFalse(ok("localhost:8765", "https://evil.example.com", "cross-site"))
        self.assertFalse(ok("localhost:8765", "https://evil.example.com", None))
        self.assertFalse(ok("localhost:8765", None, "cross-site"))
        self.assertFalse(ok("localhost:8765", "null", None))


class UploadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        old = os.environ.get("KB_DATA_ROOT")
        os.environ["KB_DATA_ROOT"] = str(self.tmp)
        from kb import settings, library
        importlib.reload(settings)

        def restore():
            if old is None:
                os.environ.pop("KB_DATA_ROOT", None)
            else:
                os.environ["KB_DATA_ROOT"] = old
            importlib.reload(settings)
        self.addCleanup(restore)
        p = patch.object(library, "APP_DIR", self.tmp / "Frank")
        p.start()
        self.addCleanup(p.stop)
        self.app = server.App(self.tmp / "packs", "m", "http://127.0.0.1:9/v1")
        self.addCleanup(lambda: [x.close() for x in self.app.packs])
        self.queued = []
        self.app.builder.enqueue = lambda src, overwrite=False, preempt=True: self.queued.append(src["path"]) or True

    def add(self, name, data=b"# Water\n\nBoil water for one minute."):
        return self.app.add_document(name, io.BytesIO(data), len(data))

    def test_dropped_file_lands_in_your_documents_and_builds(self):
        r = self.add("Home Preparedness Guide.md")
        folder = self.tmp / "Frank" / "packs-src" / "Your documents"
        self.assertEqual((r["file"], r["queued"]), ("Home Preparedness Guide.md", True))
        self.assertTrue((folder / "Home Preparedness Guide.md").exists())
        self.assertIn('"title": "Your documents"', (folder / "pack.json").read_text())
        self.assertEqual(self.queued, [str(folder)])

    def test_same_name_is_kept_not_overwritten(self):
        self.add("guide.md")
        self.assertEqual(self.add("guide.md", b"# Other\n\nSecond copy.")["file"], "guide (2).md")

    def test_the_same_file_again_is_not_copied_but_is_read_again(self):
        self.add("guide.md")
        r = self.add("guide renamed.md")
        self.assertEqual((r["file"], r["already"], r["queued"]), ("guide.md", True, True))
        folder = self.tmp / "Frank" / "packs-src" / "Your documents"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["guide.md", "pack.json"])

    def test_documents_not_built_before_frank_closed_are_built_at_the_next_start(self):
        self.assertFalse(self.app.unfinished_documents())          # nothing added yet
        self.add("guide.md")
        self.queued.clear()
        self.assertTrue(self.app.unfinished_documents())           # no pack yet
        folder = self.tmp / "Frank" / "packs-src" / "Your documents"
        built = packs.build(str(folder), str(self.tmp / "packs" / "your-documents.kbpack"))
        os.utime(built, (time.time() + 5,) * 2)
        self.app.refresh(force=True)
        self.assertFalse(self.app.unfinished_documents())          # up to date
        os.utime(folder / "guide.md", (time.time() + 60,) * 2)
        self.assertTrue(self.app.unfinished_documents())           # added after the pack was built

    def test_unsafe_names_and_types_are_refused_or_cleaned(self):
        with self.assertRaises(ValueError):
            self.add("virus.exe")
        with self.assertRaises(ValueError):
            self.add("empty.pdf", b"")
        r = self.add('..\\..\\evil<>:|?.md')
        self.assertEqual(r["file"], "evil.md")
        self.assertTrue((self.tmp / "Frank" / "packs-src" / "Your documents" / "evil.md").exists())

    def test_cut_off_upload_leaves_nothing_behind(self):
        with self.assertRaises(ValueError):
            self.app.add_document("cut.md", io.BytesIO(b"short"), 1000)
        self.assertEqual(sorted(p.name for p in (self.tmp / "Frank" / "packs-src" / "Your documents").iterdir()),
                         ["pack.json"])


if __name__ == "__main__":
    unittest.main()
