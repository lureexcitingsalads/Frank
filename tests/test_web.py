"""Live web search: library first, web passages marked, pages saved for offline use."""
import importlib
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path

PAGE = """<html><head><title>Purifying water | Example Health</title></head><body><nav>Home About</nav>
<h1>How to purify water in an emergency</h1>
<p>Boiling is the surest way to make water safe to drink. Bring the water to a rolling boil for one minute,
then let it cool. At elevations above 2,000 metres, boil for three minutes.</p>
<p>If you cannot boil water, unscented household bleach can disinfect it: add a small amount, stir and wait
thirty minutes before drinking. Cloudy water should be filtered through a clean cloth first.</p>
</body></html>"""
OFFTOPIC = "<html><body><h1>Best hiking boots 2026</h1><p>" + "Boots and laces and soles. " * 40 + "</p></body></html>"


class _Resp(io.BytesIO):
    def __init__(self, url, body, ctype="text/html; charset=utf-8"):
        super().__init__(body.encode())
        self.url, self.headers = url, {"Content-Type": ctype}

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class FakeNet:
    def __init__(self, results=None, pages=None, robots=None, down=False):
        self.results = results if results is not None else []
        self.pages = pages or {}
        self.robots = robots or {}
        self.down = down
        self.calls = []

    def open(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        self.calls.append(url)
        if self.down:
            raise urllib.error.URLError("network unreachable")
        if "/search?" in url:
            return _Resp(url, json.dumps({"results": self.results}), "application/json")
        if url.endswith("/robots.txt"):
            host = url.split("/")[2]
            if host in self.robots:
                return _Resp(url, self.robots[host], "text/plain")
            raise urllib.error.HTTPError(url, 404, "nf", {}, None)
        if url in self.pages:
            return _Resp(url, self.pages[url])
        raise urllib.error.HTTPError(url, 404, "nf", {}, None)


class WebTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = os.environ.get("KB_DATA_ROOT")
        os.environ["KB_DATA_ROOT"] = self.tmp.name
        from kb import settings, web
        importlib.reload(settings)

        def restore():
            if old is None:
                os.environ.pop("KB_DATA_ROOT", None)
            else:
                os.environ["KB_DATA_ROOT"] = old
            importlib.reload(settings)
        self.addCleanup(restore)
        self.settings, self.web = settings, web
        web._down_until = 0.0
        web._PageFetcher._shared.clear()
        self.packs = Path(self.tmp.name) / "packs"
        self.packs.mkdir()
        settings.update(web_search_url="http://192.168.1.20:8888", web_search=True)

    def net(self, **kw):
        kw.setdefault("results", [{"url": "https://health.example/water", "title": "Purifying water"},
                                  {"url": "https://boots.example/best", "title": "Boots"},
                                  {"url": "http://insecure.example/x", "title": "skipped: not https"}])
        kw.setdefault("pages", {"https://health.example/water": PAGE, "https://boots.example/best": OFFTOPIC})
        return FakeNet(**kw)

    def test_addresses_are_tidied(self):
        n = self.web.normal_url
        self.assertEqual(n("192.168.1.20:8888/"), "http://192.168.1.20:8888")
        self.assertEqual(n("https://search.home.arpa/search"), "https://search.home.arpa")
        self.assertEqual(n(""), "")
        with self.assertRaises(ValueError):
            n("http://?q=x")

    def test_json_turned_off_gives_the_fix(self):
        class Refuse:
            def open(self, req, timeout=None):
                raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
        with self.assertRaises(self.web.SearchServerError) as e:
            self.web.searx("water", "http://192.168.1.20:8888", opener=Refuse())
        self.assertIn("json", str(e.exception))

    def test_relevant_page_is_used_marked_and_saved_for_offline(self):
        net = self.net()
        hits, info = self.web.lookup("how do I purify water to drink", self.packs, opener=net)
        self.assertEqual(info, {"state": "ok", "pages": 1, "searched": 2})
        self.assertEqual([h.source for h in hits], ["https://health.example/water"])
        self.assertEqual(hits[0].pack, "frank-web")
        self.assertFalse(any("insecure.example" in c for c in net.calls))
        # Offline later: the saved copy is an ordinary pack, ranked below the library.
        from kb import retrieve
        pack = retrieve.Pack(self.web.pack_path(self.packs))
        try:
            self.assertEqual((pack.name, pack.weight, pack.meta["doc_count"]), ("frank-web", 0.7, "1"))
            found = pack.search('"bleach" OR "disinfect"', 3)
            self.assertTrue(found and "Not reviewed" in pack.search('"saved"', 1)[0].body)
        finally:
            pack.close()
        self.assertEqual([p["title"] for p in self.web.saved()], [hits[0].title])

    def test_asking_again_refreshes_instead_of_duplicating(self):
        for _ in range(2):
            self.web.lookup("how do I purify water to drink", self.packs, opener=self.net())
        self.assertEqual(self.web.count(), 1)
        from kb import retrieve
        pack = retrieve.Pack(self.web.pack_path(self.packs))
        try:
            self.assertEqual(pack.meta["doc_count"], "1")
        finally:
            pack.close()

    def test_robots_txt_is_respected(self):
        net = self.net(robots={"health.example": "User-agent: *\nDisallow: /"})
        hits, info = self.web.lookup("how do I purify water to drink", self.packs, opener=net)
        self.assertEqual((hits, info["pages"]), ([], 0))
        self.assertNotIn("https://health.example/water", net.calls)

    def test_sites_the_library_holds_are_skipped(self):
        net = self.net()
        hits, _ = self.web.lookup("how do I purify water to drink", self.packs, skip_hosts={"health.example"}, opener=net)
        self.assertEqual(hits, [])
        self.assertFalse(any("health.example" in c for c in net.calls))

    def test_offline_is_quick_and_not_retried_every_question(self):
        down = self.net(down=True)
        self.assertEqual(self.web.lookup("purify water", self.packs, opener=down)[1], {"state": "offline"})
        self.assertEqual(self.web.lookup("purify water", self.packs, opener=down)[1], {"state": "offline"})
        self.assertEqual(len(down.calls), 1)

    def test_off_means_no_requests(self):
        self.settings.update(web_search=False)
        net = self.net()
        self.assertEqual(self.web.lookup("purify water", self.packs, opener=net), ([], {"state": "off"}))
        self.assertEqual(net.calls, [])

    def test_keep_makes_a_page_trusted_and_remove_deletes_it(self):
        from kb import research
        self.web.lookup("how do I purify water to drink", self.packs, opener=self.net())
        pid = self.web.saved()[0]["id"]
        self.assertTrue(self.web.keep(self.packs, pid))
        self.assertEqual(self.web.count(), 0)
        self.assertEqual([p["url"] for p in research.approved()], ["https://health.example/water"])
        research.build_pack(self.packs / "frank-research.kbpack")  # the kept record builds as before
        self.web.lookup("how do I purify water to drink", self.packs, opener=self.net())
        self.assertIsNotNone(self.web.remove(self.packs, self.web.saved()[0]["id"]))
        self.assertIsNone(self.web.remove(self.packs, "nonsense"))
        self.assertEqual(self.web.count(), 0)

    def test_prompt_marks_web_passages_and_prefers_the_library(self):
        from kb import ask
        from kb.store import Hit
        lib = Hit("medlineplus", "Water purification", "", "Boil water for one minute.", None, -1.0)
        webhit = Hit("frank-web", "Purifying water", "", "Use bleach.", "https://health.example/water", 0.0)
        system, user = (m["content"] for m in ask.build_messages("purify water?", [lib, webhit]))
        self.assertIn("Prefer the library", system)
        self.assertIn("[1] (medlineplus)", user)
        self.assertIn("[2] (WEB, not reviewed: https://health.example/water)", user)
        system, _ = (m["content"] for m in ask.build_messages("purify water?", [lib]))
        self.assertNotIn("WEB PASSAGES", system)


class KeepPageAddressTests(unittest.TestCase):
    def test_search_server_address_in_the_page_box_points_to_the_right_box(self):
        from kb import research
        for addr in ("http://100.108.29.115:8888", "192.168.1.20:8888", "searxng.local"):
            with self.assertRaises(ValueError) as e:
                research.add_page(addr, opener=lambda *a, **k: None)
            self.assertIn("Live web search", str(e.exception), addr)

    def test_addresses_without_https_are_completed(self):
        from kb import research
        seen = []

        def opener(req, timeout=None):
            seen.append(req.full_url)
            raise urllib.error.URLError("stop here")
        for addr in ("www.example.org/page", "http://www.example.org/page"):
            with self.assertRaises(OSError):
                research.add_page(addr, opener=opener)
        self.assertTrue(all(u.startswith("https://www.example.org/") for u in seen), seen)


class RefreshTests(unittest.TestCase):
    def test_a_finished_build_does_not_close_packs_a_question_is_reading(self):
        # Reported: "Cannot operate on a closed database" when a build finished mid-question.
        from kb import packs as packs_mod, retrieve, server
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for name in ("a", "b"):
                (d / name).mkdir()
                (d / name / "x.md").write_text(f"# {name}\n\n" + "Water purification by boiling. " * 30, encoding="utf-8")
                packs_mod.build(str(d / name), str(d / "packs" / f"{name}.kbpack"))
            app = server.App(d / "packs", "m", "http://127.0.0.1:9/v1")
            try:
                in_flight = list(app.packs)                 # a question picked these packs...
                app._release("b")                           # ...then b is rebuilt
                app._built("b")
                hits = retrieve.search(in_flight, "water boiling", k=4)  # must not raise
                self.assertTrue(any(h.pack == "a" for h in hits))
                self.assertIn("a", [p.name for p in app.packs])
                self.assertIs(next(p for p in app.packs if p.name == "a"),
                              next(p for p in in_flight if p.name == "a"))  # untouched pack kept open
            finally:
                for p in app.packs:
                    p.close()

    def test_unchanged_packs_stay_open_when_another_changes(self):
        from kb import packs as packs_mod, server
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for name in ("a", "b"):
                (d / name).mkdir()
                (d / name / "x.md").write_text(f"# {name}\n\nSome text about {name}.", encoding="utf-8")
                packs_mod.build(str(d / name), str(d / "packs" / f"{name}.kbpack"))
            app = server.App(d / "packs", "m", "http://127.0.0.1:9/v1")
            try:
                first = {p.name: p for p in app.packs}
                path = d / "packs" / "b.kbpack"
                os.utime(path, (path.stat().st_atime, path.stat().st_mtime + 5))
                app.refresh()
                now = {p.name: p for p in app.packs}
                self.assertIs(now["a"], first["a"])
                self.assertIsNot(now["b"], first["b"])
                first["b"].conn.execute("SELECT count(*) FROM docs").fetchone()  # still open for a question in flight
            finally:
                app.close()


if __name__ == "__main__":
    unittest.main()
