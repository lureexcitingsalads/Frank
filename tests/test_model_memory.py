"""A model too big for free memory gets a plain explanation, and answers fall back to a smaller model."""
import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from kb import llm

OOM = ('{"error":{"message":"llama-server process has terminated: exit status 1: '
       'ggml_backend_cpu_buffer_type_alloc_buffer: failed to allocate buffer of size 2610954240"}}')


class _Opener:
    def __init__(self, fail_for):
        self.fail_for, self.models = fail_for, []

    def open(self, req, timeout=None):
        model = json.loads(req.data)["model"]
        self.models.append(model)
        if model == self.fail_for:
            raise urllib.error.HTTPError(req.full_url, 500, "err", {}, io.BytesIO(OOM.encode()))
        return io.BytesIO(b'data: {"choices":[{"delta":{"content":"Boil it."}}]}\n\ndata: [DONE]\n')


class ModelMemoryTests(unittest.TestCase):
    def test_out_of_memory_is_explained_in_plain_words(self):
        op = _Opener("qwen3.5:35b")
        with patch("urllib.request.build_opener", return_value=op):
            with self.assertRaises(llm.ModelTooBig) as e:
                list(llm.chat_stream([{"role": "user", "content": "x"}], model="qwen3.5:35b"))
        self.assertIn("doesn't fit", str(e.exception))
        self.assertIn("qwen3:8b", str(e.exception))

    def test_graphics_driver_crash_says_update_the_driver(self):
        err = llm._server_error(500, "llama-server process has terminated: exit status 0xc0000409: The system "
                                     "detected an overrun... CUDA error: a PTX JIT compilation failed", "qwen3:8b")
        self.assertIn("Update the NVIDIA driver", str(err))
        self.assertNotIsInstance(err, llm.ModelTooBig)  # a smaller model wouldn't help

    def test_other_server_errors_stay_as_they_were(self):
        err = llm._server_error(500, "something else broke", "m")
        self.assertNotIsInstance(err, llm.ModelTooBig)
        self.assertIn("500", str(err))

    def test_fallback_is_a_clearly_smaller_answer_model(self):
        from pathlib import Path
        import tempfile
        from kb import server
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)  # registered first, so it runs after the packs are closed
        d = tmp.name
        app = server.App(Path(d), "qwen3.5:35b", "http://127.0.0.1:9/v1")
        self.addCleanup(lambda: [p.close() for p in app.packs])  # Windows can't delete open files
        installed = [{"name": "qwen3.5:35b", "size": "23.9 GB"}, {"name": "qwen3:8b", "size": "5.2 GB"},
                     {"name": "qwen3:4b", "size": "2.5 GB"}, {"name": "nomic-embed-text:latest", "size": "0.3 GB"}]
        with patch.object(server.ollama_api, "models", return_value=installed):
            self.assertEqual(app.smaller_model("qwen3.5:35b"), "qwen3:8b")
            self.assertEqual(app.smaller_model("qwen3:8b"), "qwen3:4b")
        with patch.object(server.ollama_api, "models", return_value=installed[:1]):
            self.assertIsNone(app.smaller_model("qwen3.5:35b"))


if __name__ == "__main__":
    unittest.main()
