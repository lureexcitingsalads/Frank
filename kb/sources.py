"""Do the passages really answer the question, and does the answer agree with them?

Word matching can't tell: for "is it a bad idea to run a generator in my garage with the door open?" the library gave
garage doors, and gaps.covered() called that covered. Meaning scores can't either: on 15 real questions useless passages
scored up to 0.78 and useful ones from 0.75. The main model can, in 2 to 3 seconds:
  fitting   which passages help, and better search words when they don't. The others are left out
  check     after the answer: what in it a source contradicts, and which facts a wrong value would matter for have no source
Both only add information. An answer is never held back or changed, and when the model gives no usable reply
everything goes on as if it hadn't been asked.
"""

from __future__ import annotations

import json
import re
import urllib.request

from . import ollama_api
from .store import Hit

SYSTEM = {"role": "system", "content": "You help an offline reference app. Reply only with JSON."}

FIT = """Question: {question}

{passages}

Which of these passages help answer this exact question? A passage on a related but different topic, about another make or model, or that only shares words with it, does not count. Also write a web search (2 to 7 words, no personal details) that would find a good source. Reply only with JSON like {{"help": [1, 3], "search": "..."}}; nothing helps: "help": []."""

CHECK = """Question: {question}

SOURCES:
{passages}

ANSWER TO CHECK:
{answer}

Compare the answer with the sources. Report only:
- "conflicts": statements in the answer that a source about the same thing clearly contradicts: both can't be true. Copy the words from the ANSWER TO CHECK into "answer" and the words from the source into "says". A missing detail, another wording or another thing is not a conflict.
- "unsourced": at most 3 exact facts in the answer that no source states and that would do harm or damage if wrong (a dose, torque, pressure, temperature, voltage, mixing ratio, time limit). Not general advice.
Usually both are empty. Reply only with JSON like {{"conflicts": [{{"answer": "under 15 words", "source": 2, "says": "under 15 words"}}], "unsourced": ["under 8 words"]}}."""


def _ask(prompt: str, model: str, url: str, room: int, timeout: float) -> dict:
    body = {"model": model, "messages": [SYSTEM, {"role": "user", "content": prompt}], "stream": False, "format": "json",
            "think": False, "options": {"temperature": 0, "num_predict": room}}
    req = urllib.request.Request(ollama_api.base_url(url) + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            got = json.loads(json.load(r)["message"]["content"])
        return got if isinstance(got, dict) else {}
    except Exception:  # no such model, not Ollama, cut off: carry on without it
        return {}


def _passages(hits: list[Hit], words: int) -> str:
    return "\n\n".join(f"[{i}] {h.title}" + (f" > {h.section}" if h.section else "") + "\n" + " ".join(h.body.split()[:words])
                       for i, h in enumerate(hits, 1))


def fitting(question: str, hits: list[Hit], model: str, url: str) -> tuple[list[Hit] | None, str]:
    """(the passages that help, better search words). None: couldn't tell, keep what there is."""
    if not hits:
        return [], ""
    got = _ask(FIT.format(question=question[:600], passages=_passages(hits, 110)), model, url, 80, 45)
    helps = got.get("help")
    if not isinstance(helps, list):
        return None, ""
    search = " ".join(re.findall(r"[\w.'/-]+", str(got.get("search") or "")))[:80]
    picked = {n for n in helps if isinstance(n, int)}
    return [h for i, h in enumerate(hits, 1) if i in picked], search


CONFIRM = """Question: {question}

One text says: "{answer}"
Another text says: "{says}"

Are both about the same thing, and is it impossible that both are right? Different things, a missing detail or another wording: false. Reply only with JSON like {{"contradict": true}}."""

# A wrong one breaks or hurts something: torque, pressure, dose, voltage, mixing ratio, temperature.
_RISKY = re.compile(r"\b\d[\d.,]*\s*(?:-|to|–)?\s*\d*\s*(?:lb-?ft|ft-?lbs?|in-?lbs?|n[·. ]?m|psi|kpa|bar|mg|mcg|ml/kg|volts?|amps?|°\s?[cf])(?![a-z])", re.I)
NO_SOURCE = "No source was found for the figures in this answer. Check them before you rely on them."


def risky_figures(answer: str) -> bool:
    return bool(_RISKY.search(answer))


def _in(words: str, text: str) -> bool:
    """Is this (nearly) what the text says? The model also "quotes" things that aren't there."""
    want = set(re.findall(r"\w+", words.lower()))
    return bool(want) and len(want & set(re.findall(r"\w+", text.lower()))) >= 0.75 * len(want)


_FIGURE = re.compile(r"\d")


def worth_checking(answer: str, hits: list[Hit]) -> bool:
    """Something to compare with, and enough said to be wrong about."""
    return bool(hits) and len(answer.split()) >= 6


def check(question: str, answer: str, hits: list[Hit], model: str, url: str) -> dict:
    """{"conflicts": [{"answer", "source", "says"}], "unsourced": [...]}, both maybe empty. {} when it couldn't be checked."""
    got = _ask(CHECK.format(question=question[:600], passages=_passages(hits, 220), answer=answer[:6000]), model, url, 220, 60)
    if "conflicts" not in got and "unsourced" not in got:
        return {}
    clip = lambda x: " ".join(str(x or "").split())[:140]
    found = [{"answer": clip(c.get("answer")), "source": c["source"], "says": clip(c.get("says"))}
                 for c in got.get("conflicts") or [] if isinstance(c, dict) and isinstance(c.get("source"), int)
                 and 1 <= c["source"] <= len(hits) and c.get("answer") and c.get("says")]
    # It sees the conflict and quotes the wrong side ("NEVER run a generator ..." as the answer's words). Then the
    # answer's opening is what counts: that is where it says yes or no.
    opening = ""
    for sentence in re.split(r"(?<=[.!?])\s", " ".join(answer.split())):  # "Not necessarily." alone says nothing
        opening = clip(f"{opening} {sentence}")
        if len(opening.split()) >= 7:
            break
    found = [c if _in(c["answer"], answer) else {**c, "answer": opening} for c in found]
    conflicts = [c for c in found[:3] if _in(c["says"], f"{hits[c['source'] - 1].title} {hits[c['source'] - 1].body}")
                 and _ask(CONFIRM.format(question=question[:300], **c), model, url, 20, 30).get("contradict") is True]
    # Only figures that are really in the answer: the model also lists things it didn't say.
    unsourced = [clip(u) for u in got.get("unsourced") or [] if isinstance(u, str) and _FIGURE.search(u)
                 and all(n in answer for n in re.findall(r"\d+(?:[.,]\d+)?", u))]
    return {"conflicts": conflicts, "unsourced": unsourced[:3]}


def lines(found: dict) -> list[str]:
    """What the user sees under the answer: nothing when all is well."""
    out = [f"Check this: the answer says \"{c['answer']}\", but source [{c['source']}] says \"{c['says']}\"."
           for c in found.get("conflicts", [])]
    if found.get("unsourced"):
        out.append("No source for: " + "; ".join(found["unsourced"]) + ". Check before you rely on it.")
    return out
