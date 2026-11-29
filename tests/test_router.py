"""Model-based pack routing, against a stand-in for Ollama's /api/chat."""

import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path

from kb import packs, retrieve, router

ROOT = Path(__file__).resolve().parent.parent


class FakeRouterLLM(http.server.BaseHTTPRequestHandler):
    reply = '{"packs": ["mechanical-starter"]}'
    seen: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeRouterLLM.seen.append(body)
        data = json.dumps({"message": {"role": "assistant", "content": FakeRouterLLM.reply}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class RouterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        for name in ("mechanical-starter", "programming-starter"):
            packs.build(str(ROOT / "packs-src" / name), str(d / f"{name}.kbpack"))
        (d / "src").mkdir()
        (d / "src" / "pack.json").write_text('{"name": "enwiki"}')
        (d / "src" / "a.md").write_text("# Diesel engine\n\nA diesel engine ignites fuel by compression heat in the cylinder.")
        packs.build(str(d / "src"), str(d / "enwiki.kbpack"))
        cls.packs = retrieve.load_packs(d)
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeRouterLLM)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        for p in cls.packs:
            p.close()
        cls.tmp.cleanup()

    def test_describes_known_packs(self):
        wiki = next(p for p in self.packs if p.name == "enwiki")
        self.assertIn("encyclopedia", router.describe(wiki).lower())
        mech = next(p for p in self.packs if p.name == "mechanical-starter")
        self.assertIn("sample showing the pack format", router.describe(mech))  # its own pack.json description

    def test_picks_packs_with_fast_json_request(self):
        FakeRouterLLM.reply = '{"packs": ["mechanical-starter", "ENWIKI", "no-such-pack"]}'
        chosen = router.choose("why is my pump whining", self.packs, "m", self.url)
        self.assertEqual([p.name for p in chosen], ["mechanical-starter", "enwiki"])
        req = FakeRouterLLM.seen[-1]
        self.assertEqual((req["format"], req["think"], req["stream"]), ("json", False, False))
        self.assertIn("mechanical-starter:", req["messages"][1]["content"])

    def test_tolerates_chatter_and_thinking(self):
        FakeRouterLLM.reply = '<think>hmm</think> Sure! {"packs": ["programming-starter"]} hope that helps'
        self.assertEqual([p.name for p in router.choose("git undo", self.packs, "m", self.url)],
                         ["programming-starter"])

    def test_query_expansion_finds_source_without_shared_words(self):
        from kb import packs as packs_mod
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "src").mkdir()
            (d / "src" / "pack.json").write_text('{"name": "prep"}', encoding="utf-8")
            (d / "src" / "a.md").write_text("# Refrigerator food safety\n\nDuring a power failure a closed "
                                            "refrigerator keeps perishable food safe for about 4 hours.", encoding="utf-8")
            packs_mod.build(str(d / "src"), str(d / "prep.kbpack"))
            p = retrieve.load_packs(d)
            try:
                self.assertEqual(retrieve.search(p, "fridge blackout?"), [])  # no shared words
                hits = retrieve.search(p, "fridge blackout?", extra_terms=["refrigerator", "power failure", "perishable"])
                self.assertEqual(hits[0].title, "Refrigerator food safety")
            finally:
                for x in p:
                    x.close()

    def test_plan_returns_packs_and_terms_in_one_call(self):
        FakeRouterLLM.reply = '{"packs": ["enwiki"], "terms": ["refrigerator", "power outage"]}'
        FakeRouterLLM.seen.clear()
        chosen, terms = router.plan("fridge blackout", self.packs, "m", self.url, pick=True, expand=True)
        self.assertEqual(([p.name for p in chosen], terms), (["enwiki"], ["refrigerator", "power outage"]))
        self.assertEqual(len(FakeRouterLLM.seen), 1)
        self.assertIn("extra search words", FakeRouterLLM.seen[0]["messages"][0]["content"])

    def test_switched_off_packs_are_not_used(self):
        import os
        from kb import server
        os.environ["KB_DATA_ROOT"] = self.tmp.name  # settings file in the temp folder
        import importlib
        from kb import settings
        importlib.reload(settings)
        server.settings = settings
        app = server.App(Path(self.tmp.name), "m", "http://127.0.0.1:9/v1")
        try:
            app.setup_action({"action": "pack_on", "name": "enwiki", "on": False}, local=True)
            self.assertNotIn("enwiki", [p.name for p in app.select(None)])
            app.setup_action({"action": "pack_on", "name": "enwiki", "on": True}, local=True)
            self.assertIn("enwiki", [p.name for p in app.select(None)])
        finally:
            for p in app.packs:
                p.close()
            del os.environ["KB_DATA_ROOT"]
            importlib.reload(settings)
            server.settings = settings

    def test_bad_reply_means_search_everything(self):
        FakeRouterLLM.reply = "I don't know"
        self.assertIsNone(router.choose("anything", self.packs, "m", self.url))
        self.assertIsNone(router.choose("anything", self.packs, "m", "http://127.0.0.1:9/v1"))

    def test_picks_are_a_preference_not_a_filter(self):
        from kb import server
        app = server.App(Path(self.tmp.name), "m", self.url)
        try:
            # A wrong pick must not hide the pack that has the answer.
            FakeRouterLLM.reply = '{"packs": ["programming-starter"]}'
            hits, info = app.routed_search("diesel compression ignition", None, "m", auto=True)
            self.assertEqual(info["packs"], ["programming-starter"])
            self.assertIn("Diesel engine", [h.title for h in hits])
            self.assertNotIn("offlm-help", [h.pack for h in hits])  # the manual stays out of normal answers
            # Questions about OffLM itself go to its manual, without asking the model.
            FakeRouterLLM.seen.clear()
            hits, info = app.routed_search("What can't you do?", None, "m", auto=True)
            self.assertTrue(info["self"])
            self.assertTrue(all(h.pack == "offlm-help" for h in hits))
            self.assertEqual(FakeRouterLLM.seen, [])
        finally:
            for p in app.packs:
                p.close()


if __name__ == "__main__":
    unittest.main()
