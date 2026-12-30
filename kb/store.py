"""The .kbpack file format: one SQLite database per knowledge pack.

Tables
------
meta(key, value)          manifest fields (name, title, version, license, ...)
docs(id, title, source)   one row per article / file
chunks (FTS5)             title, section, body, doc_id — BM25-searchable
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

FORMAT_VERSION = "1"

_SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE docs(id INTEGER PRIMARY KEY, title TEXT NOT NULL, source TEXT);
CREATE VIRTUAL TABLE chunks USING fts5(
    title, section, body, doc_id UNINDEXED,
    tokenize = 'porter unicode61 remove_diacritics 2'
);
"""

# Column weights for bm25(): a match in the title counts far more than in the body.
_BM25 = "bm25(chunks, 3.0, 1.5, 1.0)"


def check_free_space(folder, needed_bytes: float, what: str) -> None:
    """Fail early with a clear message instead of hours later with a full disk."""
    import shutil
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free
    if free < needed_bytes:
        raise SystemExit(
            f"error: not enough free disk space for {what}: about {needed_bytes / 1e9:.0f} GB needed, "
            f"{free / 1e9:.0f} GB free on the drive holding {folder}. Free up space (for example delete "
            f"downloads whose packs are already built) and try again.")


# Packs bigger than this skip the final full 'optimize' merge: on a ~40 GB
# Wikipedia pack it would need about as much free space again and hours more,
# for a small speed gain. FTS5's automatic merging keeps searches fast anyway.
OPTIMIZE_MAX_CHUNKS = 3_000_000


def _quote(term: str) -> str:
    return '"' + term.replace('"', "") + '"'


class PackWriter:
    """Builds a pack into ``<out>.partial`` and renames it into place on success,
    so an interrupted multi-hour Wikipedia build never leaves a broken pack."""

    def __init__(self, out: str | os.PathLike, manifest: dict, overwrite: bool = False):
        self.out = Path(out)
        if self.out.exists() and not overwrite:
            raise FileExistsError(f"{self.out} exists (use --overwrite)")
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.tmp = self.out.with_suffix(self.out.suffix + ".partial")
        if self.tmp.exists():
            try:
                self.tmp.unlink()
            except PermissionError:
                raise SystemExit(
                    f"error: {self.tmp.name} is still open in another program: most likely an earlier build of this "
                    "pack that kept running after Frank was closed. Restart the PC (or end leftover 'python' "
                    "processes in Task Manager), then build again.")
        self.manifest = dict(manifest)
        # Keep SQLite's scratch files next to the pack instead of the system
        # temp folder (usually C:), which can fill up on a big Wikipedia build.
        scratch = self.out.parent / ".tmp"
        scratch.mkdir(exist_ok=True)
        for var in ("SQLITE_TMPDIR", "TMP", "TEMP", "TMPDIR"):
            os.environ[var] = str(scratch)
        self.conn = sqlite3.connect(self.tmp)
        self.conn.executescript(
            "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-200000;"
        )
        self.conn.executescript(_SCHEMA)
        self.n_docs = 0
        self.n_chunks = 0
        self._pending = 0

    def add_doc(self, title: str, source: str | None, chunks: list[tuple[str, str]]) -> None:
        if not chunks:
            return
        cur = self.conn.execute("INSERT INTO docs(title, source) VALUES (?, ?)", (title, source))
        doc_id = cur.lastrowid
        self.conn.executemany(
            "INSERT INTO chunks(title, section, body, doc_id) VALUES (?, ?, ?, ?)",
            [(title, section, body, doc_id) for section, body in chunks],
        )
        self.n_docs += 1
        self.n_chunks += len(chunks)
        self._pending += 1
        if self._pending >= 5000:
            self.conn.commit()
            self._pending = 0

    def close(self) -> Path:
        meta = {
            **self.manifest,
            "format_version": FORMAT_VERSION,
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "doc_count": str(self.n_docs),
            "chunk_count": str(self.n_chunks),
        }
        self.conn.executemany(
            "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
            [(k, v if isinstance(v, str) else json.dumps(v)) for k, v in meta.items()],
        )
        self.conn.commit()
        if self.n_chunks <= OPTIMIZE_MAX_CHUNKS:
            self.conn.execute("INSERT INTO chunks(chunks) VALUES ('optimize')")
            self.conn.commit()
        self.conn.close()
        # Windows Defender, search indexing, or another short-lived reader can
        # briefly hold a just-built pack. Retry atomic replacement before failing.
        for attempt in range(8):
            try:
                os.replace(self.tmp, self.out)
                break
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(0.25 * (attempt + 1))
        return self.out

    def abort(self) -> None:
        try:
            self.conn.close()
        finally:
            if self.tmp.exists():
                self.tmp.unlink()


@dataclass
class Hit:
    pack: str
    title: str
    section: str
    body: str
    source: str | None
    score: float  # raw bm25 (lower = better) within its own pack
    rowid: int = 0


class Pack:
    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)
        self.conn = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, check_same_thread=False)
        self.meta = dict(self.conn.execute("SELECT key, value FROM meta"))
        self.name = self.meta.get("name") or self.path.stem
        try:
            self.weight = float(self.meta.get("weight", "1.0"))
        except ValueError:
            self.weight = 1.0
        self.n_chunks = int(self.meta.get("chunk_count") or 0) or self.conn.execute(
            "SELECT count(*) FROM chunks").fetchone()[0]
        self._df: dict[str, int] = {}
        self._meaning = False  # not looked for yet (see meaning())

    def meaning(self):
        """This pack's meaning index (kb/meaning.py), or None if it has none that fits this build."""
        if self._meaning is False:
            from . import meaning
            self._meaning = meaning.open_for(self.path, self.meta)
        return self._meaning

    def drop_meaning(self) -> None:
        """Let go of the meaning index file (it's being replaced); the next search looks again."""
        m, self._meaning = self._meaning, False
        if m:
            m.close()

    def article_passage(self, first_rowid: int, terms: list[str], limit: int = 40) -> Hit | None:
        """The passage of the article starting at ``first_rowid`` that has the most of ``terms``
        (its opening passage if none has more)."""
        try:
            rows = self.conn.execute(
                "SELECT rowid, title, section, body, doc_id FROM chunks WHERE rowid >= ? AND rowid < ? ORDER BY rowid",
                (first_rowid, first_rowid + limit)).fetchall()
            if not rows:
                return None
            doc = rows[0][4]
            rows = [r for r in rows if r[4] == doc]
            src = self.conn.execute("SELECT source FROM docs WHERE id = ?", (doc,)).fetchone()
        except sqlite3.ProgrammingError:
            return None
        want = set(terms)
        def score(r):
            words = set(re.findall(r"[\w][\w'\-]*", (r[2] + " " + r[3]).lower()))
            return len(want & words)
        best = max(rows, key=lambda r: (score(r), -r[0]))
        return Hit(self.name, best[1], best[2], best[3], src[0] if src else None, 0.0, best[0])

    def doc_freq(self, term: str) -> int:
        """How many chunks contain ``term`` (cached). 0 if the pack was closed meanwhile."""
        if term not in self._df:
            try:
                self._df[term] = self.conn.execute(
                    "SELECT count(*) FROM chunks WHERE chunks MATCH ?", (_quote(term),)
                ).fetchone()[0]
            except sqlite3.ProgrammingError:  # closed for a rebuild while a question was searching
                return 0
        return self._df[term]

    def rows_matching(self, term: str, rowids: list[int], columns: str) -> set[int]:
        """Which of ``rowids`` contain ``term`` in the given FTS columns."""
        if not rowids:
            return set()
        marks = ",".join("?" * len(rowids))
        q = f"{{{columns}}} : {_quote(term)}"
        try:
            return {r for (r,) in self.conn.execute(
                f"SELECT rowid FROM chunks WHERE chunks MATCH ? AND rowid IN ({marks})", (q, *rowids))}
        except sqlite3.ProgrammingError:
            return set()

    def search(self, fts_query: str, k: int = 8) -> list[Hit]:
        # FTS5's hidden rank column is optimized for ORDER BY rank LIMIT.
        # Supplying the BM25 weights through rank MATCH preserves our title/section
        # weighting while allowing FTS5 to stop early instead of sorting every match.
        try:
            rows = self.conn.execute(
                """SELECT c.title, c.section, c.body, d.source, rank AS s, c.rowid
                    FROM chunks c JOIN docs d ON d.id = c.doc_id
                    WHERE chunks MATCH ? AND rank MATCH 'bm25(3.0,1.5,1.0)'
                    ORDER BY rank LIMIT ?""",
                (fts_query, k),
            ).fetchall()
        except sqlite3.ProgrammingError:  # closed for a rebuild or delete: skip it this time
            return []
        return [Hit(self.name, t, sec, b, src, s, r) for t, sec, b, src, s, r in rows]

    def close(self) -> None:
        self.drop_meaning()
        self.conn.close()
