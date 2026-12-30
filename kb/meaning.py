"""Meaning index: find articles by what they're about, not only by the words they share.

Keyword search can't connect "get a tick off my kid" to the article "Tick removal", or "my phone
won't charge" to "Battery (electricity)". The meaning index keeps one vector per article (its title
and opening paragraph, embedded by the same small model that ranks passages), so a question can
find the articles closest to it in meaning. Their best passages join the keyword candidates, and
the usual ranking decides what the answer uses.

Each pack gets its own ``<pack>.meaning`` file beside it; packs themselves are never rewritten. An
index made for another version of the pack, or with another embedding model, is ignored.

Big packs (Wikipedia: millions of articles) are split into clusters of similar articles, and a
question only compares itself with the articles in the few clusters nearest to it. Numbers are
stored as one byte each (int8 with a scale per article). Needs numpy, which comes with the PDF and
scan readers; without it meaning search is simply off.

Building is slow (every article goes through the embedding model), so it runs as overnight work and
resumes where it stopped: ``<pack>.meaning.partial`` holds the articles done so far.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import struct
import time
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover - depends on the PC
    np = None

SUFFIX = ".meaning"
MAGIC = b"FRANKMI1"
HEADER = 4096          # bytes reserved for the JSON header (final and partial files)
INTRO_WORDS = 120      # title + this many words of the opening passage
BATCH = 64             # articles per embedding request
SCAN = 2000            # passages read per database query while looking for article openings
FLAT_MAX = 20_000      # up to this many articles: one cluster, every article compared
PROBE = 16             # clusters searched per question in big packs
_WORD = re.compile(r"[\w][\w'\-]*", re.UNICODE)


def available() -> bool:
    return np is not None


def index_path(pack_path) -> Path:
    return Path(pack_path).with_suffix(SUFFIX)


def partial_path(pack_path) -> Path:
    return Path(pack_path).with_suffix(SUFFIX + ".partial")


def stamp(meta: dict) -> str:
    """Identifies one build of a pack: a rebuilt pack makes its old index stale."""
    return f"{meta.get('built_at', '')}|{meta.get('chunk_count', '')}|{meta.get('doc_count', '')}"


def same_model(a: str, b: str) -> bool:
    norm = lambda m: (m or "").removesuffix(":latest")
    return norm(a) == norm(b)


def _read_header(path: Path) -> dict | None:
    try:
        with open(path, "rb") as f:
            raw = f.read(HEADER)
    except OSError:
        return None
    if len(raw) < 12 or raw[:8] != MAGIC:
        return None
    n = struct.unpack("<I", raw[8:12])[0]
    try:
        return json.loads(raw[12:12 + n].decode("utf-8"))
    except ValueError:
        return None


def _header_bytes(head: dict) -> bytes:
    body = json.dumps(head).encode("utf-8")
    if 12 + len(body) > HEADER:
        raise ValueError("meaning index header too large")
    return (MAGIC + struct.pack("<I", len(body)) + body).ljust(HEADER, b"\0")


def as_query(vec) -> "np.ndarray":
    q = np.asarray(vec, dtype=np.float32)
    n = float(np.linalg.norm(q))
    return q / n if n else q


def quantize(vecs) -> tuple["np.ndarray", "np.ndarray"]:
    """Unit vectors -> int8 values and one scale per vector (value * scale ~ original)."""
    v = np.asarray(vecs, dtype=np.float32)
    norms = np.linalg.norm(v, axis=1, keepdims=True)
    v = v / np.where(norms > 0, norms, 1)
    scale = np.abs(v).max(axis=1) / 127.0
    scale[scale == 0] = 1.0
    return np.round(v / scale[:, None]).astype(np.int8), scale.astype(np.float32)


# -- reading ------------------------------------------------------------------------------
class MeaningIndex:
    def __init__(self, path: Path, head: dict):
        self.path, self.head = path, head
        self.model, self.dims, self.n, self.k = head["model"], head["dims"], head["n"], head["k"]
        arrays = {}
        for name, (dtype, shape, offset) in head["arrays"].items():
            arrays[name] = np.memmap(path, dtype=dtype, mode="r", offset=offset, shape=tuple(shape)) \
                if int(np.prod(shape)) else np.zeros(shape, dtype=dtype)
        self.centroids, self.starts = arrays["centroids"], arrays["starts"]
        self.rowids, self.scales, self.vecs = arrays["rowid"], arrays["scale"], arrays["vec"]

    def search(self, q: "np.ndarray", n: int = 4, probe: int = PROBE) -> list[tuple[float, int]]:
        """The ``n`` articles nearest to unit vector ``q``: [(similarity, first passage rowid)]."""
        if self.n == 0 or q.shape[0] != self.dims:
            return []
        if self.k <= probe:
            clusters = range(self.k)
        else:
            near = self.centroids @ q
            clusters = np.argpartition(-near, probe)[:probe]
        sims, rows = [], []
        for c in clusters:
            a, b = int(self.starts[c]), int(self.starts[c + 1])
            if b > a:
                sims.append((self.vecs[a:b].astype(np.float32) @ q) * self.scales[a:b])
                rows.append(self.rowids[a:b])
        if not sims:
            return []
        sims, rows = np.concatenate(sims), np.concatenate(rows)
        top = np.argsort(-sims)[:n]
        return [(float(sims[i]), int(rows[i])) for i in top]

    def close(self) -> None:
        for name in ("centroids", "starts", "rowids", "scales", "vecs"):
            m = getattr(self, name, None)
            mm = getattr(m, "_mmap", None)
            setattr(self, name, None)
            if mm is not None:
                try:
                    mm.close()
                except (BufferError, ValueError):
                    pass  # still in use by a search: freed when it finishes


def open_for(pack_path, meta: dict) -> MeaningIndex | None:
    """The pack's meaning index if numpy is here and the index matches this build of the pack."""
    if np is None:
        return None
    path = index_path(pack_path)
    head = _read_header(path) if path.exists() else None
    if not head or head.get("stamp") != stamp(meta) or head.get("kind") != "final":
        return None
    try:
        return MeaningIndex(path, head)
    except (OSError, ValueError, KeyError):
        return None


def status(pack_path, meta: dict) -> dict:
    """For the Library page: ready, partly built (with progress), stale or not built."""
    docs = int(meta.get("doc_count") or 0)
    head = _read_header(index_path(pack_path)) if index_path(pack_path).exists() else None
    if head and head.get("stamp") == stamp(meta):
        return {"state": "ready", "done": head.get("n", 0), "docs": docs, "model": head.get("model")}
    part = partial_path(pack_path)
    phead = _read_header(part) if part.exists() else None
    if phead and phead.get("stamp") == stamp(meta) and phead.get("dims"):
        rec = 12 + phead["dims"]
        done = max(0, (part.stat().st_size - HEADER) // rec)
        return {"state": "partial", "done": done, "docs": docs, "model": phead.get("model")}
    return {"state": "stale" if head else "none", "done": 0, "docs": docs}


# -- building -----------------------------------------------------------------------------
def _intro_text(title: str, body: str) -> str:
    return f"{title}. " + " ".join((body or "").split()[:INTRO_WORDS])


def _openings(conn, after: int, prev_doc):
    """Yield (rowid, doc_id, title, body) for each article's first passage after rowid ``after``.
    A pack stores each article's passages one after another, so a new doc_id means a new article."""
    while True:
        rows = conn.execute("SELECT rowid, doc_id, title, body FROM chunks WHERE rowid > ? ORDER BY rowid LIMIT ?",
                            (after, SCAN)).fetchall()
        if not rows:
            return
        for rowid, doc, title, body in rows:
            if doc != prev_doc:
                prev_doc = doc
                yield rowid, doc, title, body
        after = rows[-1][0]


def build(pack_path, meta: dict, embed, model: str, log=print, check=lambda: None,
          release=lambda: None) -> tuple[bool, str]:
    """Build or continue the pack's meaning index. ``embed(texts) -> vectors`` (document side,
    prefix included by the caller). ``check()`` raises to stop between batches (limits, Cancel);
    what's done is kept in the .partial file and the next run carries on from there.
    ``release()`` lets go of the pack's current index file before it's replaced (Windows)."""
    if np is None:
        return False, "numpy isn't installed (it comes with the PDF and scan readers)."
    pack_path = Path(pack_path)
    part = partial_path(pack_path)
    want = {"kind": "partial", "stamp": stamp(meta), "model": model}
    head = _read_header(part) if part.exists() else None
    if head and all(head.get(k) == v for k, v in want.items()) and head.get("dims"):
        dims = head["dims"]
        rec = 12 + dims
        size = part.stat().st_size
        whole = HEADER + (size - HEADER) // rec * rec
        if whole != size:
            with open(part, "r+b") as f:
                f.truncate(whole)  # drop a half-written article from an interrupted run
    else:
        head, dims = None, None
        part.unlink(missing_ok=True)
    total = int(meta.get("doc_count") or 0)
    conn = sqlite3.connect(f"file:{pack_path}?mode=ro", uri=True)
    try:
        done, after, prev = 0, 0, None
        if head:
            done = (part.stat().st_size - HEADER) // (12 + dims)
            if done:
                with open(part, "rb") as f:
                    f.seek(HEADER + (done - 1) * (12 + dims))
                    after = struct.unpack("<q", f.read(8))[0]
                row = conn.execute("SELECT doc_id FROM chunks WHERE rowid = ?", (after,)).fetchone()
                prev = row[0] if row else None
            log(f"  continuing: {done:,} of {total:,} articles done before")
        started, made = time.time(), 0
        batch: list[tuple[int, str]] = []
        f = open(part, "ab") if head else None
        try:
            def flush():
                nonlocal f, dims, made, done
                vecs = embed([t for _, t in batch])
                if vecs is None or len(vecs) != len(batch):
                    raise RuntimeError("the embedding model didn't answer")
                q, scale = quantize(vecs)
                if f is None:
                    dims = q.shape[1]
                    f = open(part, "wb")
                    f.write(_header_bytes({**want, "dims": dims}))
                recs = np.zeros(len(batch), dtype=[("rowid", "<i8"), ("scale", "<f4"), ("vec", "i1", (dims,))])
                recs["rowid"] = [r for r, _ in batch]
                recs["scale"], recs["vec"] = scale, q
                f.write(recs.tobytes())
                f.flush()
                made += len(batch)
                done += len(batch)
                batch.clear()
                if made % (BATCH * 50) == 0:
                    rate = made / max(1e-6, time.time() - started)
                    left = (total - done) / rate / 3600 if rate and total > done else 0
                    log(f"  {done:,} of {total:,} articles ({rate:.0f} a second, about {left:.1f} h left)")

            for rowid, _doc, title, body in _openings(conn, after, prev):
                batch.append((rowid, _intro_text(title, body)))
                if len(batch) == BATCH:
                    check()
                    flush()
            if batch:
                check()
                flush()
        finally:
            if f:
                f.close()
    finally:
        conn.close()
    if not part.exists():
        return True, "No articles to index."
    log(f"  all {done:,} articles embedded; grouping them for fast search…")
    check()
    _finalize(part, index_path(pack_path), release)
    return True, f"Meaning index ready: {done:,} articles."


def _kmeans(x: "np.ndarray", k: int, iters: int = 8, seed: int = 0) -> "np.ndarray":
    """Spherical k-means: k unit centroids for the unit rows of x."""
    rng = np.random.default_rng(seed)
    cent = x[rng.choice(len(x), k, replace=False)].copy()
    for _ in range(iters):
        assign = _nearest(x, cent)
        counts = np.bincount(assign, minlength=k)
        order = np.argsort(assign, kind="stable")
        bounds = np.minimum(np.searchsorted(assign[order], np.arange(k)), len(x) - 1)
        sums = np.add.reduceat(x[order], bounds, axis=0)
        empty = counts == 0
        if empty.any():  # a cluster nobody joined: restart it from a random article
            sums[empty] = x[rng.choice(len(x), int(empty.sum()), replace=False)]
        norms = np.linalg.norm(sums, axis=1, keepdims=True)
        cent = (sums / np.where(norms > 0, norms, 1)).astype(np.float32)
    return cent


def _nearest(x: "np.ndarray", cent: "np.ndarray", step: int = 65536) -> "np.ndarray":
    out = np.empty(len(x), dtype=np.int32)
    for i in range(0, len(x), step):
        out[i:i + step] = np.argmax(x[i:i + step] @ cent.T, axis=1)
    return out


def _finalize(part: Path, out: Path, release) -> None:
    head = _read_header(part)
    dims = head["dims"]
    dtype = np.dtype([("rowid", "<i8"), ("scale", "<f4"), ("vec", "i1", (dims,))])
    n = (part.stat().st_size - HEADER) // dtype.itemsize
    recs = np.memmap(part, dtype=dtype, mode="r", offset=HEADER, shape=(n,))
    unit = lambda r: r["vec"].astype(np.float32) * r["scale"][:, None]
    if n <= FLAT_MAX:
        k, assign, cent = 1, np.zeros(n, dtype=np.int32), np.zeros((1, dims), dtype=np.float32)
    else:
        k = int(min(4096, max(16, round(2 * n ** 0.5))))
        rng = np.random.default_rng(0)
        sample = np.sort(rng.choice(n, min(n, k * 32), replace=False))
        cent = _kmeans(unit(recs[sample]), k)
        assign = np.concatenate([_nearest(unit(recs[i:i + 200_000]), cent) for i in range(0, n, 200_000)])
    order = np.argsort(assign, kind="stable")
    starts = np.zeros(k + 1, dtype=np.int64)
    starts[1:] = np.cumsum(np.bincount(assign, minlength=k))
    arrays, offset = {}, HEADER
    for name, dt, shape in (("centroids", "<f4", (k, dims)), ("starts", "<i8", (k + 1,)), ("rowid", "<i8", (n,)),
                            ("scale", "<f4", (n,)), ("vec", "i1", (n, dims))):
        arrays[name] = [dt, list(shape), offset]
        offset += -(-int(np.prod(shape)) * np.dtype(dt).itemsize // 64) * 64
    head = {"kind": "final", "stamp": head["stamp"], "model": head["model"], "dims": dims, "n": int(n), "k": k,
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "arrays": arrays}
    tmp = out.with_suffix(SUFFIX + ".new")
    with open(tmp, "wb") as f:
        f.write(_header_bytes(head))
        def put(name, data):
            f.seek(arrays[name][2])
            f.write(np.ascontiguousarray(data, dtype=arrays[name][0]).tobytes())
        put("centroids", cent)
        put("starts", starts)
        for i in range(0, n, 200_000):  # in cluster order, a slice at a time (Wikipedia doesn't fit in memory)
            sel = recs[order[i:i + 200_000]]
            f.seek(arrays["rowid"][2] + i * 8); f.write(sel["rowid"].astype("<i8").tobytes())
            f.seek(arrays["scale"][2] + i * 4); f.write(sel["scale"].astype("<f4").tobytes())
            f.seek(arrays["vec"][2] + i * dims); f.write(np.ascontiguousarray(sel["vec"]).tobytes())
        f.truncate(offset)
    del recs, sel
    release()
    for attempt in range(40):  # a search may still hold the old index for a moment (Windows)
        try:
            os.replace(tmp, out)
            break
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.5)
            release()
    part.unlink(missing_ok=True)
    release()  # and pick up the new one
