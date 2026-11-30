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
                "license": "CC BY-SA â€” Stack Exchange contributors"}
    parts = name.lower().split("_")
    if parts[0] in _WIKIMEDIA and len(parts) > 1:
        proj, lang = parts[0], parts[1]
        # wikipedia_en_medicine_maxi -> enwikipedia-medicine-zim (not the same name as all of Wikipedia)
        flavour = [x for x in parts[2:] if x not in ("all", "maxi", "nopic", "mini")]
        pack = f"{lang}{proj}" + (f"-{'-'.join(flavour)}" if flavour else "") + "-zim"
        return {"kind": "wikimedia", "pack": pack, "include": None,
                "site": f"https://{lang}.{proj}.org/wiki/",
                "license": "CC BY-SA â€” Wikimedia contributors"}
    return {"kind": "generic", "pack": re.sub(r"[^a-z0-9.\-]+", "-", host).strip("-") or "zim",
            "include": None, "site": None, "license": ""}


# --- worker side: each process opens its own reader -----------------------
_W: dict = {}

# Documents inside ZIMs (Kiwix "nautilus" collections store PDFs, EPUBs etc. under files/).
DOC_TYPES = {"application/pdf": "pdf", "application/epub+zip": "epub", "text/plain": "text"}
DOC_EXT = {".pdf": "pdf", ".epub": "epub", ".txt": "text"}


def _catalogue(zim) -> dict:
    """Titles/descriptions from a nautilus collection's database.js: {"files/x.pdf": {...}}."""
    import ast
    try:
        raw = bytes(zim.get_entry_by_path("database.js").get_item().content).decode("utf-8", "replace")
    except Exception:
        return {}
    out = {}
    for line in raw.splitlines():
        line = line.strip().rstrip(",")
        if not line.startswith("{"):
            continue
        try:
            doc = ast.literal_eval(line)
        except (ValueError, SyntaxError):
            continue
        for fp in doc.get("fp", []):
            out["files/" + fp] = {"title": doc.get("ti") or "", "description": doc.get("dsc") or "",
                                  "authors": doc.get("aut") or ""}
    return out


def _init(path, include, exclude, min_words):
    from libzim.reader import Archive
    zim = Archive(path)
    try:
        import pypdf  # noqa: F401
        has_pdf = True
    except ImportError:
        has_pdf = False
    _W.update(zim=zim, include=include and re.compile(include), exclude=exclude and re.compile(exclude),
              min_words=min_words, catalogue=_catalogue(zim), has_pdf=has_pdf)


def _pdf_sections(data: bytes) -> list[tuple[str, str]]:
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    secs = []
    for n, page in enumerate(reader.pages, 1):
        try:
            text = page.extract_text() or ""
        except Exception:
            continue
        if text.strip():
            secs.append((f"Page {n}", re.sub(r"[ \t]+", " ", text)))
    return secs


def _epub_sections(data: bytes) -> list[tuple[str, str]]:
    import io
    import zipfile
    secs = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in sorted(n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm"))):
            title, parts = htmltext.extract(z.read(name).decode("utf-8", "replace"))
            for sec, text in parts:
                secs.append((sec or title or "", text))
    return secs


def _process(i: int):
    """-> (title, path, chunks, kind) for a page/document, ("note", reason) for a notable skip, or None."""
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
        mime = item.mimetype.split(";")[0].strip()
        ext = ("." + path.rsplit(".", 1)[-1].lower()) if "." in path.rsplit("/", 1)[-1] else ""
        # Nautilus collections contain real documents under files/. Other entries
        # (templates, source maps, scripts, database.js) are implementation assets,
        # even when a ZIM labels them text/plain. Use the filename extension as the
        # document allow-list; MIME alone is not sufficient.
        is_document_file = path.lstrip("/").lower().startswith("files/")
        kind = "html" if mime == "text/html" else (DOC_EXT.get(ext) if is_document_file else None)
        if not kind:
            return None
        meta = _W["catalogue"].get(path, {})
        online = 0
        if kind == "html":
            html = bytes(item.content).decode("utf-8", "replace")
            # links to the live web: videos and documents that are NOT inside this file
            online = len(re.findall(r"""href=["']https?://(?![^"']*(wikipedia|wikimedia)\.org)""", html))
            page_title, secs = htmltext.extract(html)
        elif kind == "pdf":
            if not _W["has_pdf"]:
                return ("note", "pdf-no-reader")
            try:
                secs = _pdf_sections(bytes(item.content))
            except Exception:
                return ("note", "pdf-unreadable")
            if not secs:
                return ("note", "pdf-no-text")  # scanned pages: pictures of text, needs OCR
            page_title = ""
        elif kind == "epub":
            secs, page_title = _epub_sections(bytes(item.content)), ""
        else:
            secs, page_title = [("", bytes(item.content).decode("utf-8", "replace"))], ""
        if meta.get("description") or meta.get("authors"):
            about = " ".join(x for x in (meta.get("description", ""), f"By {meta['authors']}." if meta.get("authors") else "") if x)
            secs = [("About this document", about)] + secs
        chunks = chunk_sections(secs)
        # Near-empty web pages are menus and lists; even a short document (a leaflet) is worth keeping.
        if sum(len(c.split()) for _, c in chunks) < (_W["min_words"] if kind == "html" else 10):
            return ("note", f"{kind}-too-short") if kind in ("pdf", "epub") else None
        filename = path.rsplit("/", 1)[-1]
        title = meta.get("title") or entry.title or page_title or filename
        if kind != "html" and title == path:
            title = filename
        return title, path, chunks, kind, online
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
        kinds: dict[str, int] = {}
        notes: dict[str, int] = {}
        for done, res in enumerate(results, 1):
            if res and res[0] == "note":
                notes[res[1]] = notes.get(res[1], 0) + 1
                res = None
            if res:
                page_title, page_path, chunks, kind, online = res
                kinds[kind] = kinds.get(kind, 0) + 1
                notes["online-links"] = notes.get("online-links", 0) + online
                src = (prof["site"] + page_path) if prof["site"] else f"{Path(path).name}/{page_path}"
                writer.add_doc(page_title, src, chunks)
                if limit and writer.n_docs >= limit:
                    break
            if done % 20000 == 0:
                rate = done / max(1e-9, time.time() - start)
                print(f"\r  {done:,}/{total:,} entries Â· {writer.n_docs:,} pages kept Â· "
                      f"{writer.n_chunks:,} chunks Â· {rate:,.0f}/s", end="", file=sys.stderr, flush=True)
        if pool:
            pool.terminate()
        print(file=sys.stderr)
        names = {"html": "web pages", "pdf": "PDFs", "epub": "e-books", "text": "text files"}
        print("  indexed: " + (", ".join(f"{n:,} {names.get(k, k)}" for k, n in kinds.items()) or "nothing"), file=sys.stderr)
        explain = {"pdf-no-reader": "PDFs skipped: the PDF reader isn't installed (Library -> Install readers)",
                   "pdf-no-text": "PDFs skipped: scanned pages with no text inside (would need OCR)",
                   "pdf-unreadable": "PDFs skipped: damaged or protected",
                   "pdf-too-short": "PDFs skipped: almost no text", "epub-too-short": "e-books skipped: almost no text",
                   "text-too-short": "text files skipped: almost no text"}
        pages = max(1, kinds.get("html", 0))
        explain["online-links"] = (f"links to websites inside the pages (about {notes.get('online-links', 0) / pages:.1f} "
                                   "per page). Those links open online only; the pages' own text is fully offline")
        for k, n in notes.items():
            if n:
                print(f"  note: {n:,} {explain.get(k, k)}", file=sys.stderr)
        if writer.n_docs == 0:
            message = f"No searchable documents were extracted from {Path(path).name}; refusing to create an empty pack."
            print(f"  error: {message}", file=sys.stderr)
            raise RuntimeError(message)
        print("  finishing index...", file=sys.stderr)
        return writer.close()
    except BaseException:
        if pool:
            pool.terminate()
        writer.abort()
        raise
    finally:
        _W.clear()  # drop this process's handle on the .zim (Windows won't delete/replace open files)
        del zim
