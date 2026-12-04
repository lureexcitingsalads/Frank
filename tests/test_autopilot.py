"""Autopilot: picks downloads that fit, verifies them, never deletes on its own."""
import hashlib
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import autopilot
from kb.autopilot import GB


def entry(file, size, title="T", flavour=""):
    name = file.rsplit("_", 1)[0]
    return (f'<entry><title>{title}</title><name>{name}</name><flavour>{flavour}</flavour>'
            f'<link rel="http://opds-spec.org/acquisition/open-access" type="application/x-zim" '
            f'href="https://download.kiwix.org/zim/x/{file}.meta4" length="{size}"/></entry>')


CATALOG_XML = {
    "ham": "<feed>" + entry("ham.stackexchange.com_en_all_2026-10.zim", int(0.3 * GB), "Amateur Radio") + "</feed>",
    "wikibooks": "<feed>" + entry("wikibooks_en_all_maxi_2026-09.zim", 5 * GB, "Wikibooks", "maxi")
                 + entry("wikibooks_en_all_nopic_2026-09.zim", 2 * GB, "Wikibooks", "nopic") + "</feed>",
    "outdoors": "<feed>" + entry("outdoors.stackexchange.com_en_all_2026-11.zim", int(0.2 * GB)) + "</feed>",
}


class FakeResp(io.BytesIO):
    def __init__(self, url, body, status=200):
        super().__init__(body)
        self.url, self.status = url, status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def geturl(self):
        return self.url


class FakeKiwix:
    def __init__(self, files=None, catalog=CATALOG_XML):
        self.files, self.catalog, self.requests = files or {}, catalog, []

    def __call__(self, req, timeout=30):
        url = req.full_url
        self.requests.append((url, dict(req.header_items())))
        if url.startswith(autopilot.KIWIX_CATALOG):
            key = url.split("q=")[1] if "q=" in url else url.split("name=")[1].split(".")[0]
            return FakeResp(url, self.catalog.get(key, "<feed></feed>").encode())
        for name, data in self.files.items():
            if url.endswith(name + ".meta4"):
                sha = hashlib.sha256(data).hexdigest()
                xml = (f'<metalink><file name="{name}"><size>{len(data)}</size><hash type="sha-256">{sha}</hash>'
                       f'<url priority="1">http://mirror.example/{name}</url><url priority="2">https://mirror2.example/{name}</url>'
                       f'</file></metalink>')
                return FakeResp(url, xml.encode())
            if url.endswith("/" + name):
                rng = req.get_header("Range")
                if rng:
                    start = int(rng.split("=")[1].rstrip("-"))
                    return FakeResp(url, data[start:], 206)
                return FakeResp(url, data)
        raise OSError("not found " + url)


CATALOG = [{"id": "ham", "name": "Amateur Radio Stack Exchange", "kiwix": "ham", "installed": "^ham"},
           {"id": "wikibooks", "name": "Wikibooks", "kiwix": "wikibooks", "installed": "wikibooks"},
           {"id": "canning", "name": "Canning guide", "installed": "canning"}]


class SpaceTests(unittest.TestCase):
    def test_reserve_is_twenty_gb_or_ten_percent(self):
        self.assertEqual(autopilot.reserve_bytes(100 * GB), 20 * GB)
        self.assertEqual(autopilot.reserve_bytes(1000 * GB), 100 * GB)


class CatalogTests(unittest.TestCase):
    def test_parses_kiwix_entries(self):
        e = autopilot.kiwix_entries("wikibooks", FakeKiwix())
        self.assertEqual([x["file"] for x in e], ["wikibooks_en_all_maxi_2026-09.zim", "wikibooks_en_all_nopic_2026-09.zim"])
        self.assertEqual(e[0]["size"], 5 * GB)
        self.assertEqual(e[0]["date"], "2026-09")

    def test_pictures_when_they_fit_smaller_version_when_not(self):
        e = autopilot.kiwix_entries("wikibooks", FakeKiwix())
        self.assertIn("_maxi_", autopilot.pick_entry(e, "wikibooks", 10 * GB)["file"])
        self.assertIn("_nopic_", autopilot.pick_entry(e, "wikibooks", 3 * GB)["file"])
        self.assertIsNone(autopilot.pick_entry(e, "wikibooks", 1 * GB))


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.zims = Path(self.tmp.name) / "zims"
        self.zims.mkdir()

    def report(self, *ids):
        return {"suggestions": [{"id": i, "questions": [f"q{n}" for n in range(qs)]} for i, qs in ids]}

    def test_downloads_what_closes_gaps_within_budget(self):
        items = autopilot.plan(self.report(("ham", 1), ("wikibooks", 3), ("canning", 2)), CATALOG, [], [self.zims],
                               budget=4 * GB, opener=FakeKiwix(), log=lambda *_: None)
        files = [i["file"] for i in items]
        # ham helps fewer questions but costs far less per question than any Wikibooks file
        self.assertEqual(files[0], "ham.stackexchange.com_en_all_2026-10.zim")
        self.assertIn("wikibooks_en_all_nopic_2026-09.zim", files)  # maxi doesn't fit in what's left
        self.assertLessEqual(sum(i["size"] for i in items), 4 * GB)
        self.assertFalse(any("canning" in f for f in files))  # no Kiwix download: left for research

    def test_skips_installed_sources_and_finds_updates(self):
        (self.zims / "outdoors.stackexchange.com_en_all_2026-01.zim").write_bytes(b"old")
        items = autopilot.plan(self.report(("ham", 1)), CATALOG, ["ham.stackexchange"], [self.zims],
                               budget=10 * GB, opener=FakeKiwix(), log=lambda *_: None)
        self.assertEqual([i["file"] for i in items], ["outdoors.stackexchange.com_en_all_2026-11.zim"])
        self.assertEqual(items[0]["reason"], "update")
        self.assertTrue(items[0]["replaces"].endswith("_2026-01.zim"))

    def test_falls_back_to_exact_book_names(self):
        cat = {"ham": CATALOG_XML["ham"]}  # word search for "ham.stackexchange" finds nothing; the name does
        web = FakeKiwix(catalog=cat)
        src = [{"id": "ham", "name": "Amateur Radio", "kiwix": "ham.stackexchange", "installed": "^ham"}]
        items = autopilot.plan(self.report(("ham", 1)), src, [], [self.zims], budget=10 * GB, opener=web,
                               log=lambda *_: None)
        self.assertEqual([i["file"] for i in items], ["ham.stackexchange.com_en_all_2026-10.zim"])
        self.assertTrue(any("name=ham.stackexchange.com_en_all" in u for u, _ in web.requests))

    def test_starter_references_come_after_gaps_by_exact_book_name(self):
        cat = dict(CATALOG_XML, **{"zimgit-water_en": "<feed>" + entry("zimgit-water_en_2024-08.zim", 20 << 20) + "</feed>",
                                   "zimgit-knots_en": "<feed>" + entry("zimgit-knots_en_2024-08.zim", 27 << 20) + "</feed>"})
        web = FakeKiwix(catalog=cat)
        src = CATALOG + [{"id": "w", "name": "Water", "kiwix": "zimgit-water_en", "book": "zimgit-water_en",
                          "installed": "^zimgit-water", "essential": True},
                         {"id": "k", "name": "Knots", "kiwix": "zimgit-knots_en", "book": "zimgit-knots_en",
                          "installed": "^zimgit-knots", "essential": True}]
        items = autopilot.plan(self.report(("ham", 1)), src, ["zimgit-knots"], [self.zims], budget=10 * GB,
                               opener=web, log=lambda *_: None)
        self.assertEqual([(i["file"], i["reason"]) for i in items],
                         [("ham.stackexchange.com_en_all_2026-10.zim", "gap"), ("zimgit-water_en_2024-08.zim", "starter")])
        self.assertTrue(any("name=zimgit-water_en" in u for u, _ in web.requests))
        self.assertFalse(any("q=zimgit" in u for u, _ in web.requests))  # exact names, no guessing

    def test_shipped_catalogue_starters_have_exact_book_names(self):
        import json
        cat = json.loads((Path(autopilot.__file__).parent / "catalog.json").read_text(encoding="utf-8"))["sources"]
        starters = [c for c in cat if c.get("essential")]
        self.assertGreaterEqual(len(starters), 5)
        for c in starters:
            self.assertRegex(c["book"], r"^[a-z0-9.\-]+_en(_[a-z0-9\-]+)?$")
            self.assertTrue(c["installed"] and c["topics"])

    def test_nothing_when_no_space(self):
        self.assertEqual(autopilot.plan(self.report(("ham", 5)), CATALOG, [], [self.zims], budget=0,
                                        opener=FakeKiwix(), log=lambda *_: None), [])


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.data = b"zim-bytes" * 1000
        self.item = {"file": "ham.stackexchange.com_en_all_2026-10.zim",
                     "meta4": "https://download.kiwix.org/zim/x/ham.stackexchange.com_en_all_2026-10.zim.meta4"}

    def test_verified_download_prefers_https_mirror(self):
        web = FakeKiwix({self.item["file"]: self.data})
        path = autopilot.download(self.item, self.dir, log=lambda *_: None, opener=web)
        self.assertEqual(path.read_bytes(), self.data)
        self.assertTrue(any(u.startswith("https://mirror2.example/") for u, _ in web.requests))
        self.assertFalse(any(u.startswith("http://mirror.example/") for u, _ in web.requests))

    def test_resumes_a_partial_download(self):
        part = self.dir / (self.item["file"] + ".part")
        part.write_bytes(self.data[:4000])
        web = FakeKiwix({self.item["file"]: self.data})
        path = autopilot.download(self.item, self.dir, log=lambda *_: None, opener=web)
        self.assertEqual(path.read_bytes(), self.data)
        self.assertTrue(any(h.get("Range") == "bytes=4000-" for _, h in web.requests))

    def test_checksum_mismatch_is_deleted(self):
        web = FakeKiwix({self.item["file"]: self.data})
        real = web.__call__

        def corrupt(req, timeout=30):
            r = real(req, timeout)
            if req.full_url.endswith(".zim"):
                return FakeResp(r.url, b"tampered" + r.getvalue()[8:])
            return r
        with self.assertRaises(RuntimeError):
            autopilot.download(self.item, self.dir, log=lambda *_: None, opener=corrupt)
        self.assertEqual(list(self.dir.iterdir()), [])


class HousekeepingTests(unittest.TestCase):
    def test_lists_old_versions_but_never_deletes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "diy.stackexchange.com_en_all_2026-01.zim").write_bytes(b"x" * 10)
            (d / "diy.stackexchange.com_en_all_2026-10.zim").write_bytes(b"y")
            (d / "ifixit_en_all_2026-05.zim").write_bytes(b"z")
            old = autopilot.superseded([d])
            self.assertEqual([o["name"] for o in old], ["diy.stackexchange.com_en_all_2026-01.zim"])
            self.assertEqual(old[0]["size"], 10)
            self.assertTrue((d / "diy.stackexchange.com_en_all_2026-01.zim").exists())

    def test_runs_once_a_night_only_when_on(self):
        night = time.strptime("2026-12-05 03:00", "%Y-%m-%d %H:%M")
        with patch("kb.autopilot.settings.load", return_value={"autopilot": True}):
            self.assertTrue(autopilot.due_tonight(night))
            self.assertFalse(autopilot.due_tonight(time.strptime("2026-12-05 12:00", "%Y-%m-%d %H:%M")))
        with patch("kb.autopilot.settings.load", return_value={"autopilot": True, "autopilot_last_night": "2026-12-05"}):
            self.assertFalse(autopilot.due_tonight(night))
        with patch("kb.autopilot.settings.load", return_value={}):
            self.assertFalse(autopilot.due_tonight(night))


class MissedNightTests(unittest.TestCase):
    def test_warns_only_when_on_since_before_last_night_and_no_run(self):
        morning = time.strptime("2026-12-05 08:00", "%Y-%m-%d %H:%M")
        cases = [({"autopilot": True, "autopilot_on_since": "2026-12-04"}, True),
                 ({"autopilot": True, "autopilot_on_since": "2026-12-04", "autopilot_last_night": "2026-12-05"}, False),
                 ({"autopilot": True, "autopilot_on_since": "2026-12-05"}, False),  # turned on this morning
                 ({"autopilot_on_since": "2026-12-01"}, False)]
        for data, want in cases:
            with patch("kb.autopilot.settings.load", return_value=data):
                self.assertEqual(autopilot.missed_last_night(morning), want, data)
        with patch("kb.autopilot.settings.load", return_value=cases[0][0]):
            self.assertFalse(autopilot.missed_last_night(time.strptime("2026-12-05 03:00", "%Y-%m-%d %H:%M")))


class BuilderTests(unittest.TestCase):
    def test_follow_up_work_does_not_stop_the_automatic_task(self):
        from kb import library
        with tempfile.TemporaryDirectory() as d:
            b = library.Builder(Path(d))
            b.current = {"id": "task:autopilot", "yields": True}
            b.enqueue({"id": "zim:x", "pack": "x"}, preempt=False)
            self.assertFalse(b._cancelled)
            b.queue.clear()
            b.enqueue({"id": "zim:y", "pack": "y"})  # the user starting a build does stop it
            self.assertTrue(b._cancelled)
            b.queue.clear()
            b.current = None


if __name__ == "__main__":
    unittest.main()
