"""Talk to a local model over the OpenAI-compatible chat API.

Ollama, llama.cpp's ``llama-server``, LM Studio, vLLM and others all speak
this, so the same client works with whichever one you install. Stdlib only.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Iterator

DEFAULT_URL = os.environ.get("KB_LLM_URL", "http://localhost:11434/v1")  # Ollama
DEFAULT_MODEL = os.environ.get("KB_MODEL", "qwen3:8b")


class LLMUnavailable(RuntimeError):
    pass


def chat_stream(
    messages: list[dict], model: str = DEFAULT_MODEL, base_url: str = DEFAULT_URL,
    temperature: float = 0.2, timeout: float = 600, seed: int | None = None,
) -> Iterator[str]:
    payload = {"model": model, "messages": messages, "stream": True, "temperature": temperature}
    # Qwen3 enables hidden reasoning by default in Ollama. Frank deliberately
    # exposes concise, auditable rationale in its answer rather than private
    # chain-of-thought; disabling the hidden channel also avoids delaying the
    # first visible token while that internal trace is generated.
    if model.split(":", 1)[0].lower().startswith("qwen3"):  # qwen3, qwen3.5, ...
        payload["think"] = False
    if seed is not None:
        payload["seed"] = seed  # with temperature 0: the same answer every time (repeatable tests)
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    # Local server: never route through an HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        resp = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        if "think" in payload and e.code == 400 and "think" in detail.lower():
            # A model variant without the thinking switch: ask again without it.
            payload.pop("think")
            req = urllib.request.Request(req.full_url, data=json.dumps(payload).encode(), headers=dict(req.header_items()))
            try:
                resp = opener.open(req, timeout=timeout)
            except urllib.error.HTTPError as e2:
                raise LLMUnavailable(f"model server returned {e2.code}: {e2.read().decode(errors='replace')[:300]}") from e2
            except (urllib.error.URLError, ConnectionError, TimeoutError) as e2:
                raise LLMUnavailable(f"no model server at {base_url} ({e2})") from e2
        else:
            raise LLMUnavailable(f"model server returned {e.code}: {detail}") from e
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise LLMUnavailable(
            f"no model server at {base_url} ({e}).\n"
            f"  Ollama:    ollama serve   then   ollama pull {model}\n"
            f"  llama.cpp: llama-server -m model.gguf --port 8080  and pass --url http://localhost:8080/v1\n"
            f"  Or use `kb search` — it needs no model at all."
        ) from e
    with resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                delta = json.loads(data)["choices"][0].get("delta", {})
            except (json.JSONDecodeError, KeyError, IndexError):
                continue
            if delta.get("content"):
                yield delta["content"]
