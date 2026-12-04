"""Read scanned PDF pages (images of text) so they can be searched.

Uses two pip packages that install into Frank's own Python, so a USB drive stays
self-contained: pypdfium2 turns a page into an image, RapidOCR (ONNX runtime, CPU) reads
the text. Pages are read in column order, which matters for magazines: plain top-to-bottom
order would interleave the lines of side-by-side columns.

Results are cached per page, so a long job (hundreds of magazine issues) that is stopped
carries on where it left off, and rebuilding a pack never reads the same page twice.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

from . import settings

DPI = 150           # enough for print-size text; higher is slower for little gain
MIN_CONFIDENCE = 0.5
_engine = None


def available() -> bool:
    importlib.invalidate_caches()
    return all(importlib.util.find_spec(m) is not None for m in ("pypdfium2", "rapidocr_onnxruntime"))


def _cache_dir() -> Path:
    return settings.DATA_ROOT / "ocr-cache"


def file_key(path: Path) -> str:
    """Identify a file by its size and first megabyte: fast, and changes if the file is replaced."""
    st = path.stat()
    with open(path, "rb") as f:
        head = f.read(1 << 20)
    return hashlib.sha1(head + str(st.st_size).encode()).hexdigest()[:16]


def reading_order(boxes: list[tuple[float, float, float, float, str]], width: float) -> list[str]:
    """Order text boxes (x0, y0, x1, y1, text) as a person reads a magazine page.

    Boxes spanning most of the page (headlines) split the page into bands; within a band,
    narrower boxes are grouped into columns by where they start, read left column first.
    """
    if not boxes:
        return []
    boxes = sorted(boxes, key=lambda b: (b[1], b[0]))
    wide = lambda b: (b[2] - b[0]) > 0.6 * width
    out: list[str] = []
    band: list = []

    def flush():
        if not band:
            return
        starts = sorted(b[0] for b in band)
        cols, gap = [starts[0]], 0.12 * width
        for x in starts[1:]:
            if x - cols[-1] > gap:
                cols.append(x)

        def col_of(b):
            idx = 0
            for i, c in enumerate(cols):
                if b[0] >= c - gap / 2:
                    idx = i
            return idx
        for i in range(len(cols)):
            out.extend(b[4] for b in sorted((b for b in band if col_of(b) == i), key=lambda b: b[1]))
        band.clear()

    for b in boxes:
        if wide(b):
            flush()
            out.append(b[4])
        else:
            band.append(b)
    flush()
    return out


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def read_pages(path: Path, pages: list[int]) -> dict[int, str]:
    """OCR the given 1-based page numbers of a PDF. Returns {page: text}; cached on disk."""
    cache_file = _cache_dir() / f"{file_key(path)}.json"
    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    todo = [n for n in pages if str(n) not in cache]
    if todo:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(str(path))
        try:
            engine = _get_engine()
            for i, n in enumerate(todo, 1):
                page = pdf[n - 1]
                image = page.render(scale=DPI / 72).to_numpy()
                result, _ = engine(image)
                boxes = []
                for box, text, conf in result or []:
                    if float(conf) >= MIN_CONFIDENCE and text.strip():
                        xs, ys = [p[0] for p in box], [p[1] for p in box]
                        boxes.append((min(xs), min(ys), max(xs), max(ys), text.strip()))
                cache[str(n)] = "\n".join(reading_order(boxes, image.shape[1]))
                if i % 10 == 0 or i == len(todo):  # save as we go: a stopped job resumes here
                    cache_file.parent.mkdir(parents=True, exist_ok=True)
                    cache_file.write_text(json.dumps(cache), encoding="utf-8")
                    print(f"  OCR {path.name}: {i}/{len(todo)} pages", file=sys.stderr)
        finally:
            pdf.close()
    return {n: cache.get(str(n), "") for n in pages}
