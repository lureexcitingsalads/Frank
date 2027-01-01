"""The user's own setup: a short card the model always has, and staying on the pack they named.

In a real chat (2027-01-01) the user said "look at homelab manual", then wrote a message with few telling words.
The library was searched for those words, an investment forum came back, and Frank asked for the server's system and
hardware, which are on the manual's first page. So:
  card     purpose, system, hardware, addresses and apps, taken from the pack's "at a glance" section
  named    the pack the user names ("the homelab manual", "check iFixit"): searched first
  moved_on has the subject changed? Until then the named pack stays in front
"""

from __future__ import annotations

import re

from .store import Hit

HOME = "homelab"
SECTION = "at a glance"
CARD_WORDS = 120   # the whole card, heading included
HEADING = "THE USER'S HOMELAB (short card from their own manual):"
# With a longer rule here, "boost leaks on my X5" was answered with "you don't have an X5 listed in your homelab notes".
RULES = ("This card is background for questions about that server only. The user has many other things that aren't on it (cars, "
         "appliances, projects). For any other question, answer exactly as if the card weren't here: don't mention it, the server "
         "or their notes. Never ask the user for something that is on it.")
HOME_RULES = ("ABOUT THEIR OWN SETUP: say something about the user's files, folders, devices or settings only if it is on the card, in "
              "a passage or in what they told you; never make it up. Their manual is much longer than the passages you see, and covers "
              "addresses, apps, drives, backups, VPN, network, security, monitoring and updates. So never ask the user how it is set "
              "up and never say the manual doesn't have something before you have searched for it. If you need to ask, ask what they "
              "want to do, what goes wrong and what they prefer.")
_THEIR_FILES = re.compile(r"\bmy (?:\w+ )?(?:files?|folders?|notes|documents|manual)\b|\bfiles? of mine\b", re.I)

# What goes on the card, most important first. Each is the start of a line in the manual's section.
_WANTED = ("primary goal", "operating system", "homelab hardware", "network", "apps", "drives", "the pc", "backups", "users")


def _plain(line: str) -> str:
    return " ".join(re.sub(r"[*`]", "", line).lstrip("-# ").split())


def make_card(body: str) -> str:
    """The section in at most CARD_WORDS words: whole lines, and only the first sentences of a long one."""
    lines = [_plain(x) for x in body.splitlines() if x.strip()]
    room, out = CARD_WORDS - len(HEADING.split()), []
    for start in _WANTED:
        line = next((x for x in lines if x.lower().startswith(start)), "")
        if not line:
            continue
        kept = ""
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line)[:2]:
            if len(f"{kept} {sentence}".split()) > room:
                break
            kept = f"{kept} {sentence}".strip()
        if kept:
            out.append(kept)
            room -= len(kept.split())
    return HEADING + "\n" + "\n".join(out) if out else ""


def glance(pack) -> Hit | None:
    """The pack's "at a glance" section as a passage."""
    rows = pack.conn.execute("SELECT title, section, body, rowid FROM chunks WHERE section LIKE ? ORDER BY rowid LIMIT 1",
                             (f"%{SECTION}%",)).fetchall()
    return Hit(pack.name, rows[0][0], rows[0][1], rows[0][2], None, 0.0, rows[0][3]) if rows else None


def read_card(pack) -> str:
    """The card from this pack, or "" when it has no such section."""
    hit = glance(pack)
    return make_card(hit.body) if hit else ""


def about_setup(question: str, hits: list[Hit]) -> bool:
    """Do the longer rules about the user's own things belong with this question?"""
    return any(h.pack == HOME for h in hits) or bool(_THEIR_FILES.search(question))


# -- which pack the user names ------------------------------------------------------------------------
_LOOK = r"(?:look(?:ing)? (?:at|in|into|through|up in)|check|search|read|see|consult|according to|from|based on)\s+(?:the |my |your |our )?"
_KINDS = r"(?:packs?|manuals?|library|libraries|notes|guides?|documents?|docs|files|database)"
_ALIASES = {
    HOME: r"home ?-?lab|home ?-?server|(?<=my )server",
    "your-documents": r"documents|books|pdfs",
    "enwiki": r"enwiki|wikipedia",
}
_THE_MANUAL = re.compile(r"(?<!')\b(?:the|my|that|our) manual\b(?! (?:transmission|gearbox|gear|mode|override|for|of|labou?r|setting))", re.I)
_BARE = re.compile(rf"\b(?:{_ALIASES[HOME]})\b", re.I)
BARE_WORDS = 15  # in a longer message "homelab" is one interest of several, not where to look


def named(question: str, packs: list) -> tuple[str, bool]:
    """(the pack this question names or "", did they say it outright). "The manual" alone is the homelab manual,
    unless it turns out to be about something else (moved_on)."""
    have = {p.name for p in packs}
    for p in packs:
        if p.name == "frank-help":
            continue
        full, short = re.escape(p.name), re.sub(r"^zimgit-|-zim$|\.stackexchange$", "", p.name)
        alias = _ALIASES.get(p.name) or "|".join({full, re.escape(short).replace(r"\-", "[- ]")})
        # "Check the electronics" isn't a pack: a plain word needs "pack" or its full name behind it.
        plain = p.name.endswith((".stackexchange", "-starter")) or p.name.startswith("zimgit-")
        looked = full if plain else alias
        if re.search(rf"\b{_LOOK}(?:{looked})\b|\b(?:{alias}) {_KINDS}\b", question, re.I):
            return p.name, True
    if HOME in have and (_THE_MANUAL.search(question)
                         or len(question.split()) <= BARE_WORDS and _BARE.search(question)):
        return HOME, False
    return "", False


# -- has the subject changed? -------------------------------------------------------------------------
# On the real library, 20 questions after "look at the homelab manual": for follow-ups the best passage elsewhere was
# at most 0.08 closer in meaning than the manual's (once 0.13), for a new subject 0.12 to 0.31.
CLEARLY = 0.14
SOMEWHAT, POOR = 0.11, 0.62
ALSO = 0.78  # so close in meaning that it goes next to the named pack's own passages


_ELSEWHERE = re.compile(r"^\W*(?:ok(?:ay)?,? )?(?:back to|moving on|(?:a )?(?:different|unrelated|new) (?:question|topic|subject)|on (?:a|an)(?:other| different) )", re.I)
_MODEL = re.compile(r"\b[a-z]{1,4}\d\w*\b", re.I)


def elsewhere(question: str) -> bool:
    return bool(_ELSEWHERE.search(question))


def says_so(question: str, pack, named: bool = False) -> bool:
    """The words show the subject has changed: "back to the X5", or a model number the pack has never heard of.
    named: this message names the pack itself ("back to the homelab")."""
    return not named and elsewhere(question) or any(not pack.doc_freq(w.lower()) for w in _MODEL.findall(question))


def moved_on(inside: float, outside: float) -> bool:
    """inside, outside: how close the best passage in the named pack and in the others is to the question."""
    gain = outside - inside
    return gain >= CLEARLY or gain >= SOMEWHAT and inside < POOR


def note(title: str) -> str:
    """Goes right behind the question: on "look at homelab manual" the model repeated its answer about a car."""
    return f"(The user wants this answered from \"{title}\": its passages come first. Answer this message; don't repeat an earlier answer.)"
