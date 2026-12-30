"""Meaning index: articles found by what they're about, not only by shared words."""
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

from kb import meaning, night, packs, retrieve
from kb.store import Pack

# A stand-in embedding model: words map to concepts, so "kid" and "child" mean the same thing.
CONCEPTS = {"tick": 0, "ticks": 0, "parasite": 0, "kid": 1, "child": 1, "children": 1, "son": 1,
            "remove": 2, "removal": 2, "off": 2, "tweezers": 2, "battery": 3, "charge": 3, "charging": 3,
            "phone": 4, "smartphone": 4, "fire": 5, "campfire": 5, "water": 6, "purify": 7, "boil": 7}
DIMS = 48


def vec(text):
    v = [0.0] * DIMS
    for w in re.findall(r"[a-z]+", text.lower()):
        v[CONCEPTS.get(w, 8 + hash(w) % (DIMS - 8))] += 1.0 if w in CONCEPTS else 0.15
    return v


class FakeEmbedder:
    model = "fake-embed"
    q_prefix = d_prefix = ""

    def __init__(self):
        self.documents = 0

    def embed_documents(self, texts):
        self.documents += len(texts)
        return [vec(t) for t in texts]

    def query_vector(self, q):
        return vec(q)

    def similarities(self, q, docs, keys):
        a = np.array(vec(q)); a /= np.linalg.norm(a) or 1
        out = []
        for d in docs:
            b = np.array(vec(d)); b /= np.linalg.norm(b) or 1
            out.append(float(a @ b))
        return out


def make_pack(root: Path, articles: dict[str, str], name="test") -> Path:
    src = root / "src"
    src.mkdir(parents=True)
    for title, body in articles.items():
        (src / f"{title}.md").write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
    out = root / "packs" / f"{name}.kbpack"
    packs.build(src, out)
    return out


ARTICLES = {
    "Tick removal": "Grasp the parasite close to the skin with fine tweezers and pull upward with steady pressure.\n\n"
                    "## Aftercare\n\nClean the bite area with soap.",
    "Battery (electricity)": "A rechargeable cell stores energy; slow charging extends its life.",
    "Campfire": "Build a small fire ring away from overhanging branches.",
    "Water purification": "Boil water for one minute to purify it.",
}


@unittest.skipIf(np is None, "numpy isn't installed")
class MeaningTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.pack_path = make_pack(self.root, ARTICLES)
        self.pack = Pack(self.pack_path)
        self.addCleanup(self.pack.close)
        self.embedder = FakeEmbedder()

    def build(self, **kw):
        return meaning.build(self.pack_path, self.pack.meta, self.embedder.embed_documents, "fake-embed",
                             log=lambda *_: None, **kw)

    def test_one_vector_per_article_and_the_nearest_article_is_found(self):
        ok, msg = self.build()
        self.assertTrue(ok, msg)
        idx = self.pack.meaning()
        self.assertEqual(idx.n, len(ARTICLES))  # an article with two sections still counts once
        q = meaning.as_query(vec("how do I get a bug off my son"))
        (sim, rowid), *_ = idx.search(q, 2)
        self.assertEqual(self.pack.article_passage(rowid, ["son"]).title, "Tick removal")
        self.assertEqual(meaning.status(self.pack_path, self.pack.meta)["state"], "ready")

    def test_keyword_search_misses_it_and_the_meaning_index_finds_it(self):
        self.build()
        question = "my smartphone won't charge"  # the article says "rechargeable cell", not "smartphone"
        before = retrieve.search([Pack(self.pack_path)], "my smartphone won't take power")
        self.assertNotIn("Battery (electricity)", [h.title for h in before])
        hits = retrieve.search([self.pack], question, embedder=self.embedder)
        self.assertEqual(hits[0].title, "Battery (electricity)")

    def test_a_stopped_build_carries_on_where_it_left_off(self):
        calls = []

        def stop_after_two():
            calls.append(1)
            if len(calls) == 3:
                raise night.StopNight("test")
        with patch.object(meaning, "BATCH", 1):
            with self.assertRaises(night.StopNight):
                self.build(check=stop_after_two)
            st = meaning.status(self.pack_path, self.pack.meta)
            self.assertEqual((st["state"], st["done"]), ("partial", 2))
            self.assertIsNone(self.pack.meaning())
            self.embedder.documents = 0
            ok, _ = self.build()
        self.assertTrue(ok)
        self.assertEqual(self.embedder.documents, len(ARTICLES) - 2)  # only the rest was embedded
        self.pack.drop_meaning()
        rowids = list(self.pack.meaning().rowids)
        self.assertEqual(len(rowids), len(set(rowids)))

    def test_an_index_for_an_older_build_or_another_model_is_ignored(self):
        self.build()
        rebuilt = dict(self.pack.meta, built_at="2099-01-01T00:00:00")
        self.assertIsNone(meaning.open_for(self.pack_path, rebuilt))
        self.assertEqual(meaning.status(self.pack_path, rebuilt)["state"], "stale")
        other = FakeEmbedder()
        other.model = "another-embed"
        retrieve.search([self.pack], "my smartphone won't charge", embedder=other)
        self.assertEqual(retrieve.last_meaning, 0)


@unittest.skipIf(np is None, "numpy isn't installed")
class ClusteredTests(unittest.TestCase):
    def test_big_packs_search_only_nearby_clusters_and_still_find_it(self):
        root = Path(tempfile.mkdtemp())
        filler = {f"Filler {i}": " ".join(f"topic{i} subject{i * 7 + j} detail{j}" for j in range(12))
                  for i in range(400)}
        path = make_pack(root, {**filler, **ARTICLES})
        pack = Pack(path)
        self.addCleanup(pack.close)
        with patch.object(meaning, "FLAT_MAX", 50):
            ok, _ = meaning.build(path, pack.meta, FakeEmbedder().embed_documents, "fake-embed", log=lambda *_: None)
        idx = pack.meaning()
        self.assertGreater(idx.k, 16)
        self.assertEqual(idx.n, 404)
        self.assertEqual(int(idx.starts[-1]), 404)
        (sim, rowid), *_ = idx.search(meaning.as_query(vec("parasite on a child")), 1)
        self.assertEqual(pack.article_passage(rowid, []).title, "Tick removal")


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(np is None, "numpy isn't installed")
class AppTests(unittest.TestCase):
    def setUp(self):
        from kb import server
        self.server = server
        root = Path(tempfile.mkdtemp())
        make_pack(root, ARTICLES)
        self.app = server.App(root / "packs", "small:8b", "http://127.0.0.1:9/v1")
        self.addCleanup(self.app.close)
        self.app.embedder = FakeEmbedder()
        p = patch.object(server.settings, "update", lambda **kw: None)
        p.start()
        self.addCleanup(p.stop)

    def test_the_build_task_indexes_every_pack(self):
        ok, msg = self.app._meaning_job(lambda *_: None, automatic=False)
        self.assertTrue(ok, msg)
        self.assertEqual([x["state"] for x in self.app.meaning_state()["packs"]], ["ready"])
        hits, info = self.app.routed_search("my smartphone won't charge", None, "small:8b", False)
        self.assertEqual(hits[0].title, "Battery (electricity)")
        self.assertGreaterEqual(info.get("meaning", 0), 1)

    def test_overnight_it_steps_aside_while_you_use_frank(self):
        import time
        self.app.last_question_at = time.time()
        with patch.object(night, "START_HOUR", 0), patch.object(night, "END_HOUR", 24):
            ok, msg = self.app._meaning_job(lambda *_: None, automatic=True)
        self.assertIn("using Frank", msg)
        self.assertNotEqual(self.app.meaning_state()["packs"][0]["state"], "ready")

    def test_due_at_night_only_while_something_needs_indexing(self):
        import time
        two_am = time.struct_time((2026, 12, 31, 2, 0, 0, 3, 365, 0))
        noon = time.struct_time((2026, 12, 31, 12, 0, 0, 3, 365, 0))
        with patch.object(self.server.settings, "load", return_value={}):
            self.assertTrue(self.app.meaning_due_tonight(two_am))
            self.assertFalse(self.app.meaning_due_tonight(noon))
        with patch.object(self.server.settings, "load", return_value={"meaning_overnight": False}):
            self.assertFalse(self.app.meaning_due_tonight(two_am))
