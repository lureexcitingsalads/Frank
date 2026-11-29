"""Search across every enabled pack and merge the results."""

from __future__ import annotations

import math
import os
import re
from pathlib import Path

from .store import Hit, Pack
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
    return Path(os.environ.get("KB_PACKS", Path(__file__).resolve().parent.parent / "packs"))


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


def search(packs: list[Pack], question: str, k: int = 6, per_pack: int = 40,
           embedder=None, rerank_pool: int = 48, boost: dict[str, float] | None = None,
           extra_terms: list[str] | None = None) -> list[Hit]:
    """Search every pack, then rank all candidates on one common scale.

    1. Keyword stage: each pack returns its best BM25 candidates. Raw BM25
       isn't comparable across packs (6 million Wikipedia chunks vs. a 40-file
       manual), so every candidate is scored by how much of the question it
       covers, each keyword weighted by its rarity across *all* packs
       ("diesel" counts far more than "work").
    2. Smart stage (if an ``embedder`` is given and Ollama has the embedding
       model): the top candidates are re-ranked by meaning, so "how to start
       a fire" prefers fire-lighting over the song "We Didn't Start the Fire".

    A pack's ``weight`` gives it a modest edge in both stages; ``boost`` multiplies
    it for this question only (the packs the model picked as most relevant).
    """
    boost = boost or {}
    weight = lambda p: p.weight * boost.get(p.name, 1.0)
    global last_ranking
    last_ranking = "keyword"
    terms = keywords(question)
    # Query expansion: extra words (synonyms, technical names) widen what keyword search can
    # find; they count half as much as the question's own words, and smart ranking still
    # judges candidates against the original question.
    extra = []
    for phrase in extra_terms or []:
        for w in keywords(phrase):
            if w not in terms and w not in extra:
                extra.append(w)
    extra = extra[:12]
    if not terms and not extra:
        return []
    q = " OR ".join('"' + t.replace('"', "") + '"' for t in terms + extra)

    total = sum(p.n_chunks for p in packs) or 1
    idf = {}
    for t in terms + extra:
        df = sum(p.doc_freq(t) for p in packs)
        idf[t] = math.log(1 + (total - df + 0.5) / (df + 0.5)) * (0.5 if t in extra else 1.0)
    all_terms = terms + extra
    idf_sum = sum(idf.values()) or 1.0

    scored: list[tuple[float, Hit, Pack]] = []
    for pack in packs:
        hits = [h for h in pack.search(q, per_pack) if not _junk_section(h.section)]
        ids = [h.rowid for h in hits]
        in_text = {t: pack.rows_matching(t, ids, "section body") for t in all_terms}
        in_title = {t: pack.rows_matching(t, ids, "title") for t in all_terms}
        for rank, h in enumerate(hits):
            text_cov = sum(idf[t] for t in all_terms if h.rowid in in_text[t]) / idf_sum
            title_cov = sum(idf[t] for t in all_terms if h.rowid in in_title[t]) / idf_sum
            score = (text_cov + 0.35 * title_cov + 0.05 / (1 + rank)) * weight(pack)
            scored.append((score, h, pack))
    scored.sort(key=lambda x: -x[0])

    if embedder is not None and scored:
        pool = scored[:rerank_pool]
        sims = embedder.similarities(
            question,
            [f"{h.title}. {h.section}. {h.body}" if h.section else f"{h.title}. {h.body}" for _, h, _ in pool],
            keys=[(p.path.name, h.rowid) for _, h, p in pool],
        )
        if sims is not None:
            last_ranking = "smart"
            # Meaning decides; keyword coverage and pack weight break near-ties.
            pool = [(sim + 0.08 * kw / max(weight(p), 1e-9) + 0.12 * (weight(p) - 1), h, p)
                    for sim, (kw, h, p) in zip(sims, pool)]
            pool.sort(key=lambda x: -x[0])
            scored = pool

    out: list[Hit] = []
    per_doc: dict[tuple[str, str], int] = {}
    for _, hit, _ in scored:
        key = (hit.pack, hit.title)
        if per_doc.get(key, 0) >= 2:  # keep results diverse
            continue
        per_doc[key] = per_doc.get(key, 0) + 1
        out.append(hit)
        if len(out) >= k:
            break
    return out
