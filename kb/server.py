"""A small local web UI:  py -m kb serve   (or double-click Frank.bat)

Standard library only. Serves one page plus a JSON/streaming API:

  GET  /                 the chat page (kb/ui.html)
  GET  /api/packs        installed packs
  GET  /api/models       models available in Ollama (best effort)
  GET  /api/search?q=..  retrieval only
  POST /api/ask          {"question", "packs", "model", "history"} -> SSE stream
  GET  /api/memory       persistent memories and automatic-capture setting (this PC only)
  POST /api/memory       {action: add|update|delete|import|set_auto_capture, ...} (this PC only)
  GET  /api/setup        models, phone access status
  POST /api/setup        {"action": set_password|disable_phone|pull_model|delete_model, ...}
  GET  /api/library      downloads, packs, build progress
  POST /api/library      {"action": build|rebuild|build_all|cancel|delete_pack|
                                    delete_download|install_libzim, "id"/"name"}
"""

from __future__ import annotations

import base64
import filecmp
import hashlib
import hmac
import re
import shutil
import subprocess
import json
import os
import socket
import sqlite3
import sys
import time
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import html as htmllib
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import ask as ask_mod
from . import autopilot, ocr, calc, doctor, embed, evaluate, facts, focus, fresh, gaps, improve, research, sources, library, memory as memory_mod, memory_use, route, safety, tailscale, llm, ollama_api, packs as packs_mod, parts, picture, retrieve, router, settings, updater, web
from .zimserve import ZimShelf
from . import chats, meaning, night
from .store import Hit

UI_FILE = Path(__file__).with_name("ui.html")
PHONE_FILE = Path(__file__).with_name("phone.html")  # what phones get: a terminal in a page
STATIC_DIR = Path(__file__).with_name("static")
STATIC_TYPES = {".js": "text/javascript; charset=utf-8", ".png": "image/png",
                ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml"}
COOKIE = "frank_device"
LEGACY_COOKIE = "offlm_device"
APP_DIR_FOR_SUMMARY = Path(__file__).resolve().parent.parent


def _device_name(user_agent: str) -> str:
    ua = user_agent or ""
    kind = ("iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else "Android phone" if "Android" in ua
            else "Windows PC" if "Windows" in ua else "Mac" if "Macintosh" in ua else "Device")
    browser = ("Firefox" if "Firefox" in ua else "Edge" if "Edg/" in ua else "Samsung Internet" if "SamsungBrowser" in ua
               else "Chrome" if "Chrome" in ua else "Safari" if "Safari" in ua else "")
    return f"{kind}{' (' + browser + ')' if browser else ''}"


def _hit_json(h: Hit, app=None) -> dict:
    d = {"pack": h.pack, "title": h.title, "section": h.section, "body": h.body, "source": h.source,
         "read": f"/read?pack={quote(h.pack)}&title={quote(h.title)}", "web": h.pack == web.PACK_NAME}
    if app is not None:
        pack = app.pack(h.pack)
        if pack is not None:
            d["view"] = app.zims.view_url(h.pack, pack.meta, h.source)
    if h.source and not h.source.startswith(("http://", "https://")):
        d["source"] = None if d.get("view") else h.source  # local file names aren't links
    return d


READER_CSS = """body{font:17px/1.65 Georgia,serif;max-width:760px;margin:0 auto;padding:24px 18px 80px;background:#f6f5f2;color:#1d1d1b}
@media(prefers-color-scheme:dark){body{background:#161615;color:#ecebe7}a{color:#e8813f}}
h1{font:600 28px/1.2 system-ui,sans-serif}h2{font:600 19px system-ui,sans-serif;margin-top:32px}
.meta{font:13px system-ui,sans-serif;color:#888}a{color:#c2571a}pre{white-space:pre-wrap;background:rgba(127,127,127,.12);padding:10px;border-radius:6px}
ul.chapters{font:15px system-ui,sans-serif}"""


class App:
    def __init__(self, packs_dir: Path, model: str, url: str, host: str = "127.0.0.1", port: int = 8765):
        self.packs_dir = packs_dir
        self.host, self.port = host, port
        # The model chosen in the app (Setup or the Model menu on the PC) wins over the built-in default,
        # and it's what Frank's own work uses too: tests, overnight research, autopilot retests.
        self.model = settings.load().get("model") or model
        self.url = url
        # The code this process is running. The files on disk can be newer (a git pull or an
        # update that hasn't restarted yet); reports must name what actually ran.
        self.loaded_version = updater.current_version().get("sha", "?")
        self.embedder = embed.Embedder(base_url=url)
        self._retired: list = []
        self.last_timings: dict = {}
        self.last_question_at = 0.0  # when someone last asked a question (overnight work stops then)  # how long each stage of the latest question took (health check, reports)  # replaced packs a question may still be reading; closed shortly after
        self.memory = memory_mod.MemoryStore(settings.DATA_DIR / "frank-memory.sqlite3")
        self.lock = threading.Lock()  # SQLite connections are shared between request threads
        self.packs = []
        self._seen: dict = {}
        self._card: tuple = (None, "")     # the homelab pack's date and its card (kb/focus.py)
        self._focus: dict[str, str] = {}   # last answer of a chat -> the pack that chat stays on
        self.hold: set[str] = set()  # packs released while they're being rebuilt
        Path(packs_dir).mkdir(parents=True, exist_ok=True)
        try:
            library.downloads_dir(packs_dir).mkdir(parents=True, exist_ok=True)  # where downloads go
        except OSError:
            pass
        # The built-in manual used to be called offlm-help. Left in place it would act as an
        # ordinary pack and put the outdated OffLM manual into normal answers.
        legacy_help = Path(packs_dir) / "offlm-help.kbpack"
        if legacy_help.exists():
            try:
                legacy_help.unlink()
            except OSError:  # locked (Windows): at least never load it
                self.hold.add("offlm-help")
        self.refresh()
        self.builder = library.Builder(packs_dir, on_before=self._release, on_done=self._built)
        self.zims = ZimShelf(packs_dir)
        self.update_info: dict = {}
        self._ensure_help_pack()
        if evaluate.AFTER_UPDATE_MARKER.exists():
            if settings.load().get("auto_test_after_update"):
                threading.Timer(30, self._eval_after_update).start()  # give Ollama time to start
            else:
                try:
                    evaluate.AFTER_UPDATE_MARKER.unlink()
                except OSError:
                    pass

    # -- built-in help pack: Frank's own manual, so the model can answer "how do I..." --
    HELP_FILES = ("README.md", "CATALOG.md", "CHECKLIST.md", "FRANK_ARCHITECTURE.md", "FRANK_SELF_DIAGNOSTICS.md", "FRANK_AUTONOMY_ROADMAP.md")

    def _ensure_help_pack(self) -> None:
        import hashlib
        import tempfile
        app_dir = Path(__file__).resolve().parent.parent
        files = [app_dir / f for f in self.HELP_FILES if (app_dir / f).exists()]
        if not files:
            return
        digest = hashlib.sha1(b"".join(f.read_bytes() for f in files)).hexdigest()[:12]
        out = Path(self.packs_dir) / "frank-help.kbpack"
        current = self.pack("frank-help")
        if current is not None and current.meta.get("version") == digest:
            return
        try:
            with tempfile.TemporaryDirectory() as d:
                for f in files:
                    shutil.copy2(f, Path(d) / f.name)
                (Path(d) / "pack.json").write_text(json.dumps({
                    "name": "frank-help", "title": "Frank help (built in)", "version": digest,
                    "description": "How to use, set up and fix Frank itself: packs, Library, models, "
                                   "phone access, USB drive, updates, errors, where to download knowledge",
                    "license": "Frank documentation", "weight": "1.0"}), encoding="utf-8")
                if current is not None:
                    self._release("frank-help")
                packs_mod.build(d, str(out), overwrite=True)
        except Exception as e:  # never stop Frank starting over its manual
            print(f"  (couldn't build the help pack: {e})", file=sys.stderr)
        finally:
            self.hold.discard("frank-help")
            self.refresh(force=True)

    # -- self-knowledge: what Frank tells the model about itself --------------------------
    _about_cache: tuple = (0.0, None, "")

    def self_description(self, enabled: list[str] | None = None, model: str | None = None) -> str:
        key = (tuple(sorted(enabled or [])), model)
        t, k, text = self._about_cache
        if k == key and time.time() - t < 60:
            return text
        model = model or self.model
        v = updater.current_version()
        on = set(enabled) if enabled else {p.name for p in self.packs}
        lines = [f"I am Frank version {v.get('sha', '?')} ({v.get('date', '')}), running on this "
                 f"computer. While there is internet the model answers by itself (safety questions still use the library), and I search the web for things that "
                 f"change; without internet I search the library's packs for every question and cite them. The model writing this answer is {model}."]
        lines.append(f"Application source: {APP_DIR_FOR_SUMMARY}; portable data root: {settings.DATA_ROOT}.")
        lines.append("Architecture references: FRANK_ARCHITECTURE.md, FRANK_SELF_DIAGNOSTICS.md, FRANK_AUTONOMY_ROADMAP.md, and kb/system_map.json.")
        lines.append("Core components: server/UI, router, retrieval, SQLite FTS5 pack store, document ingesters, local model adapter, health diagnostics, and evaluation engine.")
        packs = sorted(self.packs, key=lambda p: -int(p.meta.get("doc_count") or 0))
        lines.append(f"\nKnowledge packs installed: {len(packs)} ({len([p for p in packs if p.name in on])} switched on for answers):")
        for p in packs[:40]:
            docs = int(p.meta.get("doc_count") or 0)
            pics = " Has pictures (Open page)." if self.zims.zim_of(p.meta) and self.zims.find_file(self.zims.zim_of(p.meta)) else ""
            lines.append(f"- {router.friendly_title(p)} [{p.name}]: {docs:,} pages, {library._human(p.path.stat().st_size)}, "
                         f"built {p.meta.get('built_at', '?')[:10]}." + (f" {router.describe(p)}." if len(packs) <= 15 else "") + pics
                         + ("" if p.name in on else " (switched off in Browse)"))
        if len(packs) > 40:
            lines.append(f"- ...and {len(packs) - 40} more")
        models = ollama_api.models(self.url)
        if models is None:
            lines.append("\nModel server (Ollama): not responding.")
        else:
            lines.append("\nModels installed: " + (", ".join(m["name"] for m in models) or "none"))
        lines.append("Smart ranking (search by meaning): " + ("on" if any("embed" in m["name"] for m in models or []) else
                                                              "off, download nomic-embed-text in Setup"))
        w = web.status()
        lines.append("Live web search (your own SearXNG server, set on the Research page): "
                     + (("on, but the search server isn't reachable right now (answering from the library)"
                         if w["offline"] else "on: used while online for questions about recent things, marked not reviewed, "
                         "and saved for offline use in the 'Saved from the web' pack") if w["on"] else "off")
                     + f". Saved web pages: {web.count()}.")
        lines.append(gaps.summary())
        lines.append("Thinking: in Frank's window the model thinks on screen before each answer. To get quick answers without "
                     "it, type /think auto (it then thinks only when you type /deep); /think on brings it back; Esc stops an answer. When the "
                     "thinking goes in circles Frank notices, stops it and answers. Going in circles is a habit of the model itself: it has "
                     "nothing to do with the graphics card, and it's no reason to suggest another model.")
        lines.append("Pictures: " + ("type /picture and a description in Frank's window; drawn on this PC, saved in the "
                                     "Pictures folder. Drop a picture on the window to change it." if picture.available() else "not set up on this drive."))
        lines.append("Videos: I can't make or edit videos.")
        lines.append("Parts for 3D printing: " + ("type /part and a description with measurements in Frank's window; it "
                                                  "writes a .stl file for the slicer into the Parts folder."
                                                  if parts.available() else "not set up on this drive."))
        try:
            checks = doctor.run(self)
            bad = [c for c in checks if c["status"] in ("fail", "warn")]
            lines.append("\nHealth check: " + ("everything fine." if not bad else
                         "; ".join(f"{c['status'].upper()} {c['title']}: {c['detail']}" for c in bad[:6])))
        except Exception:
            pass
        st = self.builder.status()
        if st["current"]:
            lines.append(f"Working on right now: {st['current']['label']} ({st['current']['progress'][:120]}).")
        if self.update_info:
            lines.append("Updates: " + (f"{len(self.update_info['changes'])} available." if self.update_info.get("available")
                                        else "up to date when last checked."))
        last = evaluate.latest()
        if last:
            s = last["summary"]
            lines.append(f"Last quality test ({last['time'][:10]}): {s['passed']}/{s['tests']} questions passed ({s['pass_rate']}%)."
                         + (" Knowledge gaps found; sources that would help: "
                            + ", ".join(f"{x['name']} ({len(x['questions'])} questions)" for x in last["suggestions"][:4])
                            if last.get("suggestions") else ""))
        else:
            lines.append("Quality tests: never run (Setup → Quality tests).")
        lines.append(f"Phone access: {'on' if settings.phone_enabled() else 'off'}. Library folder: {settings.DATA_ROOT}.")
        lines.append(
            "\nWhat I can't do: without internet, no news, prices, weather or anything newer than my packs; I can't "
            "see pictures (but 'Open page' shows original pages with pictures); I keep only the two most recent "
            "question/answer exchanges in this browser's local storage for follow-up context. That browser-local "
            "transcript is not durable or shared across devices. Separately, I have a user-controlled SQLite memory "
            "store for saved context, which is shared by paired devices and kept distinct from reference packs. "
            "Relevant saved items may be supplied as context across conversations. I never save a memory "
            "automatically, and saved memories are not reference sources. I can't change my own program."
            "\nHow I get better: add knowledge packs (📚 Library: put Kiwix .zim files or Wikipedia dumps in Library\\Downloads "
            "and click Build, put your own documents in a folder in Library\\My documents, or drop a file on the chat); mark bad answers 👎 (they "
            "become quality tests); run ⚙ Setup → Quality tests to find gaps; ⚙ Setup → Updates for new versions."
            "\nWhere things are: 📖 Browse (packs, titles, open pages), 📚 Library (build, rebuild, delete packs), "
            "⚙ Setup (health check, updates, quality tests, models, phone access, USB drive); 🧠 Memory (review, add, edit, delete saved context).")
        text = "\n".join(lines)
        self._about_cache = (time.time(), key, text)
        return text

    # -- health check, fixes, updates --------------------------------------------------
    def health(self) -> list[dict]:
        checks = doctor.run(self)
        if self.update_info.get("available"):
            n = len(self.update_info["changes"])
            checks.insert(0, {"id": "update", "title": "Update available", "status": "warn",
                              "detail": f"{n} improvement{'s' if n != 1 else ''} ready to install.",
                              "fix": {"action": "update", "label": "Update now"}, "log": ""})
        return checks

    # -- quality tests -----------------------------------------------------------------
    def start_eval(self, model: str | None = None, label: str = "", only: list[str] | None = None,
                   automatic: bool = False) -> bool:
        model = model or self.working_model() or self.model
        def job(log):
            r = evaluate.run(self, model, log, only=only, label=label)
            s = r["summary"]
            msg = f"{s['passed']}/{s['tests']} passed ({s['pass_rate']}%)"
            if r.get("compare"):
                msg += f", {r['compare']['change']:+d} points since last run"
            return True, msg
        return self.builder.enqueue_task("eval:run", "Quality tests" + (" (automatic, after update)" if automatic else ""),
                                         job, yields=automatic)

    def start_model_test(self, names: list[str]) -> bool:
        """The same questions to each model, one after the other. The main model stays the user's choice."""
        def job(log):
            lines = []
            try:
                for name in names:
                    log(f"== {name}")
                    self.make_room(name)
                    s = evaluate.run(self, name, log, label="model test",
                                     save_dir=evaluate.RESULTS / "models")["summary"]
                    lines.append(f"{name.split('/')[-1]}: {s['passed'] + s['heldout_passed']} of "
                                 f"{s['tests'] + s['heldout_tests']} right, {s['avg_seconds']:.0f} s an answer")
            finally:
                if self.stay_loaded:
                    self.load_model()
            return True, "\n".join(lines)
        return self.builder.enqueue_task("eval:models", "Same questions to each model", job)

    def start_compare(self, model: str | None = None) -> bool:
        model = model or self.model
        def job(log):
            c = evaluate.run_compare(self, model, log)
            best = max(c["rows"], key=lambda r: (r["pass_rate"], -r["avg_seconds"]))
            return True, f"Best here: {best['variant']['name']} ({best['pass_rate']}%, {best['avg_seconds']}s per answer)"
        return self.builder.enqueue_task("eval:compare", "Compare search settings", job)

    # -- research ---------------------------------------------------------------------
    def deep_model(self, everyday: str | None = None) -> str | None:
        """The model for "Go deeper" if the user chose another one for it; None: the main model does it.
        Never picked for them: one model answers everything, so it can stay in memory."""
        chosen = settings.load().get("deep_model")
        installed = {m["name"] for m in ollama_api.models(self.url) or []}
        return chosen if chosen in installed and chosen != (everyday or self.model) else None

    def end_private(self, again: bool) -> bool:
        """A private chat is over. The model server keeps the last conversation in memory to answer faster:
        unload the models to clear it, and load the main one again if Frank stays open."""
        self.embedder.forget_questions()
        for name in ollama_api.loaded(self.url):
            ollama_api.unload(name, self.url)
        for _ in range(50):
            left = ollama_api.loaded(self.url)
            if not left:
                break
            time.sleep(0.2)
        if again and self.stay_loaded:
            threading.Thread(target=self.load_model, daemon=True, name="frank-load-model").start()
        return not left

    def make_room(self, model: str) -> bool:
        """Before answering with ``model``, unload other answer models (an 8B and a 35B together don't
        fit in this kind of PC's memory). True if ``model`` itself still has to be loaded (slow)."""
        now = ollama_api.loaded(self.url)
        for other in now:
            if other != model and "embed" not in other:
                ollama_api.unload(other, self.url)
        return model not in now

    # Why the model isn't in memory: "" (it is, or nothing is known yet) or a sentence for the user.
    stay_loaded = False  # set by serve(): the model is loaded at the start and kept
    load_problem = ""
    loading = False

    def use_model(self, name: str) -> None:
        self.model = name
        if self.stay_loaded:
            threading.Thread(target=self.load_model, daemon=True, name="frank-load-model").start()

    def load_model(self, first: bool = False) -> bool:
        """Put the main model in memory and keep it there. False (and load_problem) if it can't be."""
        if self.loading and not first:
            return False
        self.loading = True
        try:
            if self.model not in (self.models() or [self.model]):
                self.load_problem = f"{self.model} isn't installed. /model shows the ones that are."
                return False
            self.make_room(self.model)
            ollama_api.load(self.model, self.url)
            self.load_problem = ""
            return True
        except llm.ModelTooBig:
            self.load_problem = self.too_big(self.model)
            return False
        except llm.LLMUnavailable as e:
            self.load_problem = str(e)
            return False
        finally:
            self.loading = False

    def too_big(self, model: str) -> str:
        """The model doesn't fit: say what is using the memory. Another model never steps in by itself."""
        return " ".join(x for x in (f"{model.split('/')[-1]} doesn't fit in this PC's memory right now, so there is no answer.",
                                    memory_use.describe(), "Close what you don't need and ask again.") if x)

    def working_model(self) -> str | None:
        """The answer model for Frank's own work: the chosen one if it's installed, otherwise any
        installed answer model (so removing the chosen model doesn't silently break overnight work)."""
        installed = [m for m in self.models() if "embed" not in m]
        if self.model in installed:
            return self.model
        return installed[0] if installed else None

    def night_model(self) -> str | None:
        """Overnight work uses the same model as answers."""
        return self.working_model()

    def _local_ask(self, overnight: bool = False):
        """The local model as ask(prompt) -> text for research, or None if there's no model.
        It only ever gets fixed small questions and only fixed-shape JSON answers are used (kb/night.py)."""
        model = self.night_model() if overnight else self.working_model()
        if not model:
            return None
        sys_msg = {"role": "system", "content": "You help an offline reference app. Reply only with JSON."}
        loaded = []

        def ask(prompt):
            if not loaded:
                self.make_room(model)  # one answer model in memory at a time
                loaded.append(model)
            return router._chat_json([sys_msg, {"role": "user", "content": prompt}], model, self.url)
        ask.model = model
        return ask

    def start_research(self, automatic: bool = False) -> bool:
        def job(log):
            ask = self._local_ask(overnight=automatic)
            log(f"Model for judging pages: {getattr(ask, 'model', None) or 'none (keyword rules only)'}")
            budget = night.Budget(automatic=automatic, last_activity=lambda: self.last_question_at)
            ok, msg = research.run(log, ask=ask, offline=research.offline_copies(self.installed()), budget=budget,
                                   save=lambda page, q, text: web.save(self.packs_dir, page, q, text, by="research"))
            self.refresh()
            return ok, msg
        return self.builder.enqueue_task("task:research", "Research online" + (" (overnight)" if automatic else ""),
                                         job, yields=automatic)

    def rebuild_research_pack(self) -> bool:
        self._research_dirty = True
        def job(log):
            n = 0
            while getattr(self, "_research_dirty", False):
                self._research_dirty = False
                out = Path(self.packs_dir) / f"{research.PACK_NAME}.kbpack"
                self._release(research.PACK_NAME)
                try:
                    if research.approved():
                        n = research.build_pack(out)
                    elif out.exists():
                        out.unlink()
                finally:
                    self._built(research.PACK_NAME)
            log(f"{n} approved page(s)")
            return True, f"Researched pages pack updated: {n} page(s)"
        return self.builder.enqueue_task("task:research-pack", "Update researched pages", job)

    def research_state(self) -> dict:
        data = settings.load()
        return {"overnight": bool(data.get("research_overnight")), "queue": research.queue(),
                "pending": research.pending(), "history": research.history()[:10], "last_run": research.last_run(),
                "approved": [{k: p[k] for k in ("id", "title", "site", "url", "fetched")} for p in research.approved()],
                "sites": [{"name": s_["name"], "hosts": s_.get("hosts", [])} for s_ in research.sites()],
                "web": web.status(), "web_saved": web.saved(100), "web_count": web.count(),
                "night": {"model": self.night_model(), "calls": night.MAX_MODEL_CALLS, "fetches": night.MAX_FETCHES,
                          "minutes": night.MAX_MINUTES, "end": night.END_HOUR, "idle": night.IDLE_MINUTES}}

    def research_action(self, req: dict) -> tuple[dict, int]:
        action = req.get("action")
        if action == "web_set":
            try:
                url = web.normal_url(req.get("url", ""))
            except ValueError as e:
                return {"error": str(e)}, 400
            settings.update(web_search_url=url, web_search=bool(req.get("on")) and bool(url))
            web._down_until = 0.0
            return {"ok": True, **web.status()}, 200
        if action == "web_test":
            try:
                return web.test(req.get("url", "")), 200
            except ValueError as e:
                return {"error": str(e)}, 400
            except web.SearchServerError as e:
                return {"ok": False, "message": f"Not working: {e}"}, 200
            except (OSError, urllib.error.URLError) as e:
                return {"ok": False, "message": f"Couldn't reach it ({getattr(e, 'reason', e)}). Check the address "
                                                f"and that this PC can reach your server."}, 200
        if action in ("web_keep", "web_remove"):
            pid = str(req.get("id", ""))
            ok = web.keep(self.packs_dir, pid) if action == "web_keep" else bool(web.remove(self.packs_dir, pid))
            if not ok:
                return {"error": "That saved page is gone already."}, 404
            if action == "web_keep":
                self.rebuild_research_pack()
            self.refresh()
            return {"ok": True}, 200
        if action == "set_overnight":
            settings.update(research_overnight=bool(req.get("on")))
            return {"ok": True}, 200
        if action == "add":
            return {"ok": research.add(str(req.get("q", "")))}, 200
        if action == "remove":
            return {"ok": research.remove(str(req.get("q", "")))}, 200
        if action == "run":
            if not research.queue():
                return {"error": "Add a question to research first."}, 400
            return {"queued": self.start_research()}, 200
        if action == "add_page":
            try:
                rec = research.add_page(str(req.get("url", "")))
            except (ValueError, OSError) as e:
                return {"error": f"Couldn't keep that page: {e}"}, 400
            return {"ok": True, "title": rec["title"]}, 200
        if action in ("keep", "discard"):
            if not research.decide(str(req.get("id", "")), action == "keep"):
                return {"error": "That page isn't waiting for review any more."}, 404
            if action == "keep":
                self.rebuild_research_pack()
            return {"ok": True}, 200
        if action == "forget":
            if not research.forget(str(req.get("id", ""))):
                return {"error": "unknown page"}, 404
            self.rebuild_research_pack()
            return {"ok": True}, 200
        return {"error": "unknown action"}, 400

    def _research_clock(self) -> None:
        """Overnight work: check every ten minutes; research and autopilot each run once a night.
        They join the build queue rather than wait for it to be empty: waiting for an idle builder
        meant one long build could silently skip a whole night."""
        while True:
            time.sleep(600)
            try:
                if autopilot.due_tonight():
                    autopilot.mark_ran_tonight()
                    self.start_autopilot(automatic=True)
                if research.due_tonight():
                    research.mark_ran_tonight()
                    self.start_research(automatic=True)
                if self.meaning_due_tonight():
                    settings.update(meaning_last_night=time.strftime("%Y-%m-%d"))
                    self.start_meaning(automatic=True)
            except Exception as e:  # never let the clock thread die
                print(f"Frank overnight schedule: {type(e).__name__}: {e}")

    # -- meaning index (kb/meaning.py) ---------------------------------------------------
    def meaning_state(self) -> dict:
        data = settings.load()
        packs = [{"name": p.name, "title": p.meta.get("title", p.name), **meaning.status(p.path, p.meta)}
                 for p in list(self.packs) if p.name != "frank-help"]
        return {"available": meaning.available(), "on": data.get("meaning_overnight", True) is not False,
                "packs": packs, "model": self.embedder.model, "last_run": data.get("meaning_last_run")}

    def meaning_due_tonight(self, now: time.struct_time | None = None) -> bool:
        """Overnight, unless turned off: only local work (the small embedding model, no internet)."""
        data = settings.load()
        now = now or time.localtime()
        return (data.get("meaning_overnight", True) is not False and meaning.available()
                and night.START_HOUR <= now.tm_hour < night.END_HOUR
                and data.get("meaning_last_night") != time.strftime("%Y-%m-%d", now)
                and any(x["state"] != "ready" for x in self.meaning_state()["packs"]))

    def _drop_meaning(self, path: Path) -> None:
        for p in list(self.packs) + list(self._retired):
            if p.path == path:
                p.drop_meaning()

    def start_meaning(self, automatic: bool = False) -> bool:
        def job(log):
            ok, msg = self._meaning_job(log, automatic)
            settings.update(meaning_last_run={"time": time.strftime("%Y-%m-%d %H:%M"), "ok": ok, "message": msg})
            return ok, msg
        return self.builder.enqueue_task("task:meaning", "Meaning index" + (" (overnight)" if automatic else ""),
                                         job, yields=automatic)

    def _meaning_job(self, log, automatic: bool) -> tuple[bool, str]:
        try:
            return self._build_meaning(log, automatic)
        finally:
            if self.stay_loaded:
                self.load_model()  # the answer model made room for embedding

    def _build_meaning(self, log, automatic: bool) -> tuple[bool, str]:
        if not meaning.available():
            return False, "Needs numpy, which comes with the PDF and scan readers: install them first (Library)."
        todo = [p for p in list(self.packs) if p.name != "frank-help"
                and meaning.status(p.path, p.meta)["state"] != "ready"]
        if not todo:
            return True, "Every pack already has its meaning index."
        todo.sort(key=lambda p: int(p.meta.get("doc_count") or 0))  # small packs first: most done soonest
        self.make_room(self.embedder.model)  # answer models out, so embedding gets the graphics card
        budget = night.Budget(automatic=automatic, last_activity=lambda: self.last_question_at,
                              minutes=(night.END_HOUR - night.START_HOUR) * 60)

        def check():
            if self.builder.cancelled():
                raise InterruptedError
            budget.check()
        ready = 0
        try:
            for p in todo:
                log(f"{p.meta.get('title', p.name)}: {int(p.meta.get('doc_count') or 0):,} articles")
                ok, msg = meaning.build(p.path, p.meta, self.embedder.embed_documents, self.embedder.model,
                                        log, check, release=lambda path=p.path: self._drop_meaning(path))
                log("  " + msg)
                ready += ok
        except night.StopNight as e:
            return True, f"Paused: {str(e).rstrip('.')}. {ready} pack(s) finished; the rest carries on next night."
        except InterruptedError:
            return False, f"Stopped. {ready} pack(s) finished; the rest carries on next time."
        except (OSError, RuntimeError, ValueError) as e:
            return False, (f"{ready} pack(s) finished, then: {type(e).__name__}: {e}. Is the embedding model "
                           f"({self.embedder.model}) installed?")
        return True, f"Meaning index ready for {ready} pack(s)."

    # -- autopilot ----------------------------------------------------------------------
    def _library_roots(self) -> list[Path]:
        return library.library_roots(self.packs_dir)

    def start_autopilot(self, automatic: bool = False) -> bool:
        def job(log):
            # Every run leaves a record, including "nothing to do": a quiet night used to leave
            # no trace at all, which looks exactly like a night it didn't run.
            lines: list[str] = []
            started = time.strftime("%Y-%m-%d %H:%M")

            def logged(line):
                lines.append(str(line))
                log(line)
            ok, msg = False, "Stopped before finishing."
            try:
                ok, msg = self._autopilot_night(logged)
                return ok, msg
            except Exception as e:
                msg = f"Failed: {type(e).__name__}: {e}"
                raise
            finally:
                autopilot.save_last_run({"time": started, "ok": ok, "message": msg, "lines": lines[-300:],
                                         "automatic": automatic})
                autopilot.record({"action": "ran" if ok else "stopped", "detail": msg,
                                  "reason": "overnight" if automatic else "Run now"})
        return self.builder.enqueue_task("task:autopilot", "Autopilot" + (" (overnight)" if automatic else ""),
                                         job, yields=automatic)

    def _autopilot_night(self, log) -> tuple[bool, str]:
        state = self.library_state()
        # 0. readers: ZIMs need libzim, scanned PDFs need OCR. Installing them needs internet,
        #    which overnight is when Frank has it, so do it rather than wait for a click.
        unbuilt = [s_ for s_ in state["sources"] if not s_["built"]]
        if ((not state["libzim"] and any(s_["kind"] == "zim" for s_ in state["sources"]))
                or (not state["ocr"] and any(s_["kind"] == "folder" and s_["pdfs"] for s_ in unbuilt))):
            if self.builder.enqueue_install_libzim(preempt=False):
                log("Installing the readers for ZIM files, PDFs and scans first")
        # 1. build anything new that's already on disk (your downloads, your folders)
        new = [s_ for s_ in state["sources"] if not s_["built"] and not (s_["kind"] == "zim" and not state["libzim"])]
        for src in new:
            self.builder.enqueue(src, preempt=False)
        if new:
            log(f"Queued {len(new)} new download(s)/folder(s) to build: " + ", ".join(s_["label"] for s_ in new))
        # 2. decide what to download, within the space left
        roots = self._library_roots()
        zims = roots[0]  # where downloads go
        space = autopilot.disk(zims)
        log(f"Space: {space['free'] / autopilot.GB:.0f} GB free, keeping {space['reserve'] / autopilot.GB:.0f} GB spare"
            f" → up to {space['budget'] / autopilot.GB:.1f} GB for downloads tonight")
        try:
            catalog = json.loads(evaluate.CATALOG.read_text(encoding="utf-8"))["sources"]
        except (OSError, ValueError, KeyError):
            catalog = []
        report = evaluate.latest()
        if not state["libzim"]:
            log("The ZIM reader isn't installed, so nothing new can be built from Kiwix files: skipping downloads.")
            items = []
        else:
            items = autopilot.plan(report, catalog, [p["name"] for p in state["packs"]], roots, space["budget"], log=log)
        if not items:
            log("Nothing to download tonight." + ("" if report else
                " There's no quality report yet, so Frank doesn't know what it's missing: run the quality "
                "tests once (Setup → Quality) and autopilot can fill the gaps they find."))
        quiet = lambda line: log(line) if not self.builder.cancelled() else None
        got, retest = [], []
        for it in items:
            why = {"gap": f"would help {len(it['questions'])} question(s)",
                   "starter": "a basic reference worth having offline",
                   "update": f"newer version ({it['date']})"}[it["reason"]]
            log(f"Downloading {it['file']} ({it['size'] / autopilot.GB:.2f} GB): {why}")
            try:
                path = autopilot.download(it, zims, quiet, should_stop=self.builder.cancelled)
            except InterruptedError:
                autopilot.record({"action": "stopped", "file": it["file"], "detail": "stopped; resumes next night"})
                return False, "Stopped. Partial downloads resume next night."
            except Exception as e:
                log(f"  failed: {e}")
                autopilot.record({"action": "failed", "file": it["file"], "detail": str(e)})
                continue
            got.append(it)
            autopilot.record({"action": "downloaded", "file": it["file"], "size": it["size"], "reason": why,
                              "questions": it["questions"], "replaces": it.get("replaces")})
            src = next((s_ for s_ in library.discover(self.packs_dir, self.installed()) if s_["path"] == str(path)), None)
            if src:
                self.builder.enqueue(src, overwrite=src["built"], preempt=False)
            retest += it["questions"]
        # 3. after the builds, re-ask the questions that asked for these sources
        if retest and report:
            ids = [r["id"] for r in report["results"] if r["q"] in retest and not r.get("heldout")]
            def check(log2):
                r = evaluate.run(self, self.working_model() or self.model, log2, only=ids,
                                 save_dir=autopilot._dir() / "retests",
                                 heldout=False, label="autopilot retest")
                s_ = r["summary"]
                autopilot.record({"action": "retested", "detail": f"{s_['passed']} of {s_['tests']} gap question(s) now pass",
                                  "questions": [x["q"] for x in r["results"]]})
                return True, f"{s_['passed']} of {s_['tests']} gap question(s) now pass"
            self.builder.enqueue_task("task:autopilot-retest", "Autopilot: re-ask the gap questions", check, yields=True)
        # 4. answers you didn't like: work out an instruction that helps and test it. It waits for your yes.
        if improve.waiting():
            self.builder.enqueue_task("task:improve", "Improving answers you marked as bad", self._improve_job, yields=True)
        parts = ([f"downloaded {len(got)} of {len(items)}"] if items else ["nothing to download"]) + \
                ([f"{len(new)} new build(s) queued"] if new else [])
        return True, "; ".join(parts).capitalize()

    def _improve_job(self, log) -> tuple[bool, str]:
        since = self.last_question_at
        busy = lambda: self.builder.cancelled() or self.last_question_at != since
        host = "127.0.0.1" if self.host in ("", "0.0.0.0", "::") else self.host
        try:
            got = improve.run(improve.Frank(f"http://{host}:{self.port}", self.working_model(), busy), log, log)
        except improve.Stopped:
            return False, "Stepped aside because you're using Frank."
        if got["state"] == "proposal":
            return True, "Frank has an improvement to show you: /improve"
        return True, "No improvement found this time. /improve list shows what is still open."

    def autopilot_state(self) -> dict:
        roots = self._library_roots()
        zims = roots[0]  # where downloads go
        return {"on": bool(settings.load().get("autopilot")), "space": autopilot.disk(zims),
                "last_run": autopilot.last_run(), "missed": autopilot.missed_last_night(),
                "history": autopilot.history()[:20], "superseded": autopilot.superseded(roots)}

    def autopilot_action(self, req: dict) -> tuple[dict, int]:
        action = req.get("action")
        if action == "set":
            on = bool(req.get("on"))
            settings.update(autopilot=on, **({"autopilot_on_since": time.strftime("%Y-%m-%d")} if on else {}))
            return {"ok": True}, 200
        if action == "run":
            return {"queued": self.start_autopilot()}, 200
        if action == "meaning_run":
            return {"queued": self.start_meaning()}, 200
        if action == "meaning_set":
            settings.update(meaning_overnight=bool(req.get("on")))
            return {"ok": True}, 200
        if action == "delete_old":
            target = str(req.get("file", ""))
            old = next((o for o in autopilot.superseded(self._library_roots()) if o["file"] == target), None)
            if not old:
                return {"error": "That file isn't an old version Frank can delete."}, 404
            Path(old["file"]).unlink()
            autopilot.record({"action": "deleted", "file": old["name"], "size": old["size"],
                              "detail": f"older copy of {old['newer']}, deleted by you"})
            return {"ok": True}, 200
        return {"error": "unknown action"}, 400

    def _eval_after_update(self) -> None:
        try:
            evaluate.AFTER_UPDATE_MARKER.unlink()
        except OSError:
            pass
        installed = ollama_api.models(self.url) or []
        if any("embed" not in m["name"] for m in installed) and evaluate.latest():
            self.start_eval(label="after update", automatic=True)

    def _mark_eval_after_update(self) -> None:
        try:
            evaluate.AFTER_UPDATE_MARKER.parent.mkdir(parents=True, exist_ok=True)
            evaluate.AFTER_UPDATE_MARKER.write_text("{}", encoding="utf-8")
        except OSError:
            pass

    def eval_state(self) -> dict:
        r = evaluate.latest()
        hist = []
        for p in evaluate.history()[:12]:
            try:
                h = json.loads(p.read_text(encoding="utf-8"))
                hist.append({"time": h["time"], "version": h.get("version"), "label": h.get("label", ""),
                             **h["summary"]})
            except (OSError, ValueError, KeyError):
                pass
        st = self.builder.status()
        cur = st["current"] if st["current"] and st["current"]["id"] == "eval:run" else None
        return {"latest": r, "history": hist, "tests": len(evaluate.load_tests()),
                "auto_after_update": bool(settings.load().get("auto_test_after_update")),
                "query_expansion": bool(settings.load().get("query_expansion")),
                "compare": evaluate.latest_compare(),
                "compare_markdown": evaluate.compare_markdown(evaluate.latest_compare()) if evaluate.latest_compare() else "",
                "running": cur, "queued": any(j["id"] == "eval:run" for j in st["queue"]),
                "weak_citations": evaluate.weak_citation_sample(r) if r else [],
                "markdown": evaluate.to_markdown(r) if r else ""}

    def _builds_running(self) -> bool:
        st = self.builder.status()
        return any(not j["id"].startswith("pull:") for j in ([st["current"]] if st["current"] else []) + st["queue"])

    def request_restart(self) -> None:
        """Exit with code 3; Frank.bat starts Frank again (picking up new code)."""
        threading.Timer(1.5, lambda: os._exit(3)).start()

    def doctor_fix(self, fix: dict) -> tuple[dict, int]:
        action = fix.get("action")
        if action == "pack_on":
            data = settings.load()
            off = set(data.get("packs_off", []))
            names = req.get("names") if isinstance(req.get("names"), list) else [req.get("name")]
            for n in names:
                if req.get("on"):
                    off.discard(str(n))
                else:
                    off.add(str(n))
            data["packs_off"] = sorted(off)
            settings.save(data)
            self._about_cache = (0.0, None, "")
            return {"ok": True}, 200
        if action == "set_model":
            if not local:
                return {"error": "Frank's main model is chosen on the PC; this device keeps its own choice."}, 403
            name = str(req.get("model", "")).strip()
            if not re.fullmatch(r"[\w.\-/:]{1,100}", name):
                return {"error": "That doesn't look like a model name."}, 400
            settings.update(model=name)
            self.use_model(name)
            return {"ok": True, "model": name}, 200
        if action == "pull_model":
            return self.setup_action({"action": "pull_model", "model": fix.get("model")}, local=True)
        if action == "install_libzim":
            return {"queued": self.builder.enqueue_install_libzim()}, 200
        if action == "retry":
            job_id = str(fix.get("id", ""))
            return self.library_action({"action": "rebuild" if any(
                s["id"] == job_id and s["built"] for s in self.library_state()["sources"]) else "build", "id": job_id})
        if action == "cleanup":
            busy = self.builder.busy_packs()
            freed = 0
            for f in list(Path(self.packs_dir).glob("*.kbpack.partial")) + list((Path(self.packs_dir) / ".tmp").glob("*")):
                if f.is_file() and not any(f.name.startswith(b + ".") for b in busy) and not busy:
                    freed += f.stat().st_size
                    try:
                        f.unlink()
                    except OSError:
                        pass
            return {"ok": True, "message": f"Freed {freed / 1e9:.1f} GB"}, 200
        if action == "start_ollama":
            exe = doctor.ollama_exe()
            if not exe:
                return {"error": "Ollama isn't installed on this PC or the drive."}, 404
            host = urlparse(ollama_api.base_url(self.url)).netloc or "127.0.0.1:11434"
            env = dict(os.environ, OLLAMA_HOST=host)
            if (settings.DATA_ROOT / "models" / "manifests").exists():
                env["OLLAMA_MODELS"] = str(settings.DATA_ROOT / "models")
            kw = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW}
                  if os.name == "nt" else {"start_new_session": True})
            subprocess.Popen([exe, "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, **kw)
            return {"ok": True, "message": "Starting Ollama…"}, 200
        if action in ("update", "undo_update"):
            if self._builds_running():
                return {"error": "Wait for the current build to finish, then update."}, 409
            fn = updater.apply if action == "update" else updater.undo
            label = "Update Frank" if action == "update" else "Undo the last update"
            def after():
                self._mark_eval_after_update()  # test the new version once it has restarted
                self.request_restart()
            return {"queued": self.builder.enqueue_task(f"task:{action}", label, fn, on_success=after,
                                                        cancellable=False)}, 200
        if action == "run_eval":
            return {"queued": self.start_eval(), "message": "Quality tests started (about 30 s per question)."}, 200
        if action == "check_updates":
            self.update_info = updater.check()
            return {"ok": True, **self.update_info, "version": updater.current_version()}, 200
        return {"error": "unknown fix"}, 400

    def explain(self, check: dict, model: str) -> str:
        """Ask the local model what a problem means, using Frank's own manual."""
        help_pack = self.pack("frank-help")
        hits = self.search(f"{check['title']} {check['detail']}", None, k=4,
                           packs=[help_pack] if help_pack else []) if help_pack else []
        manual = ask_mod.format_sources(hits, max_words=220) if hits else "(manual not available)"
        prompt = (f"Frank (an offline question-answering app) reported this problem:\n"
                  f"CHECK: {check['title']}\nSTATUS: {check['status']}\nDETAILS: {check['detail']}\n"
                  f"LOG (last lines):\n{check.get('log') or '(none)'}\n\n"
                  f"RELEVANT PARTS OF THE FRANK MANUAL:\n{manual}\n\n"
                  "Explain in plain words, for a non-programmer, what most likely went wrong and give "
                  "numbered steps to fix it in the Frank app (Library, Setup, Browse) where possible. "
                  "Be brief. If the log doesn't say enough, say what to check.")
        messages = [{"role": "system", "content": "You are Frank's built-in troubleshooter."},
                    {"role": "user", "content": prompt}]
        try:
            return "".join(ask_mod.strip_thinking(llm.chat_stream(messages, model=model, base_url=self.url)))
        except llm.LLMUnavailable as e:
            return f"The model isn't available to explain this ({e}). Fix the 'Model server' check first."

    def pack(self, name: str):
        return next((p for p in self.packs if p.name == name), None)

    BROWSE_ALL_MAX = 50_000  # bigger packs: type to find titles (sorting millions is slow)

    def titles(self, pack_name: str, q: str, offset: int = 0, page: int = 100) -> dict:
        """A-Z titles of a pack, or titles matching what was typed (fast on any size)."""
        with self.lock:
            pack = self.pack(pack_name)
            if pack is None:
                return {"error": "unknown pack"}
            total = int(pack.meta.get("doc_count") or 0)
            words = retrieve._WORD.findall(q.lower())
            if words:
                fts = "title : " + " ".join('"' + w.replace('"', "") + '"*' for w in words)
                ids: dict[int, str] = {}
                for t, did in pack.conn.execute(
                        "SELECT title, doc_id FROM chunks WHERE chunks MATCH ? LIMIT 3000", (fts,)):
                    ids.setdefault(did, t)
                ql = q.lower().strip()
                ranked = sorted(ids.items(), key=lambda kv: (not kv[1].lower().startswith(ql), len(kv[1]), kv[1]))
                rows = []
                for did, t in ranked[offset:offset + page]:
                    src = pack.conn.execute("SELECT source FROM docs WHERE id = ?", (did,)).fetchone()
                    rows.append((t, src[0] if src else None))
                more = len(ranked) > offset + page
            elif total <= self.BROWSE_ALL_MAX:
                rows = pack.conn.execute("SELECT title, source FROM docs ORDER BY title COLLATE NOCASE "
                                         "LIMIT ? OFFSET ?", (page + 1, offset)).fetchall()
                more = len(rows) > page
                rows = rows[:page]
            else:
                return {"titles": [], "total": total, "needs_query": True}
            return {"total": total, "needs_query": False, "more": more, "titles": [
                {"title": t, "read": f"/read?pack={quote(pack_name)}&title={quote(t)}",
                 "view": self.zims.view_url(pack_name, pack.meta, src)} for t, src in rows]}

    def document(self, pack_name: str, title: str) -> dict | None:
        """Rebuild a whole document's text from its chunks (fast: via the title index)."""
        with self.lock:
            pack = self.pack(pack_name)
            if pack is None:
                return None
            row = pack.conn.execute("SELECT id, source FROM docs WHERE title = ? LIMIT 1", (title,)).fetchone() \
                if pack.n_chunks < 200_000 else None
            phrase = " ".join(retrieve._WORD.findall(title.lower()))
            sections = []
            doc_id = row[0] if row else None
            source = row[1] if row else None
            if phrase:
                q = "title : " + " ".join('"' + w.replace('"', "") + '"' for w in phrase.split())
                for sec, body, did, src in pack.conn.execute(
                        "SELECT c.section, c.body, c.doc_id, d.source FROM chunks c JOIN docs d ON d.id = c.doc_id "
                        "WHERE chunks MATCH ? AND c.title = ? ORDER BY c.rowid", (q, title)):
                    if doc_id is None:
                        doc_id, source = did, src
                    if did == doc_id:
                        sections.append((sec, body))
            if not sections:
                return None
            siblings = []
            if "/" in title and ("book" in pack.name or pack.n_chunks < 200_000):
                book = title.split("/")[0]
                siblings = [t for (t,) in pack.conn.execute(
                    "SELECT title FROM docs WHERE title = ? OR title LIKE ? ORDER BY id LIMIT 300",
                    (book, book.replace("%", "") + "/%"))]
            return {"title": title, "sections": sections, "source": source, "siblings": siblings,
                    "view": self.zims.view_url(pack_name, pack.meta, source)}

    _retired: list = []

    def refresh(self, force: bool = False) -> None:
        """Pick up packs that were added, rebuilt or deleted since the last look."""
        files = sorted(p for p in Path(self.packs_dir).glob("*.kbpack") if p.stem not in self.hold)
        current = {p: p.stat().st_mtime for p in files}
        if current == self._seen and not force:
            return
        with self.lock:
            # Reopen only what changed: the web pack changes with every question that uses the web,
            # and reopening every pack (Wikipedia included) each time would throw away their caches.
            # A question may still be reading a replaced pack: close it a little later, not now. Packs
            # being rebuilt or deleted (held) close at once, because Windows can't replace an open file.
            old = {p.path: p for p in self.packs}
            packs, retire = [], []
            for f in files:
                p = old.pop(f, None)
                if p is not None and self._seen.get(f) == current[f]:
                    packs.append(p)
                    continue
                if p is not None:
                    retire.append(p)
                packs.append(retrieve.Pack(f))
            for p in old.values():
                (p.close() if p.path.stem in self.hold or p.name in self.hold else retire.append(p))
            self.packs = packs
            self._seen = current
        if retire:
            self._retired.extend(retire)
            def close_later(retire=retire):
                for p in retire:
                    p.close()
                    if p in self._retired:
                        self._retired.remove(p)
            timer = threading.Timer(120, close_later)
            timer.daemon = True
            timer.start()

    def close(self) -> None:
        """Close every pack file now, retired ones included (shutdown, tests)."""
        with self.lock:
            for p in [*self.packs, *self._retired]:
                p.close()
            self._retired.clear()

    def _release(self, pack: str) -> None:
        """Close a pack's file so it can be rebuilt or deleted (Windows locks open files)."""
        self.hold.add(pack)
        self.refresh(force=True)

    def _built(self, pack: str | None) -> None:
        self.hold.discard(pack)
        self.refresh(force=True)

    def installed(self) -> list[dict]:
        out = []
        for p in self.packs:
            m = p.meta
            src = m.get("source", "") if m.get("source", "").endswith(".zim") else m.get("version", "")
            out.append({"name": p.name, "file": p.path.name, "title": m.get("title", p.name),
                        "docs": int(m.get("doc_count") or 0), "size": library._human(p.path.stat().st_size),
                        "built_at": m.get("built_at", ""), "source_file": src})
        return out

    def setup_state(self, local: bool) -> dict:
        installed = ollama_api.models(self.url)
        names = {m["name"] for m in installed or []}
        rec = [{**r, "installed": r["name"] in names or f"{r['name']}:latest" in names}
               for r in ollama_api.RECOMMENDED]
        busy = {j["id"] for j in self.builder.status()["queue"]}
        cur = self.builder.status()["current"]
        if cur:
            busy.add(cur["id"])
        return {"local": local, "phone": settings.phone_enabled(), "port": self.port,
                "addresses": [f"http://{a}:{self.port}/" for a in lan_addresses()] if self.host != "127.0.0.1" else [],
                "local_only": self.host == "127.0.0.1",
                "tailscale": tailscale.status(), "devices": settings.devices(),
                "password_set": bool(settings.load().get("phone_password")),
                "ollama": installed is not None, "models": installed or [], "recommended": rec,
                "downloading": sorted(b[5:] for b in busy if b.startswith("pull:")),
                "data_root": str(settings.DATA_ROOT),
                "windows": os.name == "nt",
                "portable": (settings.runtime_dir() / "python" / "python.exe").exists()
                            and (settings.runtime_dir() / "ollama" / "ollama.exe").exists(),
                "preparing": "portable:setup" in busy,
                "drive_models": ollama_api.drive_models(settings.DATA_ROOT / "models") if local else [],
                "drive_models_gb": round(ollama_api.folder_gb(settings.DATA_ROOT / "models" / "blobs"), 1) if local else 0}

    def setup_action(self, req: dict, local: bool) -> tuple[dict, int]:
        action = req.get("action")
        if action in ("pair", "remove_device") and not local:
            return {"error": "Connect phones from the PC running Frank."}, 403
        if action == "pair":
            code = settings.new_pairing_code()
            ts = tailscale.status() or {}
            urls = []
            if ts.get("ip"):  # before the name: it works whatever the phone uses to look names up
                urls.append({"url": f"http://{ts['ip']}:{self.port}/pair?c={code}", "how": "Tailscale (anywhere)"})
            if ts.get("dns") and ts.get("magicdns"):
                urls.append({"url": f"http://{ts['dns']}:{self.port}/pair?c={code}", "how": "Tailscale (anywhere)"})
            for a in lan_addresses():
                if not a.startswith("100."):
                    urls.append({"url": f"http://{a}:{self.port}/pair?c={code}", "how": "Same Wi-Fi only"})
            return {"code": code, "urls": urls, "minutes": settings.PAIRING_MINUTES}, 200
        if action == "remove_device":
            return {"ok": settings.remove_device(str(req.get("id", "")))}, 200
        if action in ("set_password", "disable_phone"):
            if not local:
                return {"error": "Phone access can only be changed on the PC running Frank."}, 403
            if action == "disable_phone":
                settings.set_password(None)
                settings.clear_devices()
                return {"ok": True}, 200
            pw = str(req.get("password", ""))
            if len(pw) < 6:
                return {"error": "Use at least 6 characters."}, 400
            settings.set_password(pw)
            return {"ok": True}, 200
        if action == "prepare_portable":
            if not local:
                return {"error": "Run this on the PC itself."}, 403
            if os.name != "nt":
                return {"error": "The portable setup is for Windows."}, 400
            return {"queued": self.builder.enqueue_portable()}, 200
        if action == "pack_on":
            data = settings.load()
            off = set(data.get("packs_off", []))
            names = req.get("names") if isinstance(req.get("names"), list) else [req.get("name")]
            for n in names:
                if req.get("on"):
                    off.discard(str(n))
                else:
                    off.add(str(n))
            data["packs_off"] = sorted(off)
            settings.save(data)
            self._about_cache = (0.0, None, "")
            return {"ok": True}, 200
        if action == "set_deep_model":
            if not local:
                return {"error": "Chosen on the PC; this device keeps its own choice."}, 403
            name = str(req.get("model", "")).strip()
            if name and not re.fullmatch(r"[\w.\-/:]{1,100}", name):
                return {"error": "That doesn't look like a model name."}, 400
            settings.update(deep_model=name or None)
            return {"ok": True, "model": name}, 200
        if action == "set_model":
            if not local:
                return {"error": "Frank's main model is chosen on the PC; this device keeps its own choice."}, 403
            name = str(req.get("model", "")).strip()
            if not re.fullmatch(r"[\w.\-/:]{1,100}", name):
                return {"error": "That doesn't look like a model name."}, 400
            settings.update(model=name)
            self.use_model(name)
            return {"ok": True, "model": name}, 200
        if action == "test_models":
            names = [str(n) for n in req.get("models") or []][:3]
            missing = [n for n in names if n not in self.models()]
            if missing or not names:
                return {"error": f"{missing[0]} isn't installed." if missing else "Which model?"}, 400
            return {"queued": self.start_model_test(names)}, 200
        if action == "pull_model":
            name = str(req.get("model", "")).strip()
            if not re.fullmatch(r"[\w.\-/:]{1,160}", name):
                return {"error": "That doesn't look like a model name."}, 400
            return {"queued": self.builder.enqueue_pull(name, self.url)}, 200
        if action == "delete_model":
            try:
                ollama_api.delete(str(req.get("model", "")), self.url)
            except RuntimeError as e:
                return {"error": str(e)}, 500
            return {"ok": True}, 200
        return {"error": "unknown action"}, 400

    def library_summary(self) -> str:
        """Plain-text inventory of the library, to paste when asking which packs are worth keeping."""
        logs = Path(self.packs_dir) / ".logs"
        names = {p.name for p in self.packs}
        lines = [f"Frank library · version {updater.current_version().get('sha', '?')} · folder {settings.DATA_ROOT}"]
        try:
            free = shutil.disk_usage(self.packs_dir).free / 1e9
            lines.append(f"Free disk space: {free:.0f} GB")
        except OSError:
            pass
        lines.append(f"\nPACKS ({len(self.packs)}):")
        for p in sorted(self.packs, key=lambda x: -x.path.stat().st_size):
            m = p.meta
            zim_file = self.zims.zim_of(m)
            flags = []
            if p.name.endswith("-starter"):
                flags.append("sample pack")
            if p.name == "frank-help":
                flags.append("built in, keep")
            if p.name == "simplewiki" and names & {"enwiki", "enwikipedia-zim"}:
                flags.append("overlaps with full English Wikipedia")
            if zim_file and not self.zims.find_file(zim_file):
                flags.append("its .zim is gone (no pictures/Open page)")
            stats = ""
            log = logs / f"{p.name}.log"
            if log.exists():
                text = log.read_text(encoding="utf-8", errors="replace")
                found = [l.strip() for l in text.splitlines() if l.strip().startswith(("indexed:", "note:"))]
                stats = " | ".join(found[-6:])
            src = next((x for x in (m.get("source", ""), m.get("version", "")) if x.endswith((".zim", ".bz2"))),
                       "your own files" if p.name != "frank-help"
                       and not zim_file else "")
            src_size = ""
            if zim_file and self.zims.find_file(zim_file):
                src_size = f", .zim {library._human(self.zims.find_file(zim_file).stat().st_size)}"
            lines.append(f"- {router.friendly_title(p)} [{p.name}]: {int(m.get('doc_count') or 0):,} pages, "
                         f"pack {library._human(p.path.stat().st_size)}{src_size}, built {m.get('built_at', '?')[:10]}"
                         + (f", from {src}. " if src else ". ") + f"{router.describe(p)}."
                         + (f" FLAGS: {'; '.join(flags)}." if flags else "") + (f"\n    build: {stats}" if stats else ""))
        state = self.library_state()
        waiting = [s for s in state["sources"] if not s["built"]]
        if waiting:
            lines.append(f"\nDOWNLOADS NOT BUILT YET ({len(waiting)}):")
            lines += [f"- {s['label']} ({s['size']}) -> pack {s['pack']}" for s in waiting]
        last = evaluate.latest()
        if last:
            used: dict[str, int] = {}
            for r in last["results"]:
                for name in r.get("used") or []:
                    used[name] = used.get(name, 0) + 1
            lines.append(f"\nLAST QUALITY TEST {last['time'][:10]}: {last['summary']['passed']}/{last['summary']['tests']} passed. "
                         "Packs that supplied answers: " + (", ".join(f"{k} ({v})" for k, v in sorted(used.items(), key=lambda x: -x[1])) or "not recorded"))
        return "\n".join(lines)

    def library_state(self) -> dict:
        self.refresh()
        installed = self.installed()
        return {"roots": [str(r) for r in library.library_roots(self.packs_dir)],
                "documents": str(library.source_roots()[0]),
                "packs_dir": str(self.packs_dir), "libzim": library.libzim_installed(), "ocr": ocr.available(),
                "sources": library.discover(self.packs_dir, installed), "packs": installed,
                "busy": sorted(self.builder.busy_packs()), "jobs": self.builder.status(),
                "meaning": self.meaning_state()}

    UPLOAD_FOLDER = "Your documents"
    MAX_UPLOAD = 300 * 1024 * 1024

    def add_document(self, name: str, stream, length: int) -> dict:
        """Save a dropped document into packs-src/Your documents and (re)build that pack."""
        ext = Path(name or "").suffix.lower()
        if ext not in packs_mod.TEXT_EXT:
            raise ValueError("Frank can add PDF, Markdown, text and HTML files (.pdf .md .txt .html).")
        if length <= 0:
            raise ValueError("That file is empty.")
        if length > self.MAX_UPLOAD:
            raise ValueError("That file is over 300 MB. Copy it into a packs-src folder instead.")
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", Path(name).stem).strip(" .")[:120] or "document"
        folder = library.upload_folder()
        folder.mkdir(parents=True, exist_ok=True)
        manifest = folder / "pack.json"
        if not manifest.exists():
            manifest.write_text(json.dumps({
                "name": "your-documents", "title": "Your documents",
                "description": "Documents you added to Frank yourself (dropped into the chat): your own trusted references"},
                indent=1), encoding="utf-8")
        dest, n = folder / f"{stem}{ext}", 2
        while dest.exists():
            dest, n = folder / f"{stem} ({n}){ext}", n + 1
        part = dest.with_name(dest.name + ".part")
        left = length
        try:
            with open(part, "wb") as f:
                while left > 0:
                    chunk = stream.read(min(left, 1 << 20))
                    if not chunk:
                        raise ValueError("The upload was cut off. Try again.")
                    f.write(chunk)
                    left -= len(chunk)
            same = next((f for f in folder.iterdir() if f != part and f.is_file()
                         and f.stat().st_size == length and filecmp.cmp(f, part, shallow=False)), None)
            if same is None:
                part.replace(dest)
        finally:
            part.unlink(missing_ok=True)
        # The same file again: no second copy, but build the pack again, in case it couldn't be read before.
        return {"ok": True, "file": (same or dest).name, "folder": folder.name, "queued": self._build_documents(folder),
                "already": same is not None, "scanned": ext == ".pdf" and not ocr.available()}

    def unfinished_documents(self) -> bool:
        """Build the added documents again if Frank was closed before their pack was done. Pages already
        read from a scan are kept, so it carries on."""
        folder = library.upload_folder()
        files = [f for f in folder.glob("*") if f.suffix.lower() in packs_mod.TEXT_EXT] if folder.is_dir() else []
        if not files:
            return False
        pack = self.pack("your-documents")
        if pack is not None and pack.path.stat().st_mtime >= max(f.stat().st_mtime for f in files):
            return False
        return self._build_documents(folder)

    def _build_documents(self, folder: Path) -> bool:
        src = next((x for x in self.library_state()["sources"] if x["kind"] == "folder"
                    and Path(x["path"]) == folder), None)
        queued = False
        if src:
            queued = self.builder.enqueue(src, overwrite=src["built"])
            cur = self.builder.current
            if not queued and cur and cur.get("id") == src["id"]:
                # Building right now, maybe without this file: build again once it's done.
                def again(src=src):
                    while self.builder.current and self.builder.current.get("id") == src["id"]:
                        time.sleep(3)
                    self.builder.enqueue(src, overwrite=True)
                threading.Thread(target=again, daemon=True, name="frank-upload-rebuild").start()
                queued = True
        return queued

    def library_action(self, req: dict) -> tuple[dict, int]:
        action, target = req.get("action"), req.get("id") or req.get("name") or ""
        state = self.library_state()
        sources = {s["id"]: s for s in state["sources"]}
        if action in ("build", "rebuild"):
            src = sources.get(target)
            if not src:
                return {"error": "unknown source"}, 404
            if src["kind"] == "zim" and not state["libzim"]:
                return {"error": "The ZIM reader isn't installed yet. Click 'Install ZIM reader' first."}, 409
            queued = self.builder.enqueue(src, overwrite=action == "rebuild" or src["built"])
            return {"queued": queued}, 200
        if action == "build_all":
            n = 0
            for src in state["sources"]:
                if src["built"] or (src["kind"] == "zim" and not state["libzim"]):
                    continue
                n += self.builder.enqueue(src)
            return {"queued": n}, 200
        if action == "cancel":
            self.builder.cancel(target or None)
            return {"ok": True}, 200
        if action == "install_libzim":
            return {"queued": self.builder.enqueue_install_libzim()}, 200
        if action == "delete_pack":
            if target in self.builder.busy_packs():
                return {"error": "That pack is being built. Cancel the build first."}, 409
            pack = next((p for p in self.packs if p.name == target), None)
            if not pack:
                return {"error": "unknown pack"}, 404
            path = pack.path
            self._release(target)
            try:
                path.unlink()
            except OSError as e:
                return {"error": f"Couldn't delete: {e}"}, 500
            finally:
                self.hold.discard(target)
                self.refresh(force=True)
            return {"ok": True}, 200
        if action == "delete_download":
            src = sources.get(target)
            if not src or src["kind"] not in ("zim", "wiki"):
                return {"error": "unknown download"}, 404
            if src["pack"] in self.builder.busy_packs():
                return {"error": "That file is being built. Cancel the build first."}, 409
            app_zims = getattr(self, "zims", None)
            if app_zims:
                app_zims.close_file(Path(src["path"]).name)
            try:
                Path(src["path"]).unlink()
            except OSError as e:
                return {"error": f"Couldn't delete: {e}"}, 500
            return {"ok": True}, 200
        return {"error": "unknown action"}, 400

    def packs_off(self) -> set[str]:
        return set(settings.load().get("packs_off", []))

    def select(self, names: list[str] | None):
        if not names:  # everything switched on in Browse (shared by the PC, phones and tests)
            off = self.packs_off()
            return [p for p in self.packs if p.name not in off] or self.packs
        wanted = set(names)
        return [p for p in self.packs if p.name in wanted]

    def search(self, question: str, names: list[str] | None, k: int = 6, packs=None,
               boost: dict[str, float] | None = None, extra_terms: list[str] | None = None,
               search_mode: str = "smart", rerank_text: str | None = None) -> list[Hit]:
        with self.lock:  # only to pick the packs: searching itself runs unlocked, side by side
            chosen = packs if packs is not None else self.select(names)
        if packs is None and search_mode in ("fast", "automatic"):
            chosen = router.fast_select(question, chosen)
        return retrieve.search(chosen, question, k=k, embedder=self.embedder, boost=boost,
                               extra_terms=extra_terms, mode=search_mode, rerank_text=rerank_text)

    PICK_BOOST = 1.35  # how strongly the model's picks are preferred

    def followup(self, question: str, history: list[dict] | None, force: bool | None = None) -> str:
        """The earlier question a follow-up continues ("" if it's a fresh question)."""
        if not history:
            return ""
        return router.followup_context(question, history, related=self.embedder.related, force=force)

    def own_hits(self, question: str, names: list[str] | None = None, earlier: str = "") -> tuple[list[Hit], bool]:
        """(passages from the user's own packs that match the question, is one of their personal packs a sure
        match). Cheap: small packs."""
        own = [p for p in self.select(names) if p.name in route.OWN_PACKS]
        if not own:
            return [], False
        text = f"{earlier} {question}" if earlier else question
        found = self.search(question, None, k=8, packs=own, extra_terms=[earlier] if earlier else None,
                            rerank_text=text)
        if not found:
            return [], False
        sims = self.embedder.similarities(
            text, [f"{h.title}. {h.section}. {h.body}" if h.section else f"{h.title}. {h.body}" for h in found],
            keys=[(next(p.path.name for p in own if p.name == h.pack), h.rowid) for h in found])
        if sims is None:  # no search model: only a passage with nearly all the question's words
            words = retrieve.keywords(question)
            sims = [0.9 if len(words) >= 2 and sum(w[:5] in f"{h.title} {h.section} {h.body}".lower() for w in words)
                    >= 0.8 * len(words) else 0.0 for h in found]
        kept = {id(h) for h in no_copies(own, found)}
        found, sims = zip(*[(h, s) for h, s in zip(found, sims) if id(h) in kept]) if kept else ((), ())
        best = {}
        for h, s in zip(found, sims):
            best[h.pack] = max(best.get(h.pack, 0.0), s)
        # Once a pack matches, its next passages come along: the answer is often in the second or third.
        sure = any(best.get(p, 0.0) >= route.OWN_PACKS[p] for p in route.PERSONAL)
        least = {p: route.MAYBE if p in route.PERSONAL else at for p, at in route.OWN_PACKS.items()}
        kept = [(s, h) for h, s in zip(found, sims) if best[h.pack] >= least[h.pack] and s >= best[h.pack] - 0.12]
        out = [h for s, h in sorted(kept, key=lambda x: -x[0])][:4 if sure else 3]
        if out and route.asks_address(question):
            mine = [p for p in own if p.name in route.PERSONAL and any(h.pack == p.name for h in out)]
            listed = self.search(route.ADDRESSES, None, k=1, packs=mine) if mine else []
            out += [h for h in listed if (h.pack, h.rowid) not in {(o.pack, o.rowid) for o in out}]
        return out, sure

    def home_card(self, names: list[str] | None = None) -> str:
        """The short card about the user's homelab, made again whenever the pack changes."""
        pack = next((p for p in self.select(names) if p.name == focus.HOME), None)
        if not pack:
            return ""
        try:
            stamp = pack.path.stat().st_mtime
            if self._seen.get(pack.path) != stamp:  # rebuilt from outside Frank
                self.refresh()
                pack = next((p for p in self.select(names) if p.name == focus.HOME), None)
            if pack and self._card[0] != stamp:
                self._card = (stamp, focus.read_card(pack))
        except (OSError, sqlite3.Error):  # being rebuilt right now: the card from before is still right
            pass
        return self._card[1]

    @staticmethod
    def _chat_key(answer: str) -> str:
        return hashlib.sha1(" ".join(answer.split())[:400].encode("utf-8", "replace")).hexdigest()

    def held_focus(self, history: list[dict], packs: list) -> str:
        """The pack this chat is staying on. Known by the last answer, so every page and phone gets it without
        sending anything; after a restart of Frank, by what the user's last message named."""
        last = next((m["content"] for m in reversed(history) if m["role"] == "assistant"), "")
        if last and self._chat_key(last) in self._focus:
            name = self._focus[self._chat_key(last)]
        else:
            name = focus.named(next((m["content"] for m in reversed(history) if m["role"] == "user"), ""), packs)[0]
        return name if any(p.name == name for p in packs) else ""

    def hold_focus(self, answer: str, name: str) -> None:
        if answer.strip():
            self._focus[self._chat_key(answer)] = name
            while len(self._focus) > 200:
                self._focus.pop(next(iter(self._focus)))

    def focus_hits(self, name: str, outright: bool, question: str, earlier: str, others: list[Hit]) -> list[Hit] | None:
        """What to answer from while the chat stays on one pack: its passages, then others only if they are very close
        to the question. None: the subject has changed."""
        pack = next((p for p in self.packs if p.name == name), None)
        if not pack:
            return None
        inside = self.search(question, None, k=4, packs=[pack])
        if earlier:  # with the earlier words as well, never only with them: they can drown "where is the off-site copy?"
            more = self.search(question, None, k=3, packs=[pack], extra_terms=[earlier], rerank_text=f"{earlier} {question}")
            inside = inside[:3] + [h for h in more if h.rowid not in {x.rowid for x in inside[:3]}][:2]
        others = no_copies(self.packs, [h for h in others if h.pack != name])
        sims = self.embedder.similarities(
            question, [f"{h.title}. {h.section}. {h.body}" if h.section else f"{h.title}. {h.body}" for h in inside + others],
            keys=[(h.pack, h.rowid) for h in inside + others]) if inside or others else []
        if sims is None:  # no search model: only what the user says outright, or a clear follow-up
            return inside if outright or earlier else None
        near, far = sims[:len(inside)], sims[len(inside):]
        if not outright and focus.moved_on(max(near, default=0.0), max(far, default=0.0)):
            return None
        front = focus.glance(pack) if name == focus.HOME else None  # what it is, whatever the search made of the words
        if front and front.rowid not in {h.rowid for h in inside}:
            inside = inside + [front]
        return inside + [h for h, s in zip(others, far) if s >= focus.ALSO][:2]

    def notes_suffice(self, question: str, hits: list[Hit]) -> bool:
        """Can the user's notes stand in for the library? Only for a plain look-up whose every word is in them:
        "My dryer has no heat, what should I check first?" matched a home server's "First checks"."""
        used = {h.pack for h in hits} & set(route.PERSONAL)
        mine = [p for p in self.packs if p.name in used]
        words = [w for w in retrieve.keywords(question) if "'" not in w and "\u2019" not in w]
        return route.looks_up(question) and all(any(p.doc_freq(w) for p in mine) for w in words)

    def routed_search(self, question: str, names: list[str] | None, model: str, auto: bool,
                      history: list[dict] | None = None, k: int = 6,
                      expand: bool | None = None, search_mode: str = "smart",
                      earlier: str | None = None) -> tuple[list[Hit], dict]:
        """Search every enabled pack, preferring the ones the model picks.

        Picks are a preference, not a filter: a wrong pick (a generator question
        sent to car Q&A) must never hide the pack that has the answer (Wikipedia's
        carbon monoxide article). Questions about Frank itself search only its
        built-in help and are answered from its self-knowledge."""
        enabled = self.select(names)
        info = {"auto": auto, "packs": [], "fallback": False, "self": False,
                "search_mode": search_mode}
        help_pack = next((p for p in enabled if p.name == "frank-help"), None) or self.pack("frank-help")
        if router.is_self_question(question):
            info.update(self=True, packs=["frank-help"])
            hits = self.search(question, None, k=k, packs=[help_pack],
                               search_mode=search_mode) if help_pack else []
            return hits, info
        boost = {}
        if expand is None:
            expand = bool(settings.load().get("query_expansion"))
        t0 = time.monotonic()
        chosen, terms = (router.plan(question, enabled, model, self.url, history, pick=auto, expand=expand)
                         if enabled else (None, []))
        if auto or expand:
            info.setdefault("timings", {})["route"] = round((time.monotonic() - t0) * 1000)
        civilian_terms = router.civilian_preparedness_terms(question)
        if earlier is None:
            earlier = self.followup(question, history)
        terms = list(dict.fromkeys([*civilian_terms, *terms, *([earlier] if earlier else [])]))
        info["terms"] = terms
        if earlier:
            info["followup"] = earlier[-160:]
        if chosen and [p.name for p in chosen] == ["frank-help"]:
            # The help pack is reserved for deterministic self-question detection.
            # A model may select it for an unrelated query (for example, a safety
            # question mentioning Frank). Do not turn that routing mistake into
            # self-question mode or inject ABOUT YOU as if the user asked about Frank.
            chosen = None
        if chosen:
            info["packs"] = [p.name for p in chosen]
            boost = {p.name: self.PICK_BOOST for p in chosen}
        # Frank's own manual is excluded from ordinary questions; deterministic self-question detection handles it above.
        searched = [p for p in enabled if p.name != "frank-help" or p.name in boost]
        if not auto and search_mode in ("fast", "automatic"):
            searched = router.fast_select(question, searched or enabled)
        t0 = time.monotonic()
        hits = self.search(question, None, k=k, packs=searched or enabled, boost=boost,
                           extra_terms=terms, search_mode=search_mode,
                           rerank_text=f"{earlier} {question}" if earlier else None)
        info.setdefault("timings", {})["search"] = round((time.monotonic() - t0) * 1000)
        if retrieve.last_meaning:
            info["meaning"] = retrieve.last_meaning
        if civilian_terms:
            # Guarantee a small number of directly relevant civilian emergency
            # references when military survival manuals dominate broad occupation
            # queries. The general cross-pack results remain in the answer too.
            core = next((p for p in searched if p.name == "emergency-core"), None)
            if core is not None:
                focused = self.search(question, None, k=2, packs=[core],
                                      extra_terms=civilian_terms, search_mode=search_mode)
                seen = set()
                merged = []
                for hit in [*focused, *hits]:
                    key = (hit.pack, hit.title, hit.section, hit.source)
                    if key not in seen:
                        seen.add(key)
                        merged.append(hit)
                hits = merged[:k]
        info["used"] = list(dict.fromkeys(h.pack for h in hits))
        return hits, info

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


def known_host(hostname: str, extra=()) -> bool:
    """Addresses Frank is reached by: this PC (localhost, its name, an IP address), the home network
    and Tailscale. Anything else is a website name pointed at this PC (DNS rebinding) and is refused."""
    h = (hostname or "").strip().lower().strip("[]").rstrip(".")
    if not h or "." not in h or h in {x.lower() for x in extra}:
        return True
    if re.fullmatch(r"[0-9.]+|[0-9a-f:]+", h):
        return True  # an IP address
    return h.endswith((".ts.net", ".local", ".lan", ".home", ".home.arpa", ".internal"))


def same_site(host: str, origin: str | None, fetch_site: str | None) -> bool:
    """A request that changes something must come from Frank's own page, not from another website
    open in the same browser (which can send requests to localhost too)."""
    if (fetch_site or "").lower() == "cross-site":
        return False
    if origin is None:
        return True  # not sent by a browser (scripts, curl), or an older browser on Frank's own page
    if origin == "null":
        return False
    return urlparse(origin).netloc.lower() == (host or "").lower()


def _authorized(header: str | None, password: str) -> bool:
    """HTTP Basic auth: any username, the password must match."""
    if not header or not header.startswith("Basic "):
        return False
    try:
        _, _, given = base64.b64decode(header[6:]).decode("utf-8", "replace").partition(":")
    except ValueError:
        return False
    return hmac.compare_digest(given.encode(), password.encode())


def lan_addresses() -> list[str]:
    """This PC's addresses that other devices can reach (Wi-Fi/Ethernet, Tailscale)."""
    found = []
    try:  # the address used for the default route (no packet is actually sent)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if not a.startswith(("127.", "169.254."))]


PHONE_OFF_PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>Frank</title><body style="font:16px system-ui;max-width:420px;margin:15vh auto;padding:0 16px">
<h2>Phone access is off</h2><p>On the PC running Frank, open <b>⚙ Setup</b> and turn on
<b>Phone access</b> by choosing a password. Then reload this page.</p></body>""".encode()


def _is_local(addr: str) -> bool:
    return addr in ("::1", "localhost") or addr.startswith(("127.", "::ffff:127."))


def _auto_capture_memory(app: App, user_text: str):
    """Capture explicit durable user statements without another model inference."""
    try:
        if not settings.load().get("memory_auto_capture", False):
            return
        saved = memory_mod.capture_from_message(app.memory, user_text)
        if saved:
            print(f"Frank saved {len(saved)} memory item(s) you asked it to remember.")
    except Exception as exc:
        # Memory capture must never interfere with the user's answer or server.
        print(f"Frank automatic memory capture skipped: {type(exc).__name__}: {exc}")


def make_handler(app: App, password: str | None = None):
    class Handler(BaseHTTPRequestHandler):
        def _local(self) -> bool:
            return _is_local(self.client_address[0])

        def _cookie(self, name: str) -> str | None:
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == name:
                    return v
            return None

        def _pair(self, code: str):
            """The QR code's link: swap the one-time code for this device's own key (a cookie)."""
            token = settings.redeem_pairing(code, _device_name(self.headers.get("User-Agent", "")))
            if not token:
                body = ("<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'>"
                        "<body style='font:16px system-ui;max-width:420px;margin:15vh auto;padding:0 16px'>"
                        "<h2>This code has expired</h2><p>On the PC, open ⚙ Setup → Connect a phone again "
                        "and scan the new code.</p>").encode()
                return self._send(body, "text/html; charset=utf-8", 410)
            self.send_response(302)
            self.send_header("Set-Cookie", f"{COOKIE}={token}; Max-Age=63072000; Path=/; HttpOnly; SameSite=Lax")
            self.send_header("Location", "/?paired=1")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _refuse(self, why: str) -> bool:
            body = why.encode()
            self.send_response(403)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return False

        def _check_auth(self) -> bool:
            """The PC itself never needs a password. Other devices need phone access
            turned on (a password set in Setup) and must give that password."""
            host = self.headers.get("Host") or ""
            if not known_host(host.rsplit(":", 1)[0] if not host.endswith("]") else host,
                              settings.load().get("allowed_hosts") or ()):
                return self._refuse("Frank only answers at this PC's own addresses.")
            if self._local():
                return True
            if settings.check_device(self._cookie(COOKIE) or self._cookie(LEGACY_COOKIE)):
                return True
            if not (password or settings.phone_enabled()):
                self.send_response(403)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(PHONE_OFF_PAGE)))
                self.end_headers()
                self.wfile.write(PHONE_OFF_PAGE)
                return False
            header = self.headers.get("Authorization")
            if (password and _authorized(header, password)) or settings.check_header(header):
                return True
            body = b"Password required"
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Frank", charset="UTF-8"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return False

        def _send(self, data: bytes, ctype: str, status: int = 200, cache: bool = False):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            if cache:
                self.send_header("Cache-Control", "private, max-age=86400")
            self.end_headers()
            self.wfile.write(data)

        def _zim(self, rest: str, query: str = ""):
            pack_name, _, path = rest.partition("/")
            pack = app.pack(pack_name)
            zim_file = pack and app.zims.zim_of(pack.meta)
            final = app.zims.target(zim_file, path, query) if zim_file else None
            if final is not None and final != path and final != f"{path}?{query}":
                # Home page or redirect: send the browser to the real path, so the
                # page's relative links (pictures, styles) resolve from there.
                self.send_response(302)
                self.send_header("Location", f"/zim/{quote(pack_name)}/{quote(final)}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            got = app.zims.get(zim_file, path, query) if zim_file else None
            if got is None:
                msg = (f"<p style='font:16px system-ui;margin:2em'>This page isn't available. "
                       f"{'The ZIM file ' + htmllib.escape(zim_file) + ' is no longer in the library folders, so pictures and full pages can not be shown.' if zim_file and not app.zims.find_file(zim_file) else 'It may not exist in this ZIM.'}</p>")
                return self._send(msg.encode(), "text/html; charset=utf-8", 404)
            data, mime = got
            self._send(data, mime or "application/octet-stream", cache=not mime.startswith("text/html"))

        def _read(self, pack_name: str, title: str):
            doc = app.document(pack_name, title)
            if doc is None:
                return self._send(b"<p style='font:16px system-ui;margin:2em'>Not found.</p>", "text/html; charset=utf-8", 404)
            e = htmllib.escape
            parts = [f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                     f"<title>{e(title)}</title><style>{READER_CSS}</style><h1>{e(title)}</h1>"
                     f"<div class=meta>{e(pack_name)}"
                     + (f" · <a href='{e(doc['view'])}'>Open with pictures</a>" if doc["view"] else "")
                     + (f" · <a href='{e(doc['source'])}' target=_blank rel=noopener>Online</a>"
                        if (doc["source"] or "").startswith("http") else "") + "</div>"]
            last = None
            for sec, body in doc["sections"]:
                if sec and sec != last:
                    parts.append(f"<h2>{e(sec)}</h2>")
                    last = sec
                for para in body.split("\n\n"):
                    if para.startswith("```"):
                        parts.append(f"<pre>{e(para.strip('`').strip())}</pre>")
                    else:
                        parts.append("<p>" + e(para).replace("\n", "<br>") + "</p>")
            if len(doc["siblings"]) > 1:
                items = []
                for t in doc["siblings"]:
                    if t == title:
                        items.append("<li><b>" + e(t) + "</b></li>")
                    else:
                        href = "/read?pack=" + quote(pack_name) + "&title=" + quote(t)
                        items.append("<li><a href='" + e(href) + "'>" + e(t) + "</a></li>")
                parts.append("<h2>Other pages in this book</h2><ul class=chapters>" + "".join(items) + "</ul>")
            self._send("".join(parts).encode(), "text/html; charset=utf-8")

        def log_message(self, fmt, *args):  # keep the console quiet
            pass

        def _json(self, obj, status=200):
            data = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _upload(self):
            """A document dropped on the chat (raw file body, its name in ?name=)."""
            if self.headers.get("X-Frank-Upload") != "1":
                return self._json({"error": "bad request"}, 400)
            name = (parse_qs(urlparse(self.path).query).get("name") or [""])[0]
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body, status = app.add_document(name, self.rfile, length), 200
            except ValueError as e:
                body, status = {"error": str(e)}, 400
            return self._json(body, status)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/pair":  # before the auth check: the code IS the authentication
                return self._pair((parse_qs(u.query).get("c") or [""])[0])
            if not self._check_auth():
                return
            qs = parse_qs(u.query)
            if u.path in ("/", "/page", "/phone"):
                phone = u.path == "/phone" or (u.path == "/" and not self._local())
                data = (PHONE_FILE if phone else UI_FILE).read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif u.path == "/api/packs":
                app.refresh()
                out = []
                for p in app.packs:
                    zim_file = app.zims.zim_of(p.meta)
                    has_zim = bool(zim_file and app.zims.find_file(zim_file))
                    out.append({"name": p.name, "title": router.friendly_title(p),
                                "docs": int(p.meta.get("doc_count") or 0), "weight": p.weight,
                                "size": library._human(p.path.stat().st_size),
                                "home": f"/zim/{quote(p.name)}/" if has_zim else None,
                                "on": p.name not in app.packs_off(),
                                "sample": p.name.endswith("-starter")})
                self._json(out)
            elif u.path == "/api/titles":
                self._json(app.titles((qs.get("pack") or [""])[0], (qs.get("q") or [""])[0],
                                      int((qs.get("offset") or ["0"])[0] or 0)))
            elif u.path == "/api/models":
                app.embedder._down_until = 0  # re-check on page load
                smart = app.embedder.embed(["ping"], keys=[("ping", app.embedder.model)]) is not None
                installed = ollama_api.models(app.url)
                self._json({"default": app.model, "server": installed is not None,
                            "deep": app.deep_model() if installed else None,
                            "models": sorted(m["name"] for m in installed or []),
                            "smart": smart, "embed_model": app.embedder.model,
                            "loading": app.loading, "load_problem": app.load_problem})
            elif u.path == "/manifest.webmanifest" or u.path.startswith("/static/"):
                name = "manifest.webmanifest" if u.path == "/manifest.webmanifest" else u.path[8:]
                f = (STATIC_DIR / name).resolve()
                if f.parent != STATIC_DIR.resolve() or not f.is_file():
                    return self._json({"error": "not found"}, 404)
                self._send(f.read_bytes(), STATIC_TYPES.get(f.suffix, "application/octet-stream"), cache=True)
            elif u.path.startswith("/zim/"):
                self._zim(unquote(u.path[5:]), u.query)
            elif u.path == "/read":
                self._read((qs.get("pack") or [""])[0], (qs.get("title") or [""])[0])
            elif u.path == "/api/health":
                self._json({"checks": app.health(), "version": updater.current_version(),
                            "backups": len(updater.backups()), "update": app.update_info,
                            "local": self._local()})
            elif u.path == "/api/eval":
                self._json(app.eval_state())
            elif u.path == "/api/library/summary":
                self._send(app.library_summary().encode(), "text/plain; charset=utf-8")
            elif u.path == "/api/library":
                self._json(app.library_state())
            elif u.path == "/api/jobs":  # cheap: what's building or downloading (the terminal polls it)
                self._json(app.builder.status())
            elif u.path == "/api/setup":
                self._json(app.setup_state(local=self._local()))
            elif u.path == "/api/autopilot":
                if not self._local():
                    return self._json({"error": "Autopilot is managed on the computer running Frank."}, 403)
                self._json(app.autopilot_state())
            elif u.path == "/api/research":
                if not self._local():
                    return self._json({"error": "Research can only be managed on the computer running Frank."}, 403)
                self._json(app.research_state())
            elif u.path == "/api/memory":
                if not self._local():
                    return self._json({"error": "Memory can only be viewed on the computer running Frank."}, 403)
                q = (qs.get("q") or [""])[0]
                try:
                    limit = int((qs.get("limit") or ["200"])[0])
                except ValueError:
                    limit = 200
                self._json({"items": app.memory.list(q, limit=limit), "count": app.memory.count(),
                            "auto_capture": settings.load().get("memory_auto_capture", False)})
            elif u.path == "/api/chats":
                if not self._local():
                    return self._json({"local": False, "chats": []})
                cid = (qs.get("id") or [""])[0]
                if cid:
                    chat = chats.get(cid)
                    return self._json(chat if chat else {"error": "That chat is gone."}, 200 if chat else 404)
                self._json({"local": True, "chats": chats.listing()})
            elif u.path == "/api/search":
                q = (qs.get("q") or [""])[0]
                names = [n for n in (qs.get("packs") or [""])[0].split(",") if n]
                search_mode = (qs.get("mode") or ["smart"])[0]
                self._json([_hit_json(h, app) for h in
                            app.search(q, names, k=10, search_mode=search_mode)])
            else:
                self._json({"error": "not found"}, 404)

        def _design(self, req: dict):
            """Ask the main model for a part's design (kb/parts.py) or about a weak spot (kb/improve.py). Nothing is written down here."""
            asked = [{"role": m["role"], "content": m["content"]} for m in req.get("messages") or []
                     if isinstance(m, dict) and m.get("role") in ("system", "user", "assistant")
                     and isinstance(m.get("content"), str)]
            if not asked:
                return self._json({"error": "bad request"}, 400)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def send(event: str, data):
                self.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
                self.wfile.flush()
            if req.get("trial") is not True:  # Frank's own overnight work isn't the user at the PC
                app.last_question_at = time.time()
            model = req.get("model") or app.model
            try:
                if app.make_room(model):
                    send("loading", {"model": model})
                for kind, piece in llm.chat_parts(asked, model, app.url, 0.2, think=req.get("think") is True):
                    send("think" if kind == "think" else "token", piece)
                send("done", {})
            except llm.LLMUnavailable as e:
                send("error", str(e))
            except (BrokenPipeError, ConnectionResetError):
                pass  # stopped

        def do_POST(self):
            if not self._check_auth():
                return
            path = urlparse(self.path).path
            if not same_site(self.headers.get("Host") or "", self.headers.get("Origin"),
                             self.headers.get("Sec-Fetch-Site")):
                return self._refuse("Requests from other websites are refused.")
            if path == "/api/upload":
                return self._upload()
            if path not in ("/api/ask", "/api/library", "/api/setup", "/api/health", "/api/eval", "/api/feedback",
                            "/api/memory", "/api/research", "/api/autopilot", "/api/chats", "/api/part", "/api/improve"):
                return self._json({"error": "not found"}, 404)
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            except (ValueError, json.JSONDecodeError):
                return self._json({"error": "bad request"}, 400)
            if path == "/api/library":
                body, status = app.library_action(req)
                return self._json(body, status)
            if path == "/api/setup":
                body, status = app.setup_action(req, local=self._local())
                return self._json(body, status)
            if path == "/api/autopilot":
                if not self._local():
                    return self._json({"error": "Autopilot is managed on the computer running Frank."}, 403)
                body, status = app.autopilot_action(req)
                return self._json(body, status)
            if path == "/api/research":
                if not self._local():
                    return self._json({"error": "Research can only be managed on the computer running Frank."}, 403)
                body, status = app.research_action(req)
                return self._json(body, status)
            if path == "/api/chats":
                # Chats hold personal questions: like Memory, only on the computer running Frank.
                if not self._local():
                    return self._json({"error": "Saved chats are kept on the computer running Frank."}, 403)
                action = str(req.get("action", ""))
                try:
                    if action == "save":
                        return self._json({"ok": True, **chats.save(req.get("chat"))})
                    if action == "end_private":
                        return self._json({"ok": app.end_private(again=req.get("again") is True)})
                    if action == "rename":
                        return self._json({"ok": chats.rename(str(req.get("id", "")), str(req.get("title", "")))})
                    if action == "delete":
                        return self._json({"ok": chats.delete(str(req.get("id", "")))})
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
                return self._json({"error": "unknown action"}, 400)
            if path == "/api/memory":
                # Memories can hold personal details; a paired phone (or anyone holding its
                # cookie) must not be able to read, rewrite, import or wipe them.
                if not self._local():
                    return self._json({"error": "Memory can only be changed on the computer running Frank."}, 403)
                action = str(req.get("action", ""))
                try:
                    if action == "set_auto_capture":
                        data = settings.load()
                        data["memory_auto_capture"] = bool(req.get("enabled"))
                        settings.save(data)
                        return self._json({"ok": True, "auto_capture": data["memory_auto_capture"]})
                    if action == "import":
                        items = req.get("items", req.get("memories"))
                        result = app.memory.import_items(items)
                        return self._json({"ok": True, **result})
                    if action == "add":
                        item = app.memory.add(req.get("content"), req.get("category", "general"),
                            req.get("scope", "global"), req.get("provenance", "user_stated"),
                            req.get("source", ""), req.get("confidence", 1.0), req.get("tags", []))
                        return self._json({"ok": True, "item": item})
                    if action == "update":
                        item = app.memory.update(int(req.get("id", 0)),
                            content=req.get("content"), category=req.get("category"),
                            scope=req.get("scope"), provenance=req.get("provenance"),
                            source=req.get("source"), confidence=req.get("confidence"), tags=req.get("tags"))
                        return self._json({"ok": bool(item), "item": item}, 200 if item else 404)
                    if action == "delete":
                        return self._json({"ok": app.memory.delete(int(req.get("id", 0)))})
                    return self._json({"error": "unknown memory action"}, 400)
                except (ValueError, TypeError) as e:
                    return self._json({"error": str(e)}, 400)
            if path == "/api/feedback":
                evaluate.record_feedback(str(req.get("question", ""))[:1000], str(req.get("answer", "")),
                                         "down" if req.get("rating") == "down" else "up",
                                         [str(x) for x in req.get("packs", [])][:20], str(req.get("note", ""))[:500])
                if req.get("rating") == "down" and settings.load().get("research_overnight"):
                    research.add(str(req.get("question", "")), "you marked an answer 👎")
                return self._json({"ok": True})
            if path == "/api/eval":
                act = req.get("action")
                if act == "run":
                    return self._json({"queued": app.start_eval(req.get("model"))})
                if act == "add":
                    q = str(req.get("q", "")).strip()
                    if len(q) < 5:
                        return self._json({"error": "Type a question."}, 400)
                    expect = [[w.strip() for w in g.split("/") if w.strip()]
                              for g in str(req.get("expect", "")).split(",") if g.strip()]
                    return self._json(evaluate.add_test(q, expect))
                if act == "remove":
                    return self._json({"ok": evaluate.remove_test(str(req.get("id", "")))})
                if act == "compare":
                    return self._json({"queued": app.start_compare(req.get("model"))})
                if act == "query_expansion":
                    data = settings.load()
                    data["query_expansion"] = bool(req.get("on"))
                    settings.save(data)
                    return self._json({"ok": True})
                if act == "auto_after_update":
                    data = settings.load()
                    data["auto_test_after_update"] = bool(req.get("on"))
                    settings.save(data)
                    return self._json({"ok": True})
                return self._json({"error": "unknown action"}, 400)
            if path == "/api/health":
                if req.get("action") == "explain":
                    check = next((c for c in app.health() if c["id"] == req.get("id")), None)
                    if not check:
                        return self._json({"error": "That problem is gone. Run the check again."}, 404)
                    return self._json({"text": app.explain(check, req.get("model") or app.model)})
                if req.get("action") in ("update", "undo_update", "start_ollama") and not self._local():
                    return self._json({"error": "Do this on the PC running Frank."}, 403)
                body, status = app.doctor_fix(req)
                return self._json(body, status)
            if path in ("/api/part", "/api/improve"):
                if not self._local():
                    return self._json({"error": "This is done on the computer running Frank."}, 403)
                return self._design(req)
            # A private chat (/private): the answer is made as usual and nothing about it is written down.
            private = req.get("private") is True
            # Frank testing an instruction on itself (kb/improve.py): with the ones it names, not the approved ones.
            trial = private and req.get("trial") is True and self._local()
            lessons = ([str(t)[:600] for t in req.get("lessons") or []][:improve.MAX_LESSONS + 1] if trial else None)
            seed = req.get("seed") if trial and isinstance(req.get("seed"), int) else None
            use_web = web.enabled() and not (private and req.get("web") is False)
            question = str(req.get("question", "")).strip()
            if not question:
                return self._json({"error": "empty question"}, 400)
            lessons = improve.lessons(question) if lessons is None else lessons
            # The model's context is ~8k tokens: 5 exchanges; 3 in strict mode, where sources take more room.
            keep = 6 if req.get("strict") is True else 10
            raw_history = req.get("history", []) if isinstance(req.get("history"), list) else []
            history = [{"role": m["role"], "content": m["content"][:6000]} for m in raw_history[-keep:]
                       if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                       and isinstance(m.get("content"), str)]

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def send(event: str, data):
                self.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
                self.wfile.flush()

            started = time.monotonic()
            ms = lambda: round((time.monotonic() - started) * 1000)
            if not trial:
                app.last_question_at = time.time()  # overnight work steps aside while you use Frank
            try:
                model = req.get("model") or app.model
                deep = req.get("deep") is True
                if deep:
                    wanted = str(req.get("deep_model") or "")
                    names = [m["name"] for m in ollama_api.models(app.url) or []]
                    model = wanted if wanted in names else (app.deep_model(model) or model)
                force = req.get("followup") if isinstance(req.get("followup"), bool) else None
                # Frank decides what a question needs (kb/route.py); the user only types. The library is for
                # facts and how-to, online or not; the web is added for things that change; chat, code and
                # logic are just answered, with a search when the model is unsure. "on": always the library.
                # False (off for this chat): the model alone, except in an emergency without internet.
                wants, about_frank = req.get("library"), router.is_self_question(question)
                online = fresh.online()
                backed = wants is not False or (not online and safety.is_urgent(question))
                before = app.followup(question, history, force) if backed or history else ""
                # The pack the user names, now or earlier in this chat, until the subject changes (kb/focus.py).
                enabled = app.select(req.get("packs") or None) if backed and not about_frank else []
                look_in, outright = focus.named(question, enabled)
                named = bool(look_in)
                if named and not router.refers_back(question):
                    before = ""  # "look at the homelab manual" is not about the car they asked about before
                look_in = look_in or (app.held_focus(history, enabled) if history else "")
                if look_in and not outright and focus.says_so(question, app.pack(look_in), named):
                    look_in, named = "", False
                    before = "" if router.topic_changed(question) else before
                # "and at 3000 ft?" is the same kind of question as the one it continues.
                kind = route.kind(f"{before}\n{question}" if before else question)
                if kind == "logic" and before and not re.search(r"\d", question):
                    kind = route.kind(question)  # the figures were in the question before ("250,000 km")
                own, personal = (app.own_hits(question, req.get("packs") or None, before or "")
                                 if backed and not about_frank else ([], False))
                if kind != "fact" and not personal:
                    own = []  # sums, code and small talk only get a sure match
                if personal and kind == "chat":
                    kind = "fact"
                if named and kind == "chat":
                    kind = "fact"
                staying = look_in if kind == "fact" and not safety.is_urgent(question) else ""
                recent = (backed and online and not about_frank and not safety.is_urgent(question)
                          and fresh.needs_fresh(question) and kind != "code")
                library = backed and (wants == "on" or req.get("strict") is True or about_frank or recent
                                      or staying
                                      or (kind == "fact" and not (personal and app.notes_suffice(question, own))))
                # Model first (default): the model answers as itself, the library backs it up. "strict":
                # sources only on safety topics, the way Frank used to answer them.
                strict = req.get("strict") is True
                careful = strict and library and (safety.is_urgent(question) or safety.needs_care(question))
                # A checked fact goes in front of the usual passages, which may disagree with it.
                cards = [] if wants is False or about_frank else facts.matching(question, history)
                earlier = before
                # The web look-up runs while the library is searched. Urgent questions skip it:
                # they're answered at once from the trusted library.
                web_box: dict = {}
                read: list = []  # web pages read for this question; the ones that help are saved
                web_thread = None
                if recent and use_web:
                    skip = research.offline_copies(app.installed())  # sites the library already holds in full
                    web_q = f"{earlier} {question}" if earlier else question
                    def run_web():
                        web_box["r"] = web.lookup(web_q, app.packs_dir, skip_hosts=skip, keep_pages=not private, read=read)
                    web_thread = threading.Thread(target=run_web, daemon=True, name="frank-web")
                    web_thread.start()
                # Model pack picks cost a model call per question (seconds on a big model) and Smart
                # searches every pack anyway, so they're off unless asked for.
                def search_library():
                    return app.routed_search(question, req.get("packs") or None, model,
                                             auto=req.get("auto") is True, history=history,
                                             search_mode=req.get("search_mode", "smart"), earlier=earlier,
                                             k=(10 if deep else 6) if careful else (8 if deep else 4))
                if library:
                    hits, info = search_library()
                else:
                    hits, info = [], {"packs": [], "used": [], "terms": [], "auto": False, "self": False}
                if staying:
                    found = app.focus_hits(staying, outright, question, earlier, hits)
                    if found is None:
                        look_in = staying = ""
                        named = False
                        if earlier:  # found with the words of the subject they have left
                            earlier = ""
                            hits, info = search_library()
                    else:
                        hits, own = found, []
                        personal = personal or staying in route.PERSONAL
                info["focus"] = staying
                if own:
                    seen = {(h.pack, h.rowid) for h in own}
                    hits = own + [h for h in hits if (h.pack, h.rowid) not in seen]
                hits = facts.hits(cards) + hits
                info["route"], info["own"] = kind, list(dict.fromkeys(h.pack for h in own))
                info["library"] = backed
                info["searched"], info["online"], info["recent"] = library, online, recent
                info["library_forced"] = library and wants is False
                timings = info.setdefault("timings", {})
                titles = {p.name: router.friendly_title(p) for p in app.packs}
                info["urgent"] = safety.is_urgent(question) and not info.get("self")
                # Careful mode (safety-critical topics): the sources decide. Otherwise the model may use
                # its own knowledge too, uncited. Thinking first: only when asked for (Go deeper, or always).
                careful = careful and not info.get("self")
                think_mode = req.get("think") if req.get("think") in ("auto", "on", "off") else "auto"
                # Questions about Frank itself are answered from ABOUT YOU: nothing to reason out, and
                # on a big model thinking first took minutes for a pack list.
                think = (not route.happening_now(question) and not info.get("self") and think_mode != "off"
                         and (think_mode == "on" or deep))
                # Someone's plan or claim, or "you're wrong": a short check first, then the answer. Not for sums:
                # the calculator settles those, and talked over in words the model gave way ("108, depending").
                weigh = (think_mode != "off" and not think and not info.get("self") and not careful and kind not in ("code", "logic")
                         and route.weighs(question, bool(history)))
                info["careful"], info["think"] = careful, think
                info["titles"] = [titles.get(n, n) for n in info["packs"]]
                info["used_titles"] = [titles.get(n, n) for n in info.get("used", [])]
                if web_thread is not None:
                    t0 = time.monotonic()
                    web_thread.join(web.SEARCH_TIMEOUT + web.DEADLINE + 2)
                    timings["web_wait"] = round((time.monotonic() - t0) * 1000)
                    web_hits, info["web"] = web_box.get("r", ([], {"state": "slow"}))
                    known = {h.source for h in hits if h.source}
                    hits = hits + [h for h in web_hits if h.source not in known]
                # Nothing found covers it: search the web too, and if that doesn't help either, say so and note it.
                judged = f"{earlier} {question}" if earlier else question
                judging = (library and kind == "fact" and not info.get("self") and not personal and not info["urgent"]
                           and not careful)
                # Sharing words isn't answering: the model says which passages help (kb/sources.py).
                def fitting(found):
                    """(what to answer from, better search words, is the question covered)"""
                    if cards or not found:  # a checked fact covers it, and never hides the library (the user's rule)
                        return found, "", bool(found)
                    t0 = time.monotonic()
                    good, search = sources.fitting(judged, found, model, app.url)
                    timings["fit"] = timings.get("fit", 0) + round((time.monotonic() - t0) * 1000)
                    return (found, search, gaps.covered(judged, found)) if good is None else (good, search, bool(good))
                query, gap = "", False
                if judging:
                    if app.make_room(model):
                        send("loading", {"model": model, "deep": deep})
                    helps, query, fits = fitting(hits)
                    gap = not fits
                    info["left_out"] = len(hits) - len(helps)
                    hits = helps
                if gap and online and not recent and use_web:
                    query = query or gaps.web_query(judged)
                    send("searching", query)
                    t0 = time.monotonic()
                    more, info["web"] = web.lookup(query, app.packs_dir, keep_pages=not private, read=read,
                                                   skip_hosts=research.offline_copies(app.installed()))
                    timings["web_wait"] = round((time.monotonic() - t0) * 1000)
                    more, _, fits = fitting(more)
                    known = {h.source for h in hits if h.source}
                    hits = hits + [h for h in more if h.source not in known]
                    gap = not fits
                if read and not private and web.keep_used(app.packs_dir, read, hits):
                    app.refresh()  # the web pack was created or grew
                info["gap"] = gap
                timings["sources"] = ms()
                send("routed", info)
                send("sources", [_hit_json(h, app) for h in hits])
                if not private and (gap or library and not hits and not info.get("self", False)):
                    research.add(question, "my sources didn't cover it")
                # Memories stay on this PC; otherwise a phone could ask "what do you remember?"
                memories = app.memory.relevant(question) if self._local() else []
                # Cross-referencing: the user's other saved chats, also PC only (chats are personal).
                past, info["past_chats"] = "", []
                # Not for questions about Frank: he repeated an old wrong "I can't", word for word, over his own current facts.
                if self._local() and req.get("past_chats") is not False and not info.get("urgent") and not info.get("self"):
                    chat_id = req.get("chat_id") if isinstance(req.get("chat_id"), str) else None
                    try:
                        past, info["past_chats"] = chats.context(question, exclude=chat_id)
                    except Exception:  # a broken chat file never stops an answer
                        past = ""
                # Sums are done by Frank, and an unsure model can look things up itself.
                tools = [] if info.get("self") or careful else [
                    t for name, t, on in (("calculate", calc.TOOL, kind == "logic" or re.search(r"\d", question)),
                                          ("search", route.SEARCH_TOOL, backed and (kind != "fact" or gap or staying))) if on]
                messages = ask_mod.build_messages(question, hits, history,
                                                  about=app.self_description(req.get("packs") or None, model),
                                                  self_question=info.get("self", False),
                                                  urgent=info.get("urgent", False),
                                                  memories=memories, deep=deep, careful=careful, library=backed,
                                                  model_first=not careful, past_chats=past, gap=gap, lessons=lessons,
                                                  card=app.home_card(req.get("packs") or None),
                                                  look_in=titles.get(look_in, look_in) if named and staying else "",
                                                  tools=tuple(t["function"]["name"] for t in tools))
                if app.make_room(model):
                    send("loading", {"model": model, "deep": deep})
                answer_parts, did = [], {"calculate": 0, "search": 0}

                def run_tool(name, args):
                    if name == "calculate":
                        did["calculate"] += 1
                        return calc.calculate(args.get("expression", ""))
                    query = str(args.get("query", "")).strip()[:300]
                    if name != "search" or not query:
                        return "error: there is no such tool" if name != "search" else "error: empty query"
                    did["search"] += 1
                    send("searching", query)
                    found = app.routed_search(query, req.get("packs") or None, model, auto=False, expand=False, k=4,
                                              earlier="")[0]
                    if staying:  # the pack they named first here too
                        found = app.focus_hits(staying, True, query, "", found) or found
                    if online and use_web and fresh.needs_fresh(f"{question} {query}"):
                        found = web.lookup(query, app.packs_dir, keep_pages=not private)[0] + found
                    known = {(h.pack, h.rowid, h.title, h.section) for h in hits}
                    found = [h for h in found if (h.pack, h.rowid, h.title, h.section) not in known]
                    if not found:
                        return "Nothing found. Say that you aren't sure."
                    first = len(hits) + 1
                    hits.extend(found)
                    send("sources", [_hit_json(h, app) for h in hits])
                    return "Cite what you use as [n].\n\n" + ask_mod.format_sources(found, max_words=180, first=first)

                def check(use_model):
                    notes, words = "", 0
                    timings["thinking_from"] = ms()
                    asked = [*messages[:-1], {**messages[-1], "content": f"{messages[-1]['content']}\n\n{ask_mod.CHECK}"}]
                    for part, piece in llm.chat_parts(asked, model=use_model, base_url=app.url, temperature=None):
                        if part != "text":
                            continue
                        notes += piece
                        send("think", piece)
                        words += piece.count(" ")
                        if words > ask_mod.CHECK_WORDS:
                            break
                    return notes

                def stream(use_model):
                    """False: it was thinking in circles and was stopped."""
                    nonlocal messages, weigh
                    if weigh:
                        weigh = False
                        notes = check(use_model)
                        if notes.strip():
                            messages = ask_mod.with_check(messages, notes)
                    circles, thought[:] = llm.Circles(), []
                    pieces = llm.chat_with_tools(messages, tools, run_tool, model=use_model, base_url=app.url,
                                                 think=think, temperature=0.2 if careful else None, seed=seed)
                    for part, piece in pieces:
                        if part == "think":
                            if "thinking_from" not in timings:
                                timings["thinking_from"] = ms()
                            send("think", piece)
                            thought.append(piece)
                            if circles.feed(piece):
                                pieces.close()  # the model server stops too
                                return False
                            continue
                        if not answer_parts:
                            timings["first_words"] = ms()
                            if "thinking_from" in timings:
                                timings["thinking"] = timings["first_words"] - timings.pop("thinking_from")
                        answer_parts.append(piece)
                        send("token", piece)
                    return True
                thought: list[str] = []
                try:
                    done_thinking = stream(model)
                except llm.ModelTooBig as e:
                    # Never another model in its place without asking: say what is in the way.
                    raise llm.LLMUnavailable(app.too_big(model)) from e
                if not done_thinking or not answer_parts and "thinking_from" in timings:
                    # It thought until its memory for this chat was full, and nothing was left for the answer:
                    # minutes of waiting, then a blank reply. Answer now, without thinking.
                    think = False
                    send("notice", "The thinking used up all the room, so here is the answer without more of it." if done_thinking else
                         "The thinking was going in circles, so here is the answer.")
                    # Its last words are its conclusions: they go along, so the thinking wasn't for nothing.
                    messages = ask_mod.with_check(messages, " ".join("".join(thought).split(" ")[-ask_mod.NOTES_WORDS:]))
                    stream(model)
                timings.pop("thinking_from", None)
                timings["total"] = ms()
                # The user already has the answer: now compare it with its sources.
                answer, checked = "".join(answer_parts), None
                app.hold_focus(answer, look_in)
                if not trial and library and kind in ("fact", "logic") and not info.get("self") and sources.worth_checking(answer, hits):
                    send("checking", len(hits))
                    checked = sources.check(judged, answer, hits, model, app.url)
                    timings["check"] = ms() - timings["total"]
                app.load_problem = ""
                send("done", {"timings": timings, "model": model, "deep": deep, "think": think, "careful": careful,
                              "past_chats": info.get("past_chats", []), "check": sources.lines(checked or {}) + ([sources.NO_SOURCE] if gap and sources.risky_figures(answer) else []),
                              "used": used_line(hits, "".join(answer_parts), titles, did, timings,
                                                info.get("self", False), bool(info.get("past_chats")), gap and not private, bool(checked), bool(staying))})
                if private:
                    return
                app.last_timings = {"question_chars": len(question), "model": model, **timings}
                # Only from this PC: a phone can't see the Memory page, so it can't review what was saved.
                if (answer_parts and self._local() and not info.get("self", False)
                        and not info.get("urgent", False)):
                    threading.Thread(target=_auto_capture_memory,
                                     args=(app, question), daemon=True,
                                     name="frank-memory-capture").start()
            except llm.LLMUnavailable as e:
                send("error", str(e))
            except (BrokenPipeError, ConnectionResetError):
                pass  # browser closed the tab or pressed Stop

    return Handler


def no_copies(packs: list, hits: list[Hit]) -> list[Hit]:
    """The manual was also added as a document once: an old copy must not speak next to the current one."""
    conn = next((getattr(p, "conn", None) for p in packs if p.name == focus.HOME), None)
    if not conn or not any(h.pack == "your-documents" for h in hits):
        return hits
    titles = {t for (t,) in conn.execute("SELECT title FROM docs")}
    return [h for h in hits if h.pack != "your-documents" or h.title not in titles]


def used_line(hits: list[Hit], text: str, titles: dict, did: dict, timings: dict, about: bool,
              past: bool = False, gap: bool = False, checked: bool = False, staying: bool = False) -> str:
    """One line for under an answer: what it was made from. Only what the answer cites counts as used."""
    def name(h):
        if h.pack == web.PACK_NAME:
            return "web: " + (urllib.parse.urlsplit(h.source or "").hostname or "page").removeprefix("www.")
        return "checked safety facts" if h.pack == facts.PACK_NAME else titles.get(h.pack, h.pack)
    cited = {int(n) for group in re.findall(r"\[([\d,\s]{1,20})\]", text) for n in re.findall(r"\d+", group)}
    from_ = list(dict.fromkeys(name(h) for i, h in enumerate(hits, 1) if i in cited))
    looked = [n for n in dict.fromkeys(name(h) for h in hits) if n not in from_]
    if about:
        bits = ["Frank's own settings and manual"]
    elif from_:
        bits = [" + ".join(from_[:4])]
    elif staying and looked:
        bits = [f"{looked[0]} (no passage named)"]
    else:
        bits = ["the model's own knowledge" + (f" (looked in {', '.join(looked[:3])})" if looked else "")]
    if past:
        bits.append("your earlier chats")
    if did.get("calculate"):
        bits.append("calculator")
    if did.get("search"):
        bits.append("searched when unsure")
    if gap:
        bits.append("no good source, noted in /gaps")
    if checked:
        bits.append("compared with its sources")
    if timings.get("thinking"):
        bits.append(f"thought {max(1, round(timings['thinking'] / 1000))} s")
    if timings.get("total"):
        bits.append(f"{max(1, round(timings['total'] / 1000))} s in all")
    return "Used: " + " · ".join(bits)


def serve(packs_dir: Path, host: str | None = None, port: int = 8765, password: str | None = None,
          model: str = llm.DEFAULT_MODEL, url: str = llm.DEFAULT_URL, open_browser: bool = True,
          terminal: bool = False):
    # Listen on the network by default; other devices are still refused until
    # phone access is turned on (a password set in Setup). The PC never needs it.
    host = host or "0.0.0.0"
    app = App(packs_dir, model, url, host=host, port=port)
    threading.Thread(target=app._research_clock, daemon=True, name="frank-research-clock").start()
    app.stay_loaded = app.loading = True  # so the window waits for it from the start
    threading.Thread(target=app.load_model, args=(True,), daemon=True, name="frank-load-model").start()
    try:
        httpd = ThreadingHTTPServer((host, port), make_handler(app, password))
    except OSError:
        raise SystemExit(f"Port {port} is busy. Is Frank already running? Close the other Frank window, "
                         f"or open http://localhost:{port}/ in your browser.")
    link = f"http://localhost:{port}/"
    app.unfinished_documents()
    if terminal:
        return _serve_terminal(app, httpd, port, link, open_browser)
    print(f"Frank is running at {link}  ({len(app.packs)} packs)")
    print("  Keep this window open while you use Frank (and while packs build). Close it to stop.")
    if host != "127.0.0.1":
        if password or settings.phone_enabled():
            print("  Phone access is ON. On your phone open one of:")
            for a in lan_addresses():
                print(f"      http://{a}:{port}/" + ("   (Tailscale)" if a.startswith("100.") else ""))
        else:
            print("  Phone access is off. Turn it on in the app under Setup.")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(link)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


class _LogFile:
    """While the terminal chat owns the window, Frank's other messages go to "Frank data/frank.log"."""

    def __init__(self, path: Path):
        self.lock = threading.Lock()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.f = open(path, "w", encoding="utf-8", errors="replace")
        except OSError:
            self.f = None

    def write(self, text):
        with self.lock:
            if self.f:
                self.f.write(text)
                self.f.flush()
        return len(text)

    def flush(self):
        pass

    def isatty(self):
        return False


def _serve_terminal(app: "App", httpd, port: int, link: str, open_browser: bool):
    """The window Frank runs in becomes a chat (kb/terminal.py); the page keeps being served."""
    from . import terminal
    real_out = sys.stdout
    threading.Thread(target=httpd.serve_forever, daemon=True, name="frank-http").start()
    installed = ollama_api.models(app.url)
    answer_models = [m for m in installed or [] if "embed" not in m["name"]]
    # The page is where Frank is set up: open it when something's missing, or if the user asked to.
    needs_setup = not app.packs or not answer_models
    if open_browser and (needs_setup or settings.load().get("open_page_on_start")):
        threading.Timer(0.8, lambda: webbrowser.open(link)).start()
    log = _LogFile(settings.DATA_DIR / "frank.log")
    sys.stdout = sys.stderr = log
    try:
        t = terminal.Terminal(f"http://127.0.0.1:{port}", out=real_out, page_url=link)
        if needs_setup:
            t.out.line()
            t.say("Frank needs setting up" + (": no model server found" if installed is None else
                  ": no model yet" if not answer_models else ": no library packs yet")
                  + f". The page opened in your browser ({link}).", terminal.ACCENT)
        t.run({"model": app.model, "packs": len(app.packs)})
    finally:
        sys.stdout, sys.stderr = real_out, sys.__stderr__
        httpd.shutdown()
        httpd.server_close()

