"""What day it is, whether there is internet, and whether a question needs newer facts than the model has.

A model only knows the world up to its training, and left alone it assumes that is still today. So
every prompt says the date. While there is internet the model answers by itself, at once, and the
web is searched only for questions about things that change; the library is for when there is none.
"""

from __future__ import annotations

import os
import re
import socket
import time

_CHECK = (("1.1.1.1", 443), ("8.8.8.8", 53))  # any answer means there is internet; nothing is sent
_KEEP = 20.0  # seconds one check counts for, so a conversation doesn't check before every question
_last = (0.0, False)


def online() -> bool:
    """Is there internet right now? ``KB_ONLINE=0`` or ``1`` answers for it (tests, or trying it out)."""
    global _last
    forced = os.environ.get("KB_ONLINE")
    if forced in ("0", "1"):
        return forced == "1"
    if _last[0] and time.monotonic() - _last[0] < _KEEP:
        return _last[1]
    ok = False
    for address in _CHECK:
        try:
            socket.create_connection(address, timeout=1.0).close()
            ok = True
            break
        except OSError:
            continue
    _last = (time.monotonic(), ok)
    return ok


def today_line(now: time.struct_time | None = None) -> str:
    now = now or time.localtime()
    date = f"{time.strftime('%A', now)}, {now.tm_mday} {time.strftime('%B %Y', now)}"
    return (f"TODAY is {date}. Your training ended well before that, so the newest thing you remember is not the "
            "newest there is. Work out ages, years and \"how long ago\" from today's date. Passages given with a "
            "question are newer than your memory: trust them on anything that changes. Without one, answer from "
            "memory and, when it matters, say it may be out of date.")


_PEOPLE = (r"president|prime minister|premier|mayor|minister|governor|ceo|leader|king|queen|pope|champions?|coach|"
           r"captain|owner|richest|tallest|oldest|fastest|largest|biggest")
_FRESH = re.compile(
    r"\b(latest|newest|most recent|recent(ly)?|currently|right now|these days|as of|up[- ]to[- ]date|"
    # "current" alone is usually amps
    r"current (version|price|model|status|record|rate|population|law|rules?|" + _PEOPLE + r")|"
    r"today'?s?|tonight|tomorrow|yesterday|this (week|weekend|month|year|season|summer|winter|spring|fall)|"
    r"last (night|week|weekend|month|year|season)|next (week|month|year|season)|"
    r"news|headlines|weather|forecast|road conditions|wildfires?|"
    r"prices?|how much (is|are|does|do) .{1,60}\b(cost|worth|sell for)|on sale|in stock|where can i buy|"
    r"stock market|exchange rate|interest rates?|mortgage rates?|inflation|minimum wage|"
    r"scores?|standings|playoffs?|who won|who is winning|election|"
    r"release date|(been|get|got|was|is it) released|(coming|came) out|new (version|model|update|release)|"
    r"recalls?|open(ing)? hours|still (alive|open|available|supported|in business)|"
    r"search (the web|online|the internet|for)|look (it |this |that )?up|google|"
    r"who('s| is| are) (the |our )?(\w+ ){0,3}(" + _PEOPLE + r"))\b", re.I)
_YEAR = re.compile(r"\b(20\d\d)\b(?!\s*(m|mm|metres?|meters?|ft|feet|psi|rpm|w|watts?|v|volts?|k|ohms?|hz|kg|lbs?)\b)", re.I)
_KNOWN_UNTIL = 2024  # models are trained on less and less from their last year


def needs_fresh(question: str) -> bool:
    """Is it about something that changes, so a model's memory is likely out of date?"""
    return bool(_FRESH.search(question)) or any(_KNOWN_UNTIL <= int(m.group(1)) <= time.localtime().tm_year + 2
                                                for m in _YEAR.finditer(question))
