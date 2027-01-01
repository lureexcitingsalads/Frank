"""Supervised research: while the PC is online, look up questions Frank couldn't answer
on a short list of reputable sites, and keep what it finds for the user to review.

Nothing found here is used in answers until the user approves it in the Library. Approved
pages go into the ``frank-research`` pack, each with its web address as its source, so
answers cite them like any other pack.

Deliberately not a web crawler or a general web search:
- Only the sites in SITES (or the user's own list in settings), checked by exact host,
  over HTTPS, honouring robots.txt, one request a second per site.
- Page text is stored as the site wrote it. The model never summarises or rewrites it,
  so a reviewer sees exactly what Frank will cite.
- Only the key words of a queued question leave the PC, never the whole question; the
  queue is visible and editable in the Library before anything is sent.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path

from . import htmltext, settings, toollists

PACK_NAME = "frank-research"
UA = "Frank-offline-reference/1.0 (https://github.com/lureexcitingsalads/Frank; personal research)"
MAX_BYTES = 2_000_000
MIN_SHARE = 0.6        # one passage of the page must contain at least this share of the key words
MIN_CHARS = 300

# Reputable, stable sources. "index" sites have no search Frank can use, so Frank reads their
# topic index page(s) and follows only links whose wording matches the question.
SITES = [
    {"name": "MedlinePlus (US National Library of Medicine)", "kind": "medlineplus",
     "hosts": ["wsearch.nlm.nih.gov", "medlineplus.gov"]},
    {"name": "Canadian Red Cross", "kind": "index", "hosts": ["www.redcross.ca"],
     "start": ["https://www.redcross.ca/how-we-help/emergencies-and-disasters-in-canada/types-of-emergencies"]},
    {"name": "Ready.gov (US FEMA)", "kind": "index", "hosts": ["www.ready.gov"],
     "start": ["https://www.ready.gov/be-informed", "https://www.ready.gov/kit"]},
    # Removed 2026-12-04 because their robots.txt disallows the pages Frank would read:
    # American Red Cross (redcross.org) and Government of Canada Get Prepared (getprepared.gc.ca).
    {"name": "National Center for Home Food Preservation", "kind": "index", "hosts": ["nchfp.uga.edu"],
     "start": ["https://nchfp.uga.edu/"]},
    {"name": "Wikipedia", "kind": "mediawiki", "hosts": ["en.wikipedia.org"]},
    {"name": "Wikibooks", "kind": "mediawiki", "hosts": ["en.wikibooks.org"]},
    {"name": "Tool lists on GitHub", "kind": "lists", "hosts": [toollists.HOST]},  # only for questions about their topics
]

_STOP = set("""a about above after again all also am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further had has
have having he her here hers him his how i if in into is it its just me more most my no nor not now
of off on once only or other our out over own same she should so some such than that the their them
then there these they this those through to too under until up very was we were what when where which
while who whom why will with would you your yours get got make use using best way ways need help tell
know someone something thing things happen happens""".split())
_WORD = re.compile(r"[a-z0-9][a-z0-9'-]+")


def _dir() -> Path:
    return settings.RESEARCH_DIR


def _path(name: str) -> Path:
    return _dir() / name


_lock = threading.Lock()


def _load(name: str, default):
    try:
        return json.loads(_path(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(name: str, data) -> None:
    p = _path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


_NEGATE = {"without", "no", "non", "not", "never"}
_PRONOUN = {"i", "you", "we", "they", "he", "she", "it"}


def key_words(question: str) -> list[str]:
    """The words that leave the PC: the question's topic words, without the small words around them.

    Words after "without"/"no" are left out: searching "purify water filter" for "without a filter"
    finds pages about filters. "Can" used as a verb ("how do I safely can beans") becomes "canning".
    """
    tokens = [w.strip("'-") for w in _WORD.findall(question.lower())]
    words, negated = [], False
    for i, w in enumerate(tokens):
        if w in _NEGATE:
            negated = True
            continue
        if negated:
            if w in ("a", "an", "any", "or", "and") or (w not in _STOP and len(w) > 2):
                continue  # still inside "no cell service or internet"
            negated = False
        if w == "can" and i > 0 and tokens[i - 1] in ("i", "to", "safely", "you", "we") \
                and (i + 1 == len(tokens) or tokens[i + 1] not in _PRONOUN):
            w = "canning"
        if len(w) > 2 and w not in _STOP and w not in words:
            words.append(w)
    return words[:8]


def _stem(w: str) -> str:
    """remove/removal/removing -> remov, safely -> safe, ticks -> tick."""
    for suf in ("ingly", "edly", "ing", "ed", "es", "ly", "al", "s", "e"):
        if len(w) >= len(suf) + 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def share(words: list[str], text: str) -> float:
    if not words:
        return 0.0
    low = text.lower()
    return sum(1 for w in words if _stem(w) in low) / len(words)


# -- the queue --------------------------------------------------------------------------
def queue() -> list[dict]:
    return _load("queue.json", [])


def add(question: str, reason: str = "added by you") -> bool:
    question = re.sub(r"\s+", " ", str(question or "")).strip()[:300]
    if len(key_words(question)) < 2:
        return False
    with _lock:
        q = queue()
        if any(x["q"].lower() == question.lower() for x in q):
            return False
        q.append({"q": question, "reason": reason, "added": time.strftime("%Y-%m-%d")})
        _save("queue.json", q[-100:])
    return True


def remove(question: str) -> bool:
    with _lock:
        q = queue()
        kept = [x for x in q if x["q"] != question]
        _save("queue.json", kept)
    return len(kept) != len(q)


def history() -> list[dict]:
    return _load("history.json", [])


# -- found pages ------------------------------------------------------------------------
def pending() -> list[dict]:
    out = []
    for f in sorted((_dir() / "pending").glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append({k: d[k] for k in ("id", "q", "url", "title", "site", "fetched", "snippet", "share")})
        except (OSError, ValueError, KeyError):
            pass
    return out


def approved() -> list[dict]:
    out = []
    for f in sorted((_dir() / "approved").glob("*.json")):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return out


def _seen() -> set[str]:
    return set(_load("seen.json", []))


def _mark_seen(url: str) -> None:
    s = _load("seen.json", [])
    if url not in s:
        s.append(url)
        _save("seen.json", s[-5000:])


def decide(page_id: str, keep: bool) -> bool:
    """Keep (move to approved) or discard a found page. Discarded addresses are never fetched again."""
    if not re.fullmatch(r"[0-9a-f]{12}", page_id or ""):
        return False
    src = _dir() / "pending" / f"{page_id}.json"
    with _lock:
        if not src.exists():
            return False
        if keep:
            dest = _dir() / "approved" / src.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            src.replace(dest)
        else:
            src.unlink()
    return True


def forget(page_id: str) -> bool:
    """Remove an approved page (the pack must be rebuilt afterwards)."""
    if not re.fullmatch(r"[0-9a-f]{12}", page_id or ""):
        return False
    f = _dir() / "approved" / f"{page_id}.json"
    if f.exists():
        f.unlink()
        return True
    return False


def build_pack(out: Path) -> int:
    """Build frank-research.kbpack from the approved pages. Returns the page count."""
    from .chunking import chunk_sections
    from .store import PackWriter
    pages = approved()
    digest = hashlib.sha1("".join(sorted(p["id"] for p in pages)).encode()).hexdigest()[:12]
    writer = PackWriter(out, {"name": PACK_NAME, "title": "Researched pages (approved by you)", "version": digest,
                              "description": "Pages Frank found on reputable websites for questions it couldn't "
                                             "answer, kept because you approved them",
                              "license": "Each page belongs to its website; kept for personal reference"},
                        overwrite=True)
    try:
        for p in pages:
            intro = f"From {p['site']} ({p['url']}), retrieved {p['fetched']}."
            sections = [(s, t) for s, t in p["sections"]]
            if sections:
                sections[0] = (sections[0][0], intro + "\n\n" + sections[0][1])
            writer.add_doc(p["title"], p["url"], chunk_sections(sections))
        writer.close()
    except BaseException:
        writer.abort()
        raise
    return len(pages)


# -- fetching ---------------------------------------------------------------------------
class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


class Fetcher:
    """HTTPS GETs to allowed hosts only, robots.txt respected, one request a second per host."""
    timeout = 20

    def __init__(self, hosts: set[str], opener=None, budget=None):
        self.hosts = hosts
        self.open = opener or urllib.request.build_opener().open
        self.budget = budget  # night.Budget: counts fetches, stops at the limit
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last: dict[str, float] = {}

    def allowed(self, url: str) -> bool:
        u = urllib.parse.urlsplit(url)
        return u.scheme == "https" and u.hostname in self.hosts

    def _robots_ok(self, url: str) -> bool:
        host = urllib.parse.urlsplit(url).hostname
        if host not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                raw = self._get(f"https://{host}/robots.txt", robots=False)[0]
                rp.parse(raw.decode("utf-8", "replace").splitlines())
            except urllib.error.HTTPError as e:
                rp.parse([] if e.code >= 400 and e.code < 500 and e.code not in (401, 403)
                         else ["User-agent: *", "Disallow: /"])
            except Exception:
                rp = None  # unreachable: treat as not allowed this time
            self._robots[host] = rp
        rp = self._robots[host]
        return bool(rp and rp.can_fetch(UA, url))

    def _get(self, url: str, robots: bool = True) -> tuple[bytes, str, str]:
        if not self.allowed(url):
            raise PermissionError(f"not an allowed site: {url}")
        if robots and not self._robots_ok(url):
            raise PermissionError(f"robots.txt asks robots not to read {url}")
        host = urllib.parse.urlsplit(url).hostname
        if self.budget is not None:
            self.budget.fetch(host)
        wait = self._last.get(host, 0) + 1.0 - time.time()
        if wait > 0:
            time.sleep(wait)
        self._last[host] = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with self.open(req, timeout=self.timeout) as r:
            final = r.geturl()
            if not self.allowed(final):
                raise PermissionError(f"redirected off the allowed sites: {final}")
            data = r.read(MAX_BYTES)
            ctype = r.headers.get("Content-Type", "")
        return data, ctype, final

    def text(self, url: str, robots: bool = True) -> tuple[str, str]:
        """robots=False only for documented public APIs (Wikimedia, NLM), which invite programmatic use
        and whose robots.txt is written for crawlers of their web pages."""
        data, ctype, final = self._get(url, robots=robots)
        m = re.search(r"charset=([\w-]+)", ctype)
        return data.decode(m.group(1) if m else "utf-8", "replace"), final


def _page(html: str, url: str, site: str) -> dict | None:
    title, secs = htmltext.extract(html)
    secs = [(s, re.sub(r"\n{3,}", "\n\n", t).strip()) for s, t in secs if t.strip()]
    text = "\n\n".join(t for _, t in secs)
    if len(text) < MIN_CHARS:
        return None
    if not title:  # the extractor skips <head>, so pages without an <h1> need their <title>
        import html as html_mod
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        title = " ".join(html_mod.unescape(m.group(1)).split()) if m else ""
    return {"url": url, "title": (title or url).split(" | ")[0].split(" - ")[0].strip()[:200],
            "site": site, "sections": secs, "text": text}


def _search_medlineplus(site, words, f: Fetcher, log) -> list[dict]:
    q = urllib.parse.quote_plus(" ".join(words))
    xml, _ = f.text(f"https://wsearch.nlm.nih.gov/ws/query?db=healthTopics&retmax=3&term={q}", robots=False)
    out = []
    for doc in re.findall(r"<document\b[^>]*url=\"([^\"]+)\"[^>]*>(.*?)</document>", xml, re.S):
        url, body = doc
        title = re.search(r'<content name="title">(.*?)</content>', body, re.S)
        summary = re.search(r'<content name="FullSummary">(.*?)</content>', body, re.S)
        if not summary:
            continue
        import html as html_mod
        raw = html_mod.unescape(summary.group(1))
        page = _page(f"<html><body>{raw}</body></html>", url.replace("http://", "https://"), site["name"])
        if page:
            page["title"] = re.sub(r"<[^>]+>", "", html_mod.unescape(title.group(1))) if title else page["title"]
            out.append(page)
    return out


def _search_mediawiki(site, words, f: Fetcher, log) -> list[dict]:
    host = site["hosts"][0]
    q = urllib.parse.quote_plus(" ".join(words))
    found = json.loads(f.text(f"https://{host}/w/api.php?action=query&list=search&srlimit=2&format=json&srsearch={q}",
                              robots=False)[0])
    out = []
    for hit in found.get("query", {}).get("search", []):
        t = urllib.parse.quote(hit["title"])
        data = json.loads(f.text(f"https://{host}/w/api.php?action=query&prop=extracts&explaintext=1"
                                 f"&exsectionformat=wiki&format=json&redirects=1&titles={t}", robots=False)[0])
        for pg in data.get("query", {}).get("pages", {}).values():
            extract = pg.get("extract") or ""
            secs, name, buf = [], "", []
            for line in extract.splitlines():
                m = re.match(r"^=+\s*(.+?)\s*=+$", line)
                if m:
                    secs.append((name, "\n".join(buf).strip()))
                    name, buf = m.group(1), []
                else:
                    buf.append(line)
            secs.append((name, "\n".join(buf).strip()))
            secs = [(s, t_) for s, t_ in secs if t_ and s.lower() not in ("see also", "references", "external links",
                                                                           "further reading", "notes")]
            text = "\n\n".join(t_ for _, t_ in secs)
            if len(text) >= MIN_CHARS:
                url = f"https://{host}/wiki/{urllib.parse.quote(pg['title'].replace(' ', '_'))}"
                out.append({"url": url, "title": pg["title"], "site": site["name"], "sections": secs, "text": text})
    return out


def _search_index(site, words, f: Fetcher, log) -> list[dict]:
    candidates: dict[str, float] = {}
    for start in site.get("start", []):
        try:
            html, final = f.text(start)
        except Exception as e:
            log(f"    {site['name']}: couldn't read {start} ({e})")
            continue
        p = _Links()
        p.feed(html)
        for href, label in p.links:
            url = urllib.parse.urljoin(final, href).split("#")[0]
            if not f.allowed(url) or url == final:
                continue
            path_words = urllib.parse.unquote(urllib.parse.urlsplit(url).path).replace("-", " ").replace("_", " ")
            score = share(words, f"{label} {path_words}")
            if score > 0:
                candidates[url] = max(score, candidates.get(url, 0))
    out = []
    for url, _ in sorted(candidates.items(), key=lambda x: -x[1])[:2]:
        try:
            html, final = f.text(url)
        except Exception as e:
            log(f"    {site['name']}: couldn't read {url} ({e})")
            continue
        page = _page(html, final, site["name"])
        if page:
            out.append(page)
    return out


SEARCHERS = {"medlineplus": _search_medlineplus, "mediawiki": _search_mediawiki, "index": _search_index, "lists": toollists.search}


def sites() -> list[dict]:
    custom = settings.load().get("research_sites")
    return custom if isinstance(custom, list) and custom else SITES


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n+", text) if len(p.strip()) > 60] or [text]


_MANNER = {"safely", "safe", "properly", "correctly", "quickly", "easily", "best", "fast", "home", "keep",
           "prevent", "stop", "avoid",
           "really", "actually", "exactly", "right", "good", "possible"}


def topic_words(words: list[str]) -> list[str]:
    """Words that say what the question is about. "Safely", "quickly" and other -ly words say how,
    and a passage matching "tick" + "safely" (a cycling badge's first-aid list) never mentioned removal."""
    core = [w for w in words if w not in _MANNER and not w.endswith("ly")]
    return core or words


def relevance(words: list[str], text: str) -> float:
    """Share of the topic words found together in one passage. Counting them anywhere in a long
    article let a film called "Tick, Tick... Boom!" through for "remove a tick safely"."""
    core = topic_words(words)
    return max(share(core, p) for p in _paragraphs(text))


def _best_snippet(words: list[str], text: str) -> str:
    return max(_paragraphs(text), key=lambda p: share(topic_words(words), p))[:500]


def _store(q: str, words: list[str], page: dict) -> dict:
    pid = hashlib.sha1(page["url"].encode()).hexdigest()[:12]
    rec = {"id": pid, "q": q, "url": page["url"], "title": page["title"], "site": page["site"],
           "fetched": time.strftime("%Y-%m-%d"), "snippet": _best_snippet(words, page["text"]),
           "share": round(relevance(words, page["text"]), 2), "sections": page["sections"]}
    d = _dir() / "pending"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{pid}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    _mark_seen(page["url"])
    return rec


def add_page(url: str, opener=None) -> dict:
    """Fetch one page the user chose themselves (any HTTPS site); it still waits for approval."""
    url = str(url or "").strip()
    if url and "://" not in url:
        url = "https://" + url            # "www.example.org/page" is what people paste
    elif url.lower().startswith("http://"):
        url = "https://" + url[7:]        # nearly every site serves https; Frank only reads https
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not u.hostname or "." not in u.hostname:
        raise ValueError("That isn't a web page address. Paste the page's full address, like https://www.example.org/page")
    from .web import _local_host
    if _local_host(u.hostname):
        raise ValueError("That looks like a computer on your own network, such as your search server. "
                         "A search server's address goes in the Live web search box at the top of this page.")
    html, final = Fetcher({u.hostname}, opener).text(url)
    page = _page(html, final, u.hostname)
    if not page:
        raise ValueError("That page has too little readable text to keep.")
    return _store(f"page you added: {page['title']}", key_words(page["title"]), page)


# -- the local model's help (optional) ---------------------------------------------------
# Keyword rules can't read "without a filter" or know that a page titled "Power Outages" answers
# "keep a house from freezing". The local model can: it writes the search phrases, then reads the
# best passage of each page found and says whether it helps. It runs on this PC; only the short
# topic phrases it writes are sent to the research sites.

def _json_obj(raw: str) -> dict:
    m = re.search(r"\{.*\}", raw or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


def search_phrases(question: str, ask) -> list[str]:
    """Up to 2 short encyclopedia-style search phrases for the question's topic, from the model."""
    raw = ask("Write search phrases for looking up this question in an encyclopedia or a government "
              "safety website. Use the standard name of the topic (for example \"water purification\", "
              "\"home canning\", \"frozen pipes\"), 1 to 4 words each, no personal details. "
              'Reply only with JSON like {"searches": ["...", "..."]}.\n\nQuestion: ' + question)
    from .night import clean_phrase
    out = []
    for p in _json_obj(raw).get("searches") or []:
        p = clean_phrase(str(p), question)  # topic words only: no numbers, names or places
        if p and len(p) <= 40 and 1 <= len(p.split()) <= 4 and key_words(p) and p not in out:
            out.append(p)
    return out[:2]


def judge(question: str, page: dict, words: list[str], ask) -> tuple[bool, str]:
    """Does the page's best passage give practical help with the question? Asked of the model."""
    paras = sorted(_paragraphs(page["text"]), key=lambda p: -share(topic_words(words), p))[:2]
    passage = "\n\n".join(paras)[:1600]
    raw = ask(f"Question: {question}\n\nPassage from \"{page['title']}\" ({page['site']}):\n{passage}\n\n"
              "Does this passage give practical information that helps answer the question? A passage "
              "on a related but different topic (history, a news event" + ("" if page.get("tool") else ", a product") + ") does not count. "
              'Reply only with JSON like {"helps": true, "reason": "under 12 words"}.')
    got = _json_obj(raw)
    return got.get("helps") is True, " ".join(str(got.get("reason", "")).split())[:120]


def last_run() -> dict | None:
    return _load("last-run.json", None)


# A site you have in full offline isn't worth searching online: its pages are already in your
# library (the full Wikipedia dump is 6.8 million articles). Partial copies (WikiMed, the
# first few thousand articles) don't count.
OFFLINE_COPIES = {
    "en.wikipedia.org": (r"^(enwiki-.*pages-articles|wikipedia_en_all_)", 1_000_000),
    "en.wikibooks.org": (r"^(enwikibooks-.*pages-articles|wikibooks_en_all_)", 1_000),
    "medlineplus.gov": (r"^medlineplus\.gov_en_all", 500),
    "www.ready.gov": (r"^www\.ready\.gov_en", 100),
}


def offline_copies(installed: list[dict]) -> dict[str, str]:
    """{host: pack name} for research sites the library already holds in full."""
    out = {}
    for host, (pattern, min_docs) in OFFLINE_COPIES.items():
        for p in installed:
            if re.match(pattern, p.get("source_file") or "") and int(p.get("docs") or 0) >= min_docs:
                out[host] = p["name"]
                break
    return out


def run(log=print, max_questions: int = 8, per_question: int = 3, opener=None, ask=None,
        offline: dict[str, str] | None = None, budget=None, save=None) -> tuple[bool, str]:
    """Research the first questions in the queue, keeping a log the Research page shows.
    ``ask(prompt) -> str``: the local model, if there is one (see search_phrases and judge).
    ``save(page, question, passage)``: adds a page the model found helpful to the offline library at once, as a web page
    nobody reviewed (the user, 2027-01-01). Without the model's judgement a page still waits for the user's yes."""
    lines: list[str] = []

    def logged(line):
        lines.append(str(line))
        log(line)
    from . import night
    budget = budget or night.Budget(automatic=False)
    if ask is not None:
        model_ask = ask
        def ask(prompt):  # every model call counts against the night's limit
            budget.model_call()
            return model_ask(prompt)
    ok, msg = False, "Stopped before finishing."
    try:
        try:
            ok, msg = _run(logged, max_questions, per_question, opener, ask, offline or {}, budget, save)
        except night.StopNight as e:
            ok, msg = True, f"Stopped for tonight: {str(e).rstrip('.')}. What was found so far is in /gaps."
        logged(budget.summary())
        return ok, msg
    finally:
        _save("last-run.json", {"time": time.strftime("%Y-%m-%d %H:%M"), "ok": ok, "message": msg,
                                "lines": lines[-300:]})


def _run(log, max_questions: int, per_question: int, opener, ask=None, offline=None, budget=None, save=None) -> tuple[bool, str]:
    todo = queue()[:max_questions]
    if not todo:
        return True, "Nothing in the research queue."
    site_list = []
    for site in sites():
        have = next((offline[h] for h in site.get("hosts", []) if h in (offline or {})), None)
        if have:
            log(f"{site['name']}: not searched online, you have all of it offline (pack {have})")
        else:
            site_list.append(site)
    f = Fetcher({h for s in site_list for h in s.get("hosts", [])}, opener, budget)
    seen = _seen()
    found_total, added, reached = 0, 0, False
    for i, item in enumerate(todo, 1):
        if budget is not None:
            budget.check()
        q = item["q"]
        phrases = []
        if ask:
            try:
                phrases = search_phrases(q, ask)
            except Exception as e:
                log(f"(the local model isn't answering: {type(e).__name__}; using keyword rules instead)")
                ask = None
        searches = [key_words(p) for p in phrases] or [key_words(q)]
        log(f"[{i}/{len(todo)}] {q}  (sending only: {' | '.join(' '.join(w) for w in searches)})")
        pages = []
        for site in site_list:
            search = SEARCHERS.get(site.get("kind"))
            if not search:
                continue
            tries = searches
            if site["kind"] == "lists":
                site = {**site, "lists": toollists.about(q)}
                if not site["lists"]:
                    continue
                tries = [key_words(q)]  # matched here, on this PC: only the addresses of the lists and projects go out
            for words in tries:
                try:
                    got = search(site, words, f, log)
                    reached = True
                except Exception as e:
                    log(f"    {site['name']}: {type(e).__name__}: {e}")
                    break
                pages += [p for p in got if p["url"] not in seen and all(p["url"] != x["url"] for x in pages)]
        best = lambda p: max([toollists.telling(key_words(q))] if p.get("tool") else searches, key=lambda w: relevance(w, p["text"]))
        score = lambda p: relevance(best(p), p["text"])
        keep = []
        for p in sorted(pages, key=lambda p: -score(p)):
            if len(keep) == per_question:
                break
            if ask:
                # the model decides; keywords only rule out pages that never mention the topic
                if score(p) < 0.5:
                    log(f"    skipped (topic not mentioned): {p['title']} ({p['site']})")
                    continue
                try:
                    helps, why = judge(q, p, best(p), ask)
                except Exception as e:
                    log(f"    couldn't judge {p['title']} ({type(e).__name__}); skipped")
                    continue
                if not helps:
                    log(f"    skipped (model: {why or 'does not answer the question'}): {p['title']} ({p['site']})")
                    continue
                p["why"] = why
            elif score(p) < MIN_SHARE:
                log(f"    skipped (no passage covers the question): {p['title']} ({p['site']})")
                continue
            keep.append(p)
        for p in keep:
            if save and p.get("why") is not None:
                save(p, q, _best_snippet(best(p), p["text"]))
                _mark_seen(p["url"])
                added += 1
            else:
                _store(q, best(p), p)
            seen.add(p["url"])
            log(f"    found: {p['title']} ({p['site']})" + (f": {p['why']}" if p.get("why") else ""))
        found_total += len(keep)
        with _lock:
            _save("queue.json", [x for x in queue() if x["q"] != q])
            h = history()
            h.insert(0, {"q": q, "found": len(keep), "date": time.strftime("%Y-%m-%d")})
            _save("history.json", h[:30])
    if not reached:
        return False, "Couldn't reach any research site. Is the PC online?"
    return True, (f"Found {found_total} page(s) for {len(todo)} question(s)" +
                  (f", {added} added to your offline library" if added else "") +
                  (". Look them over on the Research page or with /gaps." if found_total > added else ". /gaps shows them.")
                  if found_total else f"Nothing reliable found for {len(todo)} question(s).")


def due_tonight(now: time.struct_time | None = None) -> bool:
    """Overnight research: on, between 1 and 5 a.m., not yet run tonight, and something queued."""
    data = settings.load()
    now = now or time.localtime()
    return (bool(data.get("research_overnight")) and 1 <= now.tm_hour < 5
            and data.get("research_last_night") != time.strftime("%Y-%m-%d", now) and bool(queue()))


def mark_ran_tonight(now: time.struct_time | None = None) -> None:
    settings.update(research_last_night=time.strftime("%Y-%m-%d", now or time.localtime()))
