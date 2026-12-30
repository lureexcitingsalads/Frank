"""Go deeper: the everyday model answers first; a bigger model re-answers on request."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import ask, ollama_api, server

INSTALLED = [{"name": "nomic-embed-text:latest", "size": "0.3 GB"},
             {"name": "hf.co/x/Qwen3-8B-GGUF:Q4_K_M", "size": "5.0 GB"},
             {"name": "hf.co/y/Qwen3.6-35B-A3B-GGUF:Q4_K_M", "size": "21.2 GB"}]
SMALL, BIG = INSTALLED[1]["name"], INSTALLED[2]["name"]


class DeepModelTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.app = server.App(Path(d) / "packs", SMALL, "http://127.0.0.1:9/v1")
        self.addCleanup(self.app.close)
        p = patch.object(ollama_api, "models", return_value=INSTALLED)
        p.start()
        self.addCleanup(p.stop)

    def test_the_biggest_model_is_the_deeper_one(self):
        with patch.object(server.settings, "load", return_value={}):
            self.assertEqual(self.app.deep_model(), BIG)
            self.assertIsNone(self.app.deep_model(BIG))  # already on the biggest: nothing deeper

    def test_a_chosen_deeper_model_wins(self):
        with patch.object(server.settings, "load", return_value={"deep_model": SMALL}):
            self.assertEqual(self.app.deep_model(everyday="qwen3:4b"), SMALL)
        with patch.object(server.settings, "load", return_value={"deep_model": "gone:latest"}):
            self.assertEqual(self.app.deep_model(), BIG)  # uninstalled choice: fall back

    def test_only_one_answer_model_is_kept_in_memory(self):
        unloaded = []
        with patch.object(ollama_api, "loaded", return_value=[SMALL, "nomic-embed-text:latest"]), \
             patch.object(ollama_api, "unload", side_effect=lambda m, url=None: unloaded.append(m)):
            self.assertTrue(self.app.make_room(BIG))  # BIG still has to load: the page says so
        self.assertEqual(unloaded, [SMALL])  # the search model stays
        with patch.object(ollama_api, "loaded", return_value=[BIG]), patch.object(ollama_api, "unload"):
            self.assertFalse(self.app.make_room(BIG))

    def test_deeper_answers_get_their_own_instructions(self):
        msgs = ask.build_messages("How do I purify water?", [], deep=True)
        self.assertIn("IN-DEPTH ANSWER", msgs[0]["content"])
        self.assertNotIn("IN-DEPTH ANSWER", ask.build_messages("How do I purify water?", [])[0]["content"])


if __name__ == "__main__":
    unittest.main()
