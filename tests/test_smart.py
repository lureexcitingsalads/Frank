"""Smart (embedding) re-ranking, against a stand-in for Ollama's /api/embed."""

import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path

from kb import embed, packs, retrieve

FIRE_WORDS = ("tinder", "kindling", "friction", "matches", "start a fire", "light a fire", "flint")
MUSIC_WORDS = ("song", "billboard", "album", "lyrics", "single", "band")


def fake_vector(text: str) -> list[float]:
    t = text.lower()
    return [1.0 + sum(t.count(w) for w in FIRE_WORDS), 1.0 + sum(t.count(w) for w in MUSIC_WORDS), 0.5]


class FakeOllama(http.server.BaseHTTPRequestHandler):
    calls = 0

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.calls += 1
        assert self.path == "/api/embed" and body["model"] == "nomic-embed-text"
        data = json.dumps({"embeddings": [fake_vector(x) for x in body["input"]]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


DOCS = {
    "we-didnt-start-the-fire.md": """# We Didn't Start the Fire

## Song
We Didn't Start the Fire is a song by Billy Joel. The song lists events and the lyrics repeat
"we didn't start the fire". The single reached number one on the Billboard chart and the album sold well.
The fire in the song is a metaphor; nobody starts a fire in the song. Fire fire start start.

## Other websites
Official site of the song with fire and start links and more start fire words here for testing.
""",
    "fire-making.md": """# Fire making

## Methods
Fire making is how people light a fire on purpose. Gather dry tinder such as grass or bark, then
kindling such as small sticks. Use matches, a lighter, flint and steel, or friction from a bow drill
to make an ember, place it in the tinder and blow gently. Add bigger fuel as the fire grows.
""",
}


class SmartRanking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        (d / "src").mkdir()
        for name, text in DOCS.items():
            (d / "src" / name).write_text(text)
        (d / "src" / "pack.json").write_text('{"name": "simplewiki-test"}')
        packs.build(str(d / "src"), str(d / "packs" / "simplewiki-test.kbpack"))
        cls.packs = retrieve.load_packs(d / "packs")
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        for p in cls.packs:
            p.close()
        cls.tmp.cleanup()

    def test_keyword_only_is_fooled_by_the_song(self):
        hits = retrieve.search(self.packs, "How to start a fire")
        self.assertEqual(retrieve.last_ranking, "keyword")
        self.assertEqual(hits[0].title, "We Didn't Start the Fire")

    def test_smart_ranking_prefers_fire_making(self):
        e = embed.Embedder(base_url=self.url + "/v1")  # /v1 suffix is stripped
        hits = retrieve.search(self.packs, "How to start a fire", embedder=e)
        self.assertEqual(retrieve.last_ranking, "smart")
        self.assertEqual(hits[0].title, "Fire making")
        before = FakeOllama.calls
        retrieve.search(self.packs, "How to start a fire", embedder=e)
        self.assertEqual(FakeOllama.calls, before)  # second time comes from the cache

    def test_junk_sections_never_returned(self):
        hits = retrieve.search(self.packs, "start fire official site links")
        self.assertNotIn("Other websites", [h.section for h in hits])

    def test_falls_back_when_ollama_missing(self):
        e = embed.Embedder(base_url="http://127.0.0.1:9")
        hits = retrieve.search(self.packs, "How to start a fire", embedder=e)
        self.assertEqual(retrieve.last_ranking, "keyword")
        self.assertTrue(hits)
        self.assertFalse(e.available())  # backs off instead of retrying every query

    def test_fast_mode_never_calls_embeddings(self):
        class NeverEmbed:
            def similarities(self, *args, **kwargs):
                raise AssertionError("Fast mode must not invoke embeddings")
        hits = retrieve.search(self.packs, "How to start a fire",
                               embedder=NeverEmbed(), mode="fast")
        self.assertTrue(hits)
        self.assertEqual(retrieve.last_ranking, "keyword")

    def test_automatic_uses_semantics_for_misleading_negation(self):
        e = embed.Embedder(base_url=self.url)
        hits = retrieve.search(self.packs, "How to start a fire",
                               embedder=e, mode="automatic")
        self.assertEqual(retrieve.last_ranking, "smart")
        self.assertEqual(hits[0].title, "Fire making")

    def test_automatic_skips_embeddings_when_title_is_clear(self):
        before = FakeOllama.calls
        e = embed.Embedder(base_url=self.url)
        hits = retrieve.search(self.packs, "What is the song We Didn't Start the Fire about?",
                               embedder=e, mode="automatic")
        self.assertTrue(hits)
        # The query itself contains the negation, so it is not a mismatch.
        self.assertEqual(FakeOllama.calls, before)

    def test_automatic_does_not_mistake_question_negation_for_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "src"
            src.mkdir()
            (src / "engine.md").write_text(
                "# Diesel engine will not start\n\nA diesel engine will not start when fuel pressure is low.")
            (src / "pack.json").write_text('{"name": "mechanics-test"}')
            packs.build(str(src), str(Path(d) / "mechanics-test.kbpack"))
            local_packs = retrieve.load_packs(d)
            try:
                before = FakeOllama.calls
                e = embed.Embedder(base_url=self.url)
                hits = retrieve.search(local_packs, "diesel engine will not start",
                                       embedder=e, mode="automatic")
                self.assertTrue(hits)
                self.assertEqual(FakeOllama.calls, before)
            finally:
                for p in local_packs:
                    p.close()


if __name__ == "__main__":
    unittest.main()
