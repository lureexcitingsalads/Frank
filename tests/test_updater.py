"""Updating without Git: GitHub's ZIP of the main branch, copied over the code."""

import io
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from kb import updater

ROOT = Path(__file__).resolve().parent.parent


class ZipUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.app = base / "Frank"
        shutil.copytree(ROOT, self.app, ignore=shutil.ignore_patterns(".git", "__pycache__", "packs"))
        (self.app / "packs").mkdir()
        (self.app / "packs" / "mine.kbpack").write_bytes(b"user data")
        (self.app / "packs-src" / "my-notes").mkdir()
        (self.app / "packs-src" / "my-notes" / "a.md").write_text("# My notes")
        # A GitHub-style archive: everything under "Frank-main/", commit SHA as the zip comment.
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for f in self.app.rglob("*"):
                rel = f.relative_to(self.app)
                if f.is_file() and rel.parts[0] not in ("packs",) and "my-notes" not in rel.parts:
                    data = f.read_bytes()
                    if rel.as_posix() == "README.md":
                        data += b"\nNEW IN THIS VERSION\n"
                    z.writestr(f"Frank-main/{rel.as_posix()}", data)
            z.writestr("Frank-main/packs/evil.kbpack", b"must never be copied")
            z.comment = b"abc1234def5678"
        self.zip = buf.getvalue()

    def tearDown(self):
        self.tmp.cleanup()

    def _fake_open(self, req, timeout=0):
        resp = io.BytesIO(self.zip)
        resp.__enter__ = lambda s=resp: s
        resp.__exit__ = lambda *a: False
        return resp

    def test_default_repository_uses_frank(self):
        self.assertEqual(updater.REPO, "lureexcitingsalads/Frank")

    def test_zip_update_keeps_user_data_and_records_version(self):
        with mock.patch.object(updater, "APP_DIR", self.app), \
             mock.patch.object(updater, "VERSION_FILE", self.app / ".frank-version"), \
             mock.patch.object(updater, "BACKUPS", Path(self.tmp.name) / "backups"), \
             mock.patch.object(updater, "uses_git", lambda: False), \
             mock.patch.object(updater._opener, "open", self._fake_open), \
             mock.patch.object(updater, "check", lambda: {"target": {"full": "abc1234def5678", "subject": "x"},
                                                          "available": True, "changes": [], "note": "", "error": ""}):
            ok, msg = updater.apply(log=lambda *_: None)
            self.assertTrue(ok, msg)
            self.assertIn("NEW IN THIS VERSION", (self.app / "README.md").read_text(encoding="utf-8"))
            self.assertEqual(json.loads((self.app / ".frank-version").read_text(encoding="utf-8"))["sha"], "abc1234")
            self.assertEqual((self.app / "packs" / "mine.kbpack").read_bytes(), b"user data")
            self.assertFalse((self.app / "packs" / "evil.kbpack").exists())
            self.assertTrue((self.app / "packs-src" / "my-notes" / "a.md").exists())
            # and undo puts the old README back
            ok, msg = updater.undo(log=lambda *_: None)
            self.assertTrue(ok, msg)
            self.assertNotIn("NEW IN THIS VERSION", (self.app / "README.md").read_text(encoding="utf-8"))


class PicksTestedVersion(unittest.TestCase):
    def test_newest_passing_version_is_chosen(self):
        changes = [{"sha": s[:7], "full": s, "subject": s} for s in ("c3" * 20, "c2" * 20, "c1" * 20)]
        results = {"c3" * 20: None, "c2" * 20: False, "c1" * 20: True}  # newest: still testing; next: failed
        with mock.patch.object(updater, "tests_passed", lambda sha: results[sha]):
            target, note = updater._pick_target(changes)
        self.assertEqual(target["full"], "c1" * 20)
        self.assertIn("newest one that passed", note)

    def test_nothing_offered_while_only_untested_or_failed(self):
        changes = [{"sha": "x", "full": "x" * 40, "subject": "x"}]
        with mock.patch.object(updater, "tests_passed", lambda sha: False), \
             mock.patch.object(updater, "_ci_exists", lambda: True):
            self.assertIsNone(updater._pick_target(changes)[0])


if __name__ == "__main__":
    unittest.main()
