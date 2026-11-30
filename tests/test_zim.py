"""ZIM import tests. Builds small ZIMs with libzim's writer; skipped if libzim isn't installed."""

import tempfile
import unittest
from pathlib import Path

from kb import htmltext, retrieve

try:
    from libzim.writer import Creator, Hint, Item, StringProvider
except ImportError:  # pragma: no cover
    Creator = None

SE_QUESTION = """<!DOCTYPE html><html><head><title>Why does my hydraulic pump whine? - Motor Vehicle Maintenance</title>
<style>.x{}</style><script>var a=1;</script></head><body>
<header class="s-topbar"><ol class="s-navigation"><li><a href="questions">Questions</a></li><li>Tags</li><li>Users</li></ol></header>
<div class="container"><div id="left-sidebar" class="left-sidebar"><nav>Home Questions Tags Users</nav></div>
<div id="question-header"><h1><a class="question-hyperlink">Why does my hydraulic pump whine?</a></h1></div>
<div><span>Asked</span><time>Jan 3, 2020</time> Viewed 12k times</div>
<div id="mainbar" role="main">
 <div id="question" class="question" data-questionid="1" data-score="25">
  <div class="post-layout"><div class="votecell post-layout--left"><div class="js-vote-count">25</div></div>
  <div class="postcell post-layout--right"><div class="s-prose js-post-body"><p>My loader's hydraulic pump whines loudly when cold. What causes this?</p></div>
   <div class="post-taglist"><a class="post-tag">hydraulics</a><a class="post-tag">loader</a></div>
   <div class="post-signature"><div class="user-info">asked by SomeUser 1,234 reputation</div></div></div></div>
  <div class="post-layout--right js-post-comments-component"><div id="comments-1" class="comments js-comments-container">
   <ul class="comments-list"><li><span class="comment-copy">Is the oil level ok? COMMENTNOISE</span></li></ul></div></div>
 </div>
 <div id="answers"><div id="answers-header"><div class="answers-subheader"><h2>3 Answers</h2></div></div>
  <div id="answer-2" class="answer  accepted-answer" data-answerid="2" data-score="40">
   <div class="post-layout"><div class="votecell"><div class="js-vote-count">40</div></div>
   <div class="postcell"><div class="s-prose js-post-body"><p>A whine when cold is classic <strong>cavitation</strong>: thick oil can't fill the pump inlet fast enough.
   Check the suction strainer and use the correct viscosity oil for your climate.</p>
   <pre><code>Check list:
  1. strainer

  2. inlet hose</code></pre></div>
   <div class="post-signature"><div class="user-info">answered by Expert 50k</div></div></div></div>
  </div>
  <div id="answer-3" class="answer" data-answerid="3" data-score="-4">
   <div class="post-layout"><div class="postcell"><div class="s-prose js-post-body"><p>DOWNVOTEDNOISE just buy a new machine lol it is broken beyond repair surely.</p></div></div></div>
  </div>
 </div>
</div>
<div id="sidebar" class="show-votes"><h4>Linked</h4><a>SIDEBARNOISE other question</a></div>
</div></body></html>"""

SE_TAG_PAGE = "<html><body><h1>Questions tagged hydraulics</h1>" + "<p>TAGLISTNOISE question title here " * 40 + "</p></body></html>"
SE_USER_PAGE = "<html><body><h1>SomeUser</h1>" + "<p>USERNOISE profile text about me " * 40 + "</p></body></html>"

WIKI_PAGE = """<html><head><title>Hydraulic pump</title></head><body>
<h1>Hydraulic pump</h1>
<div class="hatnote">HATNOTENOISE For other uses see Pump.</div>
<table class="infobox"><tr><td>INFOBOXNOISE Type: pump</td></tr></table>
<p>A hydraulic pump is a mechanical source of power that converts mechanical power into hydraulic energy.<sup class="reference"><a>[1]</a></sup>
It generates flow with enough power to overcome pressure induced by the load at the pump outlet.</p>
<h2>Types<span class="mw-editsection">[edit]</span></h2>
<h3>Gear pumps</h3><p>Gear pumps are simple and economical pumps with fixed displacement, widely used on tractors and loaders because they tolerate contamination.</p>
<ul><li>External gear pumps</li><li>Internal gear pumps</li></ul>
<h2>References</h2><ol class="references"><li>REFNOISE Smith 2001</li></ol>
<div class="navbox">NAVBOXNOISE Pumps Valves Cylinders</div>
</body></html>"""


def build_zim(path: Path, name: str, pages: list[tuple[str, str, str]], redirects=()):
    class Page(Item):
        def __init__(self, p, t, html):
            super().__init__()
            self.p, self.t, self.html = p, t, html

        def get_path(self):
            return self.p

        def get_title(self):
            return self.t

        def get_mimetype(self):
            return "text/html"

        def get_contentprovider(self):
            return StringProvider(self.html)

        def get_hints(self):
            return {Hint.FRONT_ARTICLE: True}

    with Creator(str(path)).config_indexing(False, "eng") as c:
        c.set_mainpath(pages[0][0])
        for k, v in {"Name": name, "Title": f"{name} test", "Language": "eng", "Date": "2026-11-01",
                     "Description": "test zim", "Creator": "test", "Publisher": "test"}.items():
            c.add_metadata(k, v)
        for p, t, html in pages:
            c.add_item(Page(p, t, html))
        for p, t, target in redirects:
            c.add_redirection(p, t, target, {})


class PackNames(unittest.TestCase):
    def test_different_wikipedia_zims_get_different_names(self):
        from kb.zim import profile
        self.assertEqual(profile("wikipedia_en_all_maxi")["pack"], "enwikipedia-zim")
        self.assertEqual(profile("wikipedia_en_medicine_maxi")["pack"], "enwikipedia-medicine-zim")
        self.assertEqual(profile("wikibooks_en_all_maxi")["pack"], "enwikibooks-zim")  # unchanged


class HtmlTextTests(unittest.TestCase):
    def test_stack_exchange_page(self):
        title, secs = htmltext.extract(SE_QUESTION)
        self.assertEqual(title, "Why does my hydraulic pump whine?")
        names = [n for n, _ in secs]
        self.assertIn("Question (score 25)", names)
        self.assertIn("Answer (score 40, accepted)", names)
        text = "\n".join(t for _, t in secs)
        for noise in ("COMMENTNOISE", "DOWNVOTEDNOISE", "SIDEBARNOISE", "reputation", "var a", "Users"):
            self.assertNotIn(noise, text)
        self.assertIn("cavitation", text)
        self.assertIn("```\nCheck list:\n  1. strainer\n  2. inlet hose\n```", text)

    def test_wikipedia_page(self):
        title, secs = htmltext.extract(WIKI_PAGE)
        self.assertEqual(title, "Hydraulic pump")
        text = "\n".join(t for _, t in secs)
        for noise in ("HATNOTENOISE", "INFOBOXNOISE", "REFNOISE", "NAVBOXNOISE", "[1]", "[edit]"):
            self.assertNotIn(noise, text)
        self.assertIn("Types > Gear pumps", [n for n, _ in secs])
        self.assertIn("- External gear pumps", text)


@unittest.skipIf(Creator is None, "libzim not installed")
class ZimIngestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from kb import zim

        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        se = d / "mechanics.stackexchange.com_en_all_2026-11.zim"
        build_zim(se, "mechanics.stackexchange.com_en_all", [
            ("questions/1/why-does-my-hydraulic-pump-whine", "Why does my hydraulic pump whine?", SE_QUESTION),
            ("questions/tagged/hydraulics", "Questions tagged hydraulics", SE_TAG_PAGE),
            ("users/7/someuser", "SomeUser", SE_USER_PAGE),
        ], redirects=[("questions/1", "Why does my hydraulic pump whine?", "questions/1/why-does-my-hydraulic-pump-whine")])
        wk = d / "wikipedia_en_mechanics_maxi_2026-11.zim"
        build_zim(wk, "wikipedia_en_mechanics", [("Hydraulic_pump", "Hydraulic pump", WIKI_PAGE)])
        cls.packs_dir = d / "packs"
        cls.se_pack = zim.ingest(str(se), packs_dir=cls.packs_dir, workers=1)
        cls.wk_pack = zim.ingest(str(wk), packs_dir=cls.packs_dir, workers=2)  # exercise the process pool
        cls.packs = retrieve.load_packs(cls.packs_dir)

    @classmethod
    def tearDownClass(cls):
        for p in cls.packs:
            p.close()
        cls.tmp.cleanup()

    def test_pack_names_and_links(self):
        self.assertEqual(self.se_pack.name, "mechanics.stackexchange.kbpack")
        self.assertEqual(self.wk_pack.name, "enwikipedia-mechanics-zim.kbpack")
        hits = retrieve.search(self.packs, "hydraulic pump whine cold")
        self.assertTrue(hits)
        sources = {h.source for h in hits}
        self.assertIn("https://mechanics.stackexchange.com/questions/1/why-does-my-hydraulic-pump-whine", sources)
        self.assertIn("https://en.wikipedia.org/wiki/Hydraulic_pump", sources)

    def test_only_question_pages_kept(self):
        se = next(p for p in self.packs if p.name == "mechanics.stackexchange")
        self.assertEqual(se.meta["doc_count"], "1")  # tag page, user page and redirect skipped
        self.assertEqual(se.meta["version"], "2026-11-01")
        body = " ".join(r[0] for r in se.conn.execute("SELECT body FROM chunks"))
        self.assertNotIn("TAGLISTNOISE", body)
        self.assertNotIn("USERNOISE", body)

    def test_open_page_with_pictures_from_zim(self):
        import os
        from kb.zimserve import ZimShelf
        os.environ["KB_DOWNLOADS"] = self.tmp.name
        try:
            shelf = ZimShelf(self.packs_dir)
            wk = next(p for p in self.packs if p.name == "enwikipedia-mechanics-zim")
            url = shelf.view_url(wk.name, wk.meta, "https://en.wikipedia.org/wiki/Hydraulic_pump")
            self.assertEqual(url, "/zim/enwikipedia-mechanics-zim/Hydraulic_pump")
            data, mime = shelf.get(wk.meta["source"], "Hydraulic_pump")
            self.assertTrue(mime.startswith("text/html"))
            self.assertIn(b"INFOBOXNOISE", data)  # the original page, untouched
            self.assertIsNotNone(shelf.get(wk.meta["source"], ""))  # main page
            self.assertIsNone(shelf.get(wk.meta["source"], "No_such_page"))
            se = next(p for p in self.packs if p.name == "mechanics.stackexchange")
            self.assertEqual(shelf.page_path(se.meta, "https://mechanics.stackexchange.com/questions/1/x"), "questions/1/x")
        finally:
            del os.environ["KB_DOWNLOADS"]

    def test_home_page_and_redirects_go_to_real_path(self):
        """Pages must be shown at their own path or relative picture links break (iFixit home page)."""
        import os
        from kb.zimserve import ZimShelf
        os.environ["KB_DOWNLOADS"] = self.tmp.name
        try:
            shelf = ZimShelf(self.packs_dir)
            se = next(p for p in self.packs if p.name == "mechanics.stackexchange")
            zim_file = se.meta["source"]
            self.assertEqual(shelf.target(zim_file, ""), "questions/1/why-does-my-hydraulic-pump-whine")  # main page
            self.assertEqual(shelf.target(zim_file, "questions/1"), "questions/1/why-does-my-hydraulic-pump-whine")  # redirect
            self.assertEqual(shelf.target(zim_file, "questions/1/why-does-my-hydraulic-pump-whine"),
                             "questions/1/why-does-my-hydraulic-pump-whine")
            self.assertIsNone(shelf.target(zim_file, "nope"))
        finally:
            del os.environ["KB_DOWNLOADS"]

    def test_answer_sections_searchable(self):
        hits = retrieve.search(self.packs, "cavitation suction strainer viscosity", k=3)
        self.assertEqual(hits[0].section, "Answer (score 40, accepted)")


def make_pdf(lines: list[str]) -> bytes:
    """A minimal valid one-page PDF with text, without extra libraries."""
    stream = b"BT /F1 11 Tf 50 750 Td 14 TL " + b" ".join(b"(" + l.encode() + b") '" for l in lines) + b" ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 4 0 R >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += str(i).encode() + b" 0 obj\n" + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 " + str(len(objs) + 1).encode() + b"\n0000000000 65535 f \n"
    out += b"".join(str(o).zfill(10).encode() + b" 00000 n \n" for o in offsets)
    out += b"trailer\n<< /Size " + str(len(objs) + 1).encode() + b" /Root 1 0 R >>\nstartxref\n" + str(xref).encode() + b"\n%%EOF\n"
    return bytes(out)


class DocumentCollectionZim(unittest.TestCase):
    """Kiwix 'nautilus' collections: PDFs etc. under files/, titles in database.js."""

    @unittest.skipIf(Creator is None, "libzim not installed")
    def test_pdfs_and_text_inside_zim_are_indexed(self):
        try:
            import pypdf  # noqa: F401
        except ImportError:
            self.skipTest("pypdf not installed")
        from kb import zim
        pdf = make_pdf(["Water Guide", "Add 8 drops of bleach per gallon of clear water.",
                        "Wait 30 minutes before drinking it."])
        class Doc(Item):
            def __init__(self, p, c, m):
                super().__init__()
                self.p, self.c, self.m = p, c, m

            def get_path(self):
                return self.p

            def get_title(self):
                return ""

            def get_mimetype(self):
                return self.m

            def get_contentprovider(self):
                return StringProvider(self.c)

            def get_hints(self):
                return {Hint.FRONT_ARTICLE: False}

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            db = "var DATABASE = [\n" + str({"_id": "0", "ti": "Water Guide", "dsc": "Safe drinking water.",
                                               "aut": "Agency", "fp": ["water.pdf"]}) + ",\n];\n"
            with Creator(str(d / "zimgit-water_en_2024-01.zim")).config_indexing(False, "eng") as c:
                c.set_mainpath("home")
                for k, v in {"Name": "zimgit-water_en", "Title": "Water", "Language": "eng", "Date": "2024-01-01",
                             "Description": "d", "Creator": "c", "Publisher": "p"}.items():
                    c.add_metadata(k, v)
                c.add_item(Doc("home", "<html><body><div id=app></div></body></html>", "text/html"))
                c.add_item(Doc("database.js", db, "text/javascript"))
                c.add_item(Doc("display_rows.handlebars", "template source must not be indexed", "text/plain"))
                c.add_item(Doc("files/display_rows.handlebars", "template source must not be indexed", "text/plain"))
                c.add_item(Doc("files/app.js", "javascript source must not be indexed", "text/plain"))
                c.add_item(Doc("notes.txt", "loose text asset must not be indexed", "text/plain"))
                c.add_item(Doc("files/water.pdf", pdf, "application/pdf"))
            out = zim.ingest(str(d / "zimgit-water_en_2024-01.zim"), packs_dir=d / "packs", workers=1)
            p = retrieve.load_packs(d / "packs")[0]
            try:
                hits = retrieve.search([p], "bleach drops gallon")
                self.assertEqual(hits[0].title, "Water Guide")
                self.assertIn(hits[0].section, ("Page 1", "About this document"))
                self.assertTrue(hits[0].source.endswith("files/water.pdf"))
                self.assertEqual(p.meta["doc_count"], "1")
                body = " ".join(r[0] for r in p.conn.execute("SELECT body FROM chunks"))
                for noise in ("template source", "javascript source", "loose text asset"):
                    self.assertNotIn(noise, body)
            finally:
                p.close()
            self.assertTrue(out.exists())


class PackWriterWindowsTests(unittest.TestCase):
    def test_replace_retries_transient_permission_error(self):
        from unittest.mock import patch
        from kb import store

        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "retry.kbpack"
            writer = store.PackWriter(out, {"name": "retry", "title": "Retry test"})
            writer.add_doc("Test document", None, [("", "searchable body")])
            original = store.os.replace
            attempts = 0

            def flaky_replace(src, dst):
                nonlocal attempts
                attempts += 1
                if attempts < 3:
                    raise PermissionError("temporary Windows file lock")
                return original(src, dst)

            with patch.object(store.os, "replace", side_effect=flaky_replace):
                result = writer.close()
            self.assertEqual(attempts, 3)
            self.assertTrue(result.exists())


@unittest.skipIf(Creator is None, "libzim not installed")
class EmptyZimImportTests(unittest.TestCase):
    def test_empty_import_is_rejected_and_partial_removed(self):
        from kb import zim

        class Image(Item):
            def __init__(self):
                super().__init__()

            def get_path(self):
                return "image.png"

            def get_title(self):
                return "Image"

            def get_mimetype(self):
                return "image/png"

            def get_contentprovider(self):
                return StringProvider("not an image")

            def get_hints(self):
                return {}

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            source = d / "empty_en_all_2026-11.zim"
            with Creator(str(source)).config_indexing(False, "eng") as c:
                c.set_mainpath("image.png")
                c.add_metadata("Name", "empty_en_all")
                c.add_metadata("Title", "Empty test")
                c.add_metadata("Language", "eng")
                c.add_metadata("Date", "2026-11-01")
                c.add_item(Image())
            out = d / "empty.kbpack"
            with self.assertRaisesRegex(RuntimeError, "No searchable documents"):
                zim.ingest(str(source), out=str(out), name="empty", workers=1)
            self.assertFalse(out.exists())
            self.assertFalse(out.with_suffix(".kbpack.partial").exists())


if __name__ == "__main__":
    unittest.main()
