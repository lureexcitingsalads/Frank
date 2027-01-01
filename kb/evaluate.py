"""Quality tests: ask Frank real questions, grade the answers, find knowledge gaps.

For each test question the full pipeline runs (pack picking, search, answer).
Then:
  * plain checks  - does the answer mention the key facts? cite sources? use the
                    expected pack (if the test says so)?
  * model judge   - the local model grades: are the claims backed by the sources,
                    does it actually answer, were the sources on topic, and what
                    knowledge was missing?
  * gaps          - questions whose sources were off-topic or missing facts are
                    matched against kb/catalog.json to suggest packs worth adding.
Results are saved in <library>/evals/ and compared with the previous run, so a
worse result after an update can be spotted (and undone).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from . import ask, llm, router, settings

APP_DIR = Path(__file__).resolve().parent.parent
BUILTIN = APP_DIR / "evals" / "questions.json"
HELDOUT = APP_DIR / "evals" / "heldout.json"  # scored, never shown: guards against tuning to BUILTIN
USER_TESTS = settings.DATA_DIR / "frank-tests.json"
RESULTS = settings.DATA_DIR / "evals"
CATALOG = Path(__file__).with_name("catalog.json")
FEEDBACK = settings.DATA_DIR / "frank-feedback.jsonl"
AFTER_UPDATE_MARKER = settings.runtime_dir() / "eval-after-update.json"

# Rule for questions.json: an expected fact may only be added or changed with an authority
# that states it (recorded in "authority"), never to make a particular answer pass.
JUDGE_PROMPT = """You grade answers from an offline assistant that must answer from the numbered SOURCES.
Be strict and brief. Reply with JSON only:
{"grounded": 1-5, "helpful": 1-5, "sources_relevant": 1-5, "verdict": "good" | "ok" | "bad",
 "missing": "short phrase: knowledge that was needed but not in the sources, or empty"}
grounded = the answer's claims are supported by the sources (5) or invented (1).
helpful = it actually answers the question usefully and safely (5) or not (1).
sources_relevant = the sources are about this question (5) or off-topic (1)."""

_WORDS = re.compile(r"[a-z][a-z'\-]+")


# -- tests ----------------------------------------------------------------------
def load_tests(heldout: bool = False) -> list[dict]:
    tests = []
    sources = [(BUILTIN, "built-in"), (USER_TESTS, "yours")] + ([(HELDOUT, "held-out")] if heldout else [])
    for path, origin in sources:
        try:
            for t in json.loads(path.read_text(encoding="utf-8")).get("questions", []):
                tests.append({**t, "origin": origin, "heldout": origin == "held-out"})
        except (OSError, ValueError):
            pass
    return tests


def _user_tests() -> dict:
    try:
        return json.loads(USER_TESTS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"questions": []}


def add_test(question: str, expect: list | None = None, topic: str = "yours") -> dict:
    data = _user_tests()
    tid = "user-" + hashlib.sha1(question.lower().encode()).hexdigest()[:8]
    data["questions"] = [q for q in data["questions"] if q["id"] != tid]
    data["questions"].append({"id": tid, "topic": topic, "q": question, "expect": expect or []})
    USER_TESTS.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"id": tid}


def remove_test(test_id: str) -> bool:
    data = _user_tests()
    before = len(data["questions"])
    data["questions"] = [q for q in data["questions"] if q["id"] != test_id]
    USER_TESTS.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return len(data["questions"]) < before


def record_feedback(question: str, answer: str, rating: str, packs: list[str], note: str = "") -> None:
    with open(FEEDBACK, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "rating": rating, "question": question,
                            "answer": answer[:4000], "packs": packs, "note": note}, ensure_ascii=False) + "\n")
    if rating == "down":
        add_test(question, topic="from 👎")
        from . import improve
        improve.note(question, answer, note, by="page")


# -- grading ----------------------------------------------------------------------
def facts_ok(answer: str, expect: list) -> tuple[bool, list[str]]:
    low = answer.lower()
    missing = [" / ".join(group) for group in expect if not any(w.lower() in low for w in group)]
    return not missing, missing


def _shown(h, max_words: int = 300) -> str:
    """The part of a passage the model actually saw (format_sources truncates)."""
    return " ".join(f"{h.title} {h.section or ''} {h.body}".split()[:max_words + 20]).lower()


def facts_in_sources(hits, expect: list) -> bool | None:
    """Did search bring back the expected facts at all? Separates search failures from
    answer failures: if this is False, no prompt change can fix the answer."""
    if not expect:
        return None
    seen = " ".join(_shown(h) for h in hits)
    return all(any(w.lower() in seen for w in group) for group in expect)


_CHECK_STOP = set("""about above after again also always another because been before being below between both
could does doing during each either every from further have having here into itself just like made make
many more most much must need only other over same should since some such than that their them then there
these they this those through under until upon very want were what when where which while will with within
without would your yours using used uses source sources retrieved passage passages answer note""".split())


def check_citations(answer: str, hits) -> dict:
    """Plain check of every [n]: does passage n exist, and does it share the claim's key words?

    A citation whose sentence shares fewer than a third of its content words with the cited
    passage is counted as "weak": not proof of a bad citation (paraphrase exists), but a
    rising count means the model is attaching citations to things the passage doesn't say."""
    total = weak = missing = 0
    examples, weak_list = [], []
    for sentence in re.split(r"(?<=[.!?:])\s+|\n+", answer):
        nums = [int(n) for n in re.findall(r"\[(\d+)\]", sentence)]
        if not nums:
            continue
        claim = {w for w in _WORDS.findall(re.sub(r"\[\d+\]", " ", sentence).lower())
                 if len(w) > 3 and w not in _CHECK_STOP}
        for n in dict.fromkeys(nums):
            total += 1
            if not 1 <= n <= len(hits):
                missing += 1
                examples.append(f"[{n}] does not exist")
                continue
            if len(claim) < 3:
                continue  # too short to judge
            text = _shown(hits[n - 1])
            share = sum(1 for w in claim if w in text) / len(claim)
            if share < 1 / 3:
                weak += 1
                h = hits[n - 1]
                if len(weak_list) < 5:
                    weak_list.append({"n": n, "source": f"{h.pack}: {h.title}" + (f" > {h.section}" if h.section else ""),
                                      "claim": re.sub(r"\s+", " ", sentence).strip()[:220]})
                if len(examples) < 3:
                    examples.append(f"[{n}] for: {sentence.strip()[:120]}")
    return {"total": total, "weak": weak, "missing": missing, "examples": examples, "weak_list": weak_list}


def judge(question: str, hits, answer: str, model: str, url: str) -> dict | None:
    msgs = [{"role": "system", "content": JUDGE_PROMPT},
            {"role": "user", "content": f"QUESTION: {question}\n\nSOURCES:\n{ask.format_sources(hits, 120) or '(none)'}"
                                        f"\n\nANSWER:\n{answer[:3000]}\n/no_think"}]
    try:
        raw = router._chat_json(msgs, model, url)
        m = re.search(r"\{.*\}", re.sub(r"<think>.*?</think>", "", raw, flags=re.S), re.S)
        g = json.loads(m.group(0)) if m else None
    except Exception:
        return None
    if not isinstance(g, dict):
        return None
    out = {}
    for k in ("grounded", "helpful", "sources_relevant"):
        try:
            out[k] = max(1, min(5, int(g.get(k))))
        except (TypeError, ValueError):
            pass
    out["verdict"] = g.get("verdict") if g.get("verdict") in ("good", "ok", "bad") else None
    out["missing"] = str(g.get("missing") or "")[:200]
    return out


def suggest_sources(gaps: list[dict], installed: list[str]) -> list[dict]:
    """Match knowledge gaps to catalog sources that aren't installed yet."""
    try:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))["sources"]
    except (OSError, ValueError, KeyError):
        return []
    stem = lambda w: w[:5]
    picks: dict[str, dict] = {}
    for gap in gaps:
        words = {stem(w) for w in _WORDS.findall((gap["q"] + " " + gap.get("missing", "")).lower()) if len(w) > 2}
        best, score = None, 0
        for src in catalog:
            if any(re.search(src.get("installed", "^$"), name) for name in installed):
                continue
            topics = {stem(w) for w in src["topics"].split()}
            s = len(words & topics)
            if s > score:
                best, score = src, s
        if best and score >= 1:
            entry = picks.setdefault(best["id"], {**{k: best.get(k) for k in ("id", "name", "kind", "kiwix", "get", "size")},
                                                  "questions": []})
            entry["questions"].append(gap["q"])
    return sorted(picks.values(), key=lambda e: -len(e["questions"]))


# -- running ------------------------------------------------------------------------
VARIANTS = [
    {"name": "A: model picks packs", "pick": True, "expand": False},
    {"name": "B: picks packs + adds search words", "pick": True, "expand": True},
    {"name": "C: no model step (current, fastest)", "pick": False, "expand": False},
]


def run(app, model: str, log=print, only: list[str] | None = None, label: str = "",
        variant: dict | None = None, save_dir: Path | None = None, heldout: bool = True) -> dict:
    tests = [t for t in load_tests(heldout=heldout) if not only or t["id"] in only]
    from . import updater
    report = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "model": model, "label": label, "variant": variant,
              "version": getattr(app, "loaded_version", None) or updater.current_version().get("sha", "?"),
              "on_disk": updater.current_version().get("sha", "?"), "packs": [p.name for p in app.packs],
              "results": []}
    for i, t in enumerate(tests, 1):
        log(f"[{i}/{len(tests)}] {t['q']}")
        start = time.time()
        hits, info = app.routed_search(t["q"], None, model,
                                       auto=variant["pick"] if variant else False,
                                       expand=variant["expand"] if variant else None)
        t_search = time.time() - start
        try:
            about = app.self_description(None, model) if hasattr(app, "self_description") else None
            from . import safety
            answer = "".join(ask.strip_thinking(llm.chat_stream(ask.build_messages(t["q"], hits, about=about,
                                                                                   self_question=info.get("self", False),
                                                                                   urgent=safety.is_urgent(t["q"]) and not info.get("self")),
                                                                model=model, base_url=app.url,
                                                                temperature=0, seed=42)))
        except llm.LLMUnavailable as e:
            raise RuntimeError(f"The answer model isn't reachable ({e}). Fix 'Model server' in the health check.")
        t_answer = time.time() - start - t_search
        ok_facts, missing_facts = facts_ok(answer, t.get("expect", []))
        pack_ok = True
        if t.get("expect_pack"):
            pack_ok = any(re.search(t["expect_pack"], h.pack) for h in hits)
        if t.get("expect_installed_packs"):  # must name packs that are really installed
            titles = [p.meta.get("title", p.name) for p in app.packs if p.name != "frank-help"]
            words = {w for t_ in titles for w in re.findall(r"[A-Za-z][A-Za-z]{3,}", t_)} - {"pack", "dump", "sample", "MediaWiki", "Stack", "Exchange"}
            ok_facts = ok_facts and any(w.lower() in answer.lower() for w in words)
            if not ok_facts:
                missing_facts.append("names of installed packs")
        cited = bool(re.search(r"\[\d+\]", answer)) or t.get("self", False)
        found = facts_in_sources(hits, t.get("expect", []))
        cites = check_citations(answer, hits)
        g = judge(t["q"], hits, answer, model, app.url)
        # Pass/fail is decided by plain checks only. The model-judge grades its own model's
        # answers, so it is shown as advice ("concerns"), not used to pass or fail.
        # Citing a source number that wasn't supplied is fabrication, not a judgement call.
        passed = ok_facts and pack_ok and cited and not cites["missing"]
        gap = (not hits) or (g and g.get("sources_relevant", 5) <= 2) or not ok_facts
        report["results"].append({
            "id": t["id"], "q": t["q"], "topic": t.get("topic", ""), "origin": t["origin"], "passed": passed,
            "heldout": t.get("heldout", False),
            "facts_ok": ok_facts, "missing_facts": missing_facts, "pack_ok": pack_ok, "cited": cited,
            "facts_in_sources": found, "citations": cites,
            "judge": g, "gap": bool(gap), "looked_in": info["packs"] or info.get("used", []),
            "fallback": info.get("fallback", False), "used": info.get("used", []),
            "sources": [f"{h.pack}: {h.title}" + (f" > {h.section}" if h.section else "") for h in hits],
            "answer": answer, "seconds": round(time.time() - start, 1), "search_seconds": round(t_search, 1),
        })
        if t.get("heldout"):
            log(f"    (held-out) done in {time.time() - start:.0f}s")
        else:
            log(f"    {'PASS' if passed else 'FAIL'} in {time.time() - start:.0f}s"
                + (f" · missing: {', '.join(missing_facts)}" if missing_facts else "")
                + (f" · judge: {g['verdict']}" if g and g.get("verdict") else ""))
    held = [r for r in report["results"] if r.get("heldout")]
    res = [r for r in report["results"] if not r.get("heldout")]  # every main statistic excludes held-out
    n = len(res) or 1
    judged = [r["judge"] for r in res if r["judge"]]
    avg = lambda k: round(sum(j.get(k, 0) for j in judged) / len(judged), 2) if judged else None
    report["summary"] = {
        "tests": len(res), "passed": sum(r["passed"] for r in res), "pass_rate": round(100 * sum(r["passed"] for r in res) / n),
        "grounded": avg("grounded"), "helpful": avg("helpful"), "sources_relevant": avg("sources_relevant"),
        "avg_seconds": round(sum(r["seconds"] for r in res) / n, 1),
        # Search quality, independent of the answer model.
        "search_found": sum(1 for r in res if r.get("facts_in_sources")),
        "search_checked": sum(1 for r in res if r.get("facts_in_sources") is not None),
        "citations": sum(r["citations"]["total"] for r in res if r.get("citations")),
        "citations_weak": sum(r["citations"]["weak"] for r in res if r.get("citations")),
        "citations_missing": sum(r["citations"]["missing"] for r in res if r.get("citations")),
        "heldout_tests": len(held), "heldout_passed": sum(r["passed"] for r in held),
        "heldout_search_found": sum(1 for r in held if r.get("facts_in_sources")),
    }
    gaps = [{"q": r["q"], "missing": (r["judge"] or {}).get("missing", "")} for r in res if r["gap"]]
    report["suggestions"] = suggest_sources(gaps, report["packs"])
    prev = latest() if save_dir is None else None
    if prev:
        before = {r["id"]: r["passed"] for r in prev["results"]}
        report["compare"] = {
            "previous_time": prev["time"], "previous_version": prev.get("version"),
            "previous_pass_rate": prev["summary"]["pass_rate"],
            "change": report["summary"]["pass_rate"] - prev["summary"]["pass_rate"],
            "newly_failing": [r["q"] for r in res if before.get(r["id"]) is True and not r["passed"]],
            "newly_passing": [r["q"] for r in res if before.get(r["id"]) is False and r["passed"]],
            "previous_heldout": prev["summary"].get("heldout_passed"),
        }
    out_dir = save_dir or RESULTS
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False),
                                                                     encoding="utf-8")
    return report


COMPARE_DIR = RESULTS / "compare"


def run_compare(app, model: str, log=print, variants: list[dict] | None = None) -> dict:
    """Run the same tests with different search settings, to measure which is better here."""
    variants = variants or VARIANTS
    rows = []
    for v in variants:
        log(f"=== {v['name']}")
        r = run(app, model, lambda line: log(f"{v['name'][:2]} {line}"), variant=v, save_dir=COMPARE_DIR / "runs",
                heldout=False)  # choosing a setting is tuning: never on held-out questions
        res = r["results"]
        rows.append({"variant": v, **r["summary"],
                     "avg_search_seconds": round(sum(x["search_seconds"] for x in res) / (len(res) or 1), 1),
                     "passed_ids": [x["id"] for x in res if x["passed"]], "all_ids": [x["id"] for x in res],
                     "questions": {x["id"]: x["q"] for x in res}})
    base = set(rows[0]["passed_ids"])
    for row in rows[1:]:
        mine = set(row["passed_ids"])
        row["gained"] = [row["questions"][i] for i in row["all_ids"] if i in mine - base]
        row["lost"] = [row["questions"][i] for i in row["all_ids"] if i in base - mine]
    result = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "model": model, "rows": rows}
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    (COMPARE_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False),
                                                                         encoding="utf-8")
    return result


def latest_compare() -> dict | None:
    files = sorted(COMPARE_DIR.glob("*.json"), reverse=True) if COMPARE_DIR.exists() else []
    for p in files:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


def compare_markdown(c: dict) -> str:
    lines = [f"# Frank settings comparison {c['time']} (model {c['model']})",
             "| setting | passed | pass rate | seconds per answer | of which search |", "|---|---|---|---|---|"]
    for r in c["rows"]:
        lines.append(f"| {r['variant']['name']} | {r['passed']}/{r['tests']} | {r['pass_rate']}% | "
                     f"{r['avg_seconds']} | {r['avg_search_seconds']} |")
    for r in c["rows"][1:]:
        if r.get("gained") or r.get("lost"):
            lines.append(f"\n**{r['variant']['name']}** vs A: gained {len(r.get('gained', []))}, lost {len(r.get('lost', []))}")
            lines += [f"- + {q}" for q in r.get("gained", [])] + [f"- − {q}" for q in r.get("lost", [])]
    return "\n".join(lines)


def history() -> list[Path]:
    return sorted(RESULTS.glob("*.json"), reverse=True) if RESULTS.exists() else []


def latest() -> dict | None:
    for p in history():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


def weak_citation_sample(r: dict, limit: int = 12) -> list[dict]:
    """Weak citations from every answer that is shown (held-out answers stay hidden), spread
    across questions so one long answer can't fill the sample."""
    pools = [[{**w, "q": x["q"]} for w in (x.get("citations") or {}).get("weak_list", [])]
             for x in r.get("results", []) if not x.get("heldout")]
    sample = []
    while len(sample) < limit and any(pools):
        for pool in pools:
            if pool and len(sample) < limit:
                sample.append(pool.pop(0))
    return sample


def to_markdown(r: dict) -> str:
    """A compact report to paste into a chat or an issue."""
    s = r["summary"]
    lines = [f"# Frank quality report {r['time']}",
             f"Version {r['version']} · model {r['model']} · packs: {', '.join(r['packs'])}",
             *([f"**Warning:** version {r['on_disk']} is on disk but Frank wasn't restarted, so this tested "
                f"{r['version']}. Restart Frank and test again."]
               if r.get("on_disk") and r["on_disk"] not in ("?", r["version"]) else []),
             f"**{s['passed']}/{s['tests']} passed ({s['pass_rate']}%)** · judge: grounded {s['grounded']}, "
             f"helpful {s['helpful']}, sources relevant {s['sources_relevant']} (of 5) · {s['avg_seconds']}s per answer"]
    if s.get("search_checked") is not None:
        lines.append(f"Search found the expected facts for {s['search_found']}/{s['search_checked']} questions · "
                     f"citations: {s['citations']}, weakly supported {s['citations_weak']}, "
                     f"to sources that don't exist {s['citations_missing']}")
    if s.get("heldout_tests"):
        lines.append(f"Held-out: **{s['heldout_passed']}/{s['heldout_tests']} passed** · search found the facts for "
                     f"{s['heldout_search_found']} (answers hidden on purpose: evals/heldout.json)")
    if r.get("compare"):
        c = r["compare"]
        lines.append(f"Change since {c['previous_time']} ({c['previous_version']}): {c['change']:+d} points")
        lines += [f"- newly failing: {q}" for q in c["newly_failing"]]
    lines.append("\n## Failures")
    for x in r["results"]:
        if x["passed"] or x.get("heldout"):
            continue
        j = x["judge"] or {}
        why = []
        if not x["facts_ok"]:
            why.append("missing " + "; ".join(x["missing_facts"]))
        if not x["cited"]:
            why.append("no citations")
        if not x["pack_ok"]:
            why.append("wrong pack")
        c = x.get("citations") or {}
        if c.get("missing"):
            why.append(f"cites {c['missing']} source(s) that don't exist")
        if j.get("verdict") == "bad":
            why.append("judge concern (advisory)")
        lines.append(f"\n### {x['q']}\n- why: {', '.join(why) or '?'}"
                     f"\n- picked: {', '.join(x['looked_in']) or 'none'} · sources from: {', '.join(x.get('used') or []) or '-'}"
                     f"\n- top sources: {'; '.join(x['sources'][:3]) or 'none'}"
                     + (f"\n- search: {'expected facts were in the sources' if x['facts_in_sources'] else 'expected facts were NOT in the sources (search problem)'}"
                        if x.get("facts_in_sources") is not None else "")
                     + (f"\n- citation check: {'; '.join(c['examples'])}" if c.get("examples") else "")
                     + f"\n- judge: {json.dumps(j) if j else 'n/a'}"
                     f"\n- answer: {x['answer'][:600].strip()}")
    sample = weak_citation_sample(r)
    if sample:
        lines.append("\n## Weakly supported citations (sample)")
        lines.append("Each cited sentence shares few words with its passage. Some are fair paraphrases; "
                     "check whether the passage really says it.")
        lines += [f"- {w['q']}\n  - [{w['n']}] {w['source']}\n  - claim: {w['claim']}" for w in sample]
    if r.get("suggestions"):
        lines.append("\n## Suggested sources")
        lines += [f"- {e['name']} ({len(e['questions'])} questions)" for e in r["suggestions"]]
    return "\n".join(lines)
