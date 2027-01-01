"""/find: what is offered, and that nothing is downloaded without a yes."""
import hashlib
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import finder, settings, terminal

GB = 10**9


def web(pages: dict, asked: list | None = None):
    """An opener that answers by the first key found in the address."""
    def opener(req, timeout=0):
        if asked is not None:
            asked.append(req.full_url)
        body = next((v for k, v in pages.items() if k in req.full_url), [])
        return io.BytesIO(body if isinstance(body, bytes) else json.dumps(body).encode())
    return opener


def model(repo, downloads=5000, date=None, **more):
    return {"id": repo, "downloads": downloads, "createdAt": (date or time.strftime("%Y-%m-%d")) + "T00:00:00Z",
            "gated": False, "gguf": {"architecture": "archx"}, "cardData": {"license": "mit"}, **more}


def files(*named):
    return {"siblings": [{"rfilename": n, "size": s * GB} for n, s in named]}


class FinderCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        for name, value in (("DATA_ROOT", self.root), ("DATA_DIR", self.root / "data"),
                            ("FILE", self.root / "data" / "frank-settings.json"), ("LEGACY_FILE", self.root / "old.json")):
            p = patch.object(settings, name, value)
            p.start()
            self.addCleanup(p.stop)
        for name, value in (("memory", (32 * GB, 8 * GB)), ("runs_here", None)):
            p = patch.object(finder, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)


class PickTests(unittest.TestCase):
    def test_the_best_size_that_fits_in_one_file(self):
        pick = lambda limit, *named: (finder.pick_file(files(*named)["siblings"], limit * GB) or {}).get("tag")
        self.assertEqual(pick(28, ("m-Q8_0.gguf", 35), ("m-Q4_K_M.gguf", 20), ("m-Q4_0.gguf", 19)), "Q4_K_M")
        self.assertEqual(pick(28, ("m.UD-Q4_K_M.gguf", 20)), "UD-Q4_K_M")
        self.assertEqual(pick(20, ("m-Q4_K_M.gguf", 21), ("m-Q3_K_M.gguf", 17)), "Q3_K_M")
        self.assertIsNone(pick(28, ("Q4/m-Q4_K_M-00001-of-00002.gguf", 10), ("mmproj-Q4_K_M.gguf", 1), ("m-Q2_K.gguf", 9)))

    def test_a_helper_file_is_not_the_model(self):
        helper = files(("Qwen4-35B-A3B-Q4_K_M.gguf", 1.3))["siblings"]
        self.assertIsNone(finder.pick_file(helper, 28 * GB, finder._least({"id": "x/Qwen4-35B-A3B-Uncensored-GGUF"})))
        self.assertEqual(finder._least({"id": "x/Some-Model", "gguf": {"total": 20 * GB}}), 7 * GB)
        self.assertEqual(finder._least({"id": "x/Some-Model"}), 0)

    def test_copies_of_one_model_are_one_model(self):
        same = {finder._family(r) for r in ("huihui-ai/Huihui-Qwen4-35B-A3B-abliterated-GGUF",
                                            "x/Qwen4-35B-A3B-Uncensored-GGUF", "y/Qwen4-35B-A3B-heretic-i1-GGUF")}
        self.assertEqual(same, {"qwen4-35b-a3b"})

    def test_text_from_strangers_cannot_touch_the_window(self):
        self.assertEqual(finder.plain("nice\x1b[2J tool\r\nrm -rf\u202e"), "nice [2J tool rm -rf")


class ModelTests(FinderCase):
    def test_what_is_listed(self):
        asked = []
        found = finder.models(opener=web({
            "api/models?": [model("a/New-30B-A3B-abliterated-GGUF"), model("b/New-30B-A3B-Uncensored-GGUF", 90000),
                            model("c/Big-300B-abliterated-GGUF"), model("d/Gated-9B-heretic", gated="auto"),
                            model("e/Unknown-9B-heretic", 12), model("f/Old-9B-heretic", date="2023-01-01"),
                            model("g/Dense-27B-heretic"),
                            model("h/Draw-9B-heretic", pipeline_tag="text-to-image")],
            "models/a/": files(("x-Q4_K_M.gguf", 18)), "models/b/": files(("x-Q4_K_M-00001-of-00002.gguf", 9)),
            "models/c/": files(("x-Q4_K_M.gguf", 170)), "models/g/": files(("x-Q4_K_M.gguf", 16))}, asked))
        got = {m["repo"]: m for m in found["models"]}
        self.assertEqual(set(got), {"a/New-30B-A3B-abliterated-GGUF", "g/Dense-27B-heretic"})  # b comes in parts, so a
        self.assertEqual(got["a/New-30B-A3B-abliterated-GGUF"]["name"], "hf.co/a/New-30B-A3B-abliterated-GGUF:Q4_K_M")
        self.assertTrue(got["g/Dense-27B-heretic"]["slow"])
        self.assertFalse(got["a/New-30B-A3B-abliterated-GGUF"]["slow"])
        self.assertTrue(all(u.startswith("https://huggingface.co/api/") for u in asked))


class KindTests(unittest.TestCase):
    def test_ollamas_own_files_say_what_it_can_run(self):
        with tempfile.TemporaryDirectory() as d, patch.object(settings, "runtime_dir", lambda: Path(d)):
            self.assertIsNone(finder.runs_here({"archx"}))
            (Path(d) / "ollama").mkdir()
            (Path(d) / "ollama" / "ollama.exe").write_bytes(b"..archx\0..")
            self.assertEqual(finder.runs_here({"archx", "archy"}), {"archx"})


RELEASE = {"tag_name": "v2", "published_at": "2026-12-01T00:00:00Z", "assets": [
    {"name": n, "size": 5, "digest": "sha256:" + hashlib.sha256(b"hello").hexdigest(),
     "browser_download_url": f"https://github.com/o/tool/releases/download/v2/{n}"}
    for n in ("tool-win-x64.zip", "tool-linux.zip", "tool-arm64.exe", "tool.dmg")]}


class ToolTests(FinderCase):
    def rel(self):
        return finder.release("o/tool", web({"releases/latest": RELEASE}))

    def test_only_files_for_this_kind_of_pc(self):
        self.assertEqual([f["name"] for f in self.rel()["files"]], ["tool-win-x64.zip"])

    def test_download_is_checked_and_remembered(self):
        rel = self.rel()
        path = finder.download(rel, rel["files"][0], opener=web({"download": b"hello"}))
        self.assertEqual(path, self.root / "Tools" / "tool" / "tool-win-x64.zip")
        self.assertEqual(path.read_bytes(), b"hello")
        newer = web({"releases/latest": {**RELEASE, "tag_name": "v3"}})
        self.assertEqual([(t["version"], t["newest"], t["new"]) for t in finder.updates(newer)], [("v2", "v3", True)])

    def test_a_wrong_file_or_address_leaves_nothing(self):
        rel = self.rel()
        good = rel["files"][0]
        for file, body in ((good, b"hellO"), (good, b"hell"), ({**good, "url": "https://evil.example/o/tool/releases/x"}, b"hello"),
                           ({**good, "url": "https://github.com/other/tool/releases/x"}, b"hello")):
            with self.assertRaises(finder.Problem):
                finder.download(rel, file, opener=web({"": body}))
        self.assertEqual([p for p in self.root.rglob("*") if p.is_file()], [])

    def test_a_name_cannot_leave_the_folder(self):
        rel = self.rel()
        path = finder.download(rel, {**rel["files"][0], "name": "..\\..\\x.zip"}, opener=web({"download": b"hello"}))
        self.assertEqual(path.parent, self.root / "Tools" / "tool")


class CommandTests(FinderCase):
    def go(self, *lines, private=False):
        self.sent = []

        def api(path, body=None, timeout=60):
            if body:
                self.sent.append(body)
            return {"queued": True} if body else {"models": ["mine"], "default": "mine"}
        out = io.StringIO()
        t = terminal.Terminal("http://127.0.0.1:9", inp=io.StringIO("\n".join(lines[1:]) + "\n"), out=out, colour=False)
        t.api, t.private = api, private
        found = [{"repo": "a/New-GGUF", "name": "hf.co/a/New-GGUF:Q4_K_M", "tag": "Q4_K_M", "size": GB, "date": "2026-12-01",
                  "downloads": 5000, "likes": 1, "licence": "mit", "kind": "archx", "slow": False, "runs": False}]
        with patch.object(finder, "models", return_value={"models": found, "left_out": 0, "limit": 28 * GB}), \
                patch.object(terminal.shutil, "disk_usage", return_value=type("D", (), {"free": 90 * GB})), \
                patch.object(finder, "_get", return_value=RELEASE), \
                patch.object(finder, "tools", return_value=[{"repo": "o/tool", "about": "A tool", "stars": 9, "updated": "", "licence": "MIT",
                                                             "page": "https://github.com/o/tool"}]), \
                patch.object(finder, "download", return_value=Path("saved.zip")) as self.download:
            for c in lines[0]:
                t.command(c)
        return out.getvalue()

    def test_a_model_is_downloaded_only_after_a_yes(self):
        for answer in ("n", ""):
            self.assertIn("Not downloaded", self.go(["/find models", "/find get 1"], answer))
            self.assertEqual(self.sent, [])
        text = self.go(["/find models", "/find get 1", "/find test 1"], "y")
        self.assertIn("From https://huggingface.co/a/New-GGUF", text)
        self.assertIn("1.0 GB (90 GB free)", text)
        self.assertIn("won't run until Ollama is updated", text)
        self.assertEqual(self.sent, [{"action": "pull_model", "model": "hf.co/a/New-GGUF:Q4_K_M"},
                                     {"action": "test_models", "models": ["mine", "hf.co/a/New-GGUF:Q4_K_M"]}])

    def test_tools_on_a_hand_kept_list_come_first(self):
        item = lambda name, **k: {"full_name": name, "description": "x", "stargazers_count": 60, "pushed_at": "2027-01-01", **k}
        web = {"search/repositories": {"items": [item("a/popular"), item("b/listed"), item("c/old", archived=True)]}, "repos/d/new": item("d/new")}
        get = lambda url, opener=None: next(v for k, v in web.items() if k in url)
        named = [{"repo": "d/new", "list": "Self Hosted"}, {"repo": "B/Listed", "list": "Self Hosted"}]
        with patch.object(finder, "_get", get), patch.object(finder.toollists, "repos", return_value=named):
            self.assertEqual([(t["repo"], t["list"]) for t in finder.tools("calendar")],
                             [("b/listed", "Self Hosted"), ("d/new", "Self Hosted"), ("a/popular", "")])
        with patch.object(finder, "_get", get), patch.object(finder.toollists, "repos", side_effect=OSError("offline")):
            self.assertEqual([t["repo"] for t in finder.tools("calendar")], ["a/popular", "b/listed"])

    def test_a_tool_is_downloaded_only_after_a_yes(self):
        self.go(["/find tool slicer", "/find get 1"], "", "n")
        self.go(["/find tool slicer", "/find get 1"], "1", "n")
        self.assertFalse(self.download.called)
        text = self.go(["/find tool slicer", "/find get 1"], "1", "y")
        self.assertTrue(self.download.called)
        self.assertIn("from https://github.com/o/tool?", text)
        self.assertIn("Saved, not opened: saved.zip", text)

    def test_private_and_wrong_numbers(self):
        self.assertIn("Private chat", self.go(["/find models", "/find get 1"], "y", private=True))
        self.assertIn("look first", self.go(["/find get 4"], "y"))
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
