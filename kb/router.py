"""Let the model choose which knowledge packs to search for a question.

With a dozen packs, searching all of them lets off-topic packs crowd the
answer slots (a car question pulling in cooking or finance passages). Before
answering, the model gets a one-line description of each pack and picks the
few that fit. One short, non-thinking request; if it fails or picks nothing
usable, every enabled pack is searched as before.
"""

from __future__ import annotations

import json
import re
import urllib.request

from . import llm, ollama_api

ROUTER_PROMPT = """You choose which knowledge sources to search to answer a question.
Pick the 1 to 4 most relevant sources from the list, best first.
Include the general encyclopedia when the question is general knowledge, about a
definition, history, science or a famous thing, or when you are unsure.
If the question is about you, the assistant, or Frank itself (its packs/repositories/
library, models, settings, health, updates, what it can or can't do, how to use it),
pick ONLY frank-help.
Reply with JSON only, like {"packs": ["name1", "name2"]}."""

# Descriptions for packs whose manifest has none (packs built before this existed).
_KNOWN = [
    (r"(^|[^a-z])(en|simple)wiki(pedia)?($|-)", "General encyclopedia (Wikipedia): every topic, facts, history, science, people, places"),
    (r"wikibooks", "Free textbooks and how-to books (Wikibooks): programming, science, cooking, repair, languages"),
    (r"wiktionary", "Dictionary: word meanings, spelling, translations"),
    (r"wikivoyage", "Travel guides: places, transport, things to see"),
    (r"wikiversity", "Course material and lessons"),
    (r"ifixit", "Repair guides with steps for phones, computers, appliances, vehicles, tools"),
    (r"^mechanics\.", "Q&A: car and truck maintenance and repair (Motor Vehicle Maintenance Stack Exchange)"),
    (r"^money\.", "Q&A: personal finance, investing, taxes, budgeting (Personal Finance Stack Exchange)"),
    (r"^outdoors\.", "Q&A: camping, hiking, fire making, survival, navigation (The Great Outdoors Stack Exchange)"),
    (r"^electronics\.", "Q&A: electronics and electrical engineering"),
    (r"^diy\.", "Q&A: home improvement, plumbing, wiring, carpentry"),
    (r"^arduino\.", "Q&A: Arduino and ESP32 boards, sketches, sensors, wiring"),
    (r"^iot\.", "Q&A: Internet of Things, ESP8266 and ESP32, LoRa, MQTT, smart home devices"),
    (r"^raspberrypi\.", "Q&A: Raspberry Pi hardware and software"),
    (r"^ham\.", "Q&A: amateur radio, antennas, propagation, LoRa and other digital modes"),
    (r"^security\.", "Q&A: information security, network security, passwords, encryption, hacking and defence"),
    (r"^networkengineering\.", "Q&A: network engineering, routing, switching, VLANs, firewalls"),
    (r"^reverseengineering\.", "Q&A: reverse engineering software, firmware and hardware"),
    (r"^cooking\.", "Q&A: cooking, food, recipes, kitchen technique"),
    (r"^stackoverflow", "Q&A: programming in every language, code errors, libraries"),
    (r"^superuser", "Q&A: computers, Windows, software, hardware troubleshooting"),
    (r"^(askubuntu|unix\.)", "Q&A: Linux, Ubuntu, command line, shell"),
    (r"(mdwiki|medicine|wikimed)", "Medical and health encyclopedia, first aid"),
    (r"(prepper|prepar|post-disaster|disaster|emergenc|survival|zimgit)",
     "Emergency preparedness and survival guides: power outages, water, food storage, shelter, first aid, disasters"),
    (r"gutenberg", "Classic books and literature (Project Gutenberg)"),
]


_FRIENDLY = {"enwiki": "English Wikipedia", "simplewiki": "Simple English Wikipedia",
             "enwikibooks": "Wikibooks", "enwiktionary": "Wiktionary", "enwikivoyage": "Wikivoyage",
             "enwikiversity": "Wikiversity"}


def friendly_title(pack) -> str:
    """'enwiki (MediaWiki dump)' -> 'English Wikipedia'."""
    title = pack.meta.get("title") or pack.name
    if title.endswith("(MediaWiki dump)") or title == pack.name:
        return _FRIENDLY.get(pack.name, title.replace(" (MediaWiki dump)", ""))
    return title


_SELF = [
    re.compile(r"\b(your|frank'?s?)\s+((knowledge|own|biggest|known)\s+)*(gaps?|shortcomings?|weak(ness(es)?| spots?)|blind spots?)\b|"
               r"\bwhat (are you|is frank) (bad|weak|worst) at\b", re.I),
    re.compile(r"\boff ?lm\b", re.I),
    # "You got stuck thinking in a loop for 140 seconds, how can we fix that?" got passages about an Arduino.
    re.compile(r"\byou('?re| are| were| got| get| keep| kept|'?ve been)( \w+)? (stuck|looping|thinking|going (in|round))\b|"
               r"\byour (thinking|thought process|thoughts|last (answer|response|reply))\b.{0,60}\b(loop\w*|stuck|long|slow|circles|"
               r"seconds|minutes|stop\w*)\b", re.I),
    # "Can Frank generate videos from a picture?": without Frank's own facts the model guesses.
    re.compile(r"\b(can|could|does|do|is|are|will)\s+(you|frank)\s+(?:able to\s+)?(?:(?:also|even|still|now|already|actually|please)\s+)?(make|making|create|creating|generate|generating|draw|drawing|film|edit|animate|"
               r"produce)\s+((me|an?|some|any|my|short|3d|3-d|from)\s+)*(videos?|clips?|animations?|pictures?|images?|photos?|"
               r"drawings?|3d models?|stl( files?)?)\s*([?.!]|$|\b(from|of|out of|for me|too|yet|as well|with (ai|\w+ words))\b)", re.I),
    # Frank by name. "Frank" is also a common name (Anne Frank, Frank Sinatra), so only
    # when it is used like an app: "use/open/update Frank", "Frank's packs", "Frank on my phone".
    re.compile(r"\b(use|using|open|run|start|launch|update|install|set ?up|connect(?: to)?|access|reach|reset|"
               r"restart|configure|pair|copy|move|teach|train|ask|is)\s+frank\b(?!\s+[A-Z])", re.I),
    re.compile(r"\bfrank'?s?\s+(packs?|library|settings|memory|setup|update|password|model|answers?|"
               r"knowledge|repositor\w*|manual|ui|interface|server|version)\b", re.I),
    re.compile(r"\bfrank\b.{0,30}\b(phone|tablet|usb|portable|another (?:pc|computer))\b", re.I),
    # "what repositories/packs do we have downloaded", "what packs do you have" (not "which car models have ...")
    # Not "which library should I use in Python": that's a programming question.
    re.compile(r"(?!.*\blibrar\w*\s+(?:should|can|could)\s+(?:we|i)\b)"
               r"\b(what|which|how many|list)\b.{0,40}\b(packs?|repositor\w*|librar\w*|databases?|knowledge|models?)\b"
               r".{0,40}(\b(installed|downloaded|built)\b|\b(you|we|i|frank)\b.{0,12}\b(have|got|use|using|running)\b)", re.I),
    # "what's installed", "what have we downloaded" (not "what should be installed in a smoke detector")
    re.compile(r"^\W*(what|which)\b.{0,20}\b(is|are|'s|have|has|got)\b.{0,15}\b(installed|downloaded)\W*$", re.I),
    # Architecture and implementation questions can be phrased as instructions.
    re.compile(r"\b(explain|describe|show|outline|map|inspect|review)\b.{0,60}\b(your|frank'?s|the)\b.{0,60}\b(architecture|implementation|components|system|code|configuration|documentation|capabilities|limitations)\b", re.I),
    re.compile(r"\b(where|what|which)\b.{0,40}\b(your|frank'?s)\b.{0,50}\b(architecture|implementation|components|system|code|source|documentation|docs|configuration)\b", re.I),
]


# "Who are you", "what can't you do", "how do you work", "are you working", "how are you implemented":
# a short question whose only words after "you/your" are about the assistant itself. "How do you
# purify water?" and "What do you do if a pipe bursts?" use "you" generically and are not about Frank.
_YOU_Q = re.compile(r"^\W*(what|who|how|are|can|could|do|does|why|where|will|would)\b([^?]{0,25})\b(you|your|yourself)\b([^?]{0,40})\??\W*$", re.I)
_ABOUT_YOU = set("""work works working do doing are know help there online offline ok okay alright alive implemented built
made trained called named limits limitation limitations capabilities capability abilities purpose name version model models
sources source packs pack remember me with yourself can cant can't cannot not so really actually exactly here now today
reliable accurate sure connected up running updated programmed designed different better trust trusted for good bad smart
memory learn learning think a an the of be i""".split())


def _about_you(q: str) -> bool:
    m = _YOU_Q.match(q)
    if not m:
        return False
    tail = re.findall(r"[a-z']+", m.group(4).lower())
    return all(w in _ABOUT_YOU for w in tail)


# "Give me an inventory of your library", "what's in your library", "list your packs": the whole
# question asks for Frank's own pack list. Anchored at both ends, so "list the best packs for hiking",
# "what is a library" and "what's in the Library of Congress" are ordinary questions.
_OWN = r"(?:your|frank'?s|its|my|our|the)\s+(?:own\s+|whole\s+|entire\s+|offline\s+|installed\s+|knowledge\s+)*(?:library|libraries|packs?)"
_INVENTORY = re.compile(
    r"^\W*(?:(?:hey|hi|ok|okay|please|frank)\W+)*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?(?:"
    r"(?:(?:give|show|get|tell|write|make)\s+(?:me\s+)?)?(?:an?\s+|the\s+)?(?:full\s+|complete\s+|quick\s+)?"
    r"(?:inventory|list|listing|catalog(?:ue)?|contents|overview)\s+(?:of\s+)?(?:all\s+)?(?:of\s+)?(?:what'?s\s+in\s+)?" + _OWN +
    r"|(?:show|list|tell)\s+(?:me\s+)?(?:all\s+)?(?:of\s+)?(?:what'?s\s+in\s+)?" + _OWN +
    r"|what(?:'?s|\s+is|\s+are)?\s+(?:all\s+)?in\s+" + _OWN +
    r"|what\s+(?:do|have)\s+you\s+(?:have|got)\s+in\s+" + _OWN +
    r"|(?:what|which)\s+(?:knowledge\s+)?packs\s+(?:do\s+(?:you|we|i)\s+have|are\s+(?:there|installed)|have\s+(?:you|we|i)\s+got)"
    r")(?:\s+(?:please|now|right\s+now|frank|installed|(?:do\s+)?you\s+have))*\W*$", re.I)


def is_library_inventory(question: str) -> bool:
    """The question just asks which packs Frank has: the pack list itself is the answer."""
    return len(question) < 120 and bool(_INVENTORY.match(question))


_OPINION_TAIL = re.compile(r"\W*(so |and |well,? )?(what|how) (do|would|did) you (think|say|feel|reckon|suggest|recommend|do)"
                           r"( about (it|that|this))?\W*$", re.I)


def is_self_question(question: str) -> bool:
    """Questions about the assistant itself, recognised without asking the model."""
    q = question.strip()
    if not q or len(q) >= 400:
        return False
    # Users commonly ask a self-question and then add a second sentence explaining
    # what they want. Classify each sentence so the follow-up does not hide the
    # self-reference in the opening question.
    # "...a general strike. What do you think?" asks about the strike, not about Frank.
    parts = [p for p in (q, *re.split(r"(?<=[.!?])\s+", q)) if not _OPINION_TAIL.match(p)]
    return any(is_library_inventory(part) for part in parts) \
        or any(p.search(part) for part in parts for p in _SELF) or any(_about_you(part) for part in parts)


def describe(pack) -> str:
    m = pack.meta
    desc = (m.get("description") or "").strip()
    if not desc or desc.lower() in ("test zim", "d"):
        for pat, text in _KNOWN:
            if re.search(pat, pack.name.lower()):
                desc = text
                break
    return (desc or m.get("title") or pack.name).rstrip(". ")


def _chat_json(messages: list[dict], model: str, url: str) -> str:
    """One short non-streaming request. Ollama's native API lets us switch
    'thinking' off (fast) and ask for JSON; fall back to the OpenAI-style API."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    native = {"model": model, "messages": messages, "stream": False, "format": "json",
              "think": False, "options": {"temperature": 0, "num_predict": 80}}
    for body, path in ((native, "/api/chat"), ({**native, "think": None}, "/api/chat")):
        body = {k: v for k, v in body.items() if v is not None}
        try:
            req = urllib.request.Request(ollama_api.base_url(url) + path, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with opener.open(req, timeout=60) as r:
                return json.load(r)["message"]["content"]
        except Exception:
            continue
    # Not Ollama (e.g. llama.cpp): the OpenAI-compatible endpoint
    return "".join(llm.chat_stream(messages, model=model, base_url=url, temperature=0, timeout=60))


def civilian_preparedness_terms(question: str) -> list[str]:
    """Expand civilian occupation/continuity questions toward household emergency sources.

    Military survival material is common in the corpus and can dominate broad
    occupation queries. These bounded synonyms deliberately surface civilian
    continuity topics without applying to historical resistance questions.
    """
    q = question.lower()
    if not re.search(r"\b(occupation|civilian|mutual aid)\b", q):
        return []
    if not re.search(r"\b(prepar\w*|surviv\w*|continuity|community|resilien\w*|evacuat\w*)\b", q):
        return []
    return [
        "power outage", "emergency kit", "evacuation", "food water safety",
        "medication", "first aid", "sanitation", "communications", "vulnerable people",
    ]


TERMS_PROMPT = """Also list 4 to 8 extra search words a good source would use for this question:
synonyms, the technical names, related terms (e.g. for "fridge food in a power cut":
refrigerator, power outage, perishable, food safety, spoil). Single words or short phrases."""


def plan(question: str, packs: list, model: str, url: str, history: list[dict] | None = None,
         pick: bool = True, expand: bool = False, max_packs: int = 4) -> tuple[list | None, list[str]]:
    """One short model call that picks packs and/or suggests extra search terms.
    Returns (chosen packs or None, extra terms)."""
    pick = pick and len(packs) > 2
    if not pick and not expand:
        return None, []
    earlier = [m["content"] for m in (history or []) if m.get("role") == "user"][-2:]
    context = ("Earlier questions in this conversation: " + " | ".join(earlier) + "\n") if earlier else ""
    if pick:
        system = ROUTER_PROMPT + ("\n" + TERMS_PROMPT + '\nReply with JSON only, like {"packs": ["name1"], "terms": ["word"]}.'
                                  if expand else "")
        lines = "\n".join(f"- {p.name}: {describe(p)}" for p in packs)
        user = f"SOURCES:\n{lines}\n\n{context}QUESTION: {question}\n/no_think"
    else:
        system = ("You help search an offline library. " + TERMS_PROMPT
                  + '\nReply with JSON only, like {"terms": ["word1", "word2"]}.')
        user = f"{context}QUESTION: {question}\n/no_think"
    try:
        raw = _chat_json([{"role": "system", "content": system}, {"role": "user", "content": user}], model, url)
    except Exception:
        return None, []
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.S)
    match = re.search(r"\{.*\}", raw, re.S)
    try:
        data = json.loads(match.group(0)) if match else {}
    except (ValueError, TypeError):
        data = {}
    chosen = []
    if pick:
        by_name = {p.name.lower(): p for p in packs}
        for n in data.get("packs") or [] if isinstance(data.get("packs"), list) else []:
            p = by_name.get(str(n).strip().lower())
            if p is not None and p not in chosen:
                chosen.append(p)
    terms = [str(t).strip() for t in (data.get("terms") or []) if isinstance(data.get("terms"), list) and str(t).strip()][:8] \
        if expand else []
    return (chosen[:max_packs] or None), terms




# Small, deterministic aliases let Search-only mode narrow the library without
# calling the answer model. They are intentionally broad and easy to maintain.
_PACK_HINTS = {
    "mechanics.stackexchange": "diesel engine fuel injection rail pressure crank start truck heavy duty equipment automotive hydraulics hydraulic pump excavator loader transmission brakes",
    "mechanical-starter": "diesel engine fuel injection rail pressure crank start truck heavy duty equipment automotive hydraulics hydraulic pump excavator loader transmission brakes",
    "outdoors.stackexchange": "camping hiking fire tinder kindling survival wilderness navigation knots shelter outdoors",
    "electronics.stackexchange": "electronics electrical circuit voltage current resistance sensor wiring solder microcontroller embedded",
    "arduino.stackexchange": "arduino esp32 esp8266 sketch uno nano sensor relay servo serial i2c spi pin microcontroller code library",
    "iot.stackexchange": "iot esp32 esp8266 lora lorawan mqtt zigbee wifi sensor smart home node gateway",
    "raspberrypi.stackexchange": "raspberry pi gpio raspbian sd card camera linux sensor",
    "ham.stackexchange": "radio antenna lora frequency transmitter receiver repeater vhf uhf swr coax propagation licence license ham",
    "meshtastic": "meshtastic lora mesh radio node esp32 nrf52 heltec rak t-beam antenna channel region router hops solar",
    "security.stackexchange": "security hacking hacked password encryption vulnerability exploit malware firewall attack injection tls vpn tor nmap privacy",
    "security-guides": "security hacking pentest penetration test web app vulnerability injection xss csrf owasp docker hardening secure linux server ssh firewall password storage api authentication",
    "networkengineering.stackexchange": "network router switch vlan subnet firewall routing ethernet cisco dhcp dns ip",
    "reverseengineering.stackexchange": "reverse engineering disassembler ghidra ida debugger firmware binary assembly overflow",
    "build-your-own-x": "build write make your own from scratch tutorial operating system kernel shell git docker database compiler interpreter emulator web server network stack game engine neural network",
    "unix.stackexchange": "linux unix shell bash command line ssh systemd debian ubuntu server terminal permissions",
    "money.stackexchange": "finance investing stocks portfolio tax budgeting mortgage debt retirement banking money",
    "quant.stackexchange": "finance investing quantitative stocks trading portfolio options statistics probability",
    "superuser": "computer windows pc laptop software hardware networking storage boot operating system troubleshooting",
    "ifixit": "repair phone computer appliance vehicle tools battery screen laptop electronics teardown",
    "enwikipedia-zim": "medical medicine health anatomy disease symptoms first aid clinical",
    "enwiki": "general encyclopedia facts science history geography people places definitions",
    "simplewiki": "general encyclopedia facts science history geography people places definitions",
    "enwikibooks-zim": "textbooks learning lessons programming science repair cooking",
    "wikispecies": "animals plants species biology taxonomy wildlife organisms",
    "enwikisource-zim": "literature books historical texts documents public domain",
    "zimgit-food-preparation": "cooking food recipes kitchen preparation preservation meals",
    "zimgit-knots": "knots rope lashings rigging climbing tying",
    "zimgit-medicine": "medical medicine first aid emergency trauma field health",
    "zimgit-post-disaster": "disaster emergency preparedness survival shelter water power recovery",
    "wikiciv": "civilization building infrastructure agriculture energy society",
    "restarters": "repair electronics appliances fixing reuse troubleshooting",
}

_QUERY_EXPANSIONS = {
    "diesel": "engine fuel injection truck mechanic",
    "hydraulic": "pump cylinder excavator loader heavy equipment fluid power",
    "engine": "diesel combustion motor vehicle mechanic",
    "brake": "brakes air pneumatic truck vehicle",
    "fire": "camping survival tinder kindling outdoors ignition",
    "laptop": "computer windows hardware repair",
    "phone": "mobile smartphone screen battery repair",
    "circuit": "electronics electrical voltage current wiring",
    "stock": "investing finance portfolio trading",
    "tax": "finance income revenue filing",
    "recipe": "cooking food kitchen",
    "knot": "rope tying climbing outdoors",
}

_ROUTE_STOP = set("a an and are as at be but by can could did do does for from how i in into is it of on or that the this to was what when where which who why with would you your".split())


def fast_select(question: str, packs: list, max_packs: int = 4) -> list:
    """Pick likely packs using only local names/descriptions; no model call.

    Specialist matches win over the general encyclopaedia. If nothing matches,
    fall back to Wikipedia rather than scanning every multi-gigabyte index.
    """
    if len(packs) <= 1:
        return packs
    if is_self_question(question):
        help_pack = next((p for p in packs if p.name == "frank-help"), None)
        return [help_pack] if help_pack else packs[:1]

    q = question.lower()
    terms = {w for w in re.findall(r"[a-z0-9]+", q) if len(w) > 1 and w not in _ROUTE_STOP}
    for trigger, expansion in _QUERY_EXPANSIONS.items():
        if trigger in terms or trigger in q:
            terms.update(expansion.split())

    ranked = []
    for p in packs:
        profile = " ".join((p.name, friendly_title(p), describe(p), _PACK_HINTS.get(p.name, ""))).lower()
        words = set(re.findall(r"[a-z0-9]+", profile))
        overlap = terms & words
        score = len(overlap)
        # A small bonus for an exact pack-name/topic match.
        if p.name.lower() in q:
            score += 3
        if score:
            ranked.append((score, p))

    if ranked:
        ranked.sort(key=lambda x: (-x[0], x[1].name))
        # "-starter" packs are tiny examples, not full reference libraries.
        # Prefer a real matching source whenever one is installed.
        full_sources = [(score, p) for score, p in ranked if not p.name.endswith("-starter")]
        if full_sources:
            ranked = full_sources
        best = ranked[0][0]
        return [p for score, p in ranked if score >= max(1, best * 0.45)][:max_packs]

    # No specialist clue: use the broadest general reference pack available.
    general = [p for p in packs if p.name in ("enwiki", "simplewiki")]
    if general:
        return general[:2]
    return packs[:min(2, max_packs)]


def choose(question: str, packs: list, model: str, url: str, history: list[dict] | None = None,
           max_packs: int = 4) -> list | None:
    """Return the packs to search (a subset of ``packs``), or None to search them all."""
    return plan(question, packs, model, url, history, pick=True, expand=False, max_packs=max_packs)[0]


# -- follow-up questions ------------------------------------------------------------------
# "What about for a baby?" after "How do I treat a burn?" must still search for burns. The model sees
# the conversation, but the library search only sees the words typed, so a follow-up borrows the
# earlier question's words (at half weight, so the new words still lead).
_FOLLOW_START = re.compile(
    r"^\s*(and|but|also|so|then|or|what about|how about|what if|what else|any other|anything else|"
    r"same for|tell me more|more about|more on|is that|does that|which one|why not|ok so|okay so)\b", re.I)
_REFERS_BACK = re.compile(r"\b(it|its|it's|that|this|these|those|they|them|their|theirs|he|she|him|her)\b", re.I)
# Clarifying questions about the answer itself.
_CLARIFY = re.compile(
    r"\b(you (said|say|mentioned|meant|mean|suggested|wrote)|what do you mean|what does .{1,30} mean|"
    r"step \d+|the (first|second|third|last|other|next|previous) (one|step|option|part|method)|"
    r"instead|explain|clarify|elaborate|in more detail|more detail|simpler|example)\b", re.I)


def topic_changed(question: str) -> bool:
    from . import focus
    return focus.elsewhere(question)


def refers_back(question: str) -> bool:
    return bool(_FOLLOW_START.match(question) or _REFERS_BACK.search(question))


RELATED = 0.62  # meaning similarity above which a question continues the earlier one


def followup_context(question: str, history: list[dict] | None, related=None, force: bool | None = None) -> str:
    """The earlier question(s) a follow-up depends on, or "" for a fresh question.

    force=True (the "Follow up" button) or False ("Ask as a new question") overrides the guess.
    related(a, b) -> similarity or None: a meaning check for follow-ups with no telltale words
    ("How do I stop the blistering?" after a burns question)."""
    from .retrieve import keywords
    earlier = [m.get("content", "") for m in history or [] if m.get("role") == "user" and m.get("content")]
    if not earlier or force is False:
        return ""
    words = keywords(question)
    if force is not True:
        telltale = (len(words) <= 2 or _FOLLOW_START.match(question) or _CLARIFY.search(question)
                    or (len(words) <= 8 and _REFERS_BACK.search(question)))
        if not telltale:
            if related is None or len(words) > 12:
                return ""
            sim = related(question, earlier[-1])
            if sim is None or sim < RELATED:
                return ""
    context = earlier[-1]
    if len(earlier) > 1 and len(keywords(context)) <= 3:
        context = earlier[-2] + " " + context  # the earlier question was a short follow-up too
    return context

