"""Safety mode for urgent medical and emergency questions.

An 8B model answering 'how do I stop heavy bleeding' offline, with nobody to
double-check, is the riskiest thing OffLM does. For such questions OffLM:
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
