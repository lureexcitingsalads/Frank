"""HTML -> (title, [(section heading, text)]) for retrieval.

Used for Kiwix ZIM pages (Wikipedia, Stack Exchange, iFixit, docs sites) and
for .html files in your own packs. Drops page furniture (menus, sidebars,
infoboxes, reference lists, vote buttons, comments), keeps code blocks intact,
and labels Stack Exchange posts like "Answer (score 412, accepted)" so the
model can tell well-voted answers from weak ones.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

from .wikitext import SKIP_SECTIONS

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr"}
SKIP_TAGS = {"script", "style", "nav", "header", "footer", "noscript", "svg", "button", "form",
             "template", "iframe", "head", "select", "figure", "math", "object", "canvas"}
SKIP_CLASS = {
    # Wikipedia / MediaWiki (mwoffliner)
    "infobox", "navbox", "vertical-navbox", "reflist", "references", "reference",
    "mw-references-wrap", "mw-editsection", "hatnote", "noprint", "metadata", "ambox",
    "mbox-small", "toc", "thumb", "thumbcaption", "gallery", "catlinks", "printfooter",
    "mw-jump-link", "sistersitebox", "authority-control", "portal", "shortdescription",
    # Stack Exchange (sotoki)
    "votecell", "post-signature", "user-info", "post-taglist", "comments",
    "js-comments-container", "left-sidebar", "s-topbar", "answers-subheader",
    # generic
    "sidebar", "breadcrumb", "breadcrumbs", "pagination", "share", "social", "cookie-banner",
    "skip-link", "visually-hidden", "sr-only", "headerlink",
}
SKIP_ID_PARTS = ("sidebar", "comments", "toc", "footer", "catlinks", "sitesub", "contentsub", "nav")
BLOCK = {"p", "div", "section", "article", "main", "blockquote", "dl", "dt", "dd", "table",
         "tr", "ul", "ol", "aside", "details", "summary", "caption", "center"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

_WS = re.compile(r"[ \t\r\f\v]+")
_SCORE_RE = re.compile(r"^-?\d+$")


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []  # (tag, this tag started a skip)
        self.skip = 0
        self.pre = 0
        self.title = ""
        self.h1 = ""
        self._in_title = False
        self._heading: list[str] | None = None
        self._heading_level = 0
        self.sections: list[tuple[str, list[str]]] = [("", [])]
        self._heading_path: list[tuple[int, str]] = []

    # -- helpers ---------------------------------------------------------
    def _emit(self, s: str):
        if self._heading is not None:
            self._heading.append(s)
        else:
            self.sections[-1][1].append(s)

    def _new_section(self, name: str):
        self.sections.append((name, []))

    def _should_skip(self, tag: str, attrs: dict) -> bool:
        if tag in SKIP_TAGS:
            return True
        if attrs.get("aria-hidden") == "true" or "hidden" in attrs or attrs.get("role") == "navigation":
            return True
        classes = set((attrs.get("class") or "").split())
        if classes & SKIP_CLASS:
            return True
        el_id = (attrs.get("id") or "").lower()
        if el_id and any(part in el_id for part in SKIP_ID_PARTS):
            return True
        return False

    # -- parser callbacks ------------------------------------------------
    def handle_starttag(self, tag, attrs_list):
        attrs = {k: (v or "") for k, v in attrs_list}
        if tag == "title" and not self.skip:
            self._in_title = True
        if tag in VOID:
            if not self.skip and tag == "br":
                self._emit("\n")
            return
        starts_skip = not self.skip and self._should_skip(tag, attrs)
        if not self.skip and not starts_skip and tag == "div":
            # Stack Exchange posts: <div class="question|answer" data-score="N">
            classes = set(attrs.get("class", "").split())
            score = attrs.get("data-score", "")
            if _SCORE_RE.match(score) and classes & {"question", "answer"}:
                if "answer" in classes and int(score) < 0:
                    starts_skip = True  # downvoted answers add noise
                else:
                    kind = "Question" if "question" in classes else "Answer"
                    extra = ", accepted" if "accepted-answer" in classes else ""
                    self._new_section(f"{kind} (score {score}{extra})")
        self.stack.append((tag, starts_skip))
        if starts_skip:
            self.skip += 1
            return
        if self.skip:
            return
        if tag in HEADINGS:
            self._heading = []
            self._heading_level = int(tag[1])
        elif tag == "pre":
            self.pre += 1
            self._emit("\n\n```\n")
        elif tag == "li":
            self._emit("\n- ")
        elif tag in ("td", "th"):
            self._emit(" ")
        elif tag in BLOCK:
            self._emit("\n\n")

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag == "title":
            self._in_title = False
        # pop to the matching open tag (tolerates sloppy HTML)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                break
        else:
            return
        while len(self.stack) > i:
            t, started_skip = self.stack.pop()
            if started_skip:
                self.skip -= 1
                continue
            if self.skip:
                continue
            if t in HEADINGS and self._heading is not None:
                text = _WS.sub(" ", "".join(self._heading)).strip()
                self._heading = None
                level = self._heading_level
                if level == 1:
                    self.h1 = self.h1 or text
                elif text:
                    self._heading_path = [(lv, h) for lv, h in self._heading_path if lv < level]
                    self._heading_path.append((level, text))
                    self._new_section(" > ".join(h for _, h in self._heading_path))
            elif t == "pre":
                self.pre -= 1
                self._emit("\n```\n\n")
            elif t in BLOCK:
                self._emit("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self.skip:
            return
        if self.pre:
            # keep code layout, but no blank lines (they would split the block)
            self._emit(re.sub(r"\n\s*\n", "\n", data))
        else:
            self._emit(_WS.sub(" ", data.replace("\n", " ")))


def _tidy(parts: list[str]) -> str:
    text = "".join(parts)
    out_lines = []
    in_code = False
    for line in text.split("\n"):
        if line.strip() == "```":
            in_code = not in_code
            out_lines.append("```")
            continue
        out_lines.append(line.rstrip() if in_code else line.strip())
    text = "\n".join(out_lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"^- *$", "", text, flags=re.M)  # empty list bullets
    return text.strip()


def extract(html: str) -> tuple[str, list[tuple[str, str]]]:
    """Return (title, [(section, text)]). Reference-type sections are dropped."""
    p = _Extractor()
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass  # keep whatever was parsed before the problem
    sections = []
    for name, parts in p.sections:
        last = name.split(" > ")[-1].strip().lower() if name else ""
        if last in SKIP_SECTIONS or any(seg.strip().lower() in SKIP_SECTIONS for seg in name.split(" > ")):
            continue
        text = _tidy(parts)
        if text:
            sections.append((name, text))
    title = (p.h1 or p.title).strip()
    return title, sections
