"""Autopilot: Frank fills its own knowledge gaps overnight, within the disk space it has.

Each night (1–6 a.m., when switched on):
1. Builds anything new in the library folders (ZIMs, dumps, your own document folders).
2. Picks downloads from Frank's catalogue that the latest quality report says would close a
   gap, preferring sources that help more questions per gigabyte, plus newer versions of
   ZIMs you already have. It never uses the reserve: the larger of 20 GB or 10% of the drive.
3. Downloads them from the Kiwix library, checks each against Kiwix's published SHA-256,
   builds the pack, and re-asks the questions that asked for it.

It never deletes your files. Old versions that a newer download replaced are listed in
Setup with their size, so you can delete them when you want the space.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import settings

KIWIX_CATALOG = "https://library.kiwix.org/catalog/v2/entries"
UA = "Frank-offline-reference/1.0 (https://github.com/lureexcitingsalads/Frank)"
GB = 1024 ** 3
MAX_PER_NIGHT = 4
FLAVOUR_ORDER = ("maxi", "nopic", "mini")  # pictures if there's room, then smaller versions
_ZIM_DATE = re.compile(r"^(?P<name>.+)_(?P<date>\d{4}-\d{2})\.zim$")


def _dir() -> Path:
    return settings.DATA_ROOT / "autopilot"


def _load(name: str, default):
    try:
        return json.loads((_dir() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(name: str, data) -> None:
    p = _dir() / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


# -- space ------------------------------------------------------------------------------
def reserve_bytes(total: int) -> int:
    return max(20 * GB, total // 10)


def disk(path: Path) -> dict:
    u = shutil.disk_usage(path)
    r = reserve_bytes(u.total)
    return {"total": u.total, "free": u.free, "reserve": r, "budget": max(0, u.free - r)}


# -- the Kiwix catalogue ----------------------------------------------------------------
def _open(url: str, opener=None, timeout: int = 30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return (opener or urllib.request.build_opener().open)(req, timeout=timeout)


def _text(url: str, opener=None) -> str:
    with _open(url, opener) as r:
        return r.read(5_000_000).decode("utf-8", "replace")


def _tag(xml: str, name: str) -> str:
    m = re.search(rf"<{name}\b[^>]*>(.*?)</{name}>", xml, re.S)
    return m.group(1).strip() if m else ""


def kiwix_entries(query: str = "", opener=None, name: str = "") -> list[dict]:
    """Current English ZIMs in the Kiwix library (OPDS catalogue): by search words, or by exact book name."""
    url = (f"{KIWIX_CATALOG}?lang=eng&count=40&name={urllib.parse.quote_plus(name)}" if name
           else f"{KIWIX_CATALOG}?lang=eng&count=40&q={urllib.parse.quote_plus(query)}")
    out = []
    for entry in re.findall(r"<entry\b.*?</entry>", _text(url, opener), re.S):
        link = re.search(r'<link\b[^>]*type="application/x-zim"[^>]*>', entry)
        if not link:
            continue
        href = re.search(r'href="([^"]+)"', link.group(0))
        length = re.search(r'length="(\d+)"', link.group(0))
        if not href:
            continue
        meta4 = href.group(1)
        file = meta4.rsplit("/", 1)[-1].removesuffix(".meta4")
        m = _ZIM_DATE.match(file)
        out.append({"name": _tag(entry, "name") or (m.group("name") if m else file),
                    "title": _tag(entry, "title"), "flavour": _tag(entry, "flavour"),
                    "file": file, "date": m.group("date") if m else "", "meta4": meta4,
                    "size": int(length.group(1)) if length else 0})
    return out


def pick_entry(entries: list[dict], query: str, budget: int) -> dict | None:
    """The best matching file that fits: exact project match first, then pictures if they fit."""
    q = query.lower()
    def matches(e):
        base = e["file"].lower()
        return base.startswith(q) or base.startswith(q + ".com") or f"_{q}_" in base or e["name"].lower().startswith(q)
    pool = [e for e in entries if matches(e) and e["size"] and e["size"] <= budget]
    if not pool:
        return None
    def rank(e):
        flav = e["flavour"] or next((f for f in FLAVOUR_ORDER if f"_{f}" in e["file"]), "")
        # "_all_" collections over topic subsets; then flavour; then newest
        whole = 0 if "_all" in e["file"] else 1
        return (whole, FLAVOUR_ORDER.index(flav) if flav in FLAVOUR_ORDER else 3, [-int(x) for x in e["date"].split("-")] if e["date"] else [0])
    return sorted(pool, key=rank)[0]


# -- planning ---------------------------------------------------------------------------
def local_zims(roots: list[Path]) -> dict[str, dict]:
    """Installed ZIM downloads by name (without date): newest file and its date."""
    out: dict[str, dict] = {}
    for root in roots:
        if not root.is_dir():
            continue
        for f in root.glob("*.zim"):
            m = _ZIM_DATE.match(f.name)
            if not m:
                continue
            cur = out.get(m.group("name"))
            if not cur or m.group("date") > cur["date"]:
                out[m.group("name")] = {"date": m.group("date"), "path": f}
    return out


def plan(report: dict | None, catalog: list[dict], installed_names: list[str], roots: list[Path],
         budget: int, opener=None, log=print) -> list[dict]:
    """What to download tonight, cheapest help first, never more than the budget."""
    wanted: list[dict] = []
    # 1. gaps: sources the quality report says would help, that have a Kiwix download
    by_id = {c["id"]: c for c in catalog}
    for s in (report or {}).get("suggestions", []):
        src = by_id.get(s["id"])
        if src and src.get("kiwix") and not any(re.search(src.get("installed", "^$"), n) for n in installed_names):
            wanted.append({"reason": "gap", "query": src["kiwix"], "book": src.get("book"), "source": src["name"],
                           "questions": s["questions"]})
    # 1b. starters: small, high-value references (water, first aid, medicines, disaster planning)
    #     worth having before anyone asks; after gaps, smallest first
    gap_ids = {w["source"] for w in wanted}
    for src in catalog:
        if (src.get("essential") and src.get("book") and src["name"] not in gap_ids
                and not any(re.search(src.get("installed", "^$"), n) for n in installed_names)):
            wanted.append({"reason": "starter", "query": src["kiwix"], "book": src["book"], "source": src["name"],
                           "questions": []})
    # 2. updates: a newer version of a ZIM you already have
    have = local_zims(roots)
    chosen, spent, out = set(), 0, []
    candidates = []
    for w in wanted:
        try:
            if w.get("book"):  # an exact Kiwix book name: no guessing
                found = kiwix_entries(opener=opener, name=w["book"])
            else:
                found = kiwix_entries(w["query"], opener)
                # Kiwix's word search may not match a name like "ham.stackexchange"; its book names are exact
                for book in (f"{w['query']}.com_en_all", f"{w['query']}_en_all"):
                    if not pick_entry(found, w["query"], 1 << 62):
                        found += kiwix_entries(opener=opener, name=book)
        except Exception as exc:
            log(f"  catalogue lookup for {w['source']} failed: {type(exc).__name__}: {exc}")
            continue
        e = pick_entry(found, w["query"], budget - spent)
        if not e and not pick_entry(found, w["query"], 1 << 62):
            log(f"  {w['source']}: not found in the Kiwix library (searched for '{w['query']}')")
            continue
        if e and _ZIM_DATE.match(e["file"]) and _ZIM_DATE.match(e["file"]).group("name") in have:
            continue  # already downloaded, just not built: the build step handles it
        if e:
            candidates.append({**w, **e})
        else:
            log(f"  {w['source']}: no download that fits in the space left")
    for name, cur in have.items():
        query = name.split("_")[0].removesuffix(".com")
        try:
            entries = [e for e in kiwix_entries(opener=opener, name=name) if _ZIM_DATE.match(e["file"])
                       and _ZIM_DATE.match(e["file"]).group("name") == name]
        except Exception as exc:
            log(f"  update check for {name} failed: {type(exc).__name__}: {exc}")
            continue
        newest = max(entries, key=lambda e: e["date"], default=None)
        if newest and newest["date"] > cur["date"]:
            candidates.append({**newest, "reason": "update", "query": query, "source": newest["title"] or name,
                               "questions": [], "replaces": str(cur["path"])})
    # gaps first, most questions per GB; then starter references, then updates, each smallest first
    order = {"gap": 0, "starter": 1, "update": 2}
    candidates.sort(key=lambda c: (order[c["reason"]], -len(c["questions"]) / max(c["size"] / GB, 0.05), c["size"]))
    for c in candidates:
        if c["file"] in chosen or spent + c["size"] > budget or len(out) == MAX_PER_NIGHT:
            continue
        chosen.add(c["file"])
        spent += c["size"]
        out.append(c)
    return out


# -- downloading ------------------------------------------------------------------------
def _meta4(url: str, opener=None) -> dict:
    xml = _text(url, opener)
    sha = re.search(r'<hash type="sha-256">([0-9a-f]{64})</hash>', xml)
    size = re.search(r"<size>(\d+)</size>", xml)
    urls = re.findall(r"<url\b[^>]*>(.*?)</url>", xml, re.S)
    urls = sorted((u.strip() for u in urls), key=lambda u: not u.startswith("https://"))
    return {"sha256": sha.group(1) if sha else None, "size": int(size.group(1)) if size else 0, "urls": urls}


def download(item: dict, folder: Path, log=print, opener=None, should_stop=lambda: False) -> Path:
    """Download one ZIM into ``folder``, resuming a partial file, and verify its SHA-256."""
    info = _meta4(item["meta4"], opener)
    if not info["sha256"]:
        raise RuntimeError("Kiwix published no checksum for this file; not downloading it unverified.")
    urls = info["urls"] or [item["meta4"].removesuffix(".meta4")]
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / item["file"]
    part = dest.with_name(dest.name + ".part")
    last_error = None
    for url in urls:
        try:
            done = part.stat().st_size if part.exists() else 0
            req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Range": f"bytes={done}-"} if done else {})})
            with (opener or urllib.request.build_opener().open)(req, timeout=60) as r:
                if done and getattr(r, "status", 200) != 206:
                    done = 0  # the mirror ignored the resume request: start again
                with open(part, "ab" if done else "wb") as out:
                    last = time.time()
                    while True:
                        if should_stop():
                            raise InterruptedError("stopped")
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        done += len(chunk)
                        if time.time() - last > 10:
                            last = time.time()
                            log(f"  {item['file']}: {done / GB:.2f} of {info['size'] / GB:.2f} GB")
            break
        except InterruptedError:
            raise
        except Exception as exc:
            last_error = exc
            log(f"  mirror failed ({type(exc).__name__}: {exc}); trying the next one")
    else:
        raise RuntimeError(f"all mirrors failed: {last_error}")
    log(f"  checking {item['file']}...")
    h = hashlib.sha256()
    with open(part, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    if h.hexdigest() != info["sha256"]:
        part.unlink()
        raise RuntimeError("the download didn't match Kiwix's checksum and was deleted")
    part.replace(dest)
    return dest


# -- record of what happened ------------------------------------------------------------
def record(entry: dict) -> None:
    h = _load("history.json", [])
    h.insert(0, {"time": time.strftime("%Y-%m-%d %H:%M"), **entry})
    _save("history.json", h[:60])


def history() -> list[dict]:
    return _load("history.json", [])


def superseded(roots: list[Path]) -> list[dict]:
    """Older versions of ZIMs you have a newer copy of: safe to delete once the new pack is built."""
    groups: dict[str, list[Path]] = {}
    for root in roots:
        if root.is_dir():
            for f in root.glob("*.zim"):
                m = _ZIM_DATE.match(f.name)
                if m:
                    groups.setdefault(m.group("name"), []).append(f)
    out = []
    for name, files in groups.items():
        files.sort(key=lambda f: _ZIM_DATE.match(f.name).group("date"))
        for old in files[:-1]:
            out.append({"file": str(old), "name": old.name, "size": old.stat().st_size, "newer": files[-1].name})
    return out


def due_tonight(now: time.struct_time | None = None) -> bool:
    data = settings.load()
    now = now or time.localtime()
    return (bool(data.get("autopilot")) and 1 <= now.tm_hour < 6
            and data.get("autopilot_last_night") != time.strftime("%Y-%m-%d", now))


def mark_ran_tonight(now: time.struct_time | None = None) -> None:
    settings.update(autopilot_last_night=time.strftime("%Y-%m-%d", now or time.localtime()))


def save_last_run(entry: dict) -> None:
    _save("last-run.json", entry)


def last_run() -> dict | None:
    return _load("last-run.json", None)


def missed_last_night(now: time.struct_time | None = None) -> bool:
    """On, past 6 a.m., and no run recorded for last night: Frank was closed or the PC asleep."""
    now = now or time.localtime()
    data = settings.load()
    if not data.get("autopilot") or now.tm_hour < 6:
        return False
    since = data.get("autopilot_on_since", "")
    today = time.strftime("%Y-%m-%d", now)
    return since < today and data.get("autopilot_last_night") != today
