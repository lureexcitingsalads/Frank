"""Build a knowledge pack from a folder of your own documents.

A pack source folder looks like::

    packs-src/hdm-hydraulics/
        pack.json        # {"name": "hdm-hydraulics", "title": "...", ...}
        pumps.md
        valves/relief-valves.md
        service-manual.pdf   # needs `pip install pypdf`
        notes.txt
        page.html

Markdown is split on headings, so every chunk knows which section it is from.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import htmltext
from .chunking import chunk_sections
from .store import PackWriter

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".html", ".htm", ".pdf"}
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$", re.M)
_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)


def _front_matter(text: str) -> tuple[dict, str]:
    """Split a leading YAML-style '---' block (used by MDN, Jekyll, Hugo...) off the text.
    Only simple 'key: value' lines are read; no YAML library needed."""
    m = _FRONT_MATTER.match(text)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t", "-")):
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip("'\"")
    return meta, text[m.end():]


def _md_sections(text: str) -> tuple[str | None, list[tuple[str, str]]]:
    """Return (h1 title if any, [(heading path, text)])."""
    title = None
    out: list[tuple[str, str]] = []
    stack: list[tuple[int, str]] = []
    pos = 0
    path = ""
    # '#' lines inside ``` code blocks are comments, not headings
    fences = [m.start() for m in re.finditer(r"^\s*(```|~~~)", text, re.M)]
    in_code = lambda i: sum(1 for f in fences if f < i) % 2 == 1
    for m in _MD_HEADING.finditer(text):
        if in_code(m.start()):
            continue
        body = text[pos:m.start()].strip()
        if body:
            out.append((path, body))
        level, head = len(m.group(1)), m.group(2).strip()
        if level == 1 and title is None:
            title = head
            stack = []
        else:
            stack = [(lv, h) for lv, h in stack if lv < level] + [(level, head)]
        path = " > ".join(h for _, h in stack)
        pos = m.end()
    body = text[pos:].strip()
    if body:
        out.append((path, body))
    return title, out


def _read_pdf(path: Path) -> list[tuple[str, str]]:
    """Extract selectable PDF text as page-scoped sections.

    Page boundaries are retrieval metadata: never merge adjacent pages into one
    anonymous text stream. Pages with no text layer (scans) are read with OCR when
    the OCR reader is installed, and reported as unindexed when it isn't.
    """
    try:
        from pypdf import PdfReader  # optional dependency
    except ImportError:
        print(f"  skipping {path.name}: install pypdf to index PDFs", file=sys.stderr)
        return []
    try:
        reader = PdfReader(str(path), strict=False)
    except Exception as exc:
        print(f"  warning: could not open {path.name}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return []

    sections: list[tuple[str, str]] = []
    empty_pages: list[int] = []
    failed_pages: list[tuple[int, str]] = []
    for number, page in enumerate(reader.pages, 1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            failed_pages.append((number, type(exc).__name__))
            continue
        text = re.sub(r"[ \t]+", " ", text).strip()
        # Scans often carry only a stamp like "Digitized by Google": treat that as no text.
        if len(text) >= 40:
            sections.append((f"Page {number}", text))
        else:
            empty_pages.append(number)

    from . import mineru, ocr
    # Plain extraction runs a table's cells together: read those pages again, and keep the better version.
    tables = {int(s_.split()[1]): text for s_, text in sections if mineru.looks_like_table(text)}
    if tables and mineru.available():
        try:
            read = mineru.pages(path, list(tables), scanned=False)
        except Exception as exc:
            print(f"  note: {path.name}: tables stay as plain text ({exc})", file=sys.stderr)
            read = mineru.cached(path, scanned=False)
        better = {f"Page {n}": text for n in tables if n in read and (text := mineru.with_tables(tables[n], read[n]))}
        sections = [(s_, better.get(s_, text)) for s_, text in sections]
        if better:
            print(f"  {path.name}: rebuilt the tables on {len(better)} page(s)", file=sys.stderr)

    ocr_used = bool(empty_pages) and ocr.available()
    if ocr_used:
        try:
            read = ocr.read_pages(path, empty_pages)
        except Exception as exc:
            print(f"  warning: {path.name}: OCR failed ({type(exc).__name__}: {exc})", file=sys.stderr)
            read, ocr_used = {}, False
        for number, text in read.items():
            if len(text.strip()) >= 20:
                sections.append((f"Page {number} (scanned; read by OCR)", text.strip()))
        done = {n for n, t in read.items() if len(t.strip()) >= 20}
        if done:
            print(f"  {path.name}: read {len(done)} scanned page(s) with OCR", file=sys.stderr)
        empty_pages = [n for n in empty_pages if n not in done]
        sections.sort(key=lambda s_: int(re.match(r"Page (\d+)", s_[0]).group(1)))
    elif empty_pages:
        print(f"  note: {path.name}: install the OCR reader (Library → Install readers) to read scanned pages",
              file=sys.stderr)

    if empty_pages:
        print(
            f"  note: {path.name}: {len(empty_pages)} page(s) had no selectable text"
            + ("; OCR found no readable text on them" if ocr_used else " (possibly scanned/image-only); OCR was not performed")
            + ". Pages: "
            + ", ".join(map(str, empty_pages[:20]))
            + (" ..." if len(empty_pages) > 20 else ""),
            file=sys.stderr,
        )
    if failed_pages:
        print(
            f"  warning: {path.name}: text extraction failed on "
            + ", ".join(f"{n} ({kind})" for n, kind in failed_pages[:20]),
            file=sys.stderr,
        )
    if not sections:
        print(f"  warning: {path.name}: no searchable text extracted; this PDF contributes no indexed content.",
              file=sys.stderr)
    return sections


def load_document(path: Path) -> tuple[str, list[tuple[str, str]]]:
    """Return (title, [(section, text)]) for one source file."""
    ext = path.suffix.lower()
    fallback = path.stem.replace("-", " ").replace("_", " ").strip().title()
    if path.stem.lower() in {"index", "readme"}:
        fallback = path.parent.name.replace("-", " ").replace("_", " ").strip().title() or fallback
    if ext in {".md", ".markdown"}:
        meta, text = _front_matter(path.read_text(encoding="utf-8-sig", errors="replace"))
        h1, secs = _md_sections(text)
        return meta.get("title") or h1 or fallback, secs
    if ext in {".html", ".htm"}:
        title, secs = htmltext.extract(path.read_text(encoding="utf-8-sig", errors="replace"))
        return title or fallback, secs
    if ext == ".pdf":
        return fallback, _read_pdf(path)
    return fallback, [("", path.read_text(encoding="utf-8-sig", errors="replace"))]


def read_manifest(src: Path) -> dict:
    mf = src / "pack.json"
    manifest = json.loads(mf.read_text(encoding="utf-8-sig")) if mf.exists() else {}
    manifest.setdefault("name", src.name)
    manifest.setdefault("title", manifest["name"])
    manifest.setdefault("version", "0.1.0")
    return manifest


def build(src: str, out: str, overwrite: bool = False) -> Path:
    src_path = Path(src)
    if not src_path.is_dir():
        raise NotADirectoryError(src)
    writer = PackWriter(out, read_manifest(src_path), overwrite=overwrite)
    try:
        for f in sorted(src_path.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in TEXT_EXT:
                continue
            try:
                title, secs = load_document(f)
            except OSError as e:  # blocked by the virus scanner, or open elsewhere: the other files still count
                print(f"  left out, Windows won't open it: {f.relative_to(src_path)} ({e.strerror})", file=sys.stderr)
                continue
            chunks = chunk_sections(secs)
            writer.add_doc(title, str(f.relative_to(src_path)), chunks)
            print(f"  + {f.relative_to(src_path)} ({len(chunks)} chunks)", file=sys.stderr)
        return writer.close()
    except BaseException:
        writer.abort()
        raise
