"""Health check: find what's wrong with this Frank and how to fix it.

Each check returns a dict:
    {"id", "title", "status": "ok"|"warn"|"fail"|"info", "detail",
     "fix": {"action", "label", ...} or None, "log": text for "Explain"}
The server turns "fix" into a button; the actions are carried out by
App.doctor_fix().
"""

from __future__ import annotations

import json
import os
import re
import platform
import shutil
import sqlite3
import sys
import urllib.request
from pathlib import Path

from . import library, ollama_api, settings

GB = 1024 ** 3


def _check(id, title, status, detail, fix=None, log=""):
    return {"id": id, "title": title, "status": status, "detail": detail, "fix": fix, "log": log}


def _ollama_ps(url: str) -> list[dict] | None:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(ollama_api.base_url(url) + "/api/ps", timeout=3) as r:
            return json.load(r).get("models", [])
    except Exception:
        return None


def ollama_exe() -> str | None:
    exe = settings.DATA_ROOT / "runtime" / "ollama" / ("ollama.exe" if os.name == "nt" else "ollama")
    if exe.exists():
        return str(exe)
    return shutil.which("ollama")


def run(app) -> list[dict]:
    checks = []

    # -- Python & search engine ------------------------------------------------
    portable = str(settings.DATA_ROOT / "runtime" / "python") in sys.executable
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        fts = True
    except sqlite3.Error:
        fts = False
    finally:
        conn.close()
    checks.append(_check(
        "python", "Python and search engine", "ok" if fts else "fail",
        f"Python {platform.python_version()} ({'from this drive' if portable else 'installed on this PC'}), "
        f"SQLite {sqlite3.sqlite_version}{'' if fts else ': full-text search (FTS5) is missing'}."))

    # -- Model server -----------------------------------------------------------
    models = ollama_api.models(app.url)
    if models is None:
        exe = ollama_exe()
        checks.append(_check(
            "ollama", "Model server (Ollama)", "fail",
            "Ollama isn't answering, so Ask mode can't write answers (Search still works)."
            + ("" if exe else " Ollama isn't installed on this PC or the drive: run the USB setup or install Ollama."),
            fix={"action": "start_ollama", "label": "Start Ollama"} if exe else None))
    else:
        checks.append(_check("ollama", "Model server (Ollama)", "ok", f"Running at {ollama_api.base_url(app.url)}."))
        names = {m["name"] for m in models}
        have = lambda n: n in names or f"{n}:latest" in names or any(x.split(":")[0] == n for x in names)
        answer_models = [m for m in names if "embed" not in m]
        if not answer_models:
            checks.append(_check("answer-model", "Answer model", "fail", "No answer model is installed.",
                                 fix={"action": "pull_model", "model": "qwen3:8b", "label": "Download qwen3:8b (5 GB)"}))
        elif app.model not in names and f"{app.model}:latest" not in names:
            checks.append(_check("answer-model", "Answer model", "warn",
                                 f"The default model {app.model} isn't installed. Pick an installed one in the sidebar, or download it.",
                                 fix={"action": "pull_model", "model": app.model, "label": f"Download {app.model}"}))
        else:
            checks.append(_check("answer-model", "Answer model", "ok", ", ".join(sorted(answer_models)) + " installed."))
        if not have(app.embedder.model):
            checks.append(_check("smart", "Smart ranking", "warn",
                                 "The small search model isn't installed, so results are ranked by keywords only "
                                 "(e.g. 'how to start a fire' can match a song title).",
                                 fix={"action": "pull_model", "model": app.embedder.model, "label": f"Download {app.embedder.model} (0.3 GB)"}))
        else:
            checks.append(_check("smart", "Smart ranking", "ok", f"{app.embedder.model} installed."))
        ps = _ollama_ps(app.url) or []
        for m in ps:
            size, vram = m.get("size") or 0, m.get("size_vram") or 0
            if size and vram < size * 0.95:
                pct = 100 * vram / size
                if vram < 0.02 * size:
                    checks.append(_check(
                        "gpu", "Graphics card", "warn",
                        f"{m['name']} is running entirely on the processor: the graphics card isn't being used at all. "
                        "Usually the NVIDIA driver is too old for this version of Ollama: update it (NVIDIA App, or the "
                        "latest Game Ready driver from nvidia.com) and restart the PC."))
                    break
                smaller = [x for x in answer_models if x != m["name"]]
                checks.append(_check(
                    "gpu", "Graphics card", "warn",
                    f"{m['name']} is {pct:.0f}% on the graphics card ({vram / GB:.1f} of {size / GB:.1f} GB); the rest "
                    "runs on the processor, which is slower. That's expected for a model bigger than the card. "
                    + (f"For faster answers pick a smaller model in the Model menu ({', '.join(sorted(smaller))})."
                       if smaller else "For faster answers, download a smaller model that fits the card."),
                    fix=None if smaller else {"action": "pull_model", "model": "qwen3:8b", "label": "Download qwen3:8b"}))
                break
        else:
            if ps:
                checks.append(_check("gpu", "Graphics card", "ok", f"{ps[0]['name']} is fully on the graphics card."))

    # -- Disk space ---------------------------------------------------------------
    try:
        free = shutil.disk_usage(app.packs_dir).free
        status = "fail" if free < 5 * GB else "warn" if free < 25 * GB else "ok"
        checks.append(_check("disk", "Free disk space", status,
                             f"{free / GB:.0f} GB free on the drive holding the packs."
                             + ("" if status == "ok" else " Big builds (full Wikipedia) need ~55 GB. "
                                "Delete downloads whose packs are built (Library) to free space.")))
    except OSError:
        pass

    # -- Packs --------------------------------------------------------------------
    broken = []
    for p in app.packs:
        try:
            p.conn.execute("SELECT rowid FROM chunks LIMIT 1").fetchall()
        except sqlite3.Error as e:
            broken.append(f"{p.name}: {e}")
    if not app.packs:
        checks.append(_check("packs", "Knowledge packs", "warn", "No packs yet. Build some in the Library."))
    elif broken:
        checks.append(_check("packs", "Knowledge packs", "fail",
                             "These packs can't be read (damaged file?): " + "; ".join(broken)
                             + ". Rebuild or delete them in the Library.", log="\n".join(broken)))
    else:
        checks.append(_check("packs", "Knowledge packs", "ok", f"{len(app.packs)} packs, all readable."))

    # -- Pictures (ZIM files still present) ------------------------------------------
    missing = [p.meta.get("title", p.name) for p in app.packs
               if app.zims.zim_of(p.meta) and not app.zims.find_file(app.zims.zim_of(p.meta))]
    if missing:
        checks.append(_check("pictures", "Pictures and full pages", "info",
                             "These packs' .zim files are gone, so 'Open page' and pictures won't work for them "
                             "(search still does): " + ", ".join(missing)
                             + ". Put the .zim back in the library folder to restore them."))

    by_zim: dict[str, list[str]] = {}
    for zim_file, path in list(app.zims.misses):
        by_zim.setdefault(zim_file, []).append(path)
    for zim_file, paths in by_zim.items():
        images = [p for p in paths if re.search(r"\.(png|jpe?g|gif|webp|svg)|images?/|/I/", p, re.I)]
        if len(paths) >= 3:
            checks.append(_check(
                f"zim-missing:{zim_file}", f"Missing files when showing pages from {zim_file}", "warn",
                f"{len(paths)} requests for files that aren't in the ZIM ({len(images)} look like pictures), "
                f"while {app.zims.hits[zim_file]} were found. If pictures don't show, copy these details and report "
                "them; the paths below show what the pages asked for.",
                log="\n".join(dict.fromkeys(paths[-40:]))))
    # -- ZIM reader ---------------------------------------------------------------------
    state = app.library_state()
    if any(s["kind"] == "zim" for s in state["sources"]) and not state["libzim"]:
        checks.append(_check("libzim", "ZIM reader", "fail", "You have .zim files but the ZIM reader isn't installed.",
                             fix={"action": "install_libzim", "label": "Install readers"}))
    elif any(s["kind"] in ("zim", "folder") for s in state["sources"]) and not library.pdf_reader_installed():
        checks.append(_check("pdf", "PDF reader", "warn",
                             "The PDF reader isn't installed, so PDFs inside ZIM collections (prepper and emergency "
                             "libraries are mostly PDFs) and in your own folders are skipped. Install it, then "
                             "Rebuild those packs in the Library.",
                             fix={"action": "install_libzim", "label": "Install PDF reader"}))

    # -- Leftovers from interrupted builds ---------------------------------------------
    busy = state["busy"]
    leftovers = [f for f in Path(app.packs_dir).glob("*.kbpack.partial")
                 if f.name.removesuffix(".kbpack.partial") not in busy]
    tmp = Path(app.packs_dir) / ".tmp"
    tmp_size = sum(f.stat().st_size for f in tmp.glob("*") if f.is_file()) if tmp.exists() and not busy else 0
    if leftovers or tmp_size > 100 * 1024 ** 2:
        size = sum(f.stat().st_size for f in leftovers) + tmp_size
        checks.append(_check("leftovers", "Leftovers from stopped builds", "warn",
                             f"{size / GB:.1f} GB of half-finished build files can be removed.",
                             fix={"action": "cleanup", "label": "Clean up"}))

    # -- Recent build failures ---------------------------------------------------------
    for r in state["jobs"]["recent"]:
        if not r["ok"] and r["message"] != "Cancelled":
            tail = ""
            if r.get("log"):
                try:
                    tail = "\n".join(Path(r["log"]).read_text(encoding="utf-8", errors="replace").splitlines()[-40:])
                except OSError:
                    pass
            checks.append(_check(f"build:{r['id']}", f"Failed: {r['label']}", "fail", r["message"],
                                 fix={"action": "retry", "id": r["id"], "label": "Try again"}
                                 if not r["id"].startswith(("pull:", "portable:", "pip:")) else None,
                                 log=tail or r["message"]))
            break  # the most recent failure is the useful one

    # -- Quality tests -------------------------------------------------------------------
    from . import evaluate
    last = evaluate.latest()
    if last is None:
        checks.append(_check("quality", "Quality tests", "info",
                             "Not run yet. They ask Frank real questions and show what's missing from your library.",
                             fix={"action": "run_eval", "label": "Run tests"}))
    else:
        s = last["summary"]
        c = last.get("compare") or {}
        if last.get("label") == "after update" and c.get("change", 0) <= -10:
            checks.append(_check("quality", "Answers got worse after the last update", "warn",
                                 f"{c['previous_pass_rate']}% → {s['pass_rate']}% of quality tests passed. "
                                 "You can go back to the previous version.",
                                 fix={"action": "undo_update", "label": "Undo update"},
                                 log="\n".join(c.get("newly_failing", []))))
        else:
            checks.append(_check("quality", "Quality tests", "ok" if s["pass_rate"] >= 70 else "warn",
                                 f"{s['passed']}/{s['tests']} passed on {last['time'][:10]}"
                                 + (f" ({c['change']:+d} since the run before)" if c else "")
                                 + (f". {len(last.get('suggestions', []))} source(s) suggested to fill gaps."
                                    if last.get("suggestions") else "."),
                                 fix={"action": "run_eval", "label": "Run again"}))

    # -- Phone access ---------------------------------------------------------------------
    checks.append(_check("phone", "Phone access", "info", "On." if settings.phone_enabled() else
                         "Off. Turn it on below if you want to use Frank from your phone."))
    return checks
