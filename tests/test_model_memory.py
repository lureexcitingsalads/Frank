"""A model too big for free memory gets a plain explanation, and answers fall back to a smaller model."""
import io
import json
import tempfile
import unittest
from pathlib import Path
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

    def test_models_stored_on_the_drive_are_listed_by_their_ollama_names(self):
        import tempfile
        from kb import ollama_api
        with tempfile.TemporaryDirectory() as d:
            m = Path(d) / "manifests"
            for parts in (("registry.ollama.ai", "library", "qwen3.6", "35b"),
                          ("hf.co", "mradermacher", "Huihui-Qwen3-8B-abliterated-v2-GGUF", "Q4_K_M"),
                          ("registry.ollama.ai", "batiai", "qwen3.6-35b", "q6")):
                f = m.joinpath(*parts)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("{}")
            self.assertEqual(ollama_api.drive_models(d), [
                "batiai/qwen3.6-35b:q6", "hf.co/mradermacher/Huihui-Qwen3-8B-abliterated-v2-GGUF:Q4_K_M", "qwen3.6:35b"])
        self.assertEqual(ollama_api.drive_models("/nonexistent"), [])

    def test_models_in_ollamas_newer_manifest_folder_are_listed_once(self):
        from kb import ollama_api
        with tempfile.TemporaryDirectory() as d:
            for parts in (("manifests", "registry.ollama.ai", "library", "nomic-embed-text", "latest"),
                          ("manifests-v2", "ollama.com", "library", "nomic-embed-text", "latest"),
                          ("manifests-v2", "hf.co", "x", "Qwen3-8B-GGUF", "Q4_K_M")):
                f = Path(d).joinpath(*parts)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("{}")
            self.assertEqual(ollama_api.drive_models(d), ["hf.co/x/Qwen3-8B-GGUF:Q4_K_M", "nomic-embed-text:latest"])

    def test_hidden_thinking_is_off_for_qwen3_models_from_hugging_face_too(self):
        sent = []

        class Op:
            def open(self, req, timeout=None):
                sent.append(json.loads(req.data))
                return io.BytesIO(b"data: [DONE]\n")
        with patch("urllib.request.build_opener", return_value=Op()):
            for name in ("hf.co/Bahushruth/Qwen3.6-35B-A3B-abliterated-v4-GGUF:Q4_K_M", "qwen3.6:35b", "gemma3:4b"):
                list(llm.chat_stream([{"role": "user", "content": "x"}], model=name))
        self.assertEqual([p.get("reasoning_effort") for p in sent], ["none", "none", None])
        sent.clear()
        with patch("urllib.request.build_opener", return_value=Op()):
            list(llm.chat_stream([{"role": "user", "content": "x"}], model="gemma3:4b", think=True))
        self.assertEqual(sent[0]["reasoning_effort"], "high")  # asked to think: any model

    def _gpu_check(self, vram_share, installed):
        import tempfile
        from kb import doctor, server
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = server.App(Path(tmp.name), "big:35b", "http://127.0.0.1:9/v1")
        self.addCleanup(lambda: [p.close() for p in app.packs])
        size = 22 * doctor.GB
        with patch.object(doctor.ollama_api, "models", return_value=[{"name": n, "size": "1 GB"} for n in installed]), \
                patch.object(doctor, "_ollama_ps", return_value=[{"name": "big:35b", "size": size,
                                                                  "size_vram": int(size * vram_share)}]):
            return next(c for c in doctor.run(app) if c["id"] == "gpu")

    def test_graphics_card_advice_fits_the_situation(self):
        none = self._gpu_check(0.0, ["big:35b", "small:8b"])
        self.assertIn("isn't being used at all", none["detail"])
        self.assertIn("driver", none["detail"])
        part = self._gpu_check(0.3, ["big:35b", "small:8b", "nomic-embed-text:latest"])
        self.assertIn("expected for a model bigger than the card", part["detail"])
        self.assertIn("small:8b", part["detail"])
        self.assertIsNone(part.get("fix"))  # no download pushed when a smaller model is already installed
        alone = self._gpu_check(0.3, ["big:35b"])
        self.assertEqual(alone["fix"]["model"], "qwen3:8b")

    def test_running_out_of_memory_mid_answer_is_recognised_too(self):
        err = llm._server_error(500, '{"error":{"message":"an error was encountered while running the model: '
                                     'error: task id = 8911, error: got exception: std::bad_alloc"}}', "big:35b")
        self.assertIsInstance(err, llm.ModelTooBig)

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
