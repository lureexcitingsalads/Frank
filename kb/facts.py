"""Checked numbers for the few questions where a wrong one can kill, and the models got them wrong.

On the real 8B (2026-12-30) the library wasn't enough: with the right page in front of it, beside older
pages that disagree, it still allowed green beans in a boiling-water canner and doubled the salt in a
rehydration drink. So the checked fact goes first, marked as the one to trust on numbers, and the usual
passages follow it. Keep this list short, and each number checked at its source.
"""

from __future__ import annotations

import re

from .store import Hit

PACK_NAME = "checked-facts"
# The cards add to the library, the web and what the model knows; they hide none of it (the user, 2026-12-31).
RULE = ("Passage [1] is a CHECKED SAFETY FACT. Its numbers and warnings are right: use them exactly as written, "
        "even where you remember something else or another passage differs. It was checked in December 2026, after your "
        "training: where they disagree, your memory is out of date, so never call it an error. If the question assumes something it "
        "says is unsafe, say so first. Use the other passages and everything you know for the rest of the answer.")


def rule(hits: list[Hit]) -> str:
    """What to tell the model about checked facts among these passages ("" when there are none)."""
    return RULE if hits and hits[0].pack == PACK_NAME else ""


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
     "at": _canning_at,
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
    # Asked offline on 2026-12-31, the 35B said no home-made filter works on smoke.
    {"title": "Home-made box fan filter for wildfire smoke",
     "url": "https://www.epa.gov/air-research/research-diy-air-cleaners-reduce-wildfire-smoke-indoors",
     "match": re.compile(r"^(?=.*\b(smok[ey]|wildfires?|forest fires?)\b)(?=.*\b(filters?|purifiers?|air cleaners?|"
                         r"clean (the |my |our )?(indoor )?air|box fan|corsi)\b)", re.I | re.S),
     "text": "A home-made air cleaner DOES work on wildfire smoke: EPA tests found it lowers fine smoke particles, and BC's "
             "Centre for Disease Control says it performs similarly to commercial portable cleaners.\n"
             "Build: tape a MERV 13 furnace filter to the back (intake side) of a 20 inch box fan, airflow arrow pointing "
             "into the fan. Covering the corners of the fan's front with a cardboard ring (shroud) adds about 40%. More "
             "filter area is better: smoke cleaned in EPA's tests, one 1-inch filter 111, with shroud 156, a box of four "
             "filters with shroud 401 (CADR).\n"
             "Run it in one closed room. Check the filter daily in smoke; replace it when it is dark brown or grey or "
             "smells of smoke: a dirty one does almost nothing.\n"
             "Safety: a UL or ETL marked fan from 2012 or newer, undamaged, no extension cord, working smoke alarm, "
             "children not left alone with it. An older fan never unattended or while you sleep. It does NOT remove "
             "carbon monoxide or other gases."},
    # It said to open the cold inlet, which lets dirty mains water in.
    {"title": "Drinking water from a hot water tank in an emergency",
     "url": "https://www.fema.gov/pdf/library/f&web.pdf",
     "match": re.compile(r"^(?=.*\b(hot[- ]?water (tank|heater)|water heater)\b)(?=.*\b(drink\w*|emergency|earthquake|disaster|"
                         r"water('s| is| was)? (off|out)|no water|get (the |some )?water)\b)", re.I | re.S),
     "text": "The water in the tank is safe to drink if the tap water was safe before. Steps, in order:\n"
             "1. Turn OFF the electricity (breaker) or gas to the heater.\n"
             "2. CLOSE the cold water intake valve at the tank, so dirty water from broken mains can't get in.\n"
             "3. Let it cool or be careful: the water can be scalding.\n"
             "4. Open a HOT water tap in the house: that lets air in so the tank drains.\n"
             "5. Open the drain at the bottom of the tank into a clean container. The first water may carry sediment: "
             "let it settle.\n"
             "Don't turn the electricity or gas back on until the tank is full again. If the gas was shut off, a "
             "professional has to turn it back on. If the mains may have been dirty before you closed the valve, boil it."},
    # It suggested working the panel in a wet basement from a dry mat.
    {"title": "Water in the basement and the power still on",
     "url": "https://esasafe.com/safety/storm-safety/flood-safety/",
     "match": re.compile(r"^(?=.*\b(flood\w*|water)\b)(?=.*\b(basement|cellar|crawl ?space|panel)\b)(?=.*\b(power|electric\w*|breakers?|"
                         r"outlets?|shock)\b)", re.I | re.S),
     "text": "Water can carry current from outlets, the furnace, heaters or the panel. If it has reached any of them, or you "
             "can't tell: stay OUT of the water and have the utility cut the power from outside. In BC: BC Hydro "
             "1-888-769-3766 (1-888-POWERON).\n"
             "Turn the breakers off yourself only if you can reach the panel on dry floor, without stepping in or "
             "through water.\n"
             "Go in after the power is confirmed off. Then have an electrician check what got wet before it is switched "
             "back on. If you smell gas, leave and call the gas company from outside."},
    # In trials 1 answer in 3 began "No, it isn't a bad idea" (2027-01-01), and the library offers garage doors.
    {"title": "Generators, grills and engines: carbon monoxide",
     "url": "https://www.cdc.gov/carbon-monoxide/about/index.html",
     "match": re.compile(r"^(?=.*\b(generators?|genny|genset|charcoal|bbq|barbecue|grill|hibachi|camp(ing)? stove|propane (stove|heater))\b)(?=.*\b(garage|indoors?|inside|in(to)? (the|my|our|a) (house|home|basement|cabin|tent|"
                         r"shed|kitchen|living room|bedroom|camper|rv|apartment|porch|crawl ?space)|balcony|window|carbon monoxide|"
                         r"how far|keep warm|heat (the|my|our) (house|home|room|tent))\b)"
                         r"(?=.*\b(run|runs|running|use|using|burn\w*|light|cook\w*|heat\w*|idl\w+|warm\w*|generators?|genny|genset)\b)"
                         r"|^(?=.*\b(garage|indoors|carbon monoxide)\b).*\b(run(ning)?|idl(e|ing)|warm(ing)? up|leave|left)\b.{0,30}\b(car|truck|"
                         r"van|engine|vehicle|motorcycle|motorbike)\b(?! mount)",
                         re.I | re.S),
     "text": "Deadly: NEVER run a generator inside a home or garage, even with doors and windows "
             "open. Run it outdoors, more than 20 feet (6 m) from windows, doors and vents.\n"
             "Never burn charcoal or use a portable gas camp stove indoors. Never run a car or truck in a garage attached to a "
             "house, even with the garage door open.\n"
             "Carbon monoxide has no smell or colour. Use a battery-powered CO alarm near every sleeping area. Headache, "
             "dizziness, weakness, upset stomach, vomiting, chest pain, confusion: get everyone outside at once and call 911. "
             "People who are asleep can die before they notice anything."},
    {"title": "Plugging a generator into the house",
     "url": "https://www.osha.gov/sites/default/files/publications/OSHA3286.pdf",
     "match": re.compile(r"^(?=.*\b(generators?|genny|genset|inverter)\b)(?=.*\b(back-?feed\w*|suicide cord|male[- ]to[- ]male|"
                         r"(wall|dryer|stove|range|house|garage|welder) (outlet|plug|socket|receptacle|panel)|transfer switch|interlock|"
                         r"(power|connect|hook\w*|wire|plug)\b.{0,30}\b(house|home|panel|outlet|furnace))\b)", re.I | re.S),
     "text": "NEVER plug a generator into a wall, dryer or stove outlet (backfeeding). It sends power out to the street lines and can "
             "electrocute utility workers and neighbours.\n"
             "Either plug appliances straight into the generator with heavy outdoor cords, or have a qualified electrician "
             "install a transfer switch."},
    {"title": "Mixing bleach with other cleaners",
     "url": "https://doh.wa.gov/community-and-environment/contaminants/bleach-mixing-dangers",
     "match": re.compile(r"^(?=.*\bbleach\b)(?=.*\b(mix\w*|combin\w*|together|add\w*|with|and|plus|after|stronger)\b)"
                         r"(?=.*\b(ammonia|vinegar|acids?|windex|glass cleaner|window cleaner|toilet (bowl )?cleaner|drain cleaner|"
                         r"rust remover|lemon|peroxide|oven cleaner|dishwasher detergent|cleaners?|urine|cat litter|litter box)\b)", re.I | re.S),
     "text": "NEVER mix bleach with ammonia: it makes chloramine gas. NEVER mix bleach with acids: it makes chlorine gas. Both are "
             "toxic, and a lot of chlorine can kill.\n"
             "Ammonia is in some glass and window cleaners and in urine (litter boxes, diaper pails, toilets). Acids: vinegar, toilet "
             "bowl cleaners, drain cleaners, rust removers, some glass cleaners and dishwasher detergents. Bleach also reacts with "
             "hydrogen peroxide and some oven cleaners.\n"
             "If it has happened: leave at once for fresh air. Coughing, chest pain, trouble breathing or burning eyes: get "
             "medical help or call 911."},
    {"title": "Grease or oil fire in a pan",
     "url": "https://www2.gov.bc.ca/gov/content/safety/public-safety/fire-safety/fire-safety-education/fire-safety-toolkits/cooking-bbq-fire-safety-toolkit",
     "match": re.compile(r"^(?=.*\b(grease|oil|pan|pot|fryer|frying|stove ?top|kitchen|cooking)\b)(?=.*\b(fires?|flames?|burning|"
                         r"caught fire|catch(es)? fire)\b)(?=.*\b(put (it |this |that |them )?out|water|extinguish\w*|what (do|should) i|how (do|to|should)|"
                         r"smother|lid|flour|baking soda|help|on fire)\b)(?!.*\b(camp ?fire|engine|wood stove|oil lamp|fire pit)\b)", re.I | re.S),
     "text": "NEVER pour water on it: water makes a grease fire spread instantly. Don't use a fire extinguisher on a pan either, "
             "and don't move the pan.\n"
             "1. Slide a lid or baking sheet over the pan. 2. Turn off the burner. 3. Leave it covered until it is completely "
             "cool, or it can start again.\n"
             "If it isn't out at once or it spreads: get everyone out, close the door behind you and call 911 from outside."},
    # It named weather radio, which has closed, and marine channels for talking on land.
    {"title": "Radios in Canada: what needs no licence, and what has closed",
     "url": "https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/node/2178",
     "match": re.compile(r"^(?=.*\b(canad\w+|b\.?c\.?|alberta|ontario|quebec|weatheradio)\b)(?=.*\b(radios?|weatheradio|walkie\w*|gmrs|frs|"
                         r"frequenc\w+|meshtastic|lora)\b)", re.I | re.S),
     "text": "In Canada you may talk WITHOUT a licence on certified FRS radios, certified GMRS handhelds (both 462 and 467 "
             "MHz; it is the United States that asks for a GMRS licence, not Canada) and certified CB radios (27 MHz, called "
             "General Radio Service).\n"
             "Environment Canada's notice, seen December 2026: \"Weatheradio and Hello Weather are no longer in service.\" So don't "
             "list 162 MHz as a Canadian source; near the border a US station may be heard. Working sources: local "
             "AM/FM on a battery radio, and WeatherCAN or weather.gc.ca while there is internet.\n"
             "Marine VHF (channel 16, 156.8 MHz) reaches vessels and coast stations. Amateur (ham) bands need a "
             "certificate to transmit; anyone may listen.\n"
             "Meshtastic / LoRa in Canada: set the region to US (902-928 MHz, 915 MHz boards), licence-exempt."},
]


def matching(question: str, history: list[dict] | None = None) -> list[dict]:
    """The cards for this question. A short follow-up ("and at 3000 ft?") also counts the question before it."""
    text = question
    if history and len(question.split()) <= 12:
        text = next((m["content"][:500] for m in reversed(history) if m["role"] == "user"), "") + "\n" + question
    cards, ft = [c for c in CARDS if c["match"].search(text)][:2], altitude_ft(text)
    return [{**c, "text": f"{c['at'](ft)}\n{c['text']}"} if ft and c.get("at") else c for c in cards]


def hits(cards: list[dict]) -> list[Hit]:
    """The cards as passages, to go before what the library finds."""
    return [Hit(PACK_NAME, c["title"], "", c["text"], c["url"], 0.0) for c in cards]
