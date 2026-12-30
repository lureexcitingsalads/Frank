"""The rules for Frank's unattended (overnight) work.

The big model works overnight because waiting doesn't matter then. It is only ever asked small, fixed
questions and only its fixed-shape answers are used (search phrases of 1-4 words; "does this passage
help: yes/no + a short reason"). It never chooses a site, a file, a command or a setting. On top of
that, every night has hard limits, all enforced here, outside the model:

- a time window (1-6 a.m.) and a maximum running time;
- a maximum number of model calls and of page fetches;
- only the fixed list of research sites (never the open web or your search server);
- it stops as soon as you use Frank, so it never competes with you for the PC;
- only topic words leave the PC: no numbers and no names or places from your question;
- nothing it finds is trusted until you approve it on the Research page.
"""

from __future__ import annotations

import re
import time

START_HOUR, END_HOUR = 1, 6
MAX_MINUTES = 180
MAX_MODEL_CALLS = 60
MAX_FETCHES = 150
IDLE_MINUTES = 10  # a question asked this recently means you're using Frank


class StopNight(BaseException):
    """A limit was reached: stop the night's work, keeping what's done. A BaseException on purpose:
    the research code skips over ordinary errors (a site down, a page that won't parse), and a limit
    must never be skipped over like one of those."""


class Budget:
    def __init__(self, automatic: bool = True, last_activity=lambda: 0.0, clock=time.time,
                 local=time.localtime, model_calls: int = MAX_MODEL_CALLS, fetches: int = MAX_FETCHES,
                 minutes: int = MAX_MINUTES):
        self.automatic = automatic
        self.last_activity = last_activity
        self.clock, self.local = clock, local
        self.started = clock()
        self.max_calls, self.max_fetches, self.max_minutes = model_calls, fetches, minutes
        self.calls = self.fetched = 0
        self.hosts: set[str] = set()
        self.sent: list[str] = []
        self.stopped = ""

    def _stop(self, why: str):
        self.stopped = why
        raise StopNight(why)

    def check(self) -> None:
        """Between steps: stop if the night is over or you're using Frank."""
        if self.stopped:
            raise StopNight(self.stopped)
        if self.automatic:
            hour = self.local(self.clock()).tm_hour
            if not START_HOUR <= hour < END_HOUR:
                self._stop(f"it's past {END_HOUR} a.m.")
            if (self.clock() - self.started) / 60 >= self.max_minutes:
                self._stop(f"the {self.max_minutes}-minute limit for a night was reached")
            if self.clock() - self.last_activity() < IDLE_MINUTES * 60:
                self._stop("you're using Frank, so overnight work stepped aside")

    def model_call(self) -> None:
        self.check()
        if self.calls >= self.max_calls:
            self._stop(f"the limit of {self.max_calls} model calls was reached")
        self.calls += 1

    def fetch(self, host: str) -> None:
        self.check()
        if self.fetched >= self.max_fetches:
            self._stop(f"the limit of {self.max_fetches} page fetches was reached")
        self.fetched += 1
        self.hosts.add(host)

    def summary(self) -> str:
        mins = (self.clock() - self.started) / 60
        out = (f"Limits used: {self.calls}/{self.max_calls} model calls, {self.fetched}/{self.max_fetches} "
               f"page fetches, {mins:.0f} min" + (f" of {self.max_minutes}" if self.automatic else "") + ".")
        if self.hosts:
            out += " Sites contacted: " + ", ".join(sorted(self.hosts)) + "."
        if self.stopped:
            out += f" Stopped early: {self.stopped}."
        return out


_PROPER = re.compile(r"(?<![.!?]\s)(?<!^)\b([A-Z][a-z]+)\b")


def private_words(question: str) -> set[str]:
    """Words in the question that may identify you: names and places (capitalised mid-sentence)."""
    first = re.match(r"\s*\W*(\w+)", question)
    names = {m.group(1).lower() for m in _PROPER.finditer(question)}
    if first:
        names.discard(first.group(1).lower())  # the first word is capitalised anyway
    return names


def clean_phrase(phrase: str, question: str) -> str:
    """What may leave the PC from a model-written search phrase: topic words only. Numbers (ages,
    addresses, dates) and names or places taken from your question are dropped."""
    blocked = private_words(question)
    words = [w for w in re.sub(r"[^a-z -]", " ", phrase.lower()).split() if w not in blocked]
    return " ".join(words)
