"""Turn a Kiwix ``.zim`` file into a knowledge pack.

Kiwix (https://library.kiwix.org) publishes offline copies of Wikipedia,
Stack Exchange sites, iFixit, WikiMed, Project Gutenberg, developer docs and
more. Needs the official reader:   py -m pip install libzim
"""

from __future__ import annotations

import multiprocessing as mp
import re
import sys
import time
from pathlib import Path

from . import htmltext
from .chunking import chunk_sections
from .parallel import bounded_imap
from .store import PackWriter

_SE_HOSTS = ("stackexchange.com", "stackoverflow.com", "superuser.com", "serverfault.com",
             "askubuntu.com", "mathoverflow.net", "stackapps.com")
_WIKIMEDIA = ("wikipedia", "wikibooks", "wiktionary", "wikivoyage", "wikiversity",
              "wikisource", "wikiquote", "wikinews")


def _require_libzim():
    try:
        from libzim.reader import Archive  # noqa: F401
    except ImportError:
        raise SystemExit("Reading .zim files needs the libzim package. Install it with:\n"
                         "    py -m pip install libzim")


def _meta(zim, key: str) -> str:
    try:
        return bytes(zim.get_metadata(key)).decode("utf-8", "replace").strip()
    except Exception:
        return ""


def zim_name(zim, path: str) -> str:
    """'mechanics.stackexchange.com_en_all_2025-11.zim' -> 'mechanics.stackexchange.com_en_all'"""
    return _meta(zim, "Name") or re.sub(r"_\d{4}-\d{2}$", "", Path(path).stem)


def profile(name: str) -> dict:
    """Defaults per kind of ZIM: which pages to keep and how to link back to the live site."""
    host = name.split("_")[0].lower()
    if host.endswith(_SE_HOSTS):
        return {"kind": "stackexchange", "pack": host.replace(".com", "").replace(".net", ""),
                "include": r"^questions/\d+/", "site": f"https://{host}/",
                "license": "CC BY-SA — Stack Exchange contributors"}
    parts = name.lower().split("_")
    if parts[0] in _WIKIMEDIA and len(parts) > 1:
        proj, lang = parts[0], parts[1]
        return {"kind": "wikimedia", "pack": f"{lang}{proj}-zim", "include": None,
                "site": f"https://{lang}.{proj}.org/wiki/",
                "license": "CC BY-SA — Wikimedia contributors"}
    return {"kind": "generic", "pack": re.sub(r"[^a-z0-9.\-]+", "-", host).strip("-") or "zim",
            "include": None, "site": None, "license": ""}


# --- worker side: each process opens its own reader -----------------------
_W: dict = {}


def _init(path, include, exclude, min_words):
    from libzim.reader import Archive
    _W.update(zim=Archive(path), include=include and re.compile(include),
              exclude=exclude and re.compile(exclude), min_words=min_words)


def _process(i: int):
    try:
        entry = _W["zim"].get_entry_by_id(i)
        if entry.is_redirect:
            return None
        path = entry.path
        if _W["include"] and not _W["include"].search(path):
            return None
        if _W["exclude"] and _W["exclude"].search(path):
            return None
        item = entry.get_item()
        if not item.mimetype.startswith("text/html"):
            return None
        html = bytes(item.content).decode("utf-8", "replace")
        page_title, secs = htmltext.extract(html)
        chunks = chunk_sections(secs)
        if sum(len(c.split()) for _, c in chunks) < _W["min_words"]:
            return None
        return (entry.title or page_title or path), path, chunks
    except Exception:
        return None  # one bad page must not stop a multi-hour build


def ingest(
    path: str, out: str | None = None, packs_dir: Path | None = None, name: str | None = None,
    title: str | None = None, weight: float = 1.0, include: str | None = None,
    exclude: str | None = None, min_words: int = 40, limit: int | None = None,
    workers: int | None = None, overwrite: bool = False,
) -> Path:
    _require_libzim()
    from libzim.reader import Archive

    zim = Archive(path)
    zname = zim_name(zim, path)
    prof = profile(zname)
    include = include if include is not None else prof["include"]
    pack_name = name or prof["pack"]
    out_path = Path(out) if out else Path(packs_dir or ".") / f"{pack_name}.kbpack"
    manifest = {
        "name": pack_name,
        "title": title or _meta(zim, "Title") or zname,
        "version": _meta(zim, "Date") or Path(path).name,
        "description": _meta(zim, "Description"),
        "license": prof["license"] or _meta(zim, "License") or "see the ZIM's source site",
        "source": Path(path).name,
        "weight": str(weight),
    }
    total = zim.all_entry_count
    print(f"Ingesting {Path(path).name} ({total:,} entries, profile: {prof['kind']}) -> {out_path}",
          file=sys.stderr)

    writer = PackWriter(out_path, manifest, overwrite=overwrite)
    workers = workers or max(1, (mp.cpu_count() or 2) - 1)
    start = time.time()
    pool = None
    try:
        args = (path, include, exclude, min_words)
        if workers == 1:
            _init(*args)
            results = map(_process, range(total))
        else:
            pool = mp.Pool(workers, initializer=_init, initargs=args)
            results = bounded_imap(pool, _process, range(total), chunksize=256)
        for done, res in enumerate(results, 1):
            if res:
                page_title, page_path, chunks = res
                src = (prof["site"] + page_path) if prof["site"] else f"{Path(path).name}/{page_path}"
                writer.add_doc(page_title, src, chunks)
                if limit and writer.n_docs >= limit:
                    break
            if done % 20000 == 0:
                rate = done / max(1e-9, time.time() - start)
                print(f"\r  {done:,}/{total:,} entries · {writer.n_docs:,} pages kept · "
                      f"{writer.n_chunks:,} chunks · {rate:,.0f}/s", end="", file=sys.stderr, flush=True)
        if pool:
            pool.terminate()
        print(file=sys.stderr)
        if writer.n_docs == 0:
            print("  warning: no pages kept. Try --include '' to keep every HTML page.", file=sys.stderr)
        print("  finishing index...", file=sys.stderr)
        return writer.close()
    except BaseException:
        if pool:
            pool.terminate()
        writer.abort()
        raise
