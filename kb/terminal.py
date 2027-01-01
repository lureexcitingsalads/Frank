"""Frank in the terminal: the window Frank runs in becomes the chat.

Same answers as the page (it asks Frank's own server on this PC), same saved chats, same library,
and every answer can draw on your other chats. The page keeps running for Setup, the library,
clickable sources and phones: /web opens it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path

from . import chats, improve, parts, picture, router, settings
from .owl import Owl, Walking
from .terminal_setup import SetupCommands, dropped

# -- colours -----------------------------------------------------------------------------------------
ACCENT, DIM, BOLD, ITALIC, CODE, RED, GREEN, YELLOW = "38;5;173", "2", "1", "3", "36", "31", "32", "33"


def enable_colour(stream) -> bool:
    if os.environ.get("NO_COLOR") or not getattr(stream, "isatty", lambda: False)():
        return False
    if os.name != "nt":
        return True
    try:  # Windows 10+: switch the console to understand colour codes
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        return bool(k.GetConsoleMode(h, ctypes.byref(mode)) and k.SetConsoleMode(h, mode.value | 0x0004))
    except Exception:
        return False


class Out:
    """Writes to the terminal, with or without colour; one lock so the spinner and the answer don't mix."""

    def __init__(self, stream, colour: bool):
        self.stream, self.colour, self.lock = stream, colour, threading.RLock()
        self.owl: Owl | None = None
        self.walking: Walking | None = None

    def c(self, code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.colour and text else text

    def write(self, text: str):
        with self.lock:
            if self.walking:
                self.walking.wrote(text)
            else:
                self.raw(text)
            if self.owl and self.owl.alive:
                self.owl.wrote(text)

    def raw(self, text: str):
        with self.lock:
            try:
                self.stream.write(text)
            except UnicodeEncodeError:
                enc = getattr(self.stream, "encoding", None) or "ascii"
                self.stream.write(text.encode(enc, "replace").decode(enc))
            self.stream.flush()

    def line(self, text: str = ""):
        self.write(text + "\n")

    def width(self) -> int:
        return max(40, min(shutil.get_terminal_size((100, 30)).columns - 2, 100))


# -- streaming markdown ------------------------------------------------------------------------------
class Renderer:
    """Turns the model's markdown into styled, word-wrapped terminal text as it streams in.
    Handles **bold**, `code`, ``` blocks, # headings, - bullets and [1] citations; holds back a
    marker that might be cut in half between two pieces of the stream."""

    def __init__(self, out: Out, indent: str = "  ", first: str = "", base: str = ""):
        self.out, self.indent, self.base = out, indent, base
        self.width = out.width()
        self.pend = ""
        self.word: list[tuple[str, str]] = []   # (style, char)
        self.col = 0
        self.line_start = True
        self.bold = self.code = self.fence = self.heading = False
        self.first = first or indent
        self.started = False
        self.hang = ""                           # indent for the wrapped lines of a bullet
        self.code_line = ""

    def _style(self) -> str:
        if self.fence or self.code:
            return CODE
        parts = []
        if self.bold or self.heading:
            parts.append(BOLD)
        if self.heading:
            parts.append(ACCENT)
        return ";".join(parts) or self.base

    def _begin_line(self):
        if not self.started:
            self.out.write(self.first)
            self.started = True
        else:
            self.out.write(self.indent)
        self.col = len(self.indent)

    def _flush_word(self):
        if not self.word:
            return
        if self.col == 0:
            self._begin_line()
        w = len(self.word)
        if self.col + w > self.width and self.col > len(self.indent) + len(self.hang):
            self.out.write("\n" + self.indent + self.hang)
            self.col = len(self.indent) + len(self.hang)
        text, cur = "", None
        for style, ch in self.word:
            if style != cur:
                if cur and self.out.colour:
                    text += "\x1b[0m"
                if style and self.out.colour:
                    text += f"\x1b[{style}m"
                cur = style
            text += ch
        if cur and self.out.colour:
            text += "\x1b[0m"
        self.out.write(text)
        self.col += w
        self.word = []

    def _newline(self):
        self._flush_word()
        if self.col == 0 and not self.started:
            self._begin_line()
        self.out.write("\n")
        self.col = 0
        self.line_start = True
        self.heading = False
        self.hang = ""

    def _code_line_out(self, newline: bool = True):
        if self.col == 0 and (self.code_line or newline):
            self._begin_line()
        self.out.write(self.out.c(CODE, self.code_line) + ("\n" if newline else ""))
        self.col = 0 if newline else self.col + len(self.code_line)
        self.code_line = ""

    def feed(self, text: str):
        self.pend += text
        self._run(final=False)

    def finish(self):
        self._run(final=True)
        self._flush_word()
        if self.col:
            self.out.write("\n")
        self.col = 0

    def _run(self, final: bool):
        p = self.pend
        i = 0
        while i < len(p):
            rest = p[i:]
            ch = p[i]
            if self.fence:
                if self.line_start and not final and len(rest) < 3 and "```".startswith(rest):
                    break
                if self.line_start and rest.startswith("```"):
                    end = rest.find("\n")
                    if end < 0 and not final:
                        break
                    self.fence = False
                    i += (end + 1) if end >= 0 else len(rest)
                    self.line_start = True
                    continue
                nl = rest.find("\n")
                if nl < 0:  # code is printed a whole line at a time
                    self.code_line += rest
                    i = len(p)
                    self.line_start = False
                    if final:
                        self._code_line_out(newline=False)
                    break
                self.code_line += rest[:nl]
                self._code_line_out()
                i += nl + 1
                self.line_start = True
                continue
            if self.line_start:
                if not final and len(rest) < 4 and any(m.startswith(rest) for m in ("```", "# ", "## ", "### ", "- ", "* ")):
                    break
                if rest.startswith("```"):
                    end = rest.find("\n")
                    if end < 0 and not final:
                        break
                    self._flush_word()
                    self.fence = True
                    i += (end + 1) if end >= 0 else len(rest)
                    continue
                m = re.match(r"#{1,6} ", rest)
                if m:
                    self.heading = True
                    i += m.end()
                    self.line_start = False
                    continue
                m = re.match(r"([ \t]*)[-*] ", rest)
                if m:
                    lead = m.group(1).replace("\t", "  ")
                    self._flush_word()
                    if self.col == 0:
                        self._begin_line()
                    self.out.write(lead + self.out.c(ACCENT, "•") + " ")
                    self.col += len(lead) + 2
                    self.hang = lead + "  "
                    i += m.end()
                    self.line_start = False
                    continue
                m = re.match(r"([ \t]*)(\d+)\. ", rest)
                if m:
                    self.hang = m.group(1) + " " * (len(m.group(2)) + 2)
            if ch == "\n":
                self._newline()
                i += 1
                continue
            self.line_start = False
            if ch == "*":
                if rest.startswith("**"):
                    self.bold = not self.bold
                    i += 2
                    continue
                if len(rest) < 2 and not final:
                    break
            if ch == "`":
                if rest.startswith("```"):  # ``` in the middle of a line: show as it is
                    self.word.extend((self._style(), c) for c in "```")
                    i += 3
                    continue
                if len(rest) < 3 and not final and "```".startswith(rest):
                    break
                self.code = not self.code
                i += 1
                continue
            if ch == "[":
                m = re.match(r"\[(\d{1,3}(?:,\s*\d{1,3})*)\]", rest)
                if m:
                    self.word.extend((ACCENT, c) for c in m.group(0))
                    i += m.end()
                    continue
                if not final and re.fullmatch(r"\[[\d,\s]{0,12}", rest):
                    break
            if ch == " " and not self.code:
                self._flush_word()
                if self.col and self.col < self.width:
                    self.out.write(" ")
                    self.col += 1
                i += 1
                continue
            self.word.append((self._style(), ch))
            i += 1
        self.pend = p[i:]


def forget_typed() -> None:
    """Windows keeps the lines typed in a window (the up arrow brings them back). Clear them."""
    if os.name != "nt":
        return
    try:
        import ctypes
        for exe in {Path(sys.executable).name, Path(getattr(sys, "_base_executable", sys.executable)).name}:
            ctypes.WinDLL("kernel32").ExpungeConsoleCommandHistoryW(ctypes.c_wchar_p(exe))
    except (OSError, AttributeError):
        pass


# -- the chat ----------------------------------------------------------------------------------------
COMMANDS = [
    # (name, argument, what it does, section)
    ("new", "", "start a new chat", "Chats"),
    ("chats", "", "list recent chats, then type a number to open one", "Chats"),
    ("resume", "", "continue your last chat", "Chats"),
    ("open", "<n>", "open chat n from the list", "Chats"),
    ("private", "[offline]", "a chat that saves nothing and is wiped by /quit or /new; offline: no web look-ups either", "Chats"),
    ("rename", "<name>", "rename this chat", "Chats"),
    ("delete", "", "delete this chat", "Chats"),
    ("library", "", "this chat: library when offline / always / never", "Answers"),
    ("model", "", "choose the main model", "Answers"),
    ("deep", "", "ask the last question again with the big model, in depth", "Answers"),
    ("think", "", "thinking first: always / only with /deep / off", "Answers"),
    ("strict", "", "sources only on safety topics (doses, wiring, gas, canning): on / off", "Answers"),
    ("sources", "[n|saved]", "the last answer's sources; /sources saved: web pages kept offline", "Answers"),
    ("thoughts", "[on|off]", "show the thinking as it happens: on / off; alone: what it thought last", "Answers"),
    ("remember", "<fact>", "save a fact to Frank's memory", "Answers"),
    ("memory", "", "what Frank remembers; /memory forget <n>", "Answers"),
    ("bad", "[what was wrong]", "the last answer wasn't good: Frank notes it and works on it with /improve or overnight", "Answers"),
    ("improve", "[list|undo]", "Frank finds what went wrong, tests a fix and shows you before and after; you say yes or no", "Answers"),
    ("gaps", "[now|add ...]", "what Frank couldn't find sources for, and pages found since; keep or drop them", "Answers"),
    ("picture", "<what>", "draw a picture; start with -wide, -tall or -small for another size; again: a new version",
     "Answers"),
    ("picture edit", "<change>", "change the last picture; to change one of yours, drop it on this window", "Answers"),
    ("part", "<what>", "design a part to 3D print, from a description with measurements; change <what>: alter the last one",
     "Answers"),
    ("status", "", "how Frank is doing, and anything to fix", "Setup"),
    ("fix", "<n>", "fix a problem /status found", "Setup"),
    ("packs", "[n]", "your library packs; /packs <n> turns one on or off", "Setup"),
    ("build", "", "turn new downloads and document folders into packs", "Setup"),
    ("models", "", "installed and recommended models: get, remove, choose /deep's", "Setup"),
    ("find", "<what>", "new models and tools from the internet; asks before any download", "Setup"),
    ("update", "", "get the latest Frank", "Setup"),
    ("autopilot", "[on|off]", "overnight downloads, builds and tests, within hard limits; run: now", "Setup"),
    ("phone", "[wifi|off]", "use Frank from your phone (scan a QR code)", "Setup"),
    ("web", "", "open the old page in your browser", "Other"),
    ("startup", "", "when Frank starts: just this window, or open the page too", "Other"),
    ("clear", "", "clear the screen", "Other"),
    ("help", "", "this list", "Other"),
    ("quit", "", "close Frank", "Other"),
]
LIBRARY_MODES = {True: "Library: Frank uses it for facts and how-to, and your own packs whenever they match. The web is added for "
                       "things that change.",
                 "on": "Library: searched for every answer in this chat (slower).",
                 False: "Model only for this chat: no library or web. In an emergency without internet the library "
                        "is still used."}
THINK_MODES = {"on": "always", "auto": "only with /deep", "off": "off"}


def when(stamp: str) -> str:
    try:
        t = datetime.strptime(stamp[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return stamp
    s = (datetime.now() - t).total_seconds()
    if s < 3600:
        return f"{max(1, int(s // 60))} min ago"
    if s < 86400:
        return f"{int(s // 3600)} h ago"
    if s < 2 * 86400:
        return "yesterday"
    if s < 7 * 86400:
        return f"{int(s // 86400)} days ago"
    return t.strftime("%b %d")


class EscWatch:
    """Esc stops an answer in a Windows console. (Ctrl+C works too, but in a window started from a .bat
    file Windows then asks "Terminate batch job?" when Frank closes.) Keys typed during an answer are
    dropped; elsewhere Ctrl+C is the stop key."""

    def __init__(self, interactive: bool):
        self.on = interactive and os.name == "nt"
        self.hint = "Esc to stop" if self.on else ("Ctrl+C to stop" if interactive else "")

    def pressed(self) -> bool:
        if not self.on:
            return False
        try:
            import msvcrt
            hit = False
            while msvcrt.kbhit():
                hit = msvcrt.getwch() == "\x1b" or hit
            return hit
        except Exception:
            return False


class Spinner:
    FRAMES = "◐◓◑◒"

    def __init__(self, out: Out):
        self.out, self.text, self.started = out, "", 0.0
        self.hint = ""
        self.running = False
        self.thread = None

    def start(self, text: str):
        self.text, self.started, self.running = text, time.monotonic(), True
        if not self.out.colour:  # plain output (piped, tests): one line, no animation
            self.out.line(f"  {text}")
            return
        self.thread = threading.Thread(target=self._spin, daemon=True)
        self.thread.start()

    def set(self, text: str):
        if text != self.text:
            self.text = text
            if not self.out.colour:
                self.out.line(f"  {text}")

    def _spin(self):
        n = 0
        while self.running:
            secs = int(time.monotonic() - self.started)
            with self.out.lock:
                if self.running:
                    self.out.write("\r\x1b[2K  " + self.out.c(ACCENT, self.FRAMES[n % 4]) + " "
                                   + self.out.c(DIM, f"{self.text} {secs}s" + (f" · {self.hint}" if self.hint else "")))
            n += 1
            time.sleep(0.15)

    def stop(self):
        if not self.running:
            return
        self.running = False
        if self.thread:
            self.thread.join(1)
            self.out.write("\r\x1b[2K")


class Thoughts:
    """The model's thinking, dim, as it comes. The moving line makes room for it."""

    def __init__(self, out: Out, spin: Spinner):
        self.out, self.spin, self.r = out, spin, None
        self.owl = Walking(out, ACCENT, DIM, lambda: " · ".join(
            x for x in (f"Thinking… {int(time.monotonic() - spin.started)}s", spin.hint) if x))

    def feed(self, text: str):
        if self.r is None:
            text = text.lstrip()
            if not text:
                return
            self.spin.stop()
            if self.out.owl:
                self.out.owl.leave()
            else:
                self.out.line()
            self.out.line("  " + self.out.c(ACCENT, "Thinking"))
            self.r = Renderer(self.out, base=DIM)
            self.owl.start()
        self.r.feed(text)

    def end(self, then: str = ""):
        """The thinking is over; ``then`` is what the moving line says next."""
        if self.r is None:
            return
        self.r.finish()
        self.owl.stop()
        self.r = None
        if then:
            self.spin.start(then)


class Terminal(SetupCommands):
    def __init__(self, base_url: str, inp=None, out=None, colour: bool | None = None, page_url: str = ""):
        self.base = base_url.rstrip("/")
        self.page = page_url or self.base + "/"
        self.inp = inp or sys.stdin
        stream = out or sys.stdout
        self.out = Out(stream, enable_colour(stream) if colour is None else colour)
        self.interactive = getattr(self.inp, "isatty", lambda: False)() and self.inp is sys.stdin
        self.chat = {"id": None, "title": "", "library": True, "messages": []}
        self.picking: list[dict] = []
        self.last_hits: list[dict] = []
        self.last_thoughts = ""
        self.last_question = ""
        self.last_picture: tuple[str, str, Path | None] | None = None  # size, words, the picture it was made from
        self.last_made: Path | None = None
        self.spin = Spinner(self.out)
        self.last_part: tuple[str, str] | None = None  # what was asked for, its design
        self.complained = False   # this message was a complaint about the last answer
        self.private = False      # /private: nothing is saved, and it is wiped when it ends
        self.private_web = True
        s = settings.load()
        self.model = s.get("model") or None
        self.think = s.get("terminal_think") if s.get("terminal_think") in THINK_MODES else "on"
        self.strict = bool(s.get("terminal_strict"))
        self.show_thoughts = s.get("terminal_thoughts") is not False

    # -- talking to Frank's server ------------------------------------------------------------------
    def _get(self, path: str):
        with urllib.request.urlopen(self.base + path, timeout=30) as r:
            return json.loads(r.read())

    # -- output helpers -----------------------------------------------------------------------------
    def say(self, text: str = "", style: str = ""):
        self.out.line(("  " + self.out.c(style, text)) if text else "")

    def dim(self, text: str):
        self.say(text, DIM)

    def banner(self, info: dict):
        o = self.out
        if o.colour:
            o.write("\x1b]0;Frank\x07")  # the window's title
        status = f"{info.get('model') or 'no model yet'} · {info.get('packs', 0)} packs · / for commands"
        side = ["", o.c(BOLD, "Frank"), o.c(DIM, status), ""]
        o.line()
        Owl(o, ACCENT).stand(side)

    def owl(self):
        """Frank himself, above an answer. Plain output (piped, no colour) has none."""
        if self.out.colour:
            Owl(self.out, ACCENT).stand()

    def show_chat(self, last: int = 2):
        msgs = self.chat["messages"]
        pairs = [(i, m) for i, m in enumerate(msgs) if m["role"] == "user"]
        shown = pairs[-last:]
        hidden = len(pairs) - len(shown)
        self.out.line()
        self.say(self.chat["title"] or "New chat", BOLD)
        if hidden:
            self.dim(f"… {hidden} earlier question{'s' if hidden != 1 else ''} (the model still sees the latest ones)")
        for i, m in shown:
            self.out.line()
            self.out.line(self.out.c(ACCENT, "› ") + m["content"].split("\n")[0][:200])
            if i + 1 < len(msgs) and msgs[i + 1]["role"] == "assistant":
                self.out.line()
                self.owl()
                r = Renderer(self.out)
                r.feed(msgs[i + 1]["content"])
                r.finish()
                self.last_hits = msgs[i + 1].get("sources") or []
                self.last_question = m["content"]
        self.out.line()
        if self.chat.get("library", True) is not True:
            self.dim(LIBRARY_MODES[self.chat["library"]])

    # -- chats --------------------------------------------------------------------------------------
    def save(self):
        if self.private:
            return
        try:
            r = chats.save(self.chat)
            self.chat["id"], self.chat["title"] = r["id"], r["title"]
        except (ValueError, OSError) as e:
            self.say(f"Couldn't save this chat: {e}", RED)

    def start_private(self, arg: str):
        if self.private:
            self.end_private()
        self.new_chat(quiet=True)
        self.private, self.private_web = True, arg.lower() not in ("offline", "noweb", "no web")
        self.out.line()
        self.say("Private chat. Nothing is saved, and /quit or /new wipes it.", ACCENT)
        self.dim("No web look-ups in this chat." if not self.private_web else
                 "A web look-up still sends the topic words out, if you have it on. /private offline stops that.")

    def end_private(self, closing: bool = False):
        """Wipe a private chat: this window, what was typed, its pictures, and the model's memory of it."""
        if not self.private:
            return
        self.chat = {"id": None, "title": "", "library": True, "messages": []}
        self.last_hits, self.last_thoughts, self.last_question = [], "", ""
        self.last_picture = self.last_made = self.last_part = None
        self.private = False
        if self.out.colour:
            self.out.write("\x1b[H\x1b[2J\x1b[3J")
        forget_typed()
        kept = [] if picture.forget_private() else [f"its pictures (delete {picture.private_folder()} yourself)"]
        if not self.api("/api/chats", {"action": "end_private", "again": not closing}).get("ok"):
            kept.append("the model server's memory of it (gone when the model server stops)")
        if kept:
            self.say("Private chat ended, but this couldn't be wiped: " + "; ".join(kept) + ".", RED)
        else:
            self.dim("Private chat wiped. Nothing was saved.")

    def new_chat(self, quiet: bool = False):
        self.end_private()
        self.chat = {"id": None, "title": "", "library": True, "messages": []}
        self.last_hits, self.last_thoughts, self.last_question = [], "", ""
        if not quiet:
            self.out.line()
            self.dim("New chat. Ask anything.")

    def list_chats(self):
        items = chats.listing(20)
        self.out.line()
        if not items:
            self.dim("No saved chats yet. Every chat is saved as you go.")
            return
        self.say("Recent chats", BOLD)
        for n, c in enumerate(items, 1):
            mark = self.out.c(ACCENT, " ●") if c["id"] == self.chat.get("id") else "  "
            title = (c["title"] if c["library"] else "(model only) " + c["title"])[:52]
            self.out.line(f"  {self.out.c(DIM, f'{n:>2}')}{mark} {title:<54} {self.out.c(DIM, when(c['updated']))}")
        self.dim("Type a number to open a chat, or keep asking.")
        self.picking = items

    def open_chat(self, chat_id: str):
        c = chats.get(chat_id)
        if not c:
            return self.say("That chat is gone.", RED)
        self.end_private()
        self.chat = {"id": c["id"], "title": c.get("title", ""), "library": "on" if c.get("library") == "on" else c.get("library", True) is not False,
                     "messages": c.get("messages", [])}
        self.last_thoughts = ""
        self.show_chat()

    def history(self) -> list[dict]:
        return [{"role": m["role"], "content": m["content"]} for m in self.chat["messages"][-10:]]

    # -- asking -------------------------------------------------------------------------------------
    def ask(self, question: str, deep: bool = False):
        body = {"question": question, "history": self.history(), "model": self.model, "deep": deep,
                "think": self.think, "library": self.chat.get("library", True), "strict": self.strict,
                "chat_id": self.chat.get("id"), "search_mode": "smart"}
        if self.private:
            body.update(private=True, web=self.private_web)
        spin = Spinner(self.out)
        if self.out.colour:
            self.out.line()
            self.owl()
        spin.start("Working on it…")
        text, hits, info, done, thoughts = "", [], {}, {}, ""
        # "That's not what I asked": the answer before this one goes on the list (kb/improve.py).
        self.complained = not self.private and not deep and improve.complaint(question) and self.weak_spot(question, "chat")
        think_from = None
        renderer = None
        failed = stopped = complete = False
        req = urllib.request.Request(self.base + "/api/ask", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        keys = EscWatch(self.interactive)
        spin.hint = keys.hint
        live = Thoughts(self.out, spin)
        try:
            with urllib.request.urlopen(req, timeout=900) as resp:
                event = None
                for raw in resp:
                    if keys.pressed():
                        raise KeyboardInterrupt
                    line = raw.decode("utf-8", "replace").rstrip("\r\n")
                    if line.startswith("event: "):
                        event = line[7:]
                        continue
                    if not line.startswith("data: "):
                        continue
                    data = json.loads(line[6:])
                    if event != "think":
                        live.end("Writing…")
                    if event == "routed":
                        info = data
                        if info.get("library_forced"):
                            spin.stop()
                            self.say("Emergency question: Frank used your library even though it's off here.", ACCENT)
                            spin.start("Searching your library…")
                        spin.set("Thinking…" if info.get("think") else "Writing…")
                    elif event == "sources":
                        hits = data
                    elif event == "loading":
                        spin.set(f"Loading {data.get('model')} into memory (this takes a minute)…")
                    elif event == "searching":
                        if renderer is None:
                            spin.set(f"Looking up: {str(data)[:60]}…")
                    elif event == "checking":
                        if renderer:  # the answer is complete: Esc from here on only skips the comparison
                            renderer.finish()
                            complete = True
                            spin.start("Comparing it with its sources…")
                    elif event == "think":
                        if think_from is None:
                            think_from = time.monotonic()
                        thoughts += data
                        if self.show_thoughts and renderer is None:
                            live.feed(data)
                        else:
                            spin.set(f"Thinking ({len(thoughts.split()):,} words so far)…")
                    elif event == "notice":
                        spin.stop()
                        self.dim(str(data))
                        spin.start("Writing…")
                    elif event == "error":
                        spin.stop()
                        self.say(str(data), RED)
                        failed = True
                    elif event == "token":
                        if renderer is None:
                            spin.stop()
                            self.out.line()
                            if self.out.owl and not self.out.owl.on_screen():  # he walked along with the thinking
                                self.owl()
                                self.out.line()
                            renderer = Renderer(self.out)
                        text += data
                        renderer.feed(data)
                    elif event == "done":
                        done = data
        except KeyboardInterrupt:
            stopped = not complete
            done = done or {"used": "Used: see /sources · comparison with them skipped"}
            live.end()
            spin.stop()
        except (urllib.error.URLError, OSError, ValueError) as e:
            failed = not complete
            live.end()
            spin.stop()
            self.say(f"Frank's server didn't answer ({e}).", RED)
        live.end()
        spin.stop()
        if renderer and not complete:
            renderer.finish()
        if stopped:
            self.dim("Stopped.")
        self.last_hits, self.last_thoughts, self.last_question = hits, thoughts, question
        if failed or not text:
            if not failed and not stopped:
                self.dim("No answer came back.")
            return
        self.footer(info, done, hits, text)
        meta = {"careful": bool(done.get("careful")), "think": bool(done.get("think")),
                "model": done.get("model") or "", "deep": deep, "library": info.get("library", True) is not False,
                "thought": int(time.monotonic() - think_from) if think_from else 0}
        self.chat["messages"] += [{"role": "user", "content": question},
                                  {"role": "assistant", "content": text + ("\n\n(stopped)" if stopped else ""),
                                   "sources": hits, "meta": meta}]
        self.save()
        if self.complained:
            self.complained = False
            self.dim("Your complaint is noted as a weak spot. /improve works on it, /improve list shows them.")

    def footer(self, info: dict, done: dict, hits: list[dict], text: str):
        """One dim line: what the answer was made from. /sources has the rest."""
        self.out.line()
        for line in done.get("check") or []:
            self.say(line, ACCENT)
        self.dim(done.get("used") or "Used: the model's own knowledge")

    # -- commands -----------------------------------------------------------------------------------
    def help(self):
        self.out.line()
        section = None
        for name, arg, what, sec in COMMANDS:
            if sec != section:
                section = sec
                self.out.line(("\n" if name != COMMANDS[0][0] else "") + "  " + self.out.c(BOLD, sec))
            left = f"/{name}" + (f" {arg}" if arg else "")
            self.out.line(f"  {self.out.c(ACCENT, f'{left:<20}')} {what}")
        self.dim("Drop a PDF or text file on this window and press Enter to add it to your documents.")
        self.dim('Paste several lines at once, or start and end a long message with """ on its own line.')

    def command(self, line: str) -> bool:
        """Run a / command. Returns False to quit."""
        name, _, arg = line[1:].strip().partition(" ")
        arg = arg.strip()
        if not name:
            self.help()
            return True
        name = name.lower()
        names = [c[0] for c in COMMANDS if " " not in c[0]]
        matches = ([name] if name in names else ["quit"] if name in ("bye", "exit", "q")
                   else [n for n in names if n.startswith(name)])
        if len(matches) != 1:
            self.say(f"No command /{name}." if not matches else
                     "Which one? " + ", ".join("/" + m for m in matches), RED if not matches else "")
            if not matches:
                self.help()
            return True
        cmd = matches[0]
        if cmd == "quit":
            return False
        if self.private and (cmd in ("remember", "rename", "bad", "improve") or cmd == "gaps" and arg):
            self.dim("Private chat: that would be saved, so nothing was done.")
        elif cmd == "help":
            self.help()
        elif cmd == "private":
            self.start_private(arg)
        elif cmd == "new":
            self.new_chat()
        elif cmd == "chats":
            self.list_chats()
        elif cmd == "resume":
            last = [c for c in chats.listing(2) if c["id"] != self.chat.get("id")]
            if last:
                self.open_chat(last[0]["id"])
            else:
                self.dim("No earlier chat to continue.")
        elif cmd == "open":
            if not self.picking:
                self.picking = chats.listing(20)
            if arg.isdigit() and 1 <= int(arg) <= len(self.picking):
                self.open_chat(self.picking[int(arg) - 1]["id"])
            else:
                self.list_chats()
        elif cmd == "rename":
            if not self.chat["messages"]:
                self.dim("Ask something first; then the chat can be renamed.")
            elif not arg:
                self.dim("Type the new name after it, like: /rename Water filter build")
            else:
                self.chat["title"] = " ".join(arg.split())[:80]
                self.save()
                self.dim(f"Renamed to “{self.chat['title']}”.")
        elif cmd == "delete":
            if not self.chat.get("id"):
                self.new_chat()
            else:
                if self.confirm(f"Delete “{self.chat['title']}”? (y/n) "):
                    chats.delete(self.chat["id"])
                    self.dim("Deleted.")
                    self.new_chat()
        elif cmd == "library":
            order, words = [True, "on", False], {"auto": True, "offline": True, "on": "on", "always": "on",
                                                 "off": False, "never": False}
            now = self.chat.get("library", True)
            self.chat["library"] = words.get(arg.lower(), order[(order.index(now) + 1) % 3])
            if self.chat.get("id"):
                self.save()
            self.dim(LIBRARY_MODES[self.chat["library"]])
        elif cmd == "model":
            self.pick_model(arg)
        elif cmd == "deep":
            if not self.last_question:
                self.dim("Ask something first.")
            else:
                self.out.line(self.out.c(ACCENT, "› ") + self.out.c(DIM, "(in depth) ") + self.last_question[:200])
                self.ask(self.last_question, deep=True)
        elif cmd == "think":
            order = ["on", "auto", "off"]
            self.think = arg if arg in order else order[(order.index(self.think) + 1) % 3]
            settings.update(terminal_think=self.think)
            self.dim(f"Thinking first: {THINK_MODES[self.think]}.")
        elif cmd == "strict":
            self.strict = not self.strict
            settings.update(terminal_strict=self.strict)
            self.dim("Safety topics: answers stick to your sources." if self.strict else
                     "The model answers freely on every topic; your library backs it up.")
        elif cmd == "sources":
            self.show_sources(arg)
        elif cmd == "thoughts":
            if arg.lower() in ("on", "off"):
                self.show_thoughts = arg.lower() == "on"
                settings.update(terminal_thoughts=self.show_thoughts)
                self.dim("The thinking is shown as it happens. /think says when Frank thinks first." if self.show_thoughts else
                         "The thinking isn't shown. /thoughts shows it afterwards.")
            elif self.last_thoughts:
                self.out.line()
                r = Renderer(self.out, base=DIM)
                r.feed(self.last_thoughts.strip())
                r.finish()
            else:
                self.dim("The last answer came without visible thinking.")
        elif cmd == "remember":
            self.remember(arg)
        elif cmd == "status":
            self.status()
        elif cmd == "fix":
            self.fix(arg)
        elif cmd == "packs":
            self.packs(arg)
        elif cmd == "build":
            self.build(arg)
        elif cmd == "models":
            self.models(arg)
        elif cmd == "find":
            self.find(arg)
        elif cmd == "update":
            self.update(arg)
        elif cmd == "autopilot":
            self.autopilot(arg)
        elif cmd == "phone":
            self.phone(arg)
        elif cmd == "memory":
            self.memory(arg)
        elif cmd == "gaps":
            self.gaps(arg)
        elif cmd == "bad":
            self.bad(arg)
        elif cmd == "improve":
            self.improve(arg)
        elif cmd == "picture":
            self.picture(arg)
        elif cmd == "part":
            self.part(arg)
        elif cmd == "startup":
            on = not settings.load().get("open_page_on_start")
            settings.update(open_page_on_start=on)
            self.dim("Frank will open the page in your browser too when it starts." if on else
                     "Frank starts here only. /web opens the page whenever you want it.")
        elif cmd == "web":
            webbrowser.open(self.page)
            self.dim(f"Opened {self.page}")
        elif cmd == "clear":
            self.out.write("\x1b[2J\x1b[H" if self.out.colour else "\n" * 3)
        return True

    def picture(self, arg: str):
        """Draw a picture on this PC, save it in the Pictures folder and open it."""
        if not picture.available():
            return self.dim("Pictures aren't set up on this drive. It takes about 8 GB and an NVIDIA card; README.md says how.")
        source = None
        edit = re.match(r"edit(?:\s+(.*))?$", arg, re.I | re.S)
        if arg.lower() in ("again", "another"):
            if not self.last_picture:
                return self.dim("Nothing to draw again yet. Like: /picture a red truck by a lake")
            size, what, source = self.last_picture
        elif edit:
            size = ""
            source, what = picture.read_edit(edit.group(1) or "")
            if source is None and re.search(r"[\\/].*\.\w{3,4}\b", what):
                return self.say("That picture isn't there. Drop it on this window instead: that types its full name.")
            source = source or self.last_made
            if source is None:
                return self.dim("Which picture? Drop it on this window and press Enter.")
        else:
            size, what = picture.read_request(arg)
        if source and not picture.can_edit():
            return self.dim("Changing a picture needs one more download, about 2.6 GB; README.md says how.")
        if source and not source.is_file():
            return self.say(f"{source.name} isn't there any more.")
        if not what:
            return self.dim("Say what to change, like: /picture edit make the truck blue" if source else
                            "Say what to draw, like: /picture a red truck by a lake at sunrise, photograph")
        doing = "Changing it" if source else "Drawing"
        self.out.line()
        try:
            path = self.with_progress(f"{doing}, about half a minute…", lambda tell, stopped: picture.make(
                what, size, on_step=lambda n, of: tell(f"{doing}, step {n} of {of}…"), stopped=stopped,
                private=self.private, source=source))
        except (picture.Stopped, KeyboardInterrupt):
            return self.dim("Stopped. No picture was kept.")
        except (RuntimeError, OSError) as e:
            return self.say(f"No picture: {e}.", RED)
        self.last_picture, self.last_made = (size, what, source), path
        self.say(str(path))
        if source:
            self.dim("The original is unchanged.")
        self.show_file(path, "/picture again makes another version, /picture edit <change> changes this one.")

    def part(self, arg: str):
        """Design a part with the main model, make the .stl file and show what it really measures."""
        if not parts.available():
            return self.dim("Parts for 3D printing aren't set up on this drive. It takes a 71 MB download; README.md says how.")
        code = change = ""
        if m := re.match(r"change(?:\s+(.*))?$", arg, re.I | re.S):
            if not self.last_part:
                return self.dim("No part to change yet. Like: /part a 60 x 40 x 3 mm plate with a 5 mm hole in each corner")
            (arg, code), change = self.last_part, (m.group(1) or "").strip()
            if not change:
                return self.dim("Say what to change, like: /part change make it 5 mm taller")
        if not arg:
            return self.dim("Say what to make, with measurements, like: /part an L bracket, 50 x 40 mm, 30 mm wide, 4 mm thick")
        thoughts: list[str] = []
        self.out.line()
        try:
            path, code, shape, differs = self.with_progress("Working out the measurements…", lambda tell, stopped: parts.make(
                arg, lambda asked, think: self.design(asked, think, tell, stopped, thoughts),
                code, change, tell, stopped, self.private))
        except (parts.Stopped, KeyboardInterrupt):
            return self.dim("Stopped. No part was kept.")
        except parts.Failed as e:
            self.say(f"No part: {parts.TRIES} designs in a row didn't work. Simpler words or fewer features may help.", RED)
            return self.dim(f"The last problem: {str(e).splitlines()[0][:200]}")
        except OSError as e:
            return self.say(f"No part: {str(e).rstrip('.')}.", RED)
        finally:
            self.last_thoughts = "\n\n".join(t for t in thoughts if t)
        self.last_part = (f"{arg}\n{change}".strip(), code)
        self.say(str(path))
        self.say(f"It measures {shape.words()}.")
        if differs:
            self.say(f"Look at this one closely. {differs}", YELLOW)
        if not shape.closed:
            self.say("Its surface isn't closed, so your slicer may have to repair it.", YELLOW)
        self.dim("Check it in your slicer before printing: the model can misplace a hole that the size doesn't show.")
        self.show_file(path.with_suffix(".png"), "/part change <what> alters it.")

    def design(self, asked: list[dict], think: bool, tell, stopped, thoughts: list[str]) -> str:
        """One question to the main model through Frank's server. Returns its whole reply."""
        body = {"messages": asked, "model": self.model, "think": think and self.think != "off"}
        req = urllib.request.Request(self.base + "/api/part", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        thoughts.append("")
        live = Thoughts(self.out, self.spin)
        try:
            return self._design(req, live, asked, tell, stopped, thoughts)
        finally:
            live.end()

    def live_thoughts(self) -> Thoughts:
        return Thoughts(self.out, self.spin)

    def answer_text(self, text: str):
        """An answer in the usual layout, outside the chat itself."""
        r = Renderer(self.out)
        r.feed(text)
        r.finish()

    def _design(self, req, live: Thoughts, asked: list[dict], tell, stopped, thoughts: list[str]) -> str:
        reply, event = "", ""
        with urllib.request.urlopen(req, timeout=900) as resp:
            for raw in resp:
                if stopped():
                    raise parts.Stopped()
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: "):
                    data = json.loads(line[6:])
                    if event != "think":
                        live.end("Writing…")
                    if event == "token":
                        reply += data
                        if parts.stuck(reply):
                            break
                    elif event == "think":
                        thoughts[-1] += data
                        if len(thoughts[-1]) > parts.THOUGHT:
                            break
                        if self.show_thoughts:
                            live.feed(data)
                            continue
                        tell(f"Thinking ({len(thoughts[-1].split()):,} words so far)…")
                    elif event == "loading":
                        tell(f"Loading {data.get('model')} into memory (this takes a minute)…")
                    elif event == "error":
                        raise OSError(data)
        if not reply and len(thoughts[-1]) > parts.THOUGHT:
            live.end("That took too much thinking. Writing it without…")
            return self.design(asked, False, tell, stopped, thoughts)
        return reply

    def edit_dropped(self, line: str) -> bool:
        """A picture dropped on the window, alone or with what to change after it. False: it's something else."""
        source, what = picture.read_edit(line)
        if source is None or what.endswith("?") and not re.match(r"(can|could|would) you\b", what, re.I):
            return False
        if not what and picture.can_edit():
            try:
                self.out.write(f"  What should change in {source.name}? (Enter: nothing) ")
                what = self.readline().strip()
            except EOFError:
                pass
            if not what:
                self.dim("Nothing changed.")
                return True
        self.picture(f'edit "{source}" {what}')
        return True

    def show_file(self, path: Path, tip: str):
        """Open a finished picture, unless the chat is private."""
        if self.private:
            return self.dim("Deleted when this chat ends. Not opened for you: Windows may remember pictures it opens.")
        self.dim(tip)
        if self.interactive and os.name == "nt":
            try:
                os.startfile(path)
            except OSError:
                pass  # no program for pictures: the path is on screen

    def with_progress(self, text: str, work):
        """Run work(tell, stopped) with the moving line and Esc to stop it."""
        spin, keys = Spinner(self.out), EscWatch(self.interactive)
        spin.hint = keys.hint
        spin.start(text)
        self.spin = spin
        try:
            return work(lambda t: self.out.colour and spin.set(t), keys.pressed)
        finally:
            spin.stop()

    def confirm(self, prompt: str) -> bool:
        try:
            self.out.write("  " + prompt)
            return self.readline().strip().lower() in ("y", "yes")
        except EOFError:
            return False

    def pick_model(self, arg: str):
        try:
            d = self._get("/api/models")
        except (urllib.error.URLError, OSError, ValueError):
            return self.say("Couldn't reach the model server.", RED)
        names = [m for m in d.get("models", []) if "embed" not in m]
        if not names:
            return self.dim("No models installed yet. /web → Setup to download one.")
        current = self.model or d.get("default")
        if not arg:
            self.out.line()
            self.say("Models", BOLD)
            for n, m in enumerate(names, 1):
                mark = self.out.c(ACCENT, "●") if m == current else " "
                deep = self.out.c(DIM, "  (used by /deep)") if m == d.get("deep") else ""
                self.out.line(f"  {self.out.c(DIM, f'{n:>2}')} {mark} {m}{deep}")
            self.out.write("  Number (Enter keeps the current one): ")
            try:
                arg = self.readline().strip()
            except EOFError:
                return
        if not arg:
            return
        pick = names[int(arg) - 1] if arg.isdigit() and 1 <= int(arg) <= len(names) else (arg if arg in names else None)
        if not pick:
            return self.say("No such model.", RED)
        try:
            r = self._post_json("/api/setup", {"action": "set_model", "model": pick})
            if r.get("error"):
                return self.say(r["error"], RED)
        except (urllib.error.URLError, OSError, ValueError) as e:
            return self.say(f"Couldn't switch: {e}", RED)
        self.model = pick
        self.dim(f"Model: {pick}. The first answer loads it, which can take a minute for a big one.")

    def _post_json(self, path: str, body: dict) -> dict:
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read() or b"{}")

    def saved_pages(self, arg: str):
        """The web pages kept for offline use: every page that helped with an answer, and what the nightly look-up added."""
        d = self.api("/api/research")
        pages = d.get("web_saved") or []
        drop = [int(n) for n in re.findall(r"\d+", arg)] if "drop" in arg.lower() else []
        for n in drop:
            if 1 <= n <= len(pages):
                r = self.api("/api/research", {"action": "web_remove", "id": pages[n - 1]["id"]})
                self.dim(r["error"] if r.get("error") else f"Removed: {pages[n - 1]['title'][:80]}")
        if drop:
            return
        if not pages:
            return self.dim("No web pages saved yet. Every page that helps with an answer is kept for offline use.")
        self.out.line()
        for n, p in enumerate(pages[:40], 1):
            self.out.line(f"  {self.out.c(ACCENT, f'[{n}]')} {p['title'][:70]}" + self.out.c(DIM, f"  · {p['site']} · {p['fetched']}"))
        self.dim(f"{d.get('web_count', len(pages))} saved, not reviewed. /sources saved drop <n> removes one.")

    def show_sources(self, arg: str):
        if arg.lower().startswith("saved"):
            return self.saved_pages(arg)
        if not self.last_hits:
            return self.dim("The last answer had no sources.")
        if arg.isdigit() and 1 <= int(arg) <= len(self.last_hits):
            h = self.last_hits[int(arg) - 1]
            self.out.line()
            self.say(f"[{arg}] {h['title']}" + (f" › {h['section']}" if h.get("section") else ""), BOLD)
            self.dim(("Web page, unreviewed: " if h.get("web") else f"Pack: {h['pack']}") +
                     (f" · {h['source']}" if h.get("source") else ""))
            self.out.line()
            r = Renderer(self.out)
            r.feed(h.get("body", ""))
            r.finish()
            link = self.page.rstrip("/") + (h.get("view") or h.get("read") or "")
            self.dim(f"Whole article: {link}")
            return
        self.out.line()
        for n, h in enumerate(self.last_hits, 1):
            where = "web, unreviewed" if h.get("web") else h["pack"]
            self.out.line(f"  {self.out.c(ACCENT, f'[{n}]')} {h['title']}" + self.out.c(DIM, f"  · {where}"))
        self.dim("/sources <n> shows one in full.")

    def remember(self, fact: str):
        if not fact:
            return self.dim("Type the fact after it, like: /remember My well is 40 m deep")
        r = self._post_json("/api/memory", {"action": "add", "content": fact, "provenance": "user_stated"})
        self.dim("Remembered. Frank uses it when it's relevant · /memory to see what it knows" if r.get("ok")
                 else f"Couldn't save it: {r.get('error', 'unknown error')}")

    # -- input --------------------------------------------------------------------------------------
    def readline(self) -> str:
        if self.interactive:
            owl = self.out.owl
            if owl and owl.alive:
                owl.wait_for_typing()
            try:
                return input()
            finally:
                if owl:
                    owl.typed()
        line = self.inp.readline()
        if not line:
            raise EOFError
        if not self.interactive:
            self.out.write(line if line.endswith("\n") else line + "\n")
        return line.rstrip("\r\n")

    def _pending(self) -> bool:
        """More pasted lines waiting? Then they belong to the same message."""
        if not self.interactive:
            return False
        try:
            if os.name == "nt":
                import msvcrt
                time.sleep(0.03)
                return msvcrt.kbhit()
            import select
            return bool(select.select([sys.stdin], [], [], 0.03)[0])
        except Exception:
            return False

    def read_message(self) -> str:
        self.out.write("\n" + self.out.c(ACCENT + ";" + BOLD, "private › " if self.private else "› "))
        first = self.readline()
        if first.strip() == '"""':
            lines = []
            while True:
                self.out.write(self.out.c(DIM, "… "))
                nxt = self.readline()
                if nxt.strip() == '"""':
                    break
                lines.append(nxt)
            return "\n".join(lines).strip()
        lines = [first]
        while self._pending():
            lines.append(self.readline())
        return "\n".join(lines).strip()

    # -- main loop ----------------------------------------------------------------------------------
    def wait_for_model(self, check=None, limit: float = 600):
        """The model loads once, as Frank starts. Wait for it here, so no answer has to."""
        check = check or (lambda: self._get("/api/models"))
        spin, end = Spinner(self.out), time.monotonic() + limit
        spin.start("Loading the model into memory (once per start, about a minute)…")
        problem = ""
        try:
            while time.monotonic() < end:
                d = check()
                if not d.get("loading"):
                    problem = d.get("load_problem") or ""
                    break
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass  # ask anyway: the answer waits for it instead
        except (urllib.error.URLError, OSError, ValueError):
            pass
        finally:
            spin.stop()
        if problem:
            self.say(problem, RED)

    def run(self, info: dict | None = None):
        self.banner(info or {})
        picture.forget_private()  # left behind if the window was closed in the middle of a private chat
        recent = chats.listing(1)
        if recent:
            self.out.line()
            title = recent[0]["title"] if len(recent[0]["title"]) <= 40 else recent[0]["title"][:39] + "…"
            self.dim(f"Last chat: “{title}” · {when(recent[0]['updated'])} · /resume")
        if improve.load()["proposal"]:
            self.dim("Frank worked out how to do something better: /improve shows it and asks you.")
        self.wait_for_model()
        interrupts = 0
        self.job_notices()
        while True:
            try:
                self.job_notices()
                line = self.read_message()
                interrupts = 0
            except EOFError:
                break
            except KeyboardInterrupt:
                interrupts += 1
                if interrupts > 1:
                    break
                self.out.line()
                self.dim("Press Ctrl+C again, or type /quit, to close Frank.")
                continue
            if not line:
                continue
            if self.picking and line.isdigit():
                n = int(line)
                if 1 <= n <= len(self.picking):
                    self.open_chat(self.picking[n - 1]["id"])
                    self.picking = []
                    continue
            self.picking = [] if not line.startswith("/") else self.picking
            if self.edit_dropped(line):
                continue
            files = dropped(line)
            if files:
                self.add_files(files)
                continue
            if line.startswith("/") and not line.startswith("//"):
                if not self.command(line):
                    break
                continue
            if not line.startswith("//") and router.is_library_inventory(line):
                self.packs("")  # answered from Frank's own list at once, no model needed
                self.dim("That's Frank's own list, no model needed. Start with // to ask the model instead.")
                continue
            wanted = None if line.startswith("//") or not picture.available() else picture.asked_for(line)
            if wanted is not None:
                self.out.line()
                if wanted:
                    self.picture(wanted)
                else:
                    self.say("Yes. Type /picture and what you want to see, like: /picture a red truck by a lake")
                self.out.line()
                continue
            part = None if line.startswith("//") or not parts.available() else parts.asked_for(line)
            if part:
                self.part(part)
                continue
            self.ask(line[2:] if line.startswith("//") else line)
        self.out.line()
        private = self.private
        self.end_private(closing=True)
        self.dim("Bye." if private else "Bye. Your chats are saved.")
