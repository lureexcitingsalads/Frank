"""The drive tidy-up: old flat layout -> Library / Saved from the web / Frank data / Program."""
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import layout

REPO = Path(__file__).resolve().parent.parent


def old_drive(root: Path) -> Path:
    """A drive as it looked before: everything loose in S:\\OLLM, packs inside the program folder."""
    app = root / "Frank"
    (app / "packs").mkdir(parents=True)
    (app / "packs" / "enwiki.kbpack").write_text("pack")
    (app / "packs-src" / "mechanical-starter").mkdir(parents=True)
    (app / "packs-src" / "PreparedBC").mkdir(parents=True)
    (app / "packs-src" / "PreparedBC" / "guide.pdf").write_text("pdf")
    (app / "packs-src" / "Your documents").mkdir(parents=True)
    (root / "runtime" / "python").mkdir(parents=True)
    (root / "zims").mkdir()
    (root / "zims" / "wikimed.zim").write_text("zim")
    (root / "loose.zim").write_text("zim")
    (root / "enwiki-latest-pages-articles.xml.bz2").write_text("dump")
    (root / "notes.txt").write_text("the user's own file, not Frank's")
    (root / "frank-settings.json").write_text("{}")
    (root / "frank-memory.sqlite3").write_text("db")
    (root / "evals").mkdir()
    (root / "web" / "pages").mkdir(parents=True)
    (root / "research" / "approved").mkdir(parents=True)
    return app


class MigrateTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.app = old_drive(self.root)

    def test_everything_lands_in_its_folder_and_nothing_is_lost(self):
        with patch.object(layout, "_shipped_sources", return_value={"mechanical-starter"}):
            r = layout.migrate(self.root, self.app)
        lib, data, saved = self.root / "Library", self.root / "Frank data", self.root / "Saved from the web"
        for p in (lib / "Packs" / "enwiki.kbpack", lib / "Downloads" / "wikimed.zim", lib / "Downloads" / "loose.zim",
                  lib / "Downloads" / "enwiki-latest-pages-articles.xml.bz2",
                  lib / "My documents" / "PreparedBC" / "guide.pdf", lib / "My documents" / "From the chat",
                  data / "frank-settings.json", data / "frank-memory.sqlite3", data / "evals",
                  saved / "Web search" / "pages", saved / "Research" / "approved"):
            self.assertTrue(p.exists(), p)
        self.assertTrue((self.root / "notes.txt").exists())  # not Frank's: untouched
        self.assertTrue((self.app / "packs-src" / "mechanical-starter").exists())  # ships with Frank
        self.assertFalse((self.root / "zims").exists())  # emptied, so removed
        self.assertFalse(r["failed"])
        self.assertEqual(len(list(data.glob("Files moved *.txt"))), 1)

    def test_running_again_does_nothing(self):
        layout.migrate(self.root, self.app)
        r = layout.migrate(self.root, self.app)
        self.assertEqual(r, {"moved": [], "failed": []})
        self.assertEqual(len(list((self.root / "Frank data").glob("Files moved *.txt"))), 1)

    def test_a_clash_leaves_the_file_where_it_is(self):
        (self.root / "Library" / "Packs").mkdir(parents=True)
        (self.root / "Library" / "Packs" / "enwiki.kbpack").write_text("newer")
        r = layout.migrate(self.root, self.app)
        self.assertTrue((self.app / "packs" / "enwiki.kbpack").exists())
        self.assertEqual((self.root / "Library" / "Packs" / "enwiki.kbpack").read_text(), "newer")
        self.assertTrue(any("enwiki.kbpack" in f for f in r["failed"]))

    def test_only_a_frank_drive_is_tidied(self):
        dev = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, dev, True)
        self.assertFalse(layout.is_frank_drive(dev))  # the folder above a developer's checkout
        self.assertTrue(layout.is_frank_drive(self.root))
        with patch.dict(os.environ, {"KB_DATA_ROOT": str(dev)}):
            self.assertIsNone(layout.prepare())
        self.assertFalse((dev / "Library").exists())


class SettingsFollowTheLayoutTests(unittest.TestCase):
    def test_paths_point_into_the_new_folders(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        old_drive(root)
        layout.migrate(root, root / "Frank")
        (root / "Program" / "runtime").mkdir(parents=True)
        from kb import settings, retrieve, library
        with patch.dict(os.environ, {"KB_DATA_ROOT": str(root)}):
            os.environ.pop("KB_PACKS", None)
            importlib.reload(settings)
            try:
                self.assertEqual(settings.FILE, root / "Frank data" / "frank-settings.json")
                self.assertEqual(settings.runtime_dir(), root / "Program" / "runtime")
                self.assertEqual(settings.WEB_DIR, root / "Saved from the web" / "Web search")
                shutil.rmtree(root / "Saved from the web")
                importlib.reload(settings)  # nothing saved from the web yet: still goes in the new folder
                self.assertEqual(settings.RESEARCH_DIR, root / "Saved from the web" / "Research")
                self.assertEqual(retrieve.default_packs_dir(), root / "Library" / "Packs")
                self.assertEqual(library.library_roots(root)[0], root / "Library" / "Downloads")
                self.assertEqual(library.upload_folder(), root / "Library" / "My documents" / "From the chat")
            finally:
                os.environ.pop("KB_DATA_ROOT", None)
        importlib.reload(settings)


class LauncherTests(unittest.TestCase):
    def test_old_launcher_is_replaced_and_padded_for_the_running_copy(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        old = '@echo off\r\ncall "%~dp0Frank\\Frank.bat" %*\r\n'
        (root / "Start Frank.bat").write_bytes(old.encode())
        self.assertTrue(layout.update_launcher(root))
        new = (root / "Start Frank.bat").read_bytes().decode()
        # Windows carries on reading the running old launcher at this position once Frank closes:
        self.assertTrue(new[len(old):].startswith("if defined FRANK_APP exit /b\r\n"))
        self.assertIn("Program\\Frank\\Frank.bat", new)
        self.assertFalse(layout.update_launcher(root))  # already new: left alone

    def test_a_launcher_the_user_wrote_is_left_alone(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        (root / "Start Frank.bat").write_text("@echo off\r\necho my own\r\n")
        self.assertFalse(layout.update_launcher(root))

    def test_make_portable_writes_the_same_launcher(self):
        ps = (REPO / "Make-Portable.ps1").read_text()
        for line in layout.LAUNCHER_BODY.split("\r\n")[:-1]:
            self.assertIn("'" + line.replace("'", "''") + "'", ps)


@unittest.skipUnless(sys.platform == "win32", "runs Frank.bat: Windows only")
class FrankBatTidyTests(unittest.TestCase):
    """Runs the real launcher on a fake drive. Python and Ollama are stand-ins, so Frank itself
    doesn't start; the folder moves and the launcher's path handling are checked."""

    def drive(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        (root / "Frank").mkdir()
        shutil.copy(REPO / "Frank.bat", root / "Frank" / "Frank.bat")
        # Stand-ins that run and exit at once (an empty .exe makes Windows show a dialog and wait).
        stand_in = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "where.exe"
        for exe in ("python/python.exe", "ollama/ollama.exe"):
            (root / "runtime" / exe).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(stand_in, root / "runtime" / exe)
        (root / "Start Frank.bat").write_bytes(layout.launcher_text(0).encode("ascii"))
        return root

    def run_launcher(self, root, tidy_only=True, temp=None):
        env = {k: v for k, v in os.environ.items() if k != "FRANK_APP"}
        # Pack builds in earlier tests point TEMP at their own (since deleted) scratch folders.
        env["TEMP"] = env["TMP"] = str(temp or root.parent)
        if tidy_only:
            env["FRANK_TIDY_ONLY"] = "1"
        log = root.parent / f"{root.name}-launcher.log"
        self.addCleanup(lambda: log.unlink(missing_ok=True))
        with open(log, "w") as out:  # a file, not a pipe: a leftover child can't keep it open
            try:
                subprocess.run(["cmd", "/c", str(root / "Start Frank.bat")], cwd=root, env=env,
                               stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, timeout=60)
            except subprocess.TimeoutExpired:
                self.fail("launcher hung; its output:\n" + log.read_text(errors="replace"))
        return log.read_text(errors="replace")

    def test_program_and_runtime_move_into_program(self):
        root = self.drive()
        out = self.run_launcher(root)
        self.assertTrue((root / "Program" / "Frank" / "Frank.bat").exists(), out)
        self.assertTrue((root / "Program" / "runtime" / "python" / "python.exe").exists())
        self.assertFalse((root / "Frank").exists())
        self.assertFalse((root / "runtime").exists())
        out = self.run_launcher(root)  # the next start goes through Program\Frank and changes nothing
        self.assertIn("Program\\runtime", out)
        self.assertTrue((root / "Program" / "Frank" / "Frank.bat").exists())

    def test_nothing_moves_if_the_launcher_cannot_run_from_a_copy(self):
        root = self.drive()
        out = self.run_launcher(root, temp=root / "no-such-folder")  # the copy to TEMP fails
        self.assertTrue((root / "Frank" / "Frank.bat").exists(), out)
        self.assertTrue((root / "runtime" / "python" / "python.exe").exists(), out)
        self.assertIn("tidy-only", out)  # and it still carried on

    def test_the_whole_launcher_runs_to_the_end(self):
        # Past the tidy-up too: finding Python/Ollama in Program\runtime and starting them (stand-ins
        # that exit at once, so Frank doesn't really start; the launcher must still finish, not hang).
        root = self.drive()
        with patch.dict(os.environ, {"FRANK_TRACE": "1"}):  # print each line as it runs, for the failure message
            out = self.run_launcher(root, tidy_only=False)
        self.assertTrue((root / "Program" / "Frank" / "Frank.bat").exists(), out)
        self.assertIn("Starting the model server from this drive", out, out[-6000:])
        self.assertIn("-m kb serve", out, out[-6000:])

    def test_nothing_moves_if_the_program_folder_is_in_use(self):
        root = self.drive()
        with open(root / "Frank" / "busy.txt", "w") as f:  # an open file: Windows refuses the rename
            f.write("x")
            f.flush()
            out = self.run_launcher(root)
        self.assertTrue((root / "Frank" / "Frank.bat").exists(), out)
        self.assertTrue((root / "runtime" / "python" / "python.exe").exists())  # moved back
        self.assertFalse((root / "Program" / "runtime").exists())


if __name__ == "__main__":
    unittest.main()


FAKE_OLLAMA_CS = r"""
using System;
class P {
  static int Main(string[] a) {
    if (a.Length > 0 && a[0] == "list") {
      Console.WriteLine("NAME                                ID      SIZE     MODIFIED");
      string[] names = { "nomic-embed-text:latest", "hf.co/x/Qwen3-8B-GGUF:Q4_K_M", "hf.co/y/Qwen3.6-35B-GGUF:Q4_K_M" };
      foreach (string n in names) Console.WriteLine(n + "    0a1b2c    5.0 GB   2 days ago");
      return 0;
    }
    if (a.Length > 1 && a[0] == "run") {
      Console.WriteLine("RUN " + a[1] + " HOST=" + Environment.GetEnvironmentVariable("OLLAMA_HOST")
        + " MODELS=" + Environment.GetEnvironmentVariable("OLLAMA_MODELS"));
      return 0;
    }
    return 1;
  }
}
"""


class ChatLauncherTests(unittest.TestCase):
    def test_written_once_and_a_replaced_file_is_left_alone(self):
        root = Path(tempfile.mkdtemp())
        self.assertTrue(layout.write_chat_launcher(root))
        self.assertFalse(layout.write_chat_launcher(root))  # already current
        f = root / layout.CHAT_NAME
        self.assertIn(b"\r\n", f.read_bytes())  # cmd needs CRLF for its labels
        f.write_bytes(b"@echo off\r\nollama run mine\r\n")
        self.assertFalse(layout.write_chat_launcher(root))
        self.assertEqual(f.read_bytes(), b"@echo off\r\nollama run mine\r\n")

    @unittest.skipUnless(sys.platform == "win32", "runs a .bat: Windows only")
    def test_lists_the_drives_models_and_runs_the_one_picked(self):
        csc = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
        if not csc.exists():
            self.skipTest("no C# compiler for the stand-in ollama.exe")
        root = Path(tempfile.mkdtemp())
        exe = root / "Program" / "runtime" / "ollama" / "ollama.exe"
        exe.parent.mkdir(parents=True)
        src = root / "fake.cs"
        src.write_text(FAKE_OLLAMA_CS)
        # Other tests' pack builds point TMP/TEMP at folders that are gone by now (store.PackWriter)
        env = {**os.environ, "TMP": str(root), "TEMP": str(root)}
        built = subprocess.run([str(csc), "/nologo", f"/out:{exe}", str(src)], capture_output=True, timeout=120, env=env)
        self.assertEqual(built.returncode, 0, built.stdout.decode(errors="replace") + built.stderr.decode(errors="replace"))
        layout.write_chat_launcher(root)
        (root / "answer.txt").write_text("2\r\n")
        out = root / "out.txt"
        with open(root / "answer.txt", "rb") as stdin, open(out, "wb") as stdout:
            subprocess.run(["cmd", "/c", str(root / layout.CHAT_NAME)], stdin=stdin, stdout=stdout,
                           stderr=subprocess.STDOUT, timeout=60, cwd=root, env=env)
        text = out.read_text(errors="replace")
        self.assertIn("1. hf.co/x/Qwen3-8B-GGUF:Q4_K_M", text)
        self.assertNotIn("nomic-embed", text)  # the search model isn't a chat model
        self.assertIn(f"RUN hf.co/y/Qwen3.6-35B-GGUF:Q4_K_M HOST=127.0.0.1:11435 MODELS={root}\\models", text, text)
