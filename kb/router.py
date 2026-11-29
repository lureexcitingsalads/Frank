"""Let the model choose which knowledge packs to search for a question.

With a dozen packs, searching all of them lets off-topic packs crowd the
answer slots (a car question pulling in cooking or finance passages). Before
answering, the model gets a one-line description of each pack and picks the
few that fit. One short, non-thinking request; if it fails or picks nothing
usable, every enabled pack is searched as before.
"""

from __future__ import annotations

import json
import re
import urllib.request

from . import llm, ollama_api

ROUTER_PROMPT = """You choose which knowledge sources to search to answer a question.
Pick the 1 to 4 most relevant sources from the list, best first.
Include the general encyclopedia when the question is general knowledge, about a
definition, history, science or a famous thing, or when you are unsure.
If the question is about you, the assistant, or OffLM itself (its packs/repositories/
library, models, settings, health, updates, what it can or can't do, how to use it),
pick ONLY offlm-help.
Reply with JSON only, like {"packs": ["name1", "name2"]}."""

# Descriptions for packs whose manifest has none (packs built before this existed).
_KNOWN = [
    (r"(^|[^a-z])(en|simple)wiki(pedia)?($|-)", "General encyclopedia (Wikipedia): every topic, facts, history, science, people, places"),
    (r"wikibooks", "Free textbooks and how-to books (Wikibooks): programming, science, cooking, repair, languages"),
    (r"wiktionary", "Dictionary: word meanings, spelling, translations"),
    (r"wikivoyage", "Travel guides: places, transport, things to see"),
    (r"wikiversity", "Course material and lessons"),
    (r"ifixit", "Repair guides with steps for phones, computers, appliances, vehicles, tools"),
    (r"^mechanics\.", "Q&A: car and truck maintenance and repair (Motor Vehicle Maintenance Stack Exchange)"),
    (r"^money\.", "Q&A: personal finance, investing, taxes, budgeting (Personal Finance Stack Exchange)"),
    (r"^outdoors\.", "Q&A: camping, hiking, fire making, survival, navigation (The Great Outdoors Stack Exchange)"),
    (r"^electronics\.", "Q&A: electronics and electrical engineering"),
    (r"^diy\.", "Q&A: home improvement, plumbing, wiring, carpentry"),
    (r"^cooking\.", "Q&A: cooking, food, recipes, kitchen technique"),
    (r"^stackoverflow", "Q&A: programming in every language, code errors, libraries"),
    (r"^superuser", "Q&A: computers, Windows, software, hardware troubleshooting"),
    (r"^(askubuntu|unix\.)", "Q&A: Linux, Ubuntu, command line, shell"),
    (r"(mdwiki|medicine|wikimed)", "Medical and health encyclopedia, first aid"),
    (r"(prepper|prepar|post-disaster|disaster|emergenc|survival|zimgit)",
     "Emergency preparedness and survival guides: power outages, water, food storage, shelter, first aid, disasters"),
    (r"gutenberg", "Classic books and literature (Project Gutenberg)"),
]


_FRIENDLY = {"enwiki": "English Wikipedia", "simplewiki": "Simple English Wikipedia",
             "enwikibooks": "Wikibooks", "enwiktionary": "Wiktionary", "enwikivoyage": "Wikivoyage",
             "enwikiversity": "Wikiversity"}


def friendly_title(pack) -> str:
    """'enwiki (MediaWiki dump)' -> 'English Wikipedia'."""
    title = pack.meta.get("title") or pack.name
    if title.endswith("(MediaWiki dump)") or title == pack.name:
        return _FRIENDLY.get(pack.name, title.replace(" (MediaWiki dump)", ""))
    return title


_SELF = [
    re.compile(r"\boff ?lm\b", re.I),
    # "what can't you do", "who are you", "how do you work", "are you working"
    re.compile(r"^\W*(what|who|how|are|can|do|does|why|where)\b[^?]{0,25}\b(you|your|yourself)\b[^?]{0,25}\??\W*$", re.I),
    # "what repositories/packs do we have downloaded", "what's installed"
    re.compile(r"\b(what|which|how many|list)\b.{0,40}\b(packs?|repositor\w*|librar\w*|databases?|knowledge|models?)\b"
               r".{0,40}\b(have|got|installed|downloaded|built|available|using)\b", re.I),
    re.compile(r"\b(what|which)\b.{0,30}\b(installed|downloaded)\b", re.I),
]


def is_self_question(question: str) -> bool:
    """Questions about the assistant itself, recognised without asking the model."""
    q = question.strip()
    return len(q) < 160 and any(p.search(q) for p in _SELF)


def describe(pack) -> str:
    m = pack.meta
    desc = (m.get("description") or "").strip()
    if not desc or desc.lower() in ("test zim", "d"):
        for pat, text in _KNOWN:
            if re.search(pat, pack.name.lower()):
                desc = text
                break
    return (desc or m.get("title") or pack.name).rstrip(". ")


def _chat_json(messages: list[dict], model: str, url: str) -> str:
    """One short non-streaming request. Ollama's native API lets us switch
    'thinking' off (fast) and ask for JSON; fall back to the OpenAI-style API."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    native = {"model": model, "messages": messages, "stream": False, "format": "json",
              "think": False, "options": {"temperature": 0, "num_predict": 80}}
    for body, path in ((native, "/api/chat"), ({**native, "think": None}, "/api/chat")):
        body = {k: v for k, v in body.items() if v is not None}
        try:
            req = urllib.request.Request(ollama_api.base_url(url) + path, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with opener.open(req, timeout=60) as r:
                return json.load(r)["message"]["content"]
        except Exception:
            continue
    # Not Ollama (e.g. llama.cpp): the OpenAI-compatible endpoint
    return "".join(llm.chat_stream(messages, model=model, base_url=url, temperature=0, timeout=60))


TERMS_PROMPT = """Also list 4 to 8 extra search words a good source would use for this question:
synonyms, the technical names, related terms (e.g. for "fridge food in a power cut":
refrigerator, power outage, perishable, food safety, spoil). Single words or short phrases."""


def plan(question: str, packs: list, model: str, url: str, history: list[dict] | None = None,
         pick: bool = True, expand: bool = False, max_packs: int = 4) -> tuple[list | None, list[str]]:
    """One short model call that picks packs and/or suggests extra search terms.
    Returns (chosen packs or None, extra terms)."""
    pick = pick and len(packs) > 2
    if not pick and not expand:
        return None, []
    earlier = [m["content"] for m in (history or []) if m.get("role") == "user"][-2:]
    context = ("Earlier questions in this conversation: " + " | ".join(earlier) + "\n") if earlier else ""
    if pick:
        system = ROUTER_PROMPT + ("\n" + TERMS_PROMPT + '\nReply with JSON only, like {"packs": ["name1"], "terms": ["word"]}.'
                                  if expand else "")
        lines = "\n".join(f"- {p.name}: {describe(p)}" for p in packs)
        user = f"SOURCES:\n{lines}\n\n{context}QUESTION: {question}\n/no_think"
    else:
        system = ("You help search an offline library. " + TERMS_PROMPT
                  + '\nReply with JSON only, like {"terms": ["word1", "word2"]}.')
        user = f"{context}QUESTION: {question}\n/no_think"
    try:
        raw = _chat_json([{"role": "system", "content": system}, {"role": "user", "content": user}], model, url)
    except Exception:
        return None, []
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.S)
    match = re.search(r"\{.*\}", raw, re.S)
    try:
        data = json.loads(match.group(0)) if match else {}
    except (ValueError, TypeError):
        data = {}
    chosen = []
    if pick:
        by_name = {p.name.lower(): p for p in packs}
        for n in data.get("packs") or [] if isinstance(data.get("packs"), list) else []:
            p = by_name.get(str(n).strip().lower())
            if p is not None and p not in chosen:
                chosen.append(p)
    terms = [str(t).strip() for t in (data.get("terms") or []) if isinstance(data.get("terms"), list) and str(t).strip()][:8] \
        if expand else []
    return (chosen[:max_packs] or None), terms


def choose(question: str, packs: list, model: str, url: str, history: list[dict] | None = None,
           max_packs: int = 4) -> list | None:
    """Return the packs to search (a subset of ``packs``), or None to search them all."""
    return plan(question, packs, model, url, history, pick=True, expand=False, max_packs=max_packs)[0]
