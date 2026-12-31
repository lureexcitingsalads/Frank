"""Manage Ollama models from the UI: list, download (with progress), delete."""

from __future__ import annotations

import json
from pathlib import Path
import urllib.error
import urllib.request

from . import llm

# Shown in the UI's "Models" section. Sizes are approximate downloads.
RECOMMENDED = [
    {"name": "qwen3.6:35b", "size": "24 GB", "about": "Best answers. Needs 32 GB of RAM; on an 8 GB graphics card most of it "
                                                    "runs on the processor, so it's slower. Frank falls back to a smaller "
                                                    "model if it doesn't fit."},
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


def loaded(url: str | None = None) -> list[str]:
    """Models in memory right now ([] if Ollama can't say)."""
    try:
        with _req("/api/ps", url, timeout=3) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except Exception:
        return []


def load(name: str, url: str | None = None, timeout: float = 600) -> None:
    """Put a model in memory and keep it there until Ollama stops or it's unloaded.
    Raises llm.ModelTooBig if it doesn't fit, llm.LLMUnavailable for anything else."""
    try:
        with _req("/api/generate", url, {"model": name, "keep_alive": -1}, timeout=timeout) as r:
            r.read()
    except urllib.error.HTTPError as e:
        raise llm._server_error(e.code, e.read().decode(errors="replace")[:300], name) from e
    except (OSError, ValueError) as e:
        raise llm.LLMUnavailable(f"no model server at {base_url(url)} ({e})") from e


def unload(name: str, url: str | None = None) -> None:
    """Free a model's memory now instead of after Ollama's idle timeout. Never raises."""
    try:
        with _req("/api/generate", url, {"model": name, "keep_alive": 0}, timeout=30):
            pass
    except Exception:
        pass


def size_gb(entry: dict) -> float:
    try:
        return float(entry["size"].split()[0])
    except (KeyError, ValueError, IndexError):
        return 1e9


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


def drive_models(models_dir) -> list[str]:
    """Model names stored in an Ollama models folder (the drive's), read from its manifests."""
    out = set()
    # Newer Ollama versions keep a model they create or change only in manifests-v2, where their own
    # library is called ollama.com.
    for folder in ("manifests", "manifests-v2"):
        for tag in (Path(models_dir) / folder).glob("*/*/*/*"):
            if not tag.is_file():
                continue
            host, ns, repo = tag.parts[-4], tag.parts[-3], tag.parts[-2]
            own = host in ("registry.ollama.ai", "ollama.com")
            prefix = "" if own and ns == "library" else f"{ns}/" if own else f"{host}/{ns}/"
            out.add(f"{prefix}{repo}:{tag.name}")
    return sorted(out)


def folder_gb(folder) -> float:
    try:
        return sum(f.stat().st_size for f in Path(folder).rglob("*") if f.is_file()) / 1e9
    except OSError:
        return 0.0

