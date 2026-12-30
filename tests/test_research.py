"""Supervised research: only allowed sites, robots.txt respected, nothing used until approved."""
import json
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from kb import research

ARTICLE = """<html><head><title>Tick bites | Ready</title></head><body><nav>Menu</nav><main>
<h1>Tick bites</h1><p>To remove a tick, use fine-tipped tweezers. Grasp the tick close to the skin and pull
upward with steady, even pressure. Do not twist or jerk the tick. After removing the tick, clean the bite
area and your hands with rubbing alcohol or soap and water.</p><p>Watch for a rash or fever over the next
several weeks and see a doctor if either develops. Ticks can carry Lyme disease.</p></main></body></html>"""

INDEX = """<html><body><a href="/tick-bites">Tick bites</a> <a href="/floods">Floods</a> <a href="/tick-film">Tick film</a>
<a href="https://evil.example/tick-bites">Tick bites elsewhere</a></body></html>"""

FILM = ("<html><head><title>Tick, Tick... Boom! (film)</title></head><body><main>"
        "<p>Tick, Tick... Boom! is a 2021 musical drama film about a composer in New York who worries about "
        "turning thirty and whether his work will ever be staged.</p>"
        "<p>Several songs were removed from the stage version during editing, and the cast rehearsed for weeks "
        "before shooting began in the spring.</p>"
        "<p>Critics praised the lead performance, and the film safely recovered its budget through streaming "
        "and festival screenings around the world.</p></main></body></html>")

OFF_TOPIC = "<html><body><main><p>" + "Floods happen when rivers rise. " * 30 + "</p></main></body></html>"

MEDLINE = """<nlmSearchResult><list><document rank="0" url="https://medlineplus.gov/tickbites.html">
<content name="title">&lt;span class="qt0"&gt;Tick&lt;/span&gt; Bites</content>
<content name="FullSummary">&lt;p&gt;Ticks are small bugs. To remove a tick safely, use tweezers to grasp it near
the skin and pull it out steadily. Clean the bite. Tick bites can spread diseases such as Lyme disease, so
watch for symptoms and remove ticks promptly after outdoor activities in grassy or wooded areas. Check your
skin, clothing and pets for ticks after being outdoors.&lt;/p&gt;</content>
</document></list></nlmSearchResult>"""


class FakeResponse:
    def __init__(self, url, body, ctype="text/html; charset=utf-8"):
        self.url, self.body, self.headers = url, body.encode(), {"Content-Type": ctype}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def geturl(self):
        return self.url

    def read(self, n=-1):
        return self.body


class FakeWeb:
    def __init__(self, pages, robots="User-agent: *\nDisallow: /private\n"):
        self.pages, self.robots, self.requested = pages, robots, []

    def __call__(self, req, timeout=20):
        url = req.full_url
        self.requested.append(url)
        if url.endswith("/robots.txt"):
            return FakeResponse(url, self.robots, "text/plain")
        for prefix, body in self.pages.items():
            if url.startswith(prefix):
                if isinstance(body, tuple):  # (redirect target, body)
                    return FakeResponse(body[0], body[1])
                return FakeResponse(url, body, "text/xml" if "wsearch" in url else "text/html; charset=utf-8")
        raise urllib.error.HTTPError(url, 404, "not found", {}, None)


SITES = [
    {"name": "Ready", "kind": "index", "hosts": ["www.ready.gov"], "start": ["https://www.ready.gov/be-informed"]},
    {"name": "MedlinePlus", "kind": "medlineplus", "hosts": ["wsearch.nlm.nih.gov", "medlineplus.gov"]},
]


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        patches = [patch.object(research, "_dir", lambda: root / "research"),
                   patch.object(research, "sites", lambda: SITES),
                   patch.object(research.time, "sleep", lambda s: None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def web(self, **extra):
        pages = {"https://www.ready.gov/be-informed": INDEX, "https://www.ready.gov/tick-bites": ARTICLE,
                 "https://www.ready.gov/tick-film": FILM,
                 "https://www.ready.gov/floods": OFF_TOPIC, "https://wsearch.nlm.nih.gov/ws/query": MEDLINE}
        pages.update(extra)
        return FakeWeb(pages)

    def test_only_topic_words_leave_the_pc(self):
        self.assertEqual(research.key_words("How do I remove a tick safely from my child?"),
                         ["remove", "tick", "safely", "child"])

    def test_words_after_without_or_no_are_not_searched(self):
        self.assertEqual(research.key_words("How do I purify water without a filter?"), ["purify", "water"])
        self.assertEqual(research.key_words("How do I communicate with no cell service or internet?"),
                         ["communicate"])

    def test_can_as_a_verb_means_canning(self):
        self.assertIn("canning", research.key_words("How do I safely can low-acid vegetables?"))
        self.assertNotIn("canning", research.key_words("Can I eat wild mushrooms?"))
        self.assertNotIn("canning", research.key_words("What can I use instead of bleach?"))

    def test_local_model_writes_the_search_and_judges_each_page(self):
        research.add("How do I get a tick off my kid?")
        prompts = []

        def ask(prompt):
            prompts.append(prompt)
            if "search phrases" in prompt:
                return '{"searches": ["tick removal", "Tick bite (first aid)!"]}'
            helps = "tweezers" in prompt
            return '{"helps": %s, "reason": "%s"}' % ("true" if helps else "false",
                                                       "explains removal" if helps else "about a film")
        web = self.web()
        ok, _ = research.run(log=lambda *_: None, opener=web, ask=ask)
        self.assertTrue(ok)
        lines = "\n".join(research.last_run()["lines"])
        self.assertIn("sending only: tick removal | tick bite first aid", lines)
        self.assertIn("found: Tick bites (Ready): explains removal", lines)
        self.assertIn("skipped (model: about a film): Tick, Tick... Boom! (film)", lines)
        self.assertNotIn("Floods", lines)  # never mentions ticks: not even shown to the model
        self.assertFalse(any("kid" in u for u in web.requested))  # the question itself never leaves the PC
        self.assertIn("kid", prompts[0])  # the local model does see the question: it runs on this PC

    def test_falls_back_to_keywords_when_the_model_fails(self):
        research.add("How do I remove a tick?")

        def ask(prompt):
            raise OSError("connection refused")
        research.run(log=lambda *_: None, opener=self.web(), ask=ask)
        lines = "\n".join(research.last_run()["lines"])
        self.assertIn("using keyword rules instead", lines)
        self.assertIn("found: Tick bites (Ready)", lines)

    def test_sites_you_have_in_full_offline_are_not_searched(self):
        installed = [{"name": "enwiki", "source_file": "enwiki-20261101-pages-articles-multistream.xml.bz2",
                      "docs": 6_800_000},
                     {"name": "enwikipedia-zim", "source_file": "wikipedia_en_medicine_maxi_2026-10.zim", "docs": 61_243},
                     {"name": "wikibooks-sample", "source_file": "wikibooks_en_all_maxi_2026-09.zim", "docs": 200}]
        self.assertEqual(research.offline_copies(installed), {"en.wikipedia.org": "enwiki"})
        self.assertEqual(research.offline_copies(installed[1:]), {})  # WikiMed isn't all of Wikipedia
        self.assertEqual(research.offline_copies([{"name": "medlineplus.gov", "docs": 9000,
                                                   "source_file": "medlineplus.gov_en_all_2025-01.zim"}]),
                         {"medlineplus.gov": "medlineplus.gov"})
        wiki = {"name": "Wikipedia", "kind": "mediawiki", "hosts": ["en.wikipedia.org"]}
        research.add("How do I remove a tick?")
        web = self.web()
        with patch.object(research, "sites", lambda: SITES + [wiki]):
            research.run(log=lambda *_: None, opener=web, offline={"en.wikipedia.org": "enwiki"})
        self.assertFalse(any("wikipedia.org" in u for u in web.requested))
        self.assertIn("Wikipedia: not searched online, you have all of it offline (pack enwiki)",
                      research.last_run()["lines"])
        self.assertTrue(research.pending())  # the other sites still were

    def test_manner_words_do_not_count_toward_relevance(self):
        words = research.key_words("How do I remove a tick safely?")
        self.assertEqual(research.topic_words(words), ["remove", "tick"])
        badge = ("B. Show that you know first aid for injuries that could occur while cycling, including cuts, "
                 "blisters, sunburn, insect stings, tick bites, and snakebite. Explain how to ride safely.")
        self.assertLess(research.relevance(words, badge), research.MIN_SHARE)
        self.assertGreaterEqual(research.relevance(words, ARTICLE), research.MIN_SHARE)

    def test_queue_add_dedupes_and_rejects_empty_questions(self):
        self.assertTrue(research.add("How do I remove a tick?"))
        self.assertFalse(research.add("how do I remove a tick?"))
        self.assertFalse(research.add("why?"))
        self.assertEqual(len(research.queue()), 1)

    def test_research_finds_relevant_pages_and_waits_for_approval(self):
        research.add("How do I remove a tick?")
        web = self.web()
        ok, msg = research.run(log=lambda *_: None, opener=web)
        self.assertTrue(ok, msg)
        found = research.pending()
        urls = {p["url"] for p in found}
        self.assertIn("https://www.ready.gov/tick-bites", urls)
        self.assertIn("https://medlineplus.gov/tickbites.html", urls)
        self.assertNotIn("https://www.ready.gov/floods", urls)  # off-topic pages aren't followed or kept
        self.assertNotIn("https://www.ready.gov/tick-film", urls)  # the words appear, but never together
        self.assertIn("skipped (no passage covers the question): Tick, Tick... Boom! (film)",
                      "\n".join(research.last_run()["lines"]))
        self.assertFalse(any("evil.example" in u for u in web.requested))
        self.assertEqual(research.queue(), [])
        self.assertEqual(research.history()[0]["found"], len(found))
        self.assertEqual(research.approved(), [])  # nothing is used until the user keeps it
        tick = next(p for p in found if "ready.gov" in p["url"])
        self.assertEqual(tick["title"], "Tick bites")
        self.assertIn("tweezers", tick["snippet"])
        # the same page is never fetched into the review list twice
        research.add("How should I remove a tick?")
        research.run(log=lambda *_: None, opener=self.web())
        self.assertEqual(len(research.pending()), len(found))

    def test_robots_txt_is_respected_for_web_pages(self):
        research.add("How do I remove a tick?")
        web = self.web()
        web.robots = "User-agent: *\nDisallow: /\n"
        research.run(log=lambda *_: None, opener=web)
        self.assertFalse(any("ready.gov" in p["url"] for p in research.pending()))
        self.assertNotIn("https://www.ready.gov/tick-bites", web.requested)

    def test_redirect_off_the_allowed_sites_is_refused(self):
        f = research.Fetcher({"www.ready.gov"}, self.web(**{"https://www.ready.gov/go": ("https://evil.example/x", ARTICLE)}))
        with self.assertRaises(PermissionError):
            f.text("https://www.ready.gov/go")
        with self.assertRaises(PermissionError):
            f.text("http://www.ready.gov/tick-bites")
        with self.assertRaises(PermissionError):
            f.text("https://evil.example/tick-bites")

    def test_keep_builds_a_pack_that_cites_the_web_address(self):
        from kb.retrieve import Pack
        research.add("How do I remove a tick?")
        research.run(log=lambda *_: None, opener=self.web())
        page = next(p for p in research.pending() if "ready.gov" in p["url"])
        other = next(p for p in research.pending() if p["id"] != page["id"])
        self.assertTrue(research.decide(page["id"], keep=True))
        self.assertTrue(research.decide(other["id"], keep=False))
        self.assertEqual(research.pending(), [])
        out = Path(self.tmp.name) / "frank-research.kbpack"
        self.assertEqual(research.build_pack(out), 1)
        pack = Pack(out)
        try:
            hits = pack.search("tick tweezers", k=3)
            self.assertTrue(hits)
            self.assertEqual(hits[0].source, "https://www.ready.gov/tick-bites")
            self.assertIn("retrieved", hits[0].body)
        finally:
            pack.close()
        self.assertFalse(research.decide("../../etc", keep=True))

    def test_user_can_fetch_a_page_they_trust_which_still_needs_approval(self):
        web = FakeWeb({"https://example.org/guide": ARTICLE})
        rec = research.add_page("https://example.org/guide", opener=web)
        self.assertEqual(rec["title"], "Tick bites")
        self.assertEqual(research.approved(), [])
        with self.assertRaises(ValueError):
            research.add_page("ftp://example.org/guide", opener=web)
        self.assertEqual(research.add_page("http://example.org/guide", opener=web)["url"],
                         "https://example.org/guide")  # upgraded: Frank only reads https

    def test_overnight_only_when_on_at_night_with_something_queued(self):
        night = time.strptime("2026-12-04 02:30", "%Y-%m-%d %H:%M")
        day = time.strptime("2026-12-04 14:30", "%Y-%m-%d %H:%M")
        with patch("kb.research.settings.load", return_value={"research_overnight": True}):
            self.assertFalse(research.due_tonight(night))  # queue empty
            research.add("How do I remove a tick?")
            self.assertTrue(research.due_tonight(night))
            self.assertFalse(research.due_tonight(day))
        with patch("kb.research.settings.load", return_value={"research_overnight": True,
                                                              "research_last_night": "2026-12-04"}):
            self.assertFalse(research.due_tonight(night))
        with patch("kb.research.settings.load", return_value={}):
            self.assertFalse(research.due_tonight(night))


class ResearchApiTests(unittest.TestCase):
    def test_research_is_managed_from_the_pc_only(self):
        import http.server
        import threading
        import urllib.request
        from types import SimpleNamespace
        from kb import server
        app = SimpleNamespace(research_state=lambda: {"queue": []}, research_action=lambda req: ({"ok": True}, 200))
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{httpd.server_port}/api/research"
        try:
            self.assertEqual(json.loads(urllib.request.urlopen(base).read()), {"queue": []})
            with patch("kb.server._is_local", return_value=False):
                with self.assertRaises(urllib.error.HTTPError) as got:
                    urllib.request.urlopen(base)
                self.assertEqual(got.exception.code, 403)
                req = urllib.request.Request(base, data=b'{"action":"run"}', method="POST",
                                             headers={"Content-Type": "application/json"})
                with self.assertRaises(urllib.error.HTTPError) as got:
                    urllib.request.urlopen(req)
                self.assertEqual(got.exception.code, 403)
        finally:
            httpd.shutdown()
            httpd.server_close()
            t.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
