"""Run from offline-llm/:  python -m unittest discover -s tests"""

import bz2
import os
import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path

from kb import ask, llm, mediawiki, packs, retrieve, wikitext
from kb.chunking import chunk_text

ROOT = Path(__file__).resolve().parent.parent

LEAD = " ".join(["A hydraulic pump converts mechanical power into hydraulic energy."] * 6)

DUMP = f"""<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">
  <siteinfo><sitename>Wikipedia</sitename></siteinfo>
  <page><title>Hydraulic pump</title><ns>0</ns><id>1</id>
    <revision><text>{{{{Short description|Device}}}}
{{{{Infobox machine|name=Pump|{{{{nested|x}}}}}}}}
'''Hydraulic pumps''' are used in [[hydraulics|hydraulic]] drive systems.&lt;ref&gt;{{{{cite book|title=X}}}}&lt;/ref&gt; {LEAD}
[[File:Pump.jpg|thumb|A [[gear pump]] cutaway]]
== Types ==
=== Gear pumps ===
[[Gear pump]]s are simple and robust fixed displacement pumps used on many [[tractor]]s and loaders. They tolerate contamination well and are cheap to make.
{{| class="wikitable"
|-
| cell || cell
|}}
== References ==
{{{{reflist}}}} Some reference junk that should be dropped entirely from the index.
[[Category:Pumps]]</text></revision></page>
  <page><title>Pump (redirect)</title><ns>0</ns><id>2</id><redirect title="Hydraulic pump"/>
    <revision><text>#REDIRECT [[Hydraulic pump]]</text></revision></page>
  <page><title>Talk:Hydraulic pump</title><ns>1</ns><id>3</id>
    <revision><text>Talk page text that must not be indexed because it is not an article.</text></revision></page>
  <page><title>Pump (disambiguation)</title><ns>0</ns><id>4</id>
    <revision><text>'''Pump''' may refer to many things in many contexts. {{{{disambiguation}}}}</text></revision></page>
</mediawiki>"""


class WikitextTests(unittest.TestCase):
    def test_clean_strips_markup(self):
        t = wikitext.clean("'''Bold''' [[Target|label]] {{a|{{b}}}} x<ref>r</ref> [http://e.com site] &amp;")
        self.assertEqual(t, "Bold label x site &")

    def test_sections_skip_references(self):
        secs = wikitext.sections("Lead text.\n== History ==\nOld.\n== References ==\nJunk\n=== Sub ===\nMore junk\n== Later ==\nKeep")
        self.assertEqual([h for h, _ in secs], ["", "History", "Later"])


class AuthTests(unittest.TestCase):
    def test_basic_auth(self):
        import base64
        from kb.server import _authorized
        tok = lambda u, p: "Basic " + base64.b64encode(f"{u}:{p}".encode()).decode()
        self.assertTrue(_authorized(tok("anyone", "pa:ss word"), "pa:ss word"))
        self.assertFalse(_authorized(tok("anyone", "wrong"), "pa:ss word"))
        self.assertFalse(_authorized(None, "x"))
        self.assertFalse(_authorized("Basic !!!notbase64", "x"))


class LeftoverBuildTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows job objects")
    def test_builds_end_when_offlm_ends(self):
        """Closing OffLM must end its builds (they used to keep running and lock files)."""
        import subprocess
        import sys
        import time
        from kb import library
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            self.assertTrue(library.contain(child))
            k32, job = library._windows_job()
            k32.CloseHandle(job)  # what happens when OffLM exits
            library._job = None
            deadline = time.time() + 10
            while child.poll() is None and time.time() < deadline:
                time.sleep(0.2)
            self.assertIsNotNone(child.poll(), "child kept running after the job closed")
        finally:
            if child.poll() is None:
                child.kill()


class UiScriptTests(unittest.TestCase):
    def test_page_script_has_no_syntax_errors(self):
        """A single stray character in ui.html's script breaks the whole app."""
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not installed")
        html = (ROOT / "kb" / "ui.html").read_text(encoding="utf-8")
        script = html[html.rindex("<script>") + 8: html.rindex("</script>")]
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(script)
        try:
            r = subprocess.run([node, "--check", f.name], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            Path(f.name).unlink()


class SafetyTests(unittest.TestCase):
    def test_urgent_questions_detected(self):
        from kb.safety import is_urgent
        for q in ("How do I stop heavy bleeding from a cut?", "How do I do CPR on an adult?",
                  "Is it safe to run a generator in the garage? carbon monoxide?", "My child swallowed bleach",
                  "I smell gas in the kitchen", "What are the warning signs of a heart attack?"):
            self.assertTrue(is_urgent(q), q)
        for q in ("What is the capital of Australia?", "How do I bake bread without yeast?",
                  "How do I change a flat tire?", "How does compound interest work?"):
            self.assertFalse(is_urgent(q), q)

    def test_safety_prompt_added(self):
        from kb import ask
        msgs = ask.build_messages("bleeding", [], urgent=True)
        self.assertIn("SAFETY MODE", msgs[0]["content"])
        self.assertNotIn("SAFETY MODE", ask.build_messages("bread", [])[0]["content"])


class ChunkTests(unittest.TestCase):
    def test_long_text_is_split(self):
        text = "\n\n".join(" ".join(["word"] * 120) + "." for _ in range(10))
        chunks = chunk_text(text)
        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(len(c.split()) <= 350 for c in chunks))


class SiteGuess(unittest.TestCase):
    def test_guess_site(self):
        self.assertEqual(mediawiki.guess_site("simplewiki-latest-pages-articles.xml.bz2"), "https://simple.wikipedia.org/wiki/")
        self.assertEqual(mediawiki.guess_site("enwiki-latest-pages-articles.xml.bz2"), "https://en.wikipedia.org/wiki/")
        self.assertEqual(mediawiki.guess_site("enwikibooks-latest-pages-articles.xml.bz2"), "https://en.wikibooks.org/wiki/")


def _filler_wiki(n=3000):
    """A Wikipedia-like dump: many articles using everyday words ("work", "oil",
    "engine" now and then) plus one real Diesel engine article."""
    import random
    random.seed(0)
    common = "people work worked working city river music history oil water king war team country school".split()
    pages = []
    for i in range(n):
        words = [random.choice(common) for _ in range(60)]
        if i % 50 == 0:
            words.append("engine")
        pages.append((f"Topic {i}", " ".join(words) + "."))
    pages.append(("Diesel engine",
        "A diesel engine is an internal combustion engine. The diesel engine works by compressing air "
        "until it is hot enough to ignite the diesel fuel injected into the cylinder. " * 3))
    body = "".join(
        f"<page><title>{t}</title><ns>0</ns><id>{i}</id><revision><text>{x}</text></revision></page>"
        for i, (t, x) in enumerate(pages))
    return f'<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">{body}</mediawiki>'


class CrossPackRanking(unittest.TestCase):
    """Regression: tiny packs used to flood the top results with weak matches
    (git notes ranking above Wikipedia's Diesel engine article)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        dump = d / "simplewiki-test-pages-articles.xml"
        dump.write_text(_filler_wiki())
        mediawiki.ingest(str(dump), str(d / "packs" / "simplewiki.kbpack"), {"name": "simplewiki"}, workers=1)
        for name in ("mechanical-starter", "programming-starter"):
            packs.build(str(ROOT / "packs-src" / name), str(d / "packs" / f"{name}.kbpack"))
        cls.packs = retrieve.load_packs(d / "packs")

    @classmethod
    def tearDownClass(cls):
        for p in cls.packs:
            p.close()
        cls.tmp.cleanup()

    def test_wikipedia_article_beats_weak_small_pack_matches(self):
        hits = retrieve.search(self.packs, "how does a diesel engine work")
        self.assertEqual((hits[0].pack, hits[0].title), ("simplewiki", "Diesel engine"))
        self.assertNotIn("programming-starter", [h.pack for h in hits[:3]])
        self.assertTrue(hits[0].source.startswith("https://simple.wikipedia.org/wiki/"))

    def test_specialist_pack_still_wins_its_topic(self):
        hits = retrieve.search(self.packs, "pump whining and foamy oil")
        self.assertEqual(hits[0].section, "Cavitation versus aeration")

    def test_git_question_goes_to_git_notes(self):
        hits = retrieve.search(self.packs, "how do I undo a pushed commit")
        self.assertEqual(hits[0].section, "Undoing things")


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        dump = d / "testwiki-pages-articles.xml.bz2"
        dump.write_bytes(bz2.compress(DUMP.encode()))
        mediawiki.ingest(str(dump), str(d / "packs" / "testwiki.kbpack"), {"name": "testwiki"}, workers=1)
        packs.build(str(ROOT / "packs-src" / "mechanical-starter"), str(d / "packs" / "mechanical-starter.kbpack"))
        cls.packs = retrieve.load_packs(d / "packs")

    @classmethod
    def tearDownClass(cls):
        for p in cls.packs:
            p.close()
        cls.tmp.cleanup()

    def test_wiki_pack_contents(self):
        wiki = next(p for p in self.packs if p.name == "testwiki")
        self.assertEqual(wiki.meta["doc_count"], "1")  # redirect, talk, disambig all skipped
        bodies = " ".join(r[0] for r in wiki.conn.execute("SELECT body FROM chunks"))
        for junk in ("Infobox", "cite book", "reference junk", "wikitable", "Category", "[["):
            self.assertNotIn(junk, bodies)
        self.assertIn("Gear pumps are simple", bodies)

    def test_search_merges_packs(self):
        hits = retrieve.search(self.packs, "what causes pump cavitation?")
        self.assertTrue(hits)
        self.assertEqual(hits[0].pack, "mechanical-starter")
        self.assertIn("Cavitation", hits[0].section)

    def test_query_with_fts_syntax_is_safe(self):
        retrieve.search(self.packs, 'pump" OR NEAR( AND * -gear')  # must not raise

    def test_ask_against_fake_server(self):
        hits = retrieve.search(self.packs, "gear pump")
        messages = ask.build_messages("gear pump?", hits)
        self.assertIn("[1]", messages[-1]["content"])

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                assert body["stream"] is True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for piece in ["<think>hidden", " reasoning</think>", "Gear pumps ", "are robust [1]."]:
                    chunk = {"choices": [{"delta": {"content": piece}}]}
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                self.wfile.write(b"data: [DONE]\n\n")

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_port}/v1"
            text = "".join(ask.strip_thinking(llm.chat_stream(messages, model="x", base_url=url)))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(text, "Gear pumps are robust [1].")

    def test_web_ui_server(self):
        import urllib.request
        from kb import server
        app = server.App(self.packs[0].path.parent, model="m", url="http://127.0.0.1:9/v1")
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_port}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            self.assertIn(b"OffLM", opener.open(base + "/").read())
            names = [p["name"] for p in json.load(opener.open(base + "/api/packs"))]
            self.assertIn("mechanical-starter", names)
            hits = json.load(opener.open(base + "/api/search?q=foamy+oil&packs=mechanical-starter"))
            self.assertEqual(hits[0]["section"], "Cavitation versus aeration")
            req = urllib.request.Request(base + "/api/ask", data=b'{"question": "gear pump"}',
                                         headers={"Content-Type": "application/json"})
            stream = opener.open(req).read().decode()
            self.assertIn("event: sources", stream)
            self.assertIn("event: error", stream)  # no model running -> friendly error, not a crash
        finally:
            srv.shutdown()
            srv.server_close()
            for p in app.packs:
                p.close()

    def test_unreachable_server_gives_help(self):
        with self.assertRaises(llm.LLMUnavailable):
            list(llm.chat_stream([], base_url="http://127.0.0.1:9/v1", timeout=2))


if __name__ == "__main__":
    unittest.main()
