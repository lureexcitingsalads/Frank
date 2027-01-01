"""Finding tools and models (/find). Only looks; anything is downloaded after the user's yes, never run.

Models come from Hugging Face, tools from GitHub. Popular is not the same as good: for a model, /find test
asks it and the current one the same questions, so the choice rests on that and not on stars.
Names and descriptions found here were written by strangers: shown as plain text, never followed.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import mmap
import os
import re
import subprocess
import time
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import research, settings, toollists

HF, GH = "https://huggingface.co", "https://api.github.com"
WORDS = ("abliterated", "uncensored", "heretic")
MIN_DOWNLOADS = 1000
NEW_DAYS = 270
SHARE_OF_MEMORY = 0.7   # Windows, Frank and the conversation need the rest
_QUANT = re.compile(r"(?<![A-Za-z0-9])((?:UD-)?(?:IQ|Q)\d(?:_[A-Z0-9]+)*)(?=[.\-_/]|$)", re.I)
_ORDER = ("Q4_K_M", "Q4_K_XL", "Q4_K_L", "Q4_K_S", "Q4_0", "IQ4_XS", "Q5_K_M", "Q5_K_S", "Q3_K_XL", "Q3_K_M")
_PART = re.compile(r"-\d{5}-of-\d{5}\.gguf$", re.I)


class Problem(Exception):
    pass


def plain(text, limit: int = 200) -> str:
    """One line without control characters: a description must not be able to move the cursor or recolour."""
    text = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in str(text or ""))
    return " ".join(text.split())[:limit]


def _get(url: str, opener=None):
    req = urllib.request.Request(url, headers={"User-Agent": "Frank", "Accept": "application/json"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=20) as r:
            return json.loads(r.read(20_000_000))
    except (OSError, ValueError) as e:
        code = getattr(e, "code", None)
        where = urllib.parse.urlsplit(url).hostname
        raise Problem("GitHub allows only so many look-ups an hour; try again later" if code in (403, 429)
                      else f"{where} has nothing by that name" if code == 404
                      else f"couldn't reach {where} ({e})") from e


# -- this PC -----------------------------------------------------------------------------------------
def memory() -> tuple[int, int]:
    """(memory, graphics memory) in bytes; 0 where unknown."""
    ram = 0
    if os.name == "nt":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (n, ctypes.c_ulonglong) for n in ("total", "free", "ptotal", "pfree", "vtotal", "vfree", "ext")]
        s = Status(length=ctypes.sizeof(Status))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
            ram = s.total
    else:
        try:
            ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        except (ValueError, OSError):
            pass
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        vram = max((int(x) for x in out.split()), default=0) * 1024 * 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        vram = 0
    return ram, vram


def runs_here(kinds: set[str]) -> set[str] | None:
    """Which model types this drive's Ollama knows, read from its own program files. None: can't tell."""
    root = settings.runtime_dir() / "ollama"
    files = [f for f in root.rglob("*") if f.is_file() and f.stat().st_size and
             (f.name.startswith("ollama") or "llama." in f.name) and f.suffix in (".exe", ".dll", ".so", "")] if root.is_dir() else []
    if not files:
        return None
    known = set()
    for f in files:
        try:
            with open(f, "rb") as h, mmap.mmap(h.fileno(), 0, access=mmap.ACCESS_READ) as m:
                known |= {k for k in kinds - known if m.find(k.encode()) >= 0}
        except (OSError, ValueError):
            continue
    return known


# -- models ------------------------------------------------------------------------------------------
def _family(repo: str) -> str:
    """The model behind a repo name, so ten copies of one model are listed once."""
    name = repo.split("/")[-1].lower()
    name = re.sub(r"huihui|gguf|abliterated|uncensored|heretic|chips|gsq|rco|imatrix|\bud\b|\bi1\b|\bv\d+\b|"
                  r"iq?\d_\w+|q\d_\w+|aggressive", " ", name)
    return "-".join(re.findall(r"[a-z0-9.]+", name))


def _least(m: dict) -> float:
    """The smallest a model of this many parameters can be: anything under it is a helper file, not the model."""
    named = re.search(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)B(?![a-z])", m["id"].split("/")[-1])
    return 0.35 * max((m.get("gguf") or {}).get("total") or 0, float(named.group(1)) * 1e9 if named else 0)


def pick_file(files: list[dict], limit: float, least: float = 0) -> dict | None:
    """The version to get: around 4 bits, one file, and small enough. {"tag", "size"}"""
    found = {}
    for f in files:
        name, size = f.get("rfilename", ""), f.get("size") or 0
        m = _QUANT.search(name.split("/")[-1])
        if name.lower().endswith(".gguf") and m and not _PART.search(name) and "mmproj" not in name.lower() and max(least, 1) <= size <= limit:
            tag = m.group(1).upper()
            found.setdefault(tag.removeprefix("UD-"), {"tag": tag, "size": size})
    return next((found[t] for t in _ORDER if t in found), None)


def models(words: str = "", smallest: float = 0, opener=None) -> dict:
    """New and popular models without refusals that fit this PC, newest first."""
    ram, vram = memory()
    limit = (ram + vram) * SHARE_OF_MEMORY or 24e9
    base = (f"{HF}/api/models?filter=gguf&direction=-1&expand[]=downloads&expand[]=likes&expand[]=createdAt"
            "&expand[]=pipeline_tag&expand[]=gated&expand[]=gguf&expand[]=cardData")
    urls = [f"{base}&limit=40&sort={sort}&search={urllib.parse.quote((words + ' ' + w).strip())}"
            for w in WORDS for sort in ("trendingScore", "createdAt" if words else "downloads")]
    with ThreadPoolExecutor(6) as pool:
        pages = list(pool.map(lambda u: _get(u, opener), urls))
        seen: dict[str, dict] = {}
        for m in (m for page in pages for m in page if isinstance(m, dict)):
            if m.get("pipeline_tag") not in (None, "text-generation", "image-text-to-text", "any-to-any"):
                continue  # draws pictures, speaks ...
            if m.get("gated") or (m.get("downloads") or 0) < MIN_DOWNLOADS:
                continue
            seen[m["id"]] = m
        # a few copies of each model: the most downloaded one may come in parts, or in no size that fits
        copies: dict[str, list] = {}
        for m in sorted(seen.values(), key=lambda m: -(m.get("downloads") or 0)):
            copies.setdefault(_family(m["id"]), []).append(m)
        since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - NEW_DAYS * 86400))
        recent = [c for c in copies.values() if words or max(m.get("createdAt", "") for m in c) >= since]
        top = sorted(recent, key=lambda c: -sum(m.get("downloads") or 0 for m in c))[:14]
        flat = [(i, m) for i, c in enumerate(top) for m in c[:4]]
        details = list(pool.map(lambda x: _files(x[1]["id"], opener), flat))
    out, taken = [], set()
    for (i, m), files in zip(flat, details):
        if i in taken:
            continue
        best = pick_file(files, limit, _least(m))
        if not best or best["size"] < smallest:
            continue
        taken.add(i)
        moe = re.search(r"-A\d+B|-E\d+B|moe", m["id"], re.I)
        out.append({"repo": m["id"], "name": f"hf.co/{m['id']}:{best['tag']}", "tag": best["tag"], "size": best["size"],
                    "date": m.get("createdAt", "")[:10], "downloads": m.get("downloads") or 0, "likes": m.get("likes") or 0,
                    "licence": plain((m.get("cardData") or {}).get("license") or "not stated", 40),
                    "kind": plain((m.get("gguf") or {}).get("architecture"), 40),
                    "slow": bool(vram and best["size"] > vram and not moe)})
    known = runs_here({m["kind"] for m in out if m["kind"]})
    for m in out:
        m["runs"] = None if known is None or not m["kind"] else m["kind"] in known
    out.sort(key=lambda m: m["date"], reverse=True)
    return {"models": out, "left_out": len(top) - len(out), "limit": limit}


def _files(repo: str, opener=None) -> list[dict]:
    try:
        return _get(f"{HF}/api/models/{urllib.parse.quote(repo)}?blobs=true", opener).get("siblings") or []
    except Problem:
        return []


# -- tools -------------------------------------------------------------------------------------------
def tools(words: str, opener=None) -> list[dict]:
    q = urllib.parse.quote(f"{words} archived:false stars:>50")
    found = list(_get(f"{GH}/search/repositories?q={q}&per_page=10", opener).get("items") or [])
    # People who know the subject keep lists of tools: what is on one counts for more than stars, so those go first.
    named = {}
    try:
        named = {x["repo"].lower(): x for x in toollists.repos(words, research.Fetcher({toollists.HOST}, opener))}
        have = {r["full_name"].lower() for r in found}
        for key, x in named.items():
            if key not in have:
                found.append(_get(f"{GH}/repos/{x['repo']}", opener))
    except (Problem, OSError, KeyError):
        pass  # a bonus: the search itself worked
    found = [r for r in found if not r.get("archived")]
    found.sort(key=lambda r: r["full_name"].lower() not in named)
    return [{"repo": plain(r["full_name"], 100), "about": plain(r.get("description")), "stars": r.get("stargazers_count", 0),
             "updated": (r.get("pushed_at") or "")[:10], "licence": plain((r.get("license") or {}).get("spdx_id") or "none stated", 30)
             .replace("NOASSERTION", "own terms"), "page": f"https://github.com/{plain(r['full_name'], 100)}",
             "list": named.get(r["full_name"].lower(), {}).get("list", "")} for r in found]


def release(repo: str, opener=None) -> dict:
    """The newest release and its files for Windows."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise Problem("that isn't a GitHub project name")
    try:
        r = _get(f"{GH}/repos/{repo}/releases/latest", opener)
    except Problem as e:
        if "nothing by that name" not in str(e):
            raise
        r = {}  # a project without releases: its page is all there is
    files = []
    for a in r.get("assets") or []:
        name = a.get("name", "")
        low = name.lower()
        if (re.search(r"\.(exe|msi|zip|7z)$", low) and
                not re.search(r"linux|ubuntu|mac|darwin|osx|android|arm64|aarch64|src|source|x86-32|win32|i[36]86", low)):
            files.append({"name": name, "size": a.get("size") or 0, "url": a.get("browser_download_url", ""),
                          "sha256": (a.get("digest") or "").removeprefix("sha256:")})
    return {"repo": repo, "version": plain(r.get("tag_name"), 60), "date": (r.get("published_at") or "")[:10], "files": files[:12]}


def folder() -> Path:
    return settings.DATA_ROOT / "Tools"


def _list() -> Path:
    return settings.DATA_DIR / "tools.json"


def have() -> list[dict]:
    try:
        data = json.loads(_list().read_text(encoding="utf-8"))
        return [t for t in data if isinstance(t, dict) and t.get("repo")]
    except (OSError, ValueError):
        return []


def download(rel: dict, file: dict, on_part=None, stopped=lambda: False, opener=None) -> Path:
    """Save one release file in Tools and check it. Never opened or run. The caller has the user's yes."""
    u = urllib.parse.urlsplit(file["url"])
    if u.scheme != "https" or u.hostname != "github.com" or not u.path.lower().startswith(f"/{rel['repo'].lower()}/releases/"):
        raise Problem("the download address isn't that project's own")
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", file["name"]).strip(" .") or "download"
    dest = folder() / rel["repo"].split("/")[1].strip(" .") / safe
    dest.parent.mkdir(parents=True, exist_ok=True)
    part, h, got = dest.with_name(safe + ".part"), hashlib.sha256(), 0
    try:
        req = urllib.request.Request(file["url"], headers={"User-Agent": "Frank"})
        with (opener or urllib.request.urlopen)(req, timeout=60) as r, open(part, "wb") as f:
            while block := r.read(1 << 18):
                if stopped():
                    raise Problem("stopped")
                f.write(block)
                h.update(block)
                got += len(block)
                if on_part:
                    on_part(got)
        if file["size"] and got != file["size"]:
            raise Problem(f"only {got:,} of {file['size']:,} bytes arrived")
        if file.get("sha256") and h.hexdigest() != file["sha256"]:
            raise Problem("it isn't the file GitHub lists (wrong checksum), so it was thrown away")
        os.replace(part, dest)
    except OSError as e:
        raise Problem(f"the download failed ({e})") from e
    finally:
        part.unlink(missing_ok=True)
    kept = [t for t in have() if t["repo"].lower() != rel["repo"].lower()]
    kept.append({"repo": rel["repo"], "version": rel["version"], "file": safe, "got": time.strftime("%Y-%m-%d")})
    _list().parent.mkdir(parents=True, exist_ok=True)
    _list().write_text(json.dumps(kept, indent=1), encoding="utf-8")
    return dest


def updates(opener=None) -> list[dict]:
    """For each tool got with /find: its version and the newest one."""
    def look(t):
        try:
            r = release(t["repo"], opener)
            return {**t, "newest": r["version"], "date": r["date"], "new": r["version"] != t.get("version")}
        except Problem as e:
            return {**t, "newest": "", "problem": str(e), "new": False}
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(look, have()))
