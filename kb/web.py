"""Live web search through your own search server (SearXNG), with offline copies of what it used.

Your downloaded library stays the trusted source. While this PC is online, Frank also asks your
search server, reads the best few pages and adds their most relevant passages *after* the
library's, marked "web, not reviewed". The answer prompt tells the model to prefer the library and
to say so when the two disagree.

Every web page whose passage reaches an answer is saved straight into ``frank-web.kbpack``. That
pack is searched like any other (ranked below your library), so what Frank read online is still
there when the internet isn't. On the Research page, **Keep** makes a saved page trusted (it moves
to the researched pages pack) and **Remove** deletes it.

Privacy: the question text goes to your own search server, which passes it on to the search
engines it is set up to use. Pages are fetched from this PC; robots.txt is respected.
Urgent (emergency) questions skip the web: they are answered at once from the library.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

from . import research, settings
from .store import Hit, _SCHEMA, FORMAT_VERSION

PACK_NAME = "frank-web"
WEIGHT = 0.7          # below the library (1.0): a saved web page never outranks an equal library passage
MAX_PAGES = 4         # pages read per question
MAX_PASSAGES = 3      # web passages added to an answer
MIN_SHARE = 0.5       # the passage must contain at least half of the question's key words
SEARCH_TIMEOUT = 5.0
PAGE_TIMEOUT = 6.0
DEADLINE = 9.0        # all page reads together; slower pages are skipped
OFFLINE_RETRY = 60.0  # after a failed search, don't try again for this long (no delay on every question)

_down_until = 0.0
_lock = threading.Lock()


class SearchServerError(RuntimeError):
    """The search server answered, but not usefully (wrong address, JSON turned off, ...)."""


# -- settings -----------------------------------------------------------------------------
def normal_url(url: str) -> str:
    """'192.168.1.20:8888/' -> 'http://192.168.1.20:8888'. Raises ValueError if it isn't an address."""
    url = str(url or "").strip().rstrip("/")
    if not url:
        return ""
    if not re.match(r"^https?://", url, re.I):
        url = "http://" + url
    u = urllib.parse.urlsplit(url)
    if not u.hostname or u.query or u.fragment:
        raise ValueError("That doesn't look like a web address, e.g. http://192.168.1.20:8888")
    if u.path.endswith("/search"):
        url = url[: -len("/search")]
    return url


def config() -> dict:
    data = settings.load()
    url = data.get("web_search_url") or ""
    return {"url": url, "on": bool(url and data.get("web_search"))}


def enabled() -> bool:
    return config()["on"]


def status() -> dict:
    return {**config(), "offline": time.time() < _down_until}


# -- the search server ---------------------------------------------------------------------
def _local_host(host: str) -> bool:
    """Home-network addresses are reached directly, never through a proxy."""
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip in ipaddress.ip_network("100.64.0.0/10")
    except ValueError:
        return "." not in host or host.endswith((".local", ".lan", ".home", ".internal", ".home.arpa", ".ts.net"))


def searx(query: str, base: str, opener=None, timeout: float = SEARCH_TIMEOUT) -> list[dict]:
    """[{url, title, snippet}] from a SearXNG server's JSON API."""
    url = base.rstrip("/") + "/search?" + urllib.parse.urlencode(
        {"q": query[:300], "format": "json", "safesearch": "1"})
    if opener is None:
        host = urllib.parse.urlsplit(base).hostname or ""
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if _local_host(host) \
            else urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": research.UA, "Accept": "application/json"})
    try:
        with opener.open(req, timeout=timeout) as r:
            raw = r.read(3_000_000)
    except urllib.error.HTTPError as e:
        if e.code in (403, 404, 405):
            raise SearchServerError(
                f"the search server said {e.code}. If it's SearXNG, turn on JSON results: in its settings.yml, "
                f"under 'search:' → 'formats:', add '- json', then restart it.") from e
        if e.code == 429:
            raise SearchServerError("the search server is limiting requests (429). In SearXNG's settings.yml, "
                                    "set server: limiter: false for use on your home network.") from e
        raise SearchServerError(f"the search server said {e.code}") from e
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except ValueError as e:
        raise SearchServerError("the search server didn't send search results. Check the address: "
                                "it should be your SearXNG's main page address.") from e
    out, seen = [], set()
    for r in data.get("results") or []:
        link = str(r.get("url") or "")
        if not link.startswith("https://") or link in seen:
            continue
        seen.add(link)
        out.append({"url": link, "title": str(r.get("title") or link)[:200],
                    "snippet": str(r.get("content") or "")[:400]})
    return out


def test(url: str, opener=None) -> dict:
    """For the Test button: does this address answer searches?"""
    base = normal_url(url)
    t = time.time()
    results = searx("water purification", base, opener=opener)
    return {"ok": bool(results), "results": len(results), "seconds": round(time.time() - t, 1),
            "message": (f"Works: {len(results)} results in {time.time() - t:.1f} s." if results else
                        "The server answered but found nothing. Check that it has search engines turned on "
                        "and that this computer and the server are online.")}


# -- reading pages -------------------------------------------------------------------------
class _PageFetcher(research.Fetcher):
    """Any https site, robots.txt respected (cached across questions), short timeouts."""
    timeout = PAGE_TIMEOUT
    _shared: dict = {}
    _shared_since = time.time()

    def __init__(self, opener=None):
        super().__init__(set(), getattr(opener, "open", opener))  # an opener object or its open function
        if time.time() - _PageFetcher._shared_since > 3600 or len(_PageFetcher._shared) > 500:
            _PageFetcher._shared.clear()  # robots.txt changes, and an unreachable one shouldn't block forever
            _PageFetcher._shared_since = time.time()
        self._robots = _PageFetcher._shared

    def allowed(self, url: str) -> bool:
        u = urllib.parse.urlsplit(url)
        return u.scheme == "https" and bool(u.hostname)


def read_page(url: str, opener=None) -> dict | None:
    f = _PageFetcher(opener)
    try:
        data, ctype, final = f._get(url)
    finally:
        host = urllib.parse.urlsplit(url).hostname
        if host in f._robots and f._robots[host] is None:
            del f._robots[host]  # robots.txt unreachable just now: ask again next time
    if ctype and "html" not in ctype.lower():
        return None  # PDFs, images, feeds: not read live
    m = re.search(r"charset=([\w-]+)", ctype or "")
    try:
        html = data.decode(m.group(1) if m else "utf-8", "replace")
    except LookupError:
        html = data.decode("utf-8", "replace")
    return research._page(html, final, urllib.parse.urlsplit(final).hostname or "")


def best_passage(words: list[str], page: dict) -> tuple[float, str, str]:
    """The page's most relevant chunk as (share of key words, section, text)."""
    from .chunking import chunk_sections
    best = (0.0, "", "")
    for section, body in chunk_sections(page["sections"]):
        s = research.relevance(words, f"{page['title']} {section} {body}")
        if s > best[0]:
            best = (s, section, body)
    return best


# -- the offline copy (frank-web.kbpack) --------------------------------------------------
def pack_path(packs_dir) -> Path:
    return Path(packs_dir) / f"{PACK_NAME}.kbpack"


def _records_dir() -> Path:
    return settings.WEB_DIR / "pages"


def _open(packs_dir) -> sqlite3.Connection:
    path = pack_path(packs_dir)
    new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    if new:
        conn.executescript(_SCHEMA)
        conn.executemany("INSERT INTO meta(key, value) VALUES (?, ?)", list({
            "name": PACK_NAME, "title": "Saved from the web (not reviewed)",
            "description": "Web pages Frank read online while answering your questions, saved for offline use. "
                           "Not reviewed: your downloaded library is the trusted source",
            "license": "Each page belongs to its website; saved for personal reference",
            "weight": str(WEIGHT), "format_version": FORMAT_VERSION, "version": "live",
        }.items()))
    return conn


def _update_counts(conn: sqlite3.Connection) -> None:
    docs = conn.execute("SELECT count(*) FROM docs").fetchone()[0]
    chunks = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    conn.executemany("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
                     [("doc_count", str(docs)), ("chunk_count", str(chunks)),
                      ("built_at", time.strftime("%Y-%m-%dT%H:%M:%S"))])


def _delete_doc(conn: sqlite3.Connection, url: str) -> None:
    for (doc_id,) in conn.execute("SELECT id FROM docs WHERE source = ?", (url,)).fetchall():
        conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM docs WHERE id = ?", (doc_id,))


def page_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:12]


def save(packs_dir, page: dict, question: str, snippet: str = "", by: str = "answer") -> str:
    """Add (or refresh) a page in frank-web.kbpack and keep its record for the Research page."""
    from .chunking import chunk_sections
    pid = page_id(page["url"])
    fetched = time.strftime("%Y-%m-%d")
    sections = [(s, t) for s, t in page["sections"]]
    if sections:
        intro = f"Saved from {page['site']} ({page['url']}) on {fetched}. Not reviewed."
        sections[0] = (sections[0][0], intro + "\n\n" + sections[0][1])
    rec = {"id": pid, "q": question[:300], "url": page["url"], "title": page["title"], "site": page["site"],
           "fetched": fetched, "snippet": snippet[:500], "share": 0, "by": by, "sections": page["sections"]}
    with _lock:
        conn = _open(packs_dir)
        try:
            _delete_doc(conn, page["url"])
            cur = conn.execute("INSERT INTO docs(title, source) VALUES (?, ?)", (page["title"], page["url"]))
            conn.executemany("INSERT INTO chunks(title, section, body, doc_id) VALUES (?, ?, ?, ?)",
                             [(page["title"], s, b, cur.lastrowid) for s, b in chunk_sections(sections)])
            _update_counts(conn)
            conn.commit()
        finally:
            conn.close()
        d = _records_dir()
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{pid}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return pid


def saved(limit: int = 200) -> list[dict]:
    """Saved pages, newest first, without their text."""
    out = []
    for f in _records_dir().glob("*.json") if _records_dir().exists() else []:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append({k: d.get(k, "") for k in ("id", "q", "url", "title", "site", "fetched", "snippet", "by")}
                       | {"_m": f.stat().st_mtime})
        except (OSError, ValueError):
            pass
    out.sort(key=lambda d: -d.pop("_m"))
    return out[:limit]


def count() -> int:
    return len(list(_records_dir().glob("*.json"))) if _records_dir().exists() else 0


def remove(packs_dir, pid: str) -> dict | None:
    """Take a page out of frank-web.kbpack; returns its record (with text) or None."""
    if not re.fullmatch(r"[0-9a-f]{12}", pid or ""):
        return None
    f = _records_dir() / f"{pid}.json"
    with _lock:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if pack_path(packs_dir).exists():
            conn = _open(packs_dir)
            try:
                _delete_doc(conn, rec["url"])
                _update_counts(conn)
                conn.commit()
            finally:
                conn.close()
        f.unlink(missing_ok=True)
    return rec


def keep(packs_dir, pid: str) -> bool:
    """Make a saved page trusted: it moves to the researched pages (approved) and out of the web pack."""
    rec = remove(packs_dir, pid)
    if not rec:
        return False
    rec["share"] = rec.get("share") or 0
    dest = research._dir() / "approved" / f"{rec['id']}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return True


def keep_used(packs_dir, read: list, hits: list[Hit]) -> int:
    """Save the pages just read that are among the passages an answer is made from. Returns how many."""
    used, n = {h.source for h in hits if h.pack == PACK_NAME}, 0
    for page, question, body in read:
        if page["url"] in used:
            try:
                save(packs_dir, page, question, body)
                n += 1
            except (OSError, sqlite3.Error):
                pass  # it is used now; it just won't be there offline
    return n


# -- the live look-up ----------------------------------------------------------------------
def lookup(question: str, packs_dir, skip_hosts=(), opener=None, keep_pages: bool = True,
           read: list | None = None) -> tuple[list[Hit], dict]:
    """Search the web for one question. Returns (passages, info for the page). Never raises.
    keep_pages=False (a private chat): the pages are used for this answer and not saved.
    With a list in ``read`` nothing is saved here: the pages go into it, and keep_used() saves the ones that helped."""
    global _down_until
    cfg = config()
    if not cfg["on"]:
        return [], {"state": "off"}
    if time.time() < _down_until:
        return [], {"state": "offline"}
    try:
        results = searx(question, cfg["url"], opener=opener)
    except SearchServerError as e:
        return [], {"state": "error", "detail": str(e)}
    except (urllib.error.URLError, OSError, ValueError):
        _down_until = time.time() + OFFLINE_RETRY
        return [], {"state": "offline"}
    skip = set(skip_hosts)
    results = [r for r in results if urllib.parse.urlsplit(r["url"]).hostname not in skip][:MAX_PAGES]
    if not results:
        return [], {"state": "ok", "pages": 0, "searched": 0}

    words = research.key_words(question)
    pool = ThreadPoolExecutor(max_workers=len(results))
    futures = {pool.submit(read_page, r["url"], opener): r for r in results}
    done, _ = wait(futures, timeout=DEADLINE)
    pool.shutdown(wait=False, cancel_futures=True)
    found = []
    for fut in done:
        try:
            page = fut.result()
        except Exception:
            continue  # robots.txt says no, timeout, not HTML ...
        if not page:
            continue
        share, section, body = best_passage(words, page)
        if share >= MIN_SHARE:
            found.append((share, section, body, page))
    found.sort(key=lambda x: -x[0])
    hits = []
    for share, section, body, page in found[:MAX_PASSAGES]:
        try:
            if read is not None:
                read.append((page, question, body))
            elif keep_pages:
                save(packs_dir, page, question, body)
        except (OSError, sqlite3.Error):
            pass  # still use it now; it just won't be there offline
        hits.append(Hit(PACK_NAME, page["title"], section, body, page["url"], 0.0))
    return hits, {"state": "ok", "pages": len(hits), "searched": len(results)}
