"""Search across every enabled pack and merge the results."""

from __future__ import annotations

import math
import os
import re
from pathlib import Path

from concurrent.futures import ThreadPoolExecutor

from .store import Hit, Pack

# Packs are searched side by side: SQLite releases Python's lock while it works, so 30 packs take
# about as long as the slowest one instead of the sum of all of them.
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="frank-search")


def _each(packs: list, fn) -> list:
    """fn(pack) for every pack, in parallel, results in pack order."""
    if len(packs) <= 1:
        return [fn(p) for p in packs]
    return list(_POOL.map(fn, packs))
from .wikitext import SKIP_SECTIONS

STOPWORDS = set("""
a about above after again against all am an and any are as at be because been before
being below between both but by can could did do does doing down during each few for
from further had has have having he her here hers herself him himself his how i if in
into is it its itself just me more most my myself no nor not now of off on once only or
other our ours ourselves out over own same she should so some such than that the their
theirs them themselves then there these they this those through to too under until up
very was we were what when where which while who whom why will with would you your yours
yourself yourselves tell explain describe please whats hows difference vs versus
""".split())

_WORD = re.compile(r"[\w][\w'\-]*", re.UNICODE)


def default_packs_dir() -> Path:
    if os.environ.get("KB_PACKS"):
        return Path(os.environ["KB_PACKS"])
    from . import settings
    if settings.LIBRARY:
        return settings.LIBRARY / "Packs"
    return Path(__file__).resolve().parent.parent / "packs"


def fts_query(question: str) -> str | None:
    """Plain-English question -> safe FTS5 query: OR of quoted keywords.
    BM25 then rewards chunks that contain more (and rarer) of the terms."""
    terms = keywords(question)
    if not terms:
        return None
    return " OR ".join('"' + t.replace('"', "") + '"' for t in terms)


def load_packs(packs_dir: Path | None = None, names: list[str] | None = None) -> list[Pack]:
    packs_dir = Path(packs_dir or default_packs_dir())
    packs = [Pack(p) for p in sorted(packs_dir.glob("*.kbpack"))]
    if names:
        wanted = set(names)
        packs = [p for p in packs if p.name in wanted or p.path.stem in wanted]
        missing = wanted - {p.name for p in packs} - {p.path.stem for p in packs}
        if missing:
            raise SystemExit(f"pack(s) not found in {packs_dir}: {', '.join(sorted(missing))}")
    return packs


def keywords(question: str) -> list[str]:
    terms: list[str] = []
    for w in _WORD.findall(question.lower()):
        w = w.strip("'-")
        if len(w) > 1 and w not in STOPWORDS and w not in terms:
            terms.append(w)
    return terms


last_ranking = "keyword"  # "smart" when the last search used meaning-based re-ranking


def _junk_section(section: str) -> bool:
    return any(seg.strip().lower() in SKIP_SECTIONS for seg in (section or "").split(" > "))


BIG_PACK = 1_000_000   # passages; smaller packs are quick to search with every word
COMMON_SHARE = 0.02    # a word in more than this share of a pack's passages is common there
MIN_FIND_WORDS = 3


def find_words(pack: Pack, terms: list[str]) -> list[str]:
    """The words used to *find* passages in a big pack: the common ones are left out.

    Looking up "water" in Wikipedia means scoring a million passages, for a word that says almost
    nothing about which one is right. The rarer words find the same passages in a fraction of the
    time, and every word still counts when the found passages are ranked. The rarest few always
    stay, so a question made only of common words is still searched."""
    if pack.n_chunks < BIG_PACK or len(terms) <= MIN_FIND_WORDS:
        return terms
    rarest = [t for t in sorted(terms, key=pack.doc_freq) if pack.doc_freq(t)]
    keep = {t for t in rarest if pack.doc_freq(t) <= COMMON_SHARE * pack.n_chunks} | set(rarest[:MIN_FIND_WORDS])
    return [t for t in terms if t in keep]


def _any_of(terms: list[str]) -> str:
    return " OR ".join('"' + t.replace('"', "") + '"' for t in terms)


def search(packs: list[Pack], question: str, k: int = 6, per_pack: int = 40,
           embedder=None, rerank_pool: int = 48, boost: dict[str, float] | None = None,
           extra_terms: list[str] | None = None, mode: str = "smart",
           rerank_text: str | None = None) -> list[Hit]:
    """Search packs in Fast, Smart, or Automatic mode.

    Fast uses only each pack's FTS5/BM25 index and a lightweight reciprocal-rank
    merge. It deliberately avoids cross-pack statistics, per-term follow-up SQL
    queries, and embeddings.

    Smart retains rarity-weighted cross-pack scoring and embedding reranking.
    Candidate term coverage is measured from the already-fetched passage text,
    avoiding hundreds of extra SQLite MATCH queries across a large library.

    Automatic starts with Fast and invokes semantic reranking only when the
    leading titles/sections have weak overlap with the query.
    """
    boost = boost or {}
    mode = mode if mode in ("fast", "smart", "automatic") else "smart"
    weight = lambda p: max(0.01, p.weight * boost.get(p.name, 1.0))
    global last_ranking
    last_ranking = "keyword"

    terms = keywords(question)
    extra = []
    for phrase in extra_terms or []:
        for w in keywords(phrase):
            if w not in terms and w not in extra:
                extra.append(w)
    extra = extra[:12]
    all_terms = terms + extra
    if not all_terms:
        return []
    q = _any_of(all_terms)

    # Fast and Automatic: one FTS query per pack, no cross-pack COUNT/MATCH work.
    if mode in ("fast", "automatic"):
        scored: list[tuple[float, Hit, Pack]] = []
        found = _each(packs, lambda p: p.search(q, per_pack))
        for pack, raw in zip(packs, found):
            hits = [h for h in raw if not _junk_section(h.section)]
            for rank, hit in enumerate(hits):
                # Rank is local to each pack (BM25 scores aren't comparable between DBs).
                score = weight(pack) / (1.0 + rank)
                scored.append((score, hit, pack))
        scored.sort(key=lambda x: -x[0])
        should_embed = mode == "automatic" and embedder is not None and bool(scored)
        if should_embed:
            title_terms = set(terms)
            question_words = set(_WORD.findall(question.lower()))
            title_overlap = 0.0
            context_mismatch = False
            negation = {"not", "no", "never", "without", "didnt", "didn't", "cannot", "cant", "can't"}
            for _, hit, _ in scored[:min(8, len(scored))]:
                words = set(_WORD.findall((hit.title + " " + hit.section).lower()))
                overlap = len(title_terms & words) / max(1, len(title_terms))
                title_overlap = max(title_overlap, overlap)
                if (words & negation) - question_words:
                    context_mismatch = True
            # A strong lexical match can still be misleading (e.g. a song titled
            # "We Didn't Start the Fire"). Treat unexpected negation/context as
            # ambiguous even when query words appear in the title.
            should_embed = title_overlap < 0.25 or context_mismatch
        if mode == "fast" or not should_embed:
            return _diverse(scored, k)
        pool = _with_meaning(scored[:rerank_pool], packs, rerank_text or question, embedder, terms,
                             lambda h, p: 0.0)
        sims = embedder.similarities(
            rerank_text or question,
            [f"{h.title}. {h.section}. {h.body}" if h.section else f"{h.title}. {h.body}"
             for _, h, _ in pool],
            keys=[(p.path.name, h.rowid) for _, h, p in pool],
        )
        if sims is not None:
            last_ranking = "smart"
            scored = [(sim + 0.01 * score, h, p)
                      for sim, (score, h, p) in zip(sims, pool)]
            scored.sort(key=lambda x: -x[0])
        return _diverse(scored, k)

    # Smart: compute rarity once per pack/term (Pack.doc_freq caches it in memory).
    total = sum(p.n_chunks for p in packs) or 1
    idf = {}
    counts = _each(packs, lambda p: [p.doc_freq(t) for t in all_terms])
    for i, t in enumerate(all_terms):
        df = sum(c[i] for c in counts)
        idf[t] = math.log(1 + (total - df + 0.5) / (df + 0.5)) * (0.5 if t in extra else 1.0)
    idf_sum = sum(idf.values()) or 1.0

    def present(term, words):
        if term in words:
            return True
        # Small plural accommodation; FTS5's porter tokenizer handles
        # richer morphology during candidate retrieval.
        return (term.endswith("s") and term[:-1] in words) or (term + "s" in words)

    def coverage(h, pack, rank):
        # Tokenize each already-retrieved passage once instead of issuing
        # two additional SQLite MATCH queries per term and per pack.
        body_words = set(_WORD.findall((h.section + " " + h.body).lower()))
        title_words = set(_WORD.findall(h.title.lower()))
        text_cov = sum(idf[t] for t in all_terms if present(t, body_words)) / idf_sum
        title_cov = sum(idf[t] for t in all_terms if present(t, title_words)) / idf_sum
        return (text_cov + 0.35 * title_cov + 0.05 / (1 + rank)) * weight(pack)

    def find(pack):
        words = find_words(pack, all_terms)
        return pack.search(_any_of(words), per_pack) if words else []

    scored = []
    found = _each(packs, find)
    for pack, raw in zip(packs, found):
        hits = [h for h in raw if not _junk_section(h.section)]
        for rank, h in enumerate(hits):
            scored.append((coverage(h, pack, rank), h, pack))
    scored.sort(key=lambda x: -x[0])

    if embedder is not None:
        pool = _with_meaning(scored[:rerank_pool], packs, rerank_text or question, embedder, all_terms,
                             lambda h, p: coverage(h, p, per_pack))
    if embedder is not None and pool:
        sims = embedder.similarities(
            rerank_text or question,
            [f"{h.title}. {h.section}. {h.body}" if h.section else f"{h.title}. {h.body}"
             for _, h, _ in pool],
            keys=[(p.path.name, h.rowid) for _, h, p in pool],
        )
        if sims is not None:
            last_ranking = "smart"
            pool = [(sim + 0.08 * kw / max(weight(p), 1e-9) + 0.12 * (weight(p) - 1), h, p)
                    for sim, (kw, h, p) in zip(sims, pool)]
            pool.sort(key=lambda x: -x[0])
            scored = pool
    return _diverse(scored, k)


last_meaning = 0  # how many candidates the meaning index added to the last search


def _with_meaning(pool: list, packs: list[Pack], text: str, embedder, terms: list[str], score,
                  per_pack: int = 4, total: int = 12) -> list:
    """Add the articles nearest in meaning to the question (packs with a meaning index) to the
    candidates the reranker sees. Their best passage competes on equal terms with keyword hits."""
    global last_meaning
    last_meaning = 0
    from . import meaning
    if not meaning.available() or not hasattr(embedder, "query_vector"):
        return pool
    model = getattr(embedder, "model", "")
    idx = [(p, m) for p in packs for m in [p.meaning()] if m and meaning.same_model(m.model, model)]
    if not idx:
        return pool
    vec = embedder.query_vector(text)
    if vec is None:
        return pool
    q = meaning.as_query(vec)
    found = _each(idx, lambda pm: [(s, r, pm[0]) for s, r in pm[1].search(q, per_pack)])
    best = sorted((x for f in found for x in f), key=lambda x: -x[0])[:total]
    have = {(p.path.name, h.rowid) for _, h, p in pool}
    have_docs = {(p.path.name, h.title) for _, h, p in pool}
    added = []
    for _, rowid, pack in best:
        # One after another: several lookups at once on one pack's connection upset SQLite.
        hit = pack.article_passage(rowid, terms)
        if not hit or _junk_section(hit.section) or (pack.path.name, hit.rowid) in have \
                or (pack.path.name, hit.title) in have_docs:
            continue
        have.add((pack.path.name, hit.rowid))
        added.append((score(hit, pack), hit, pack))
    last_meaning = len(added)
    return pool + added


def _diverse(scored: list[tuple[float, Hit, Pack]], k: int) -> list[Hit]:
    """Limit duplicate passages from one document while preserving rank."""
    out: list[Hit] = []
    per_doc: dict[tuple[str, str], int] = {}
    for _, hit, _ in scored:
        key = (hit.pack, hit.title)
        if per_doc.get(key, 0) >= 2:
            continue
        per_doc[key] = per_doc.get(key, 0) + 1
        out.append(hit)
        if len(out) >= k:
            break
    return out
