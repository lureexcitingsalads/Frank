"""A small local web UI:  py -m kb serve   (or double-click OffLM.bat)

Standard library only. Serves one page plus a JSON/streaming API:

  GET  /                 the chat page (kb/ui.html)
  GET  /api/packs        installed packs
  GET  /api/models       models available in Ollama (best effort)
  GET  /api/search?q=..  retrieval only
  POST /api/ask          {"question", "packs", "model", "history"} -> SSE stream
"""

from __future__ import annotations

import json
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import ask as ask_mod
from . import embed, llm, retrieve
from .store import Hit

UI_FILE = Path(__file__).with_name("ui.html")


def _hit_json(h: Hit) -> dict:
    return {"pack": h.pack, "title": h.title, "section": h.section, "body": h.body, "source": h.source}


class App:
    def __init__(self, packs_dir: Path, model: str, url: str):
        self.packs_dir = packs_dir
        self.model = model
        self.url = url
        self.embedder = embed.Embedder(base_url=url)
        self.lock = threading.Lock()  # SQLite connections are shared between request threads
        self.packs = []
        self._seen: dict = {}
        self.refresh()

    def refresh(self) -> None:
        """Pick up packs that were added, rebuilt or deleted since the last look."""
        current = {p: p.stat().st_mtime for p in sorted(Path(self.packs_dir).glob("*.kbpack"))}
        if current == self._seen:
            return
        with self.lock:
            for p in self.packs:
                p.close()
            self.packs = retrieve.load_packs(self.packs_dir) if current else []
            self._seen = current

    def select(self, names: list[str] | None):
        if not names:
            return self.packs
        wanted = set(names)
        return [p for p in self.packs if p.name in wanted]

    def search(self, question: str, names: list[str] | None, k: int = 6) -> list[Hit]:
        with self.lock:
            return retrieve.search(self.select(names), question, k=k, embedder=self.embedder)

    def models(self) -> list[str]:
        """Ask Ollama which models are installed (native API, next to the /v1 one)."""
        base = self.url.rstrip("/")
        if base.endswith("/v1"):
            base = base[:-3]
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(base + "/api/tags", timeout=3) as r:
                return sorted(m["name"] for m in json.load(r).get("models", []))
        except Exception:
            return []


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # keep the console quiet
            pass

        def _json(self, obj, status=200):
            data = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if u.path == "/":
                data = UI_FILE.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif u.path == "/api/packs":
                app.refresh()
                self._json([
                    {"name": p.name, "title": p.meta.get("title", p.name),
                     "docs": int(p.meta.get("doc_count") or 0), "weight": p.weight}
                    for p in app.packs
                ])
            elif u.path == "/api/models":
                app.embedder._down_until = 0  # re-check on page load
                smart = app.embedder.embed(["ping"], keys=[("ping", app.embedder.model)]) is not None
                self._json({"default": app.model, "models": app.models(),
                            "smart": smart, "embed_model": app.embedder.model})
            elif u.path == "/api/search":
                q = (qs.get("q") or [""])[0]
                names = [n for n in (qs.get("packs") or [""])[0].split(",") if n]
                self._json([_hit_json(h) for h in app.search(q, names, k=10)])
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            if urlparse(self.path).path != "/api/ask":
                return self._json({"error": "not found"}, 404)
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            except (ValueError, json.JSONDecodeError):
                return self._json({"error": "bad request"}, 400)
            question = str(req.get("question", "")).strip()
            if not question:
                return self._json({"error": "empty question"}, 400)
            history = [m for m in req.get("history", [])[-4:]
                       if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def send(event: str, data):
                self.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
                self.wfile.flush()

            try:
                hits = app.search(question, req.get("packs") or None)
                send("sources", [_hit_json(h) for h in hits])
                messages = ask_mod.build_messages(question, hits, history)
                stream = llm.chat_stream(messages, model=req.get("model") or app.model, base_url=app.url)
                for piece in ask_mod.strip_thinking(stream):
                    send("token", piece)
                send("done", {})
            except llm.LLMUnavailable as e:
                send("error", str(e))
            except (BrokenPipeError, ConnectionResetError):
                pass  # browser closed the tab or pressed Stop

    return Handler


def serve(packs_dir: Path, host: str = "127.0.0.1", port: int = 8765,
          model: str = llm.DEFAULT_MODEL, url: str = llm.DEFAULT_URL, open_browser: bool = True):
    app = App(packs_dir, model, url)
    if not app.packs:
        print(f"warning: no packs in {packs_dir} yet — build one first (see README)", file=sys.stderr)
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    shown = "localhost" if host in ("127.0.0.1", "0.0.0.0") else host
    link = f"http://{shown}:{port}/"
    print(f"OffLM is running at {link}  ({len(app.packs)} packs) — close this window to stop.")
    if host == "0.0.0.0":
        print("  Other devices on your network can connect using this PC's IP address.")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(link)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
