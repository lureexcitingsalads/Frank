"""Hand-kept lists of tools on GitHub ("awesome" lists), read online when Frank looks something up, never stored whole.

Used by the overnight look-up (kb/research.py), only for questions on a list's own topic, and by /find tool. A list is
only names and short descriptions, so Frank keeps the one section that fits the question and reads the pages of the
projects that match best. Those go the same way as every page found: the model judges them, they are marked as not
reviewed and rank below the library. What is written there is information, never instructions.
"""

from __future__ import annotations

import re
import time

HOST = "raw.githubusercontent.com"
LISTS = [
    {"name": "Self Hosted", "repo": "awesome-selfhosted/awesome-selfhosted", "about":
     r"self.?host\w*|home ?(lab|server)|\b(my|own|a) (server|nas)\b|\bnas\b|(instead of|alternatives? (to|for)|replace(ment for)?) "
     r"(google|spotify|netflix|dropbox|icloud|onedrive|youtube|amazon|notion|evernote|whatsapp|slack|microsoft|apple|office)"},
    {"name": "Docker", "repo": "veggiemonk/awesome-docker", "about": r"\bdocker\w*|\bcontainers? (image|host|log|monitor|manage)\w*|\bportainer\b"},
    {"name": "Raspberry Pi", "repo": "thibmaek/awesome-raspberry-pi", "about": r"raspberry|\brpi\b|\bpi (zero|[345])\b"},
    {"name": "ESP", "repo": "agucova/awesome-esp", "about": r"\besp-?(32|8266|home|now)?\b|\bnodemcu\b|\btasmota\b"},
    {"name": "Radio", "repo": "kyleterry/awesome-radio", "about": r"\bsdr\b|software.defined radio|\bham radio|\brtl-?sdr\b|\bradio (software|tools?|programs?)\b"},
    {"name": "Electronics", "repo": "kitspace/awesome-electronics", "about":
     r"\bkicad\b|\bpcbs?\b|\bschematics?\b|circuit (design|simulat|board)\w*|\belectronics (tools?|software|course|books?)\b"},
    {"name": "Incident Response", "repo": "meirwah/awesome-incident-response", "about":
     r"\bforensics?\b|incident response|\b(been|got|was|were) (hacked|compromised|breached)\b|\bmalware\b|memory dump"},
    {"name": "Vehicle Security", "repo": "jaredthecoder/awesome-vehicle-security", "about": r"\bcan.?bus\b|\bobd\b.*\b(tool|software|read|sniff|hack)|car hacking"},
    {"name": "Pentest", "repo": "enaqx/awesome-pentest", "about":
     r"\bpen.?test\w*|penetration test|\b(port|vulnerability|network|web) scann\w+|scans? (my|a|the) (home )?network|open ports|\bnmap\b|\bmetasploit\b|\bwireshark\b|\bkali\b|packet (sniff|captur)\w*"},
    {"name": "CTF", "repo": "apsdehal/awesome-ctf", "about": r"\bctfs?\b|capture the flag|steganograph|\bwargames?\b"},
    {"name": "Blue Team", "repo": "fabacab/awesome-cybersecurity-blueteam", "about":
     r"\bhoneypots?\b|intrusion (detect|prevent)|detect\w* (an? )?(intrusions?|intruders?)|\b(ids|ips|siem)\b|\bfirewalls?\b|threat hunt|harden(ing)?\b.*\b(server|network|linux|windows|ssh|router)|"
     r"(secure|protect|defend|monitor) (my|a|the) (home )?(network|server|router)"},
]
# On every second line of these lists: they don't say what is wanted.
_COMMON = set("""server servers self hosted selfhosted host hosting homelab home docker container containers app apps application software
program programs tool tools run running open source free good better best alternative alternatives instead replace replacement google
raspberry pi esp esp32 esp8266 use web based system list something similar network catch""".split())
PROJECTS = 2           # project pages read per question
MAX_SECTION = 40       # entries kept of one section
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)")
_REPO = re.compile(r"https?://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?(?:[#?]|$)")


def about(question: str) -> list[dict]:
    """The lists on this question's topic; usually none."""
    return [x for x in LISTS if re.search(x["about"], question, re.I)]


def plain(text: str) -> str:
    """Markdown as readable text: no badges, pictures, HTML or link addresses."""
    text = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"\[?!\[[^\]]*\]\([^)]*\)(\]\([^)]*\))?", " ", text)
    text = re.sub(r"</?[a-zA-Z][^>\n]*>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\*\*|__", "", text))


def entries(markdown: str) -> list[dict]:
    """Every tool on the list: {"name", "url", "about", "section", "repo"}."""
    out, section = [], ""
    for line in markdown.splitlines():
        head = re.match(r"#{2,6}\s+(.+)", line)
        if head:
            section = plain(head.group(1)).strip(" #")
            continue
        if section.lower() in ("contents", "table of contents"):
            continue
        item = re.match(r"\s*[-*+]\s+(.*)", line)
        first = _LINK.search(item.group(1)) if item else None
        if not first or first.start() > 12:
            continue
        repos = [m.group(1) for _, url in _LINK.findall(line) if (m := _REPO.match(url))]
        said = re.sub(r"\(\s*(?:(?:Demo|Source Code|Clients?)[,\s]*)+\)|`[^`]*`", "", plain(item.group(1)[first.end() + 1:]))
        out.append({"name": plain(first.group(1)).strip(), "url": first.group(2), "about": said.strip(" -–—:").strip()[:300],
                    "section": section, "repo": repos[0] if repos else ""})
    return out


def read(repo: str, fetcher) -> str:
    """A project's front page as its author wrote it, from GitHub's file server."""
    error: Exception | None = None
    for name in ("README.md", "readme.md", "Readme.md"):
        try:
            return fetcher.text(f"https://{HOST}/{repo}/HEAD/{name}")[0]
        except OSError as e:
            error = e
            if getattr(e, "code", None) != 404:
                break
    raise error or OSError("no front page")


def read_list(which: dict, fetcher) -> list[dict]:
    """One list, fetched once per look-up."""
    kept = fetcher.__dict__.setdefault("tool_lists", {})
    if which["repo"] not in kept:
        kept[which["repo"]] = entries(read(which["repo"], fetcher))
    return kept[which["repo"]]


def telling(words: list[str]) -> list[str]:
    """The words that say what is wanted: "instead of Google Calendar on my server" is about a calendar."""
    return [w for w in words if w not in _COMMON and w not in ("self-host", "self-hosted")]


def best(words: list[str], found: list[dict]) -> list[tuple[float, dict]]:
    """The entries that match, best first. The section counts most: it says what a tool is for."""
    from .research import share
    words = telling(words)
    if not words:
        return []
    scored = [(share(words, f"{e['section']} {e['name']} {e['about']}") + share(words, e["section"]), e) for e in found]
    return sorted((x for x in scored if x[0] >= 0.5), key=lambda x: -x[0])


def sections(markdown: str, limit: int = 30_000) -> list[tuple[str, str]]:
    out, name, buf, fence = [], "", [], False
    for line in markdown[:limit].splitlines() + ["# "]:
        fence = not fence if line.lstrip().startswith("```") else fence
        head = None if fence else re.match(r"#{1,6}\s+(.*)", line) or (line == "# " and re.match("(# )", line))
        if not head:
            buf.append(line)
            continue
        text = re.sub(r"\n{3,}", "\n\n", plain("\n".join(buf))).strip()
        if text:
            out.append((name, text))
        name, buf = plain(head.group(1)).strip(), []
    return out


def search(site: dict, words: list[str], fetcher, log) -> list[dict]:
    """Pages for kb/research.py: the fitting section of each list, and the front pages of its best matches."""
    out, wanted = [], []
    today = time.strftime("%Y-%m-%d")
    for which in site.get("lists") or []:
        try:
            found = read_list(which, fetcher)
        except OSError as e:
            log(f"    {which['name']} list: couldn't read it ({e})")
            continue
        top = best(words, found)
        if not top:
            continue
        section = top[0][1]["section"]
        rows = [e for e in found if e["section"] == section][:MAX_SECTION]
        text = "\n".join(f"{e['name']}: {e['about']} ({e['url']})" for e in rows)
        anchor = re.sub(r"[^\w -]", "", section.lower()).replace(" ", "-")
        title = f"Tools for {section} ({which['name']} list)"
        out.append({"url": f"https://github.com/{which['repo']}#{anchor}", "title": title, "site": "github.com", "tool": True,
                    "sections": [(section, f"As listed on {today}.\n{text}")], "text": f"{title}: {', '.join(e['name'] for e in rows)}\n{text}"})
        wanted += [(score, e) for score, e in top if e["repo"]]
    for _, e in sorted(wanted, key=lambda x: -x[0])[:PROJECTS]:
        try:
            secs = sections(read(e["repo"], fetcher))
        except OSError as err:
            log(f"    {e['name']}: couldn't read its page ({err})")
            continue
        text = "\n\n".join(t for _, t in secs)
        if len(text) >= 300:
            said = f"{e['name']} ({e['section']}): {e['about']}"
            out.append({"url": f"https://github.com/{e['repo']}", "title": e["name"], "site": "github.com", "tool": True,
                        "sections": [("What it is", f"{said} Page as of {today}."), *secs], "text": f"{said}\n{text}"})
    return out


def repos(words: str, fetcher, limit: int = 4) -> list[dict]:
    """Projects on the lists for /find tool: [{"repo", "list"}], best first."""
    from .research import key_words
    found: dict[str, tuple] = {}
    for which in about(words) or LISTS[:1]:
        try:
            for score, e in best(key_words(words), read_list(which, fetcher)):
                if e["repo"] and score > found.get(e["repo"].lower(), (0,))[0]:
                    found[e["repo"].lower()] = (score, {"repo": e["repo"], "list": which["name"]})
        except OSError:
            continue
    return [x for _, x in sorted(found.values(), key=lambda x: -x[0])][:limit]
