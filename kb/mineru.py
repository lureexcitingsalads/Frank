"""Read scanned pages and tables with MinerU, when it is on the drive (Program/runtime/mineru).

MinerU (github.com/opendatalab/MinerU) rebuilds tables, which the small OCR reader in kb/ocr.py loses. It is
optional and big (about 2 GB with its models), so Frank never installs it by itself:
    python -m kb.mineru --install
It runs in its own process, on this PC only: never with its --remote service, and with its usage reports off.
Its "basic" reader is used. The "standard" one reads a little better, but shares the graphics card so badly with
the answer model that answers dropped from 47 to 3 tokens a second (PROJECT_LOG §76).

Whatever goes wrong here, kb/ocr.py reads the page instead.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from . import settings

VERSION = "4.5.8"
TIER = "basic"
START_TIMEOUT = 240  # seconds without a finished page before giving up; the first one loads the models
WORKER = Path(__file__).with_name("mineru_worker.py")


def home() -> Path:
    return settings.runtime_dir() / "mineru"


def available() -> bool:
    return (home() / "lib" / "mineru").is_dir() and any((home() / "home" / "models").glob("*onnx*"))


def _env() -> dict:
    return {**os.environ, "FRANK_MINERU_LIB": str(home() / "lib"), "MINERU_HOME": str(home() / "home"),
            "MINERU_TELEMETRY_DISABLED": "1", "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
            "PYTHONUTF8": "1"}


def _rows(table: str) -> str:
    """An HTML table as one line per row: 'a | b | c'."""
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S | re.I):
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip()
                 for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
        if any(cells):
            out.append("| " + " | ".join(cells) + " |")
    if len(out) > 1:
        out.insert(1, "| " + " | ".join(["---"] * out[0].count(" | ") + ["---"]) + " |")
    return "\n\n" + "\n".join(out) + "\n\n"


def clean(text: str) -> str:
    """MinerU's page as plain searchable text: no embedded pictures, tables as rows, words apart."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)  # whole pictures, as thousands of letters
    text = re.sub(r"<table.*?</table>", lambda m: _rows(m.group(0)), text, flags=re.S | re.I)
    text = re.sub(r"</?(?:div|p|br|span|sub|sup|img|details|summary)\b[^>]*>", " ", text, flags=re.I)
    text = re.sub(r"\$([^$\n]{1,200})\$", lambda m: _formula(m.group(1)), text)
    text = html.unescape(re.sub(r"\\([-~*_#%$.()\[\]+!|<>])", r"\1", text))
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _formula(tex: str) -> str:
    """$-56^{\\circ}C$ as -56°C. Anything that isn't a formula (prices) stays as it was."""
    if re.fullmatch(r"[\d\s/]+/[\d\s]+", tex):
        return re.sub(r"\s", "", tex)
    if not re.search(r"[\\^_{]", tex):
        return f"${tex}$"
    tex = re.sub(r"\\(?:mathrm|mathsf|mathbf|mathbb|text|operatorname)\s*", "", tex)
    tex = re.sub(r"\^\s*\{?\s*\\circ\s*\}?", "°", tex)
    tex = re.sub(r"\\d?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"\1/\2", tex)
    for name, sign in (("times", "×"), ("pm", "±"), ("leq?", "≤"), ("geq?", "≥"), ("approx", "≈"), ("cdot", "·"), ("circ", "°"),
                       ("left|right", ""), ("quad|,|;|!", " ")):
        tex = re.sub(rf"\\(?:{name})(?![A-Za-z])", sign, tex)
    tex = re.sub(r"[{}]", "", tex)
    return re.sub(r"(?<=[\d.,°/(-]) (?=[\d.,°CF)/])", "", " ".join(tex.split()))


def read_pages(path: Path, pages: list[int], scanned: bool = True, on_page=None) -> dict[int, str]:
    """{page: text} for the 1-based pages MinerU could read. on_page(number, text) runs after each one.
    Pages it failed on are left out; raises RuntimeError only if it couldn't read a single one."""
    if not pages:
        return {}
    out: dict[int, str] = {}
    problem = ""
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err:
        proc = subprocess.Popen(
            [sys.executable, "-P", str(WORKER), str(path), TIER, "ocr" if scanned else "txt", json.dumps(pages)],
            env=_env(), stdout=subprocess.PIPE, stderr=err, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
            errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))  # answers come first
        watch = None

        def rearm():
            nonlocal watch
            if watch:
                watch.cancel()
            watch = threading.Timer(START_TIMEOUT, proc.kill)
            watch.daemon = True
            watch.start()
        try:
            rearm()
            for line in proc.stdout:
                if not line.startswith("@@page "):
                    continue
                rearm()
                row = json.loads(line[7:])
                if "error" in row:
                    problem = row["error"]
                    continue
                out[row["n"]] = clean(row["text"])
                if on_page:
                    on_page(row["n"], out[row["n"]])
            proc.wait()
        finally:
            if watch:
                watch.cancel()
            if proc.poll() is None:  # stopped, or Frank is closing
                proc.kill()
                proc.wait()
            proc.stdout.close()
        if not out:
            err.seek(0)
            last = next((x.strip() for x in reversed(err.read().splitlines()) if x.strip()), "")
            raise RuntimeError((problem or last or f"it stopped with code {proc.returncode}")[:300])
    return out


def cached(path: Path, scanned: bool) -> dict[int, str]:
    """Pages of this file MinerU has already read."""
    from . import ocr
    return {n: ocr.split_runs(text) for n, text in _raw(path, scanned).items()}


def _raw(path: Path, scanned: bool) -> dict[int, str]:
    try:
        data = json.loads(_cache_file(path, scanned).read_text(encoding="utf-8"))
        return {int(n): text for n, text in data.items()}
    except (OSError, ValueError):
        return {}


def _cache_file(path: Path, scanned: bool) -> Path:
    from . import ocr
    return ocr._cache_dir() / f"{ocr.file_key(path)}-mineru{'' if scanned else '-tables'}.json"


def pages(path: Path, wanted: list[int], scanned: bool = True) -> dict[int, str]:
    """Like read_pages, but keeps every page on disk as it goes, so a stopped job carries on where it was."""
    from . import ocr
    done = _raw(path, scanned)
    todo = [n for n in wanted if n not in done]
    if todo:
        file, count = _cache_file(path, scanned), 0

        def keep(n: int, text: str) -> None:
            nonlocal count
            done[n], count = text, count + 1
            if count % 10 == 0 or count == len(todo):
                save()
                print(f"  {'Read' if scanned else 'Tables in'} {path.name}: {count}/{len(todo)} pages", file=sys.stderr)

        def save() -> None:
            file.parent.mkdir(parents=True, exist_ok=True)
            tmp = file.with_suffix(".tmp")
            tmp.write_text(json.dumps(done), encoding="utf-8")
            os.replace(tmp, file)
        try:
            read_pages(path, todo, scanned, keep)
        finally:
            if count:
                save()
    return {n: ocr.split_runs(done[n]) for n in wanted if n in done}


_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def looks_like_table(text: str) -> bool:
    """A page with a text layer whose numbers are probably a table: plain extraction runs the cells together."""
    numbers = len(_NUMBER.findall(text))
    return numbers >= 25 and numbers >= 0.12 * len(text.split())


def with_tables(plain: str, read: str) -> str | None:
    """MinerU's version of a page that has a text layer, plus every line it dropped (often the page's title).
    None if it found no table or lost more than a stray number: the plain text stays."""
    def found(text):
        return set(re.findall(r"\d+(?:[.,]\d+)*|[a-z]{4,}", text.lower()))
    have, numbers = found(read), set(_NUMBER.findall(plain))
    if "| --- |" not in read or len(numbers & set(_NUMBER.findall(read))) < 0.9 * len(numbers):
        return None
    dropped = [line.strip() for line in plain.splitlines()
               if found(line) - have and not re.fullmatch(r"[\W\d]*", line)]
    return "\n".join(dropped) + "\n\n" + read if dropped else read


def with_dropped(read: str, other: str) -> str:
    """MinerU's version of a scanned page, plus the lines only the other reader saw, put where they belong."""
    letters = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    size = 6
    whole = letters(read)

    def seen(line: str, where: str) -> float:
        """How much of the line is there, whatever the spacing and in spite of a misread letter."""
        s = letters(line)
        if len(s) <= size:
            return float(s in where)
        bits = [s[i:i + size] for i in range(0, len(s) - size + 1, 2)]
        return sum(b in where for b in bits) / len(bits)
    paragraphs = read.split("\n\n")
    flat = [letters(p) for p in paragraphs]
    after: dict[int, list[str]] = {}
    at, run = -1, []

    def close():
        text = " ".join(run)
        if len(re.findall(r"[A-Za-z]{3,}", text)) >= 4:  # stray labels and page numbers aren't worth it
            after.setdefault(at, []).append("\n".join(run))
        run.clear()
    for line in filter(None, map(str.strip, other.splitlines())):
        if seen(line, whole) < 0.4:
            run.append(line)
            continue
        if len(letters(line)) > 10:  # long enough to say where on the page this is
            close()
            at = max(range(len(flat)), key=lambda i: seen(line, flat[i]))
        elif run:
            run.append(line)  # "joint." in the middle of what was dropped
    close()
    out = after.get(-1, [])
    for i, p in enumerate(paragraphs):
        out += [p, *after.get(i, [])]
    return "\n\n".join(out)


def install() -> None:
    """Put MinerU and its models on the drive. Only when the user asks: it downloads about 1 GB."""
    lib, env = home() / "lib", {**_env(), "HF_HUB_OFFLINE": "0"}
    lib.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--upgrade",
                    "--target", str(lib), f"mineru=={VERSION}"], check=True)
    subprocess.run([sys.executable, "-c",
                    "import os, sys; sys.path.insert(0, os.environ['FRANK_MINERU_LIB']); "
                    "sys.argv = ['mineru-kit', 'models', 'download', '--tier', 'basic', '--small-backend', 'onnx', "
                    "'--source', 'huggingface']; from mineru.kit.main import main; main()"], env=env, check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        install()
    print("MinerU is ready." if available() else "MinerU isn't installed. python -m kb.mineru --install")
