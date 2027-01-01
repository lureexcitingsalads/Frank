"""What a question needs, decided by Frank so the user never has to: which sources to use.

  chat    greetings, opinions, writing     just answer
  code    programming                      just answer
  logic   puzzles and sums                 just answer, arithmetic done by Frank (kb/calc.py)
  fact    facts, how-to, repair, safety    the library, online or not
Things that change also go to the web (fresh.needs_fresh). The user's own packs are looked at for
every question, and used when they match. When the model is unsure in the first three it can search.
No thinking first: measured on 76 questions, 3 runs each, it got no more right (219 of 228 against 220) and
took three times as long. It is there on request (/deep, /think on).
Plain rules: instant and predictable; anything unclear counts as a fact.
"""

from __future__ import annotations

import re

from . import safety

# The user's own packs. The closeness in meaning (0..1) from which a passage counts as a match: on the
# user's real packs their own questions scored 0.69-0.81 and all others at most 0.67.
OWN_PACKS = {"homelab": 0.68, "your-documents": 0.72, "frank-research": 0.72}
# "my printer is offline" scores like a real question about the user's own things. From here up to a match,
# their notes go to the model next to the library's passages, and it judges.
MAYBE = 0.63
# About the user's own things: nothing else knows better. Not the documents they add: those can be any book, and
# a survival handbook must not stand in for the library on brake pads or CPR. They go next to it.
PERSONAL = ("homelab",)

_CODE = re.compile(
    r"```|\b(write|fix|debug|refactor|explain|review|make|create|need|give)\b.{0,60}\b"
    r"(function|script|regex|sql|macro|unit tests?|web ?page|batch file|program in|code (that|to|for|in|which))\b|"
    r"\b(python|javascript|typescript|c\+\+|c#|golang|html|css|sql query|regular expression|numpy|pandas|"
    r"stack trace|traceback|syntax ?error|arduino sketch)\b", re.I | re.S)
_TROUBLE = re.compile(
    r"\b(won'?t|will not|doesn'?t|does not|isn'?t|not working|stopped|keeps? \w+ing|fault\w*|fail(s|ed|ing|ure)?|broken?|"
    r"leak\w*|noises?|rattl\w*|error|problems?|troubleshoot\w*|repair\w*|symptoms?|codes? [pbcu]\d{4}|[pbcu]\d{4}|"
    r"misfir\w*|slow(er|ly)?|freez\w*|stuck|dead|weird|smells?|overheat\w*|crash\w*|warning light|likely (cause|at fault|problem)|what('?s| is) wrong|replace first|clean first)\b", re.I)
_UNIT = (r"%|percent|°|degrees?|volts?|v|amps?|a|ma|ah|mah|watts?|w|kw|kwh|ohms?|k|hz|mm|cm|m|km|in|inch(es)?|ft|feet|foot|"
         r"yards?|miles?|psi|kpa|bar|lbs?|pounds?|kg|g|grams?|oz|l|ml|litres?|liters?|gallons?|cups?|n·?m|lb-ft|rpm|"
         r"hours?|minutes?|seconds?|days?|weeks?|months?|years?|km/h|mph|awg|people|times|dollars?")
_AMOUNT = re.compile(rf"(\$\s?\d[\d,.]*|\b\d[\d,.]*\s*-?\s*({_UNIT})(?![a-z]))", re.I)
_ASKS_AMOUNT = re.compile(r"\b(how (many|much|long|far|fast|big|tall|wide|heavy|old)|what('?s| is| are| would| will)|which|"
                          r"calculate|work out|convert|about how|what)\b", re.I)
_LOGIC = re.compile(
    r"\b(puzzle|riddle|probability|odds of|dice|coin flips?|factorial|prime numbers?|square root|average of|"
    r"percent(age)? of|\d+ ?% of|how many (times does|letters|days (are|is)|zeros)|which (number|is) (is )?(larger|bigger|smaller|greater)|"
    r"(sisters?|brothers?) (has|have|does|do)|days (from|between|until)|hands of a clock|"
    r"calculate|solve|convert \d)\b|\d\s*[-+*/×^]\s*\d+(\s|\?|$|=)|\d(x| x )\d+(\s|\?|$|=)", re.I)  # not "E70 X5"
_GREETING = re.compile(r"^\W*(hi|hello|hey|yo|good (morning|afternoon|evening|night)|thanks?|thank you|thx|ok(ay)?|cool|"
                       r"great|nice|perfect|awesome|lol|bye|goodbye|see you|sorry|how are you|how'?s it going|what'?s up|"
                       r"yes|no|sure|never ?mind|that (worked|helped))\b", re.I)
_WRITING = re.compile(
    r"\b((write|compose|draft|make up|tell me|give me|create|rewrite|reword|rephrase|shorten|proofread|translate|"
    r"summari[sz]e|brainstorm)\b.{0,60}\b(poems?|stor(y|ies)|jokes?|songs?|limericks?|haikus?|emails?|letters?|messages?|"
    r"texts?|reply|speech|toast|captions?|names?|ideas|slogans?|cards?|this|paragraph|sentences?)|"
    r"(what do you think (of|about)|do you (like|think|prefer|have a favou?rite)|your (opinion|favou?rite)|i feel|i'?m (bored|sad|"
    r"tired|happy|lonely|stressed)|let'?s (talk|chat|play)|cheer me up))\b", re.I | re.S)
_ALSO_ASKS = re.compile(r"\b(who|what|when|where|which|how (many|much|old|long|high|deep|far))\b[^?.!]*\?", re.I)
_OPINION = re.compile(r"\b(do you|you think|should i (say|write|call)|your)\b", re.I)
_QUESTION = re.compile(r"\?|^\W*(who|what|when|where|why|how|which|is|are|was|were|do|does|did|can|could|should|would|will|"
                       r"tell me (about|how|what|why)|explain|describe|list|show me how|help me|find|look up|search|define|compare|"
                       r"i need to|i want to|steps)\b", re.I)
_NUMBER = re.compile(r"\b\d[\d,.]*")
_STATEMENT = re.compile(r"^\W*(i|i'?m|i'?ve|i'?ll|we|we'?re|my|our|that|it|it'?s|this|you|you'?re|he|she|they|just|so|well|but|and)\b", re.I)
# Happening right now: help at once, no thinking first.
_NOW = re.compile(r"\b((is|are|'s|'re|am|'m|started|just|won'?t|isn'?t|has|have) (\w+ ){0,3}(chok\w*|bleed\w*|unconscious|"
                  r"unresponsive|breathing|overdos\w*|drown\w*|seizing|swallowed|poisoned|electrocuted|collapsed)|"
                  r"having (a|an) (\w+ )?(seizure|stroke|heart attack|allergic reaction|asthma attack)|smell gas|"
                  r"on fire|help me now)\b", re.I)


_LOVED = (r"(dog|puppy|cat|kitten|horse|bird|rabbit|pet|mom|mum|mother|dad|father|parents?|wife|husband|partner|son|daughter|"
          r"baby|child|brother|sister|grand\w+|uncle|aunt|cousin|friend|buddy)")
_LOSS = re.compile(rf"\b(my|our) (\w+ ){{0,2}}{_LOVED} (just |has |have )?(died|passed( away)?|is gone)\b|\bi miss (him|her|them)\b", re.I)


def kind(question: str) -> str:
    q = question.strip()
    if _CODE.search(q):
        return "code"
    if safety.is_urgent(q) or safety.check_library(q):
        return "fact"
    if _LOSS.search(q) and "?" not in q and len(q.split()) <= 14 and not re.search(r"\b(how|what|who|where|when|need|help|tell|should|do i)\b", q, re.I):
        return "chat"  # only sharing it: kindness, not passages about grief. Any question still gets the library
    if _GREETING.match(q) and len(q.split()) <= 8 and not _TROUBLE.search(q):
        return "chat"
    if _WRITING.search(q):
        # "Tell me a joke about the lake monster, and what's it called?" asks for a fact too.
        return "fact" if _ALSO_ASKS.search(q) and not _OPINION.search(q) else "chat"
    if _LOGIC.search(q):
        return "logic"
    if _TROUBLE.search(q):
        return "fact"
    amounts = len(_AMOUNT.findall(q))
    if _ASKS_AMOUNT.search(q) and (amounts >= 2 or amounts and len(_NUMBER.findall(q)) >= 3):
        return "logic"
    asks = _QUESTION.search(q) or re.search(r"\bi (need|want|have) to know\b|\bi need help\b", q, re.I)
    return "chat" if _STATEMENT.search(q) and not asks else "fact"


# A home server's manual is close in meaning to any "what should I check first?", and if the server is a laptop,
# to every laptop. So faults and how-to get the library too, whatever the notes score.
_HOW_TO = re.compile(r"\b(how (do|can|should|would) (i|we|you)|how to|what (should|do|can) (i|we) (check|do|try|look)|"
                     r"where (do|should) (i|we) start|replac\w+|fix\w*|check (first|next))\b", re.I)


def looks_up(question: str) -> bool:
    """A plain look-up ("what time is my backup?"), not a fault or a how-to."""
    return not (_TROUBLE.search(question) or _HOW_TO.search(question))


# The user wants their idea or claim judged, or disputes an answer: worth a short check first (ask.CHECK).
_JUDGE = re.compile(
    r",\s*(right|correct|yes|no|eh|yeah|true)\s*\?|\b(good|bad|smart|sound|solid|great|safe|dumb|stupid) (plan|idea|habit|move|call|bet)\s*\?|"
    r"\b(right way|is (that|this) (right|true|correct)|sounds? (good|right|ok(ay)?)|makes? sense|thoughts|good|smart)\s*\?|"
    r"\bwhat do you think\b|\bam i (right|wrong|crazy|missing|doing)\b|\bbe (honest|frank|brutal)\b|\bis it true\b|"
    r"\bi'?(ve| have) decided\b|\bmy (plan|idea|theory|guess) is\b|\bi'?m (planning (to|on)|thinking (of|about))\b|"
    r",\s*(is|does|are|do|wo|would|ca|could|did|has|should)n['\u2019]?t (it|he|she|they|that|you|i|we)\s*\?|\bi (believe|reckon|figure)\b|"
    r"^\s*i['\u2019]?m (going to|gonna)\b[^?]*$", re.I)
# "I'll put in a 20. Good fix?", "I rinse it twice. Is that fine?": a statement, then a few words asking for a verdict.
_VERDICT_TAIL = re.compile(r"\w[.;!]\s+(?!(what|which|when|where|who|why|how|any|can|could|do you)\b)([\w'\u2019]+\s+){0,3}[\w'\u2019]+\s*\?\s*$", re.I)
_DISPUTE = re.compile(
    r"^\s*(no[,.! ]|nope|wrong|come on|that'?s (wrong|not (right|true|it|what))|it'?s not\b|i (disagree|don'?t (think|agree|believe))|"
    r"but (i|my|it|that)\b|actually\b|sorry, (but|i)\b|i'?m (an? |pretty |quite |very )?(sure|certain|positive)|i was (taught|told)|"
    r"i'?ve (done|always|been)|everybody|everyone)|\byou'?re (wrong|mistaken)\b|\bi really think\b|\bi'?m (sure|telling you)\b|"
    r"\bcan'?t be (it|right|that)\b|\b(always (said|says|told)|told me|swears?|i('?ve)? (read|heard))\b", re.I)
_PREDICTS = re.compile(r"^\s*(will|should i|can i|could i|is it (safe|ok(ay)?|worth)|would it)\b", re.I)


def weighs(question: str, follow_up: bool = False) -> bool:
    """Is the user asking to have an idea or claim judged, or disputing the last answer?"""
    if safety.is_urgent(question) or re.match(r"\s*no,? (thanks|thank you|problem)", question, re.I):
        return False
    return bool(_JUDGE.search(question) or _VERDICT_TAIL.search(question) or follow_up and _DISPUTE.search(question))


def rated(question: str, follow_up: bool = False) -> bool:
    """Does the answer need to say how sure it is: advice, a diagnosis, a prediction, a dispute?"""
    return weighs(question, follow_up) or bool(_PREDICTS.search(question) or _TROUBLE.search(question))


def happening_now(question: str) -> bool:
    return safety.is_urgent(question) and bool(_NOW.search(question)) or bool(re.search(r"\bsmell gas\b", question, re.I))


# "What do I open to see my photos?": the answer is a line in a list of addresses, which matches the question
# poorly, so that list is looked up by what it is.
ADDRESSES = "web addresses, links and ports of the apps"
_ADDRESS = re.compile(r"\b(address(es)?|url|link|ports?|web ?site|web ?page|browser|what do i (open|type)|"
                      r"how do i (open|get to|reach|connect to))\b", re.I)


def asks_address(question: str) -> bool:
    return bool(_ADDRESS.search(question))


SEARCH_TOOL = {"type": "function", "function": {
    "name": "search",
    "description": "Looks something up in the user's offline library, and on the web when there is internet. Use it when you "
                   "aren't sure of a fact the answer depends on. Don't use it for greetings, opinions, writing, "
                   "reasoning or code you can write yourself.",
    "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "a few words"}},
                   "required": ["query"]}}}
