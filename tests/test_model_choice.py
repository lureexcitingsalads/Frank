"""The model chosen on the PC is Frank's model for everything, and a missing one doesn't break background work."""
import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class ModelChoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = os.environ.get("KB_DATA_ROOT")
        os.environ["KB_DATA_ROOT"] = self.tmp.name

        def restore():
            if old is None:
                os.environ.pop("KB_DATA_ROOT", None)
            else:
                os.environ["KB_DATA_ROOT"] = old
            importlib.reload(settings)
        self.addCleanup(restore)
        from kb import server, settings
        importlib.reload(settings)
        self.server = server

    def app(self):
        a = self.server.App(Path(self.tmp.name), "qwen3:8b", "http://127.0.0.1:9/v1")
        self.addCleanup(lambda: [p.close() for p in a.packs])
        return a

    def test_choice_on_the_pc_is_saved_and_used_after_a_restart(self):
        a = self.app()
        body, status = a.setup_action({"action": "set_model", "model": "gemma3:12b"}, local=True)
        self.assertEqual((status, a.model), (200, "gemma3:12b"))
        self.assertEqual(self.app().model, "gemma3:12b")

    def test_phones_and_bad_names_cannot_change_it(self):
        a = self.app()
        self.assertEqual(a.setup_action({"action": "set_model", "model": "gemma3:12b"}, local=False)[1], 403)
        self.assertEqual(a.setup_action({"action": "set_model", "model": "x; rm -rf /"}, local=True)[1], 400)
        self.assertEqual(a.model, "qwen3:8b")

    def test_background_work_falls_back_to_an_installed_model(self):
        a = self.app()
        with patch.object(a, "models", return_value=["gemma3:12b", "nomic-embed-text:latest", "qwen3:8b"]):
            self.assertEqual(a.working_model(), "qwen3:8b")
        with patch.object(a, "models", return_value=["nomic-embed-text:latest", "gemma3:12b"]):
            self.assertEqual(a.working_model(), "gemma3:12b")  # the chosen one was removed
        with patch.object(a, "models", return_value=["nomic-embed-text:latest"]):
            self.assertIsNone(a.working_model())
            self.assertIsNone(a._local_ask())


if __name__ == "__main__":
    unittest.main()
