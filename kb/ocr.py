"""Read scanned PDF pages (images of text) so they can be searched.

Uses two pip packages that install into Frank's own Python, so a USB drive stays
self-contained: pypdfium2 turns a page into an image, RapidOCR (ONNX runtime, CPU) reads
the text. Pages are read in column order, which matters for magazines: plain top-to-bottom
order would interleave the lines of side-by-side columns.

Results are cached per page, so a long job (hundreds of magazine issues) that is stopped
carries on where it left off, and rebuilding a pack never reads the same page twice.
"""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

from . import mineru, settings

DPI = 300           # tested on 1980s magazine scans: 150 dpi merged words and dropped 25% of
                    # the text; 300 read it; 400 was slower and no better
MIN_CONFIDENCE = 0.5
_engine = None
_costs: dict[str, float] | None = None


def available() -> bool:
    """Can Frank read scanned pages at all, with either reader?"""
    return small_reader() or mineru.available()


def small_reader() -> bool:
    importlib.invalidate_caches()
    return all(importlib.util.find_spec(m) is not None for m in ("pypdfium2", "rapidocr_onnxruntime"))


def _cache_dir() -> Path:
    return settings.DATA_DIR / "ocr-cache"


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


# -- tidying the text --------------------------------------------------------------------
# The OCR model often leaves out spaces in English ("bladewithmanyteeth"), and search can't
# find a word inside a run like that. Runs that aren't words are split at the most likely word
# boundaries (Zipf word costs, the method of the wordninja package, whose word list ships with
# Frank in kb/data, MIT licence). Lines that are mostly not words (photo labels, ad fine print) are dropped.
# The list is bundled rather than installed: wordninja has no ready-built package, and the drive's
# portable Python can't build one (no setuptools), which used to make the whole reader install fail.
WORD_LIST = Path(__file__).resolve().parent / "data" / "wordninja_words.txt.gz"


def _word_costs() -> dict[str, float]:
    global _costs
    if _costs is None:
        _costs = {}
        try:
            words = gzip.decompress(WORD_LIST.read_bytes()).decode("utf-8").split()
            _costs = {w: math.log((i + 1) * math.log(len(words))) for i, w in enumerate(words)}
        except OSError:
            pass
    return _costs


def _known(w: str) -> bool:
    return w.lower() in _word_costs()


def split_run(tok: str) -> str:
    """'bladewithmanyteeth' -> 'blade with many teeth'; real words and unsplittable junk unchanged."""
    costs = _word_costs()
    if len(tok) < 8 or not costs or tok.lower() in costs:
        return tok
    s, longest = tok.lower(), 20
    best = [(0.0, 0)]
    for i in range(1, len(s) + 1):
        best.append(min((best[j][0] + costs.get(s[j:i], 9e99), j) for j in range(max(0, i - longest), i)))
    parts, i = [], len(s)
    while i > 0:
        j = best[i][1]
        parts.append(tok[j:i])
        i = j
    parts.reverse()
    if len(parts) < 2 or best[-1][0] >= 9e99 or any(len(p) == 1 and p.lower() not in "ai" for p in parts):
        return tok
    return " ".join(parts)


_SMALL = set("the and of to in is for with that on as at by from or it are was be this not you can".split())


def _surely_glued(parts: list[str]) -> bool:
    """'widespreadintropical', 'thepoison' or 'survivalsituations', but not 'decoction' or 'flowerhead'."""
    if any(len(p) < 3 and p.lower() not in _SMALL for p in parts):
        return False
    small = [p.lower() in _SMALL for p in parts]
    return (len(parts) == 2 and (small[0] and len(parts[0]) > 2 and len(parts[1]) > 3 or min(map(len, parts)) >= 7)
            or len(parts) > 2 and any(small) and all(s or len(p) > 3 for s, p in zip(small, parts)))


def mend_numbers(text: str) -> str:
    """What scans do to fractions and decimals: a printed 1½ comes out as 11/2 or 11/zin, and 1.5 as 1·5."""
    text = re.sub(r"(?<=\d)·(?=\d)", ".", text)
    text = re.sub(r"(?<=\d)/[zZ₂](?=\s?(?:in|ft|cm|m|km|hours?|pints?|miles?|lb|oz)\b|[)\s,.])", "/2", text)
    return re.sub(r"(?<![\d/.,])(\d{1,2})(1/2|[13]/4)(?![\d/])", r"\1 \2", text)


def split_runs(text: str) -> str:
    """Put spaces back where words ran together. Where that is rare, the page is spaced properly and an
    unknown long word is just that (Heimlich, decoction, a plant's name): only sure cases are split."""
    text = mend_numbers(text)
    if not _word_costs():
        return text
    words = re.findall(r"[A-Za-z]{2,}", text)
    split = {w: s for w in set(words) if (s := split_run(w)) != w}
    if sum(w in split for w in words) < 0.05 * len(words):
        split = {w: s for w, s in split.items() if _surely_glued(s.split())}
    return re.sub(r"[A-Za-z]+", lambda m: split.get(m.group(0), m.group(0)), text)


def tidy(text: str) -> str:
    if not _word_costs():
        return text
    out = []
    for line in split_runs(text).splitlines():
        words = [w for w in re.findall(r"[A-Za-z]+", line) if len(w) > 1]
        if not words:
            if len(line.strip()) >= 8:
                out.append(line)  # numbers worth keeping: measurements, phone numbers, tables
            continue
        if sum(_known(w) for w in words) / len(words) < 0.3:
            continue  # strict enough for ad fine print and photo labels, not garbled sentences
        out.append(line)
    # words broken across lines: "turpen-" + "tine" -> "turpentine", but "general-" + "purpose" stays
    joined = "\n".join(out)
    return re.sub(r"\b([a-z]{2,})[-.]\n([a-z]{2,})\b",
                  lambda m: m.group(1) + m.group(2) if _known(m.group(1) + m.group(2))
                  else f"{m.group(1)}-\n{m.group(2)}", joined)


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def read_pages(path: Path, pages: list[int]) -> dict[int, str]:
    """Read the given 1-based page numbers of a scanned PDF. Returns {page: text}; cached on disk.

    When MinerU is on the drive both readers do every page: MinerU's version has the better order and
    tables, and what it left out (once all nine steps of an instruction) is put back from the other.
    Pages the small reader did before MinerU came stay as they are: adding one file rebuilds a pack, and
    that must not read a 600-page book again."""
    better = mineru.cached(path, scanned=True)
    cache_file = _cache_dir() / f"{file_key(path)}-{DPI}.json"  # a new resolution reads pages again
    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    new = [n for n in pages if n not in better and str(n) not in cache]
    if new and mineru.available():
        try:
            better.update(mineru.pages(path, new))
        except Exception as exc:
            print(f"  note: {path.name}: MinerU couldn't read it ({exc}); using the small reader", file=sys.stderr)
            better.update(mineru.cached(path, scanned=True))  # what it did finish
    todo = [n for n in pages if str(n) not in cache] if small_reader() else []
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
    small = {n: tidy(cache.get(str(n), "")) for n in pages}  # cached raw, so better tidying needs no re-read
    return {n: mineru.with_dropped(better[n], small[n]) if n in better else small[n] for n in pages}
