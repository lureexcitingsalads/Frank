"""Manage Ollama models from the UI: list, download (with progress), delete."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import llm

# Shown in the UI's "Models" section. Sizes are approximate downloads.
RECOMMENDED = [
    {"name": "qwen3:8b", "size": "5.2 GB", "about": "Main answer model. Best fit for 8 GB graphics cards."},
    {"name": "qwen3:4b", "size": "2.5 GB", "about": "Smaller and faster. For PCs without a good graphics card."},
    {"name": "nomic-embed-text", "size": "0.3 GB", "about": "Smart ranking: finds passages by meaning. Small, recommended."},
]

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def base_url(url: str | None = None) -> str:
    u = (url or llm.DEFAULT_URL).rstrip("/")
    return u[:-3] if u.endswith("/v1") else u


def _req(path: str, url: str | None, body: dict | None = None, method: str | None = None, timeout=10):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base_url(url) + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    return _opener.open(req, timeout=timeout)


def models(url: str | None = None) -> list[dict] | None:
    """Installed models, or None if Ollama isn't reachable."""
    try:
        with _req("/api/tags", url, timeout=3) as r:
            out = []
            for m in json.load(r).get("models", []):
                out.append({"name": m["name"], "size": f"{m.get('size', 0) / 1e9:.1f} GB"})
            return sorted(out, key=lambda m: m["name"])
    except Exception:
        return None


def pull(name: str, url: str | None = None, should_stop=lambda: False):
    """Download a model; yields progress text. Raises RuntimeError on failure."""
    try:
        resp = _req("/api/pull", url, {"model": name, "stream": True}, timeout=3600)
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode(errors="replace")[:300]) from e
    except Exception as e:
        raise RuntimeError(f"Ollama isn't running ({e})") from e
    with resp:
        for raw in resp:
            if should_stop():
                return
            try:
                ev = json.loads(raw)
            except ValueError:
                continue
            if ev.get("error"):
                raise RuntimeError(ev["error"])
            status = ev.get("status", "")
            if ev.get("total"):
                done, total = ev.get("completed", 0), ev["total"]
                yield f"{status}: {done / 1e9:.2f}/{total / 1e9:.2f} GB ({100 * done / total:.0f}%)"
            elif status:
                yield status


def delete(name: str, url: str | None = None) -> None:
    try:
        with _req("/api/delete", url, {"model": name}, method="DELETE"):
            pass
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode(errors="replace")[:300]) from e
