"""Knowing what the library doesn't cover, and doing something about it.

A search always returns its best matches, however poor, so "found something" says little. Here a question
counts as covered only when one passage mentions most of what it is about. When none does, Frank searches
the web if there is internet, tells the model so it can say which part has no source, and puts the question
on the research list for the overnight look-up (kb/research.py). Pages the model finds helpful go into the offline
library by themselves, marked as not reviewed.
It never holds an answer back: the model still answers as fully as it can.
"""

from __future__ import annotations

from . import facts, research
from .store import Hit

ENOUGH = 0.6    # one passage must mention this share of the question's topic words
MIN_WORDS = 2   # fewer topic words than this can't be judged

NOTE = ("NO GOOD SOURCE: nothing found covers this question well. Answer as fully as you can from your own knowledge, "
        "and say in one short sentence which part no source backs up. If it turns on a fact you aren't sure of, "
        "search first, with different words.")


def covered(question: str, hits: list[Hit]) -> bool:
    """Does one passage cover what is asked? Checked facts count, and so does a question too short to judge."""
    words = research.key_words(question)
    if len(words) < MIN_WORDS or any(h.pack == facts.PACK_NAME for h in hits):
        return True
    return any(research.share(words, f"{h.title} {h.section} {h.body}") >= ENOUGH for h in hits)


def web_query(question: str) -> str:
    """What is sent to the user's search server: the topic words, not the whole question."""
    return " ".join(research.key_words(question))


def summary() -> str:
    """For questions about Frank itself: what it knows it doesn't know."""
    waiting, found = research.queue(), research.pending()
    if not waiting and not found:
        return "Known gaps: none recorded yet. A question my sources don't cover is put on a list and looked up overnight."
    out = f"Known gaps: {len(waiting)} question(s) my sources didn't cover, waiting to be looked up"
    if waiting:
        out += " (" + "; ".join(x["q"][:80] for x in waiting[-5:]) + ")"
    return out + f". {len(found)} found page(s) wait for your yes: type /gaps."
