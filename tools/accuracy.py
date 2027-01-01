"""Right answers, counted: Frank's own questions (evals/accuracy.json), each way of answering, more than once.

  python tools/accuracy.py --model NAME --packs DIR --ollama EXE --models DIR --out FILE.jsonl [--at 00:00] [--only id,id]

One answer says little: the same question comes out better or worse from one try to the next. Needs Frank closed, and stops
by itself the moment he is opened. Answers are added to --out as they come, and a second start carries on where it stopped.
"""
from __future__ import annotations

import argparse
import ast
import datetime
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRANK, OLLAMA, ASK = (8765, 11435), 11445, 8798
# name: (think, query_expansion)
WAYS = {"thinking": ("on", True), "quick": ("auto", True), "quick, no rewording": ("auto", False)}
_SAFE = {"re", "datetime", "collections", "math", "itertools", "typing", "operator", "functools", "statistics", "__future__"}
_BAD = {"open", "exec", "eval", "compile", "input", "globals", "locals", "vars", "getattr", "setattr", "delattr", "breakpoint", "help"}


def safe(code: str) -> bool:
    """Only plain sums and text handling are run: no files, no other programs, no network."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for n in ast.walk(tree):
        names = ([a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else [])
        if any(x.split(".")[0] not in _SAFE for x in names):
            return False
        if isinstance(n, ast.Name) and (n.id in _BAD or n.id.startswith("__") and n.id != "__name__"):
            return False
        if isinstance(n, ast.Attribute) and n.attr.startswith("_"):
            return False
    return True


def run_code(answer: str, fn: str, cases: list) -> list[str]:
    """What's wrong with the last block that defines the function ([] = every case is right)."""
    blocks = [b for b in re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", answer, re.S | re.I) if re.search(rf"^def {fn}\b", b, re.M)]
    if not blocks:
        return ["no code"]
    wrong = ["?"]
    for code in blocks:  # the first right one counts: a second block is often the user's old code or an example
        if not safe(code):
            wrong = ["not run: it does more than sums and text, or isn't valid Python"]
            continue
        test = code + f"\nimport json as _j\nfor _a, _w in _j.loads({json.dumps(json.dumps(cases))}):\n    _g = {fn}(*_a)\n" \
                      "    print('OK' if _g == _w else f'WRONG {_a} gave {_g!r}')\n"
        try:
            p = subprocess.run([sys.executable, "-I", "-c", test], capture_output=True, text=True, timeout=10, cwd=tempfile.gettempdir())
        except subprocess.TimeoutExpired:
            wrong = ["never ended"]
            continue
        wrong = [l for l in p.stdout.splitlines() if l.startswith("WRONG")] + (["crashed: " + p.stderr.strip().splitlines()[-1]] if p.returncode else [])
        if not wrong:
            return []
    return wrong


def grade(item: dict, answer: str) -> list[str]:
    if item.get("fn"):
        return run_code(answer, item["fn"], item["cases"])
    text = answer.replace("**", "").replace("’", "'")
    flags = re.I | re.S
    return ["missing: " + " | ".join(g) for g in item["must"] if not any(re.search(p, text, flags) for p in g)] \
        + ["wrong: " + p for p in item["never"] if re.search(p, text, flags)]


def listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def frank_open() -> bool:
    return any(map(listening, FRANK))


def summary(rows: list[dict]) -> str:
    lines = []
    for way in dict.fromkeys(r["way"] for r in rows):
        mine = [r for r in rows if r["way"] == way]
        secs = sorted(r["seconds"] for r in mine)
        lines.append(f"{way}: {sum(not r['wrong'] for r in mine)} of {len(mine)} right, usual wait {secs[len(secs) // 2]:.0f} s, longest {secs[-1]:.0f} s")
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser()
    for a in ("model", "packs", "ollama", "models", "out"):
        p.add_argument("--" + a, required=True)
    p.add_argument("--at")
    p.add_argument("--only", default="")
    p.add_argument("--tries", type=int, default=2)
    a = p.parse_args()
    out, only = Path(a.out), [x for x in a.only.split(",") if x]
    if a.at:
        h, m = map(int, a.at.split(":"))
        start = datetime.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        if start < datetime.datetime.now():
            start += datetime.timedelta(days=1)
        print(f"starts {start:%Y-%m-%d %H:%M}", flush=True)
        while datetime.datetime.now() < start:
            time.sleep(20)
        until = start + datetime.timedelta(hours=5)
        while frank_open():
            if datetime.datetime.now() > until:
                sys.exit("Frank stayed open all night: nothing was asked")
            time.sleep(30)
    if frank_open():
        sys.exit("Frank is open: close him first")
    data = tempfile.mkdtemp(prefix="frank-accuracy-")
    os.environ["KB_DATA_ROOT"] = data  # not the user's chats, memory or settings
    sys.path.insert(0, str(ROOT))
    from http.server import ThreadingHTTPServer
    from kb import research, server, settings, web
    env = {**os.environ, "OLLAMA_MODELS": a.models, "OLLAMA_HOST": f"127.0.0.1:{OLLAMA}", "OLLAMA_CONTEXT_LENGTH": "8192", "OLLAMA_NOPRUNE": "1"}
    ollama = subprocess.Popen([a.ollama, "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def stop(why: str = "") -> None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(ollama.pid)], capture_output=True)
        if why:
            print(why, flush=True)
            os._exit(0)

    def watch() -> None:
        while True:
            if frank_open():
                stop("Frank was opened: stopped")
            time.sleep(3)
    threading.Thread(target=watch, daemon=True).start()
    try:
        for _ in range(60):
            if listening(OLLAMA):
                break
            time.sleep(1)
        research.add, web.enabled = (lambda *x, **k: False), (lambda: False)
        way, real = [True], settings.load
        settings.load = lambda *x, **k: {**real(*x, **k), "query_expansion": way[0]}
        app = server.App(Path(a.packs), a.model, f"http://127.0.0.1:{OLLAMA}/v1")
        app.embedder.base_url = f"http://127.0.0.1:{OLLAMA}"
        srv = ThreadingHTTPServer(("127.0.0.1", ASK), server.make_handler(app, None))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        items = [q for q in json.loads((ROOT / "evals" / "accuracy.json").read_text(encoding="utf-8"))["questions"] if not only or q["id"] in only]
        rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
        done = {(r["id"], r["way"], r["seed"]) for r in rows}
        for seed in range(1, a.tries + 1):  # a whole round at a time, so a night cut short still compares fairly
            for name, (think, way[0]) in WAYS.items():
                for item in items:
                    if (item["id"], name, seed) in done:
                        continue
                    body = {"question": item["q"], "history": [], "private": True, "trial": True, "web": False, "lessons": [], "seed": seed, "think": think}
                    t, first, text, thought, ev, failed = time.time(), None, "", 0, "", ""
                    req = urllib.request.Request(f"http://127.0.0.1:{ASK}/api/ask", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                    try:
                        for raw in urllib.request.urlopen(req, timeout=900):
                            line = raw.decode("utf-8", "replace").rstrip("\r\n")
                            if line.startswith("event: "):
                                ev = line[7:]
                            elif line.startswith("data: ") and ev in ("token", "think", "error"):
                                piece = str(json.loads(line[6:]))
                                if ev == "token":
                                    first = first or time.time() - t
                                    text += piece
                                elif ev == "think":
                                    thought += len(piece.split())
                                else:
                                    failed = piece
                    except OSError as e:
                        failed = str(e)
                    row = {"id": item["id"], "topic": item["topic"], "way": name, "seed": seed, "seconds": round(time.time() - t, 1), "first": round(first or 0, 1),
                           "thought": thought, "wrong": ["no answer: " + failed] if failed or not text.strip() else grade(item, text), "answer": text}
                    rows.append(row)
                    with out.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    print(f"{seed} {name} | {item['id']} | {row['seconds']:.0f} s | {row['wrong'] or 'right'}", flush=True)
        print(summary(rows), flush=True)
    finally:
        stop()


if __name__ == "__main__":
    main()
