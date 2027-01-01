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

    def test_fast_select_chooses_specialist_without_searching_wikipedia(self):
        chosen = router.fast_select("diesel engine cranks but will not start: low fuel pressure", self.packs)
        self.assertIn("mechanical-starter", [p.name for p in chosen])
        self.assertNotIn("enwiki", [p.name for p in chosen])
        general = router.fast_select("What is the history of the Roman Empire?", self.packs)
        self.assertIn("enwiki", [p.name for p in general])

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

    def test_old_offlm_help_pack_is_removed(self):
        from kb import packs as packs_mod, server
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "src").mkdir()
            (d / "src" / "pack.json").write_text('{"name": "offlm-help"}', encoding="utf-8")
            (d / "src" / "a.md").write_text("# Old manual\n\nThe OffLM manual from before the rename.", encoding="utf-8")
            packs_mod.build(str(d / "src"), str(d / "packs" / "offlm-help.kbpack"))
            app = server.App(d / "packs", "m", "http://127.0.0.1:9/v1")
            try:
                self.assertFalse((d / "packs" / "offlm-help.kbpack").exists())
                self.assertNotIn("offlm-help", [p.name for p in app.packs])
            finally:
                for p in app.packs:
                    p.close()

    def test_frank_by_name_is_a_self_question_but_people_named_frank_are_not(self):
        for q in ("How do I use Frank from my phone?", "How do I update Frank?",
                  "That last question you got stuck thinking in a loop for 140 seconds. how can we fix that?",
                  "Can Frank generate videos from a picture? Two sentences.", "can you make videos", "Is Frank able to make 3D models?",
                  "can you also edit my photos?",
                  "Why does your thinking go in circles?", "you keep looping",
                  "What are Frank's packs?", "Can I run Frank from a USB stick?"):
            self.assertTrue(router.is_self_question(q), q)
        for q in ("What do you do when you get your truck stuck in mud?", "My Arduino got stuck in a loop",
                  "How do I stop thinking in circles at night?", "Who was Anne Frank?", "What songs did Frank Sinatra record?",
                  "Is Frank Lloyd Wright's architecture modernist?", "Can you edit videos on a Raspberry Pi 5?",
                  "Can you make a picture frame from pine?", "Can you make a video card fit?", "How do I make a video of my repair?"):
            self.assertFalse(router.is_self_question(q), q)

    def test_generic_you_questions_are_not_about_frank(self):
        # "How do you purify water?" was sent to Frank's own manual instead of the library.
        for q in ("How do you purify water?", "How do you treat a burn?", "What do you do if a pipe bursts?",
                  "Do you need to boil snow?", "Where do you find water in the desert?",
                  "Can you tell me how to splint a leg?", "How do you start a fire without matches?",
                  "What do you know about hypothermia?", "Which car models have the best towing?",
                  "What should be installed in a smoke detector?", "Why do you bleed a radiator?"):
            self.assertFalse(router.is_self_question(q), q)
        for q in ("Who are you?", "What can't you do?", "How do you work?", "Are you working?",
                  "What are your limitations?", "What can you do?", "How do you work offline?",
                  "What packs do you have?", "What's installed?", "What have we downloaded?",
                  "Which models are installed?", "Can I trust you?", "What are your sources?"):
            self.assertTrue(router.is_self_question(q), q)

    def test_asking_for_the_pack_list_is_a_question_about_frank(self):
        # "give me an inventory of your library" went to Wikipedia's article on library inventories.
        for q in ("give me an inventory of your library", "Give me an inventory of your library.",
                  "What's in your library?", "what do you have in your library", "list your packs",
                  "Show me your library", "Can you please list all of your packs?", "what packs do you have",
                  "Frank, show me what's in your library", "Which packs are installed?"):
            self.assertTrue(router.is_library_inventory(q), q)
            self.assertTrue(router.is_self_question(q), q)
        for q in ("which library should I use in python", "what python library parses html", "what is a library",
                  "list the best packs for hiking", "What's in the Library of Congress?",
                  "how do I inventory a library", "show me how to build a battery pack",
                  "what does your library say about burns"):
            self.assertFalse(router.is_library_inventory(q), q)
            self.assertFalse(router.is_self_question(q), q)

    def test_bad_reply_means_search_everything(self):
        FakeRouterLLM.reply = "I don't know"
        self.assertIsNone(router.choose("anything", self.packs, "m", self.url))
        self.assertIsNone(router.choose("anything", self.packs, "m", "http://127.0.0.1:9/v1"))

    def test_self_question_detection_handles_compound_and_architecture_questions(self):
        self.assertTrue(router.is_self_question("How are you implemented?"))
        self.assertTrue(router.is_self_question(
            "How are you implemented? Explain your major components and where your architecture documentation is."
        ))
        self.assertTrue(router.is_self_question("Where is your architecture documentation?"))
        self.assertTrue(router.is_self_question("Explain your major components."))
        self.assertFalse(router.is_self_question("How are diesel engines implemented?"))

    def test_civilian_preparedness_query_expands_to_household_continuity_terms(self):
        terms = router.civilian_preparedness_terms(
            "Our community is worried about a possible military occupation. "
            "What practical preparations improve civilian survival, continuity, and mutual aid?"
        )
        self.assertIn("power outage", terms)
        self.assertIn("emergency kit", terms)
        self.assertIn("evacuation", terms)
        self.assertIn("sanitation", terms)
        self.assertIn("vulnerable people", terms)

    def test_historical_resistance_question_is_not_given_household_prep_expansion(self):
        self.assertEqual(
            router.civilian_preparedness_terms(
                "Explain how civilian resistance movements historically operated under occupation."
            ),
            [],
        )

    def test_civilian_preparedness_keeps_emergency_core_sources_in_top_results(self):
        from kb import server
        source = Path(self.tmp.name) / "emergency-src"
        source.mkdir(exist_ok=True)
        (source / "pack.json").write_text('{"name": "emergency-core"}')
        (source / "power-outage.md").write_text(
            "# Power outages\n\nHousehold emergency kits should include drinking water, "
            "food, medication, flashlights, communications equipment, and evacuation plans. "
            "Communities should support vulnerable neighbours and maintain sanitation."
        )
        packs.build(str(source), str(Path(self.tmp.name) / "emergency-core.kbpack"), overwrite=True)
        app = server.App(Path(self.tmp.name), "m", self.url)
        try:
            FakeRouterLLM.reply = '{"packs": ["emergency-core"]}'
            question = (
                "Our community is worried about a possible military occupation. "
                "What practical preparations improve civilian survival, continuity, and mutual aid?"
            )
            hits, info = app.routed_search(question, None, "m", auto=True, search_mode="fast")
            self.assertTrue(info["used"])
            self.assertEqual(hits[0].pack, "emergency-core")
            self.assertIn("Power outages", [h.title for h in hits])
        finally:
            for p in app.packs:
                p.close()

    def test_picks_are_a_preference_not_a_filter(self):
        from kb import server
        app = server.App(Path(self.tmp.name), "m", self.url)
        try:
            # A wrong pick must not hide the pack that has the answer.
            FakeRouterLLM.reply = '{"packs": ["programming-starter"]}'
            hits, info = app.routed_search("diesel compression ignition", None, "m", auto=True)
            self.assertEqual(info["packs"], ["programming-starter"])
            self.assertIn("Diesel engine", [h.title for h in hits])
            self.assertNotIn("frank-help", [h.pack for h in hits])  # the manual stays out of normal answers
            # Questions about Frank itself go to its manual, without asking the model.
            FakeRouterLLM.seen.clear()
            hits, info = app.routed_search("What can't you do?", None, "m", auto=True)
            self.assertTrue(info["self"])
            self.assertTrue(all(h.pack == "frank-help" for h in hits))
            self.assertEqual(FakeRouterLLM.seen, [])
            # A model-selected Frank help pack must not misclassify a general
            # question as a self-question or inject ABOUT YOU context.
            FakeRouterLLM.reply = '{"packs": ["frank-help"]}'
            hits, info = app.routed_search(
                "How should a community prepare for a prolonged power outage?", None, "m", auto=True
            )
            self.assertFalse(info["self"])
            self.assertNotIn("frank-help", [h.pack for h in hits])
        finally:
            for p in app.packs:
                p.close()


if __name__ == "__main__":
    unittest.main()
