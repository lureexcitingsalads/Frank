"""Show original pages, pictures included, straight from the .zim files.

A pack built from a ZIM is the *search index*; the ZIM itself still holds the
complete pages with their images, styles and links. The UI's "Open page"
button serves those pages at /zim/<pack>/<path>, like the Kiwix reader does,
so relative links (images, next chapter, other articles) just work.

The ZIM must still be on disk (in the library folders). If it was deleted,
Frank falls back to the plain-text reader.
"""

from __future__ import annotations

import collections
import re
import threading
from pathlib import Path
from urllib.parse import quote

from . import library, zim as zim_mod

_DATE = re.compile(r"_\d{4}-\d{2}$")


class ZimShelf:
    def __init__(self, packs_dir: Path):
        self.packs_dir = Path(packs_dir)
        self._open: dict[str, tuple] = {}  # zim filename -> (Archive, Lock)
        self._lock = threading.Lock()
        self.misses: collections.deque = collections.deque(maxlen=300)  # (zim, path) not found
        self.hits = collections.Counter()  # zim -> files served

    def find_file(self, filename: str) -> Path | None:
        for root in library.library_roots(self.packs_dir):
            p = root / filename
            if p.is_file():
                return p
        return None

    def _archive(self, filename: str):
        with self._lock:
            if filename in self._open:
                return self._open[filename]
            path = self.find_file(filename)
            if not path or not library.libzim_installed():
                return None
            from libzim.reader import Archive
            entry = (Archive(str(path)), threading.Lock())
            self._open[filename] = entry
            return entry

    def close_file(self, filename: str) -> None:
        """Release a ZIM (before deleting it: Windows locks open files)."""
        with self._lock:
            self._open.pop(filename, None)

    # -- mapping packs <-> zims -------------------------------------------
    @staticmethod
    def zim_of(meta: dict) -> str | None:
        src = meta.get("source", "")
        return src if src.endswith(".zim") else None

    @staticmethod
    def page_path(meta: dict, source: str | None) -> str | None:
        """The page's path inside its ZIM, recovered from the stored source link."""
        zim_file = ZimShelf.zim_of(meta)
        if not zim_file or not source:
            return None
        if source.startswith(zim_file + "/"):
            return source[len(zim_file) + 1:]
        site = zim_mod.profile(_DATE.sub("", Path(zim_file).stem)).get("site")
        if site and source.startswith(site):
            return source[len(site):]
        return None

    def view_url(self, pack_name: str, meta: dict, source: str | None) -> str | None:
        path = self.page_path(meta, source)
        zim_file = self.zim_of(meta)
        if path is None or not zim_file or not self.find_file(zim_file):
            return None
        return f"/zim/{quote(pack_name)}/{quote(path)}"

    # -- serving -----------------------------------------------------------
    def _resolve(self, zim, path: str, query: str = ""):
        """The entry a request means: main page for '', redirects followed. (entry, its real path) or None."""
        candidates = [path]
        if query:
            candidates.insert(0, f"{path}?{query}")
        if "%" not in path:
            candidates.append(quote(path))
        for p in candidates:
            try:
                entry = zim.main_entry if p in ("", "/") else zim.get_entry_by_path(p)
                for _ in range(10):  # follow redirects
                    if not entry.is_redirect:
                        break
                    entry = entry.get_redirect_entry()
                return entry, entry.path
            except (KeyError, RuntimeError):
                continue
        return None

    def target(self, zim_file: str, path: str, query: str = "") -> str | None:
        """Where a request really lives. A page must be shown at its own path, or its relative
        links (pictures, styles, next page) point to the wrong place. This is what broke
        iFixit: its home page lives a folder deeper than the address it was shown at."""
        opened = self._archive(zim_file)
        if not opened:
            return None
        zim, lock = opened
        with lock:
            found = self._resolve(zim, path, query)
        return found[1] if found else None

    def get(self, zim_file: str, path: str, query: str = "") -> tuple[bytes, str] | None:
        opened = self._archive(zim_file)
        if not opened:
            return None
        zim, lock = opened
        with lock:
            found = self._resolve(zim, path, query)
            if found:
                item = found[0].get_item()
                self.hits[zim_file] += 1
                return bytes(item.content), item.mimetype
        self.misses.append((zim_file, path + (f"?{query}" if query else "")))
        return None
