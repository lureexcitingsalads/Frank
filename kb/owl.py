"""Frank's owl in the terminal. He stands above every answer, and blinks and turns his head where he stands
for as long as he is on the screen.

Only one owl is alive at a time. To redraw him, the cursor goes up to him and back in a single write, so it is
known how far up he is: ``Out.write`` passes everything that is printed to ``wrote``. When that can't be known for
sure (a line ran past the edge, the window changed size, he scrolled off, his face isn't where it should be), he
stands still from then on. At the
prompt he only moves until something is typed, because typed text can move the screen without Frank knowing.

While the thinking streams in he walks along underneath it (``Walking``), so a long thought doesn't push him off."""
from __future__ import annotations

import os
import random
import re
import shutil
import threading
import time
import unicodedata

FRONT = ("   ,_,", "  (O,O)", "  (   )", '  -"-"-')
BLINK = ("   ,_,", "  (-,-)", "  (   )", '  -"-"-')
LEFT = ("  ,_,", "  (O,o)", "  (   )", '  -"-"-')
RIGHT = ("    ,_,", "  (o,O)", "  (   )", '  -"-"-')
# What he does between standing still: (how he looks, for how long)
MOVES = [[(BLINK, .15)], [(BLINK, .15)], [(BLINK, .15), (FRONT, .2), (BLINK, .15)],
         [(LEFT, 1.1)], [(RIGHT, 1.1)], [(LEFT, .7), (FRONT, .2), (RIGHT, .7)]]
WIDTH = 8
_CODES = re.compile(r"\x1b(?:\[[0-9;?]*[A-Za-z]|\][^\x07]*\x07|[78])")


def size() -> tuple[int, int]:
    s = shutil.get_terminal_size((100, 30))
    return s.columns, s.lines


def cursor(read: tuple[int, int] | None = None):
    """Where the cursor is, in a Windows console. ``read`` (rows up, letters): what is written there, from the edge."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes as w

        class Info(ctypes.Structure):
            _fields_ = [("size", w._COORD), ("cursor", w._COORD), ("attributes", w.WORD),
                        ("window", w.SMALL_RECT), ("largest", w._COORD)]
        k, info = ctypes.windll.kernel32, Info()
        k.GetStdHandle.restype = w.HANDLE
        if not k.GetConsoleScreenBufferInfo(w.HANDLE(k.GetStdHandle(-11)), ctypes.byref(info)):
            return None
        if read:
            row, text, got = info.cursor.Y - read[0], ctypes.create_unicode_buffer(read[1] + 1), w.DWORD()
            if row < 0:
                return ""
            k.ReadConsoleOutputCharacterW(w.HANDLE(k.GetStdHandle(-11)), text, read[1], w._COORD(0, row), ctypes.byref(got))
            return text.value
        return info.cursor.X, info.cursor.Y
    except Exception:
        return None


def after(text: str, col: int) -> int:
    """The cursor's column after printing ``text`` from ``col``."""
    for ch in _CODES.sub("", text):
        if ch in "\n\r":
            col = 0
        elif ch == "\t":
            col += 8 - col % 8
        elif not unicodedata.combining(ch) and ch not in "\u200d\ufe0f":
            col += 2 if unicodedata.east_asian_width(ch) in "WF" else 1
    return col


def turns(pause) -> list[tuple]:
    return [(FRONT, pause), *random.choice(MOVES), (FRONT, 0)]


class Owl:
    def __init__(self, out, style: str):
        self.out, self.style = out, style
        self.alive, self.up, self.col = False, 0, 0
        self.size, self.looks, self.at = (0, 0), FRONT, None

    def stand(self, side=()):
        """Print him here, with ``side`` next to him. The owl before this one stands still from now on."""
        with self.out.lock:
            if self.out.owl:
                self.out.owl.still()
            texts = list(side) + [""] * 4
            for art, text in zip(FRONT, texts):
                self.out.line(self.out.c(self.style, f"{art:<10}") + text if text else self.out.c(self.style, art))
            if not self.out.colour:
                return
            self.out.owl, self.alive, self.up, self.col, self.size = self, True, len(FRONT), 0, size()
        threading.Thread(target=self._live, daemon=True).start()

    def still(self):
        with self.out.lock:
            if self.alive and self.looks != FRONT:
                self.draw(FRONT)
            self.alive = False

    def wrote(self, text: str):
        """Something was printed below him."""
        if "\x1b[2J" in text:
            self.alive = False
            return
        for i, line in enumerate(text.split("\n")):
            if i:
                self.up, self.col = self.up + 1, 0
            self.col = after(line, self.col)
            if self.col > self.size[0]:
                self.alive = False
                return

    def leave(self):
        """Take him away again, when nothing was printed below him yet."""
        with self.out.lock:
            if self.up == len(FRONT) and self.col == 0 and self.draw(FRONT):
                self.out.raw(f"\x1b[{self.up}A\x1b[J")
            self.still()

    def on_screen(self) -> bool:
        return self.alive and self.size == size() and self.up < self.size[1]

    def typing(self) -> bool:
        return self.at is not None and cursor() != self.at

    def draw(self, looks) -> bool:
        with self.out.lock:
            there = cursor((self.up - 1, WIDTH)) if self.on_screen() else ""
            if there is not None and there.rstrip() != self.looks[1]:  # he isn't where he should be: don't touch anything
                self.alive = False
                return False
            if self.typing():  # one last time, so he doesn't stay behind with his eyes closed
                self.alive, looks = False, FRONT
            rows = "\x1b[1B".join("\r" + self.out.c(self.style, f"{row:<{WIDTH}}") for row in looks)
            self.out.raw(f"\x1b7\x1b[{self.up}A{rows}\x1b8")
            self.looks = looks
            return self.alive

    def wait_for_typing(self):
        """Frank is at the prompt. Without a way to see that typing started, the owl stands still."""
        with self.out.lock:
            self.at = cursor()
            if self.at is None:
                self.still()

    def typed(self):
        """Enter was pressed: how far the screen moved is unknown."""
        with self.out.lock:
            self.alive = False

    def _live(self):
        while self.alive:
            pause = random.uniform(2.5, 6) if self.at else random.uniform(.8, 2.2)
            for looks, seconds in turns(pause):
                if looks != self.looks and not self.draw(looks):
                    return
                time.sleep(seconds)


class Walking:
    """The owl right under text that is still being printed, with ``says()`` next to him. Each piece of text wipes
    him, and he is drawn again below it."""

    def __init__(self, out, style: str, dim: str, says):
        self.out, self.style, self.dim, self.says = out, style, dim, says
        self.on, self.col, self.looks, self.said = False, 0, FRONT, ""

    def start(self):
        if not self.out.colour or size()[1] < 12:
            return
        with self.out.lock:
            self.on, self.col, self.out.walking = True, 0, self
            self.wrote("")
        threading.Thread(target=self._live, daemon=True).start()

    def stop(self):
        with self.out.lock:
            if self.on:
                self.on, self.out.walking = False, None
                self.out.raw("\x1b[J")

    def wrote(self, text: str):
        """Print ``text`` and put him back under it."""
        self.col = after(text.rsplit("\n", 1)[-1], 0 if "\n" in text else self.col)
        wipe = "\x1b[J"
        if any(ch >= "\u2190" for ch in text):  # consoles don't agree on how wide these are: look where it ended up
            self.out.raw(wipe + text)
            at = cursor()
            self.col, wipe, text = at[0] if at else self.col, "", ""
        columns = size()[0]
        if self.col >= columns:  # past the edge: wait for the next line, where it is known again
            self.out.raw(wipe + text)
            return
        self.said = self.says()
        rows = [self.out.c(self.style, f"{row:<10}") for row in self.looks]
        rows[1] += self.out.c(self.dim, self.said[:max(0, columns - 12)])
        self.out.raw(f"{wipe}{text}\n\n" + "\n".join(rows) + f"\x1b[{len(rows) + 1}A\x1b[{self.col + 1}G")

    def _live(self):
        while self.on:
            for looks, seconds in turns(random.uniform(.8, 2.2)):
                until = time.monotonic() + seconds
                self.looks, new = looks, True
                while new or time.monotonic() < until:
                    with self.out.lock:
                        if not self.on:
                            return
                        if (new or self.says() != self.said) and self.col < size()[0]:
                            self.wrote("")
                    new = False
                    time.sleep(min(.15, max(.01, until - time.monotonic())))
