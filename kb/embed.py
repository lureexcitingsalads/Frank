"""Smart ranking: re-order keyword candidates by *meaning* using a small
embedding model served by Ollama (default: nomic-embed-text, ~300 MB).

Keyword search finds candidates fast but can't tell "how to start a fire"
from the song "We Didn't Start the Fire". An embedding model turns the
question and each candidate into vectors; passages whose meaning is close to
the question's move up. If Ollama or the model isn't available, everything
quietly falls back to keyword ranking.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict

DEFAULT_MODEL = os.environ.get("KB_EMBED_MODEL", "nomic-embed-text")
DEFAULT_URL = os.environ.get("KB_OLLAMA_URL", "http://localhost:11434")

# nomic-style models are trained with task prefixes; harmless for others.
_PREFIXES = {"nomic": ("search_query: ", "search_document: ")}
_DOC_WORDS = 160  # embed the start of each chunk: fast, and enough to judge topic


class Embedder:
    def __init__(self, model: str = DEFAULT_MODEL, base_url: str = DEFAULT_URL, cache_size: int = 20000):
        self.model = model
        self.base_url = base_url.rstrip("/").removesuffix("/v1")
        self._cache: OrderedDict = OrderedDict()
        self._cache_size = cache_size
        self._lock = threading.Lock()
        self._down_until = 0.0  # after a failure, don't retry for a while
        self.last_error = ""
        q, d = next((v for k, v in _PREFIXES.items() if k in model.lower()), ("", ""))
        self.q_prefix, self.d_prefix = q, d

    def _post(self, texts: list[str]) -> list[list[float]]:
        body = json.dumps({"model": self.model, "input": texts, "truncate": True}).encode()
        req = urllib.request.Request(self.base_url + "/api/embed", data=body,
                                     headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=60) as r:
            return json.load(r)["embeddings"]

    def available(self) -> bool:
        return time.time() >= self._down_until

    def embed(self, texts: list[str], keys: list | None = None) -> list[list[float]] | None:
        """Embed texts, using the cache for keys seen before. None if unavailable."""
        if not self.available():
            return None
        keys = keys or texts
        out: list = [None] * len(texts)
        todo = []
        with self._lock:
            for i, k in enumerate(keys):
                if k in self._cache:
                    self._cache.move_to_end(k)
                    out[i] = self._cache[k]
                else:
                    todo.append(i)
        if todo:
            try:
                vecs = self._post([texts[i] for i in todo])
            except (urllib.error.URLError, ConnectionError, TimeoutError, KeyError, ValueError) as e:
                detail = e.read().decode(errors="replace")[:200] if isinstance(e, urllib.error.HTTPError) else str(e)
                self.last_error = detail
                self._down_until = time.time() + 60
                return None
            with self._lock:
                for i, v in zip(todo, vecs):
                    out[i] = v
                    self._cache[keys[i]] = v
                while len(self._cache) > self._cache_size:
                    self._cache.popitem(last=False)
        self.last_error = ""
        return out

    def similarities(self, question: str, docs: list[str], keys: list) -> list[float] | None:
        q = self.embed([self.q_prefix + question], keys=[("q", self.model, question)])
        if q is None:
            return None
        texts = [self.d_prefix + " ".join(d.split()[:_DOC_WORDS]) for d in docs]
        vecs = self.embed(texts, keys=[("d", self.model, k) for k in keys])
        if vecs is None:
            return None
        return [_cosine(q[0], v) for v in vecs]


    def forget_questions(self) -> None:
        """Drop the questions kept in memory (a private chat ended). Passages stay."""
        with self._lock:
            for k in [k for k in self._cache if k[0] == "q"]:
                del self._cache[k]

    def query_vector(self, question: str) -> list[float] | None:
        """The question's vector (cached: ranking passages reuses it)."""
        q = self.embed([self.q_prefix + question], keys=[("q", self.model, question)])
        return q[0] if q else None

    def embed_documents(self, texts: list[str]) -> list[list[float]] | None:
        """Vectors for many documents at once, bypassing the cache (building the meaning index)."""
        return self._post([self.d_prefix + t for t in texts])

    def related(self, a: str, b: str) -> float | None:
        """How alike two questions are in meaning (0..1), or None if the embedding model is unavailable."""
        vecs = self.embed([self.q_prefix + a, self.q_prefix + b], keys=[("q", self.model, a), ("q", self.model, b)])
        return _cosine(vecs[0], vecs[1]) if vecs else None


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


_default: Embedder | None = None


def default() -> Embedder:
    global _default
    if _default is None:
        _default = Embedder()
    return _default
