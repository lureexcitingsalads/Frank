"""Checked numbers for the few questions where a wrong one can kill, and the models got them wrong.

On the real 8B (2026-12-30) the library wasn't enough: with the right page in front of it, beside older
pages that disagree, it still allowed green beans in a boiling-water canner and doubled the salt in a
rehydration drink. So here the checked fact replaces the usual passages; the only others allowed next
to it are from the same official source. Keep this list short, and each number checked at its source.
"""

from __future__ import annotations

import re
import urllib.parse

from .store import Hit

PACK_NAME = "checked-facts"
RULE = ("Passage [1] is a CHECKED SAFETY FACT. Its numbers and warnings are right: use them exactly as written, "
        "even where you remember something else or another passage differs. If the question assumes something it "
        "says is unsafe, say so first.")

_HEIGHT = re.compile(r"\b(\d{1,2}[, ]\d{3}|\d{3,5})\s*-?\s*(feet|foot|ft|metres?|meters?|m)\b", re.I)


def altitude_ft(text: str) -> float | None:
    """The altitude a question gives, in feet (the last one, so a follow-up's wins)."""
    found = _HEIGHT.findall(text)
    if not found:
        return None
    number, unit = found[-1]
    return float(re.sub(r"[, ]", "", number)) * (3.28084 if unit.lower().startswith("m") else 1)


# The model reads the wrong row of a table now and then ("2,500 ft ... 11 psi"), so Frank looks it up.
def _canning_at(ft: float) -> str:
    if ft > 8000:
        return f"AT {ft:,.0f} ft: above the official table (it ends at 8,000 ft). Say so; don't guess a pressure."
    dial = 11 if ft <= 2000 else 12 if ft <= 4000 else 13 if ft <= 6000 else 14
    return f"AT {ft:,.0f} ft: dial-gauge canner {dial} psi; weighted-gauge canner {10 if ft <= 1000 else 15} psi."


def _boiling_at(ft: float) -> str:
    m = ft / 3.28084
    return f"AT {m:,.0f} m ({ft:,.0f} ft): boil for {3 if ft > 6500 else 1} minute{'s' if ft > 6500 else ''}."


_FOODS = (r"beans?|corn|peas|carrots?|beets?|potato(es)?|squash|pumpkin|asparagus|okra|vegetables?|veggies|soups?|"
          r"stock|broth|meat|beef|pork|venison|moose|elk|deer|chicken|turkey|rabbit|fish|salmon|tuna|clams|chili")
CARDS = [
    {"title": "Home canning low-acid food: pressure and safety",
     "url": "https://nchfp.uga.edu/how/can/general-information/ensuring-safe-canned-foods/",
     "host": "nchfp.uga.edu", "at": _canning_at,
     "match": re.compile(r"\b(home[- ]cann\w*|canning|canners?|pressure[- ]can\w*|"
                         rf"(can|cans|canned) (i |you |we )?(can |my |some |fresh |raw |green |our )*({_FOODS})\b.{{0,60}}\b"
                         r"(jars?|pints?|quarts?|at home|boil\w*|water bath|pressure))\b", re.I),
     "text": "Low-acid foods (all plain vegetables, beans, corn, meat, poultry, fish, soups, stock) must be canned in a "
             "PRESSURE canner. There is NO safe time for them in a boiling-water canner or water bath, however long "
             "they boil: boiling doesn't kill botulism spores.\n"
             "Pressure for these foods, DIAL-gauge canner: 11 psi at 0-2,000 ft; 12 psi at 2,001-4,000 ft; 13 psi at "
             "4,001-6,000 ft; 14 psi at 6,001-8,000 ft.\n"
             "WEIGHTED-gauge canner: 10 psi at 0-1,000 ft; 15 psi above 1,000 ft (never 11 to 14).\n"
             "The TIME depends on the food and jar size and doesn't change with altitude. Snap (green) beans, raw or hot "
             "pack: pints 20 minutes, quarts 25 minutes. Meat strips, cubes or chunks (beef, pork, venison): pints 75 "
             "minutes, quarts 90 minutes. For another food use the time in its own official table, and if it isn't "
             "given here, say so and don't guess.\n"
             "Fruit, jam, pickles and tomatoes with added acid are different: they have their own tables."},
    {"title": "Homemade oral rehydration drink",
     "url": "https://www.albertahealthservices.ca/assets/info/nutrition/if-nfs-ors-recipes.pdf",
     "match": re.compile(r"\b(rehydrat\w*|pedialyte|electrolyte (drink|solution|mix)\w*|"
                         r"(vomit\w*|throwing up|diarrh\w*|dehydrat\w*)\b.*\b(drinks?|mix|make|salt|sugar|give|homemade))\b",
                         re.I | re.S),
     "text": "In 1 litre (about 4 cups) of clean water dissolve 6 LEVEL teaspoons (2 tablespoons) of sugar and HALF (1/2) "
             "a LEVEL teaspoon of salt. Measure carefully: more salt than that is dangerous, most of all for a small "
             "child. Don't add baking soda or salt substitute. Give small sips often, and start again slowly after "
             "vomiting. Shop-bought rehydration drink is better when you can get it. Get medical help for a baby, or "
             "for anyone who can't keep sips down, is very sleepy or confused, has blood in the stool or vomit, or has "
             "hardly passed urine."},
    {"title": "Boiling water to make it safe to drink", "at": _boiling_at,
     "url": "https://www.epa.gov/ground-water-and-drinking-water/emergency-disinfection-drinking-water",
     "match": re.compile(r"\b(boil\w*\b.{0,60}\bwater\b.{0,80}\b(safe|drink\w*|purif\w*|minutes?|long|elevation|altitude|"
                         r"metres?|meters?|m|ft|feet)|(how long|minutes?)\b.{0,60}\b(boil\w*\b.{0,40}\bwater|"
                         r"water\b.{0,40}\bboil\w*)|(boil water|boil-water) (advisory|notice|order)|"
                         r"purif\w*\b.{0,30}\bwater)\b", re.I | re.S),
     "text": "Bring it to a full ROLLING boil and keep it there for 1 minute. Above 2,000 metres (6,500 feet) keep it "
             "boiling for 3 minutes (CDC; the US EPA is more careful and says 3 minutes from about 1,500 metres or "
             "5,000 feet). At 1,500 m or lower, 1 minute is enough; longer does no harm. If it's cloudy, let it settle "
             "and filter it through a clean cloth first. Boiling kills germs; it does not remove fuel, chemicals, salt "
             "or heavy metals."},
    {"title": "Disinfecting water with household bleach",
     "url": "https://www.epa.gov/ground-water-and-drinking-water/emergency-disinfection-drinking-water",
     "match": re.compile(r"\b(bleach\b.{0,80}\bwater|water\b.{0,80}\bbleach|(chlorinat\w*|disinfect\w*|purif\w*)\b.{0,30}"
                         r"\b(drinking |creek |well |lake |rain)?water)\b", re.I | re.S),
     "text": "Only plain, unscented bleach with 5-9% sodium hypochlorite, less than a year old. For CLEAR water:\n"
             "6% bleach: 8 drops per US gallon, 2 drops per litre or quart.\n"
             "8.25% bleach: 6 drops per US gallon, 2 drops per litre or quart.\n"
             "Double the amount ONLY if the water is cloudy, coloured or very cold. Stir and wait 30 minutes; it should "
             "smell slightly of chlorine. If not, repeat once and wait 15 minutes more. Boiling is better if you can: "
             "bleach doesn't reliably kill Cryptosporidium. Never mix bleach with ammonia or acids."},
]


def matching(question: str, history: list[dict] | None = None) -> list[dict]:
    """The cards for this question. A short follow-up ("and at 3000 ft?") also counts the question before it."""
    text = question
    if history and len(question.split()) <= 12:
        text = next((m["content"][:500] for m in reversed(history) if m["role"] == "user"), "") + "\n" + question
    cards, ft = [c for c in CARDS if c["match"].search(text)][:2], altitude_ft(text)
    return [{**c, "text": f"{c['at'](ft)}\n{c['text']}"} if ft and c.get("at") else c for c in cards]


def hits(cards: list[dict], packs: list, find) -> list[Hit]:
    """The cards as passages, then up to three more from a card's own official source (``find(packs)``)."""
    out = [Hit(PACK_NAME, c["title"], "", c["text"], c["url"], 0.0) for c in cards]
    host = next((c["host"] for c in cards if c.get("host")), None)
    research = [p for p in packs if p.name == "frank-research"] if host else []
    if research:
        same = [h for h in find(research) if urllib.parse.urlsplit(h.source or "").hostname == host]
        out += same[:3]
    return out
