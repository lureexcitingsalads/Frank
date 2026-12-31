"""Safety mode for urgent medical and emergency questions.

An 8B model answering 'how do I stop heavy bleeding' offline, with nobody to
double-check, is the riskiest thing Frank does. For such questions Frank:
  * shows "call your local emergency number" first,
  * tells the model to give only the steps the sources give, short and numbered,
  * opens the top sources so people read them, not just the summary.
Detection is a keyword check: fast and predictable, occasionally over-eager.
"""

from __future__ import annotations

import re

_URGENT = re.compile(
    r"\b(bleed\w*|blood loss|burn(s|ed)?\b|scald\w*|cpr|resuscitat\w*|chok\w*|unconscious|not breathing|"
    r"stopped breathing|chest pain|heart attack|cardiac|stroke|seizure|convuls\w*|overdos\w*|poison\w*|"
    r"swallowed|allergic reaction|anaphyla\w*|epipen|carbon monoxide|\bco poisoning|gas leak|smell(s|ing)? gas|"
    r"electrocut\w*|electric shock|drown\w*|hypotherm\w*|frostbite|heat ?stroke|heat exhaustion|"
    r"snake ?bite|spider bite|broken bone|fracture\w*|head injury|concussion|suicid\w*|self[- ]harm|"
    r"faint\w*|severe pain|can'?t breathe|difficulty breathing|shortness of breath)\b",
    re.I)

PROMPT = """SAFETY MODE: this question may be about an emergency or injury.
- Start with one short line: if it is life-threatening, call the local emergency number now.
- Then give ONLY the steps the SOURCES give, as a short numbered list, in the order to do them.
- Do not add steps, doses or numbers that are not in the sources. If the sources don't cover it, say so.
- Keep it brief. End with: "Read the sources below for details."
"""


def is_urgent(question: str) -> bool:
    return bool(_URGENT.search(question))


# Topics where a made-up number or step can hurt someone: answered in careful mode (sources decide,
# kb/ask.py CAREFUL_EVIDENCE). Everything else may use the model's own knowledge too.
_CAREFUL = re.compile(
    r"\b(dose|doses|dosage|dosing|mg|milligrams?|medication\w*|medicine\w*|drugs?|pills?|tablets?|prescri\w*|"
    r"antibiotic\w*|insulin|ibuprofen|acetaminophen|tylenol|advil|aspirin|paracetamol|naloxone|narcan|opioid\w*|"
    r"vaccin\w*|pregnan\w*|breastfeed\w*|infants?|newborns?|baby|babies|toddlers?|"
    r"symptoms?|diagnos\w*|infection|infected|wound|fever|rash|sepsis|dehydrat\w*|diabet\w*|blood pressure|"
    r"wiring|wire|rewir\w*|breakers?|electrical panel|fuse box|outlets?|mains|volts?|voltage|amps?|amperage|"
    r"240 ?v|120 ?v|230 ?v|generator backfeed|backfeed\w*|transfer switch|grounding|ground fault|gfci|"
    r"gas (line|leak|stove|furnace|heater)|propane|natural gas|furnace|chimney|wood ?stove|space heater|"
    r"chemicals?|bleach|ammonia|chlorine|lye|acid|solvents?|pesticide\w*|herbicide\w*|"
    r"canning|canned|botulism|pressure can\w*|food poisoning|ferment\w*|curing meat|"
    r"mushrooms?|foraging|forage|wild plants?|edible plants?|berries|"
    r"firearms?|guns?|rifles?|shotguns?|ammunition|ammo|chainsaws?|ladders?|roof|"
    r"brakes?|airbags?|tow(s|ed|ing)?|jack stands?|lift(ing)? a (car|truck|vehicle)|"
    r"lithium|battery fire|thermal runaway|li-?ion)\b",
    re.I)


def needs_care(question: str) -> bool:
    """Safety-critical topic: stick to the sources rather than the model's own memory."""
    return is_urgent(question) or bool(_CAREFUL.search(question))


# Online the model answers from memory, except here: a wrong number from it hurts someone, so the library
# is searched too. Narrower than _CAREFUL: "how many amps" or "soft brake pedal" needn't wait for a search.
_CHECK = re.compile(
    r"\b(dos(e|es|age|ages|ing)|\d+ ?mg|medications?|medicines?|pills?|prescri\w*|antibiotics?|insulin|ibuprofen|"
    r"acetaminophen|tylenol|advil|aspirin|paracetamol|naloxone|narcan|opioids?|epinephrine|vaccin\w*|pregnan\w*|"
    r"breastfeed\w*|infants?|newborns?|infection|infected|wounds?|fever|sepsis|(de|re)hydrat\w*|blood pressure|"
    r"wiring|rewir\w*|(wire|cable) (gauge|size)s?|gauge (of )?wire|awg|(circuit )?breakers?|electrical panel|"
    r"fuse box|backfeed\w*|transfer switch|gfci|"
    r"gas (line|leak|stove|furnace|heater)s?|propane|natural gas|chimney|wood ?stove|"
    r"bleach|ammonia|chlorine|lye|pesticides?|herbicides?|"
    r"canning|canners?|canned|botulism|food poisoning|curing meat|ferment\w*|internal temperature|leftovers|"
    r"safe to (eat|drink)|(stays?|keep|kept|make it) safe|spoil(ed|s|age)?|freezer .{0,40}\btemperature|"
    r"purif\w*|disinfect\w*|drinking water|boil\w* .{0,30}\bwater|water .{0,30}\b(rolling )?boil\w*|"
    r"mushrooms?|forag\w*|(wild|edible) (plants?|berries)|jack stands?|battery fire|thermal runaway)\b", re.I)


def check_library(question: str) -> bool:
    """A safety question, looked up in the library even while there is internet."""
    return is_urgent(question) or bool(_CHECK.search(question))


# Questions that reward thinking before answering: planning, comparing, working something out, code.
_COMPLEX = re.compile(
    r"\b(should i|which (one|is better|should)|compare|comparison|versus|vs\.?|pros and cons|trade-?offs?|"
    r"plan|planning|design|strategy|figure out|work out|calculate|calculation|estimate|how (much|many|long)\b.{0,30}?\b"
    r"(do|would|will|should|does)\b|troubleshoot\w*|debug\w*|code|coding|script|program(ming)?|function|"
    r"algorithm|regex|python|javascript|typescript|sql|bash|powershell|arduino|esp32|raspberry pi|"
    r"step[- ]by[- ]step|what if|best way|optimi[sz]e|prove)\b",
    re.I)


def worth_thinking(question: str) -> bool:
    """Auto thinking: long questions, pasted text or code, and questions that need working out."""
    return (len(question.split()) >= 30 or question.count("\n") >= 2 or "```" in question
            or bool(_COMPLEX.search(question)))
