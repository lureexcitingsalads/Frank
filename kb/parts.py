"""Parts to 3D print from a description (/part), made on this PC without internet.

The main model writes the design as OpenSCAD code, OpenSCAD (Program/runtime/openscad) turns it into a .stl
file for the slicer, and what came out is measured, so the size on screen is the real one and not the
model's word. A design that doesn't work goes back to the model with OpenSCAD's own message.
OpenSCAD is 71 MB, and Frank never installs it by itself:
    python -m kb.parts --install
"""

from __future__ import annotations

import ast
import math
import operator
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import settings

URL = "https://files.openscad.org/snapshots/OpenSCAD-2026.12.31-x86-64.zip"
SHA = "8ff0021d5c33eafd8ef1dd82fe8b3a8a0f4a540bccfb9f792720bf1cd7e1e87d"
TRIES = 4
THINKS = 3  # the try that thinks: a quick correction takes 5 seconds and mostly does it
THOUGHT = 9000  # letters of thinking about one question; past that it goes round in circles, so it answers without
ENDS = (".scad", ".stl", ".png")
SECONDS = 180  # for OpenSCAD to work out one design

SYSTEM = """You design parts for 3D printing and write them as OpenSCAD code.
Reply with one ```openscad code block holding the complete design, and nothing else. Keep comments short, and don't weigh things up in them: where the request can be read two ways, take the usual one.
- Millimetres. 1 inch = 25.4 mm.
- Every measurement the user gives is exact. "80 x 40 x 3" is the finished outside size, whatever is rounded or cut away. "A 4 mm hole" is 4 mm wide; only a hole for a named screw ("M4") gets room.
- Put the measurements in named variables at the top.
- Choose sensible values for what the user left out: walls 2 to 3 mm; holes for a named screw (M3 3.4, M4 4.5, M5 5.5); 0.3 mm of room around anything that slides or fits in.
- Build everything upward from z = 0, where the part rests, turned so that it needs as little support as possible. Never use center = true: it moves a shape down by half its height. cube() has its corner at 0,0,0, so positions on it run from 0 to its length, never negative.
- difference() { } keeps its first shape and cuts away every other one. So everything that stays goes first, together in one union() { } when it is more than one shape, and after it come only holes and hollows.
- A hole right through starts at z = -1 and is 2 mm longer than the material. A hollow with a floor starts exactly at the floor's thickness and ends 1 mm above the top. Hollows open upward: a cap or cover is made upside down, its closed side on z = 0 as the floor.
- A hexagon is a cylinder with $fn = 6, written on that cylinder. Its diameter is the width across the flats / cos(30).
- Something round that narrows is cylinder(d1 = bottom, d2 = top, h = height).
- The solid pieces of one part overlap by at least 0.1 mm, so they come out as one piece. Separate parts, such as a box and its lid, lie next to each other with 10 mm between them.
- minkowski() and offset() make a shape bigger: allow for that. Don't use import, include, use or surface.

Example 1. "A block 60 x 40 x 20 with a 15 mm deep hollow, 3 mm walls, and in the middle of the floor an M4 hole with room for the nut (7 mm across the flats, 2 mm deep) from below":
```openscad
$fn = 64;
length = 60; width = 40; height = 20;
wall = 3; hollow = 15;
screw = 4.5; nut = 7; nut_depth = 2;
floor_z = height - hollow;
difference() {
    cube([length, width, height]);
    translate([wall, wall, floor_z]) cube([length - 2*wall, width - 2*wall, hollow + 1]);
    translate([length/2, width/2, -1]) cylinder(d = screw, h = floor_z + 2);
    translate([length/2, width/2, -1]) cylinder(d = nut / cos(30), h = nut_depth + 1, $fn = 6);
}
```
Example 2. "A 50 x 30 x 4 mm foot with a round post on the middle, 12 mm thick and 20 mm high above the foot, and a 5 mm hole down through both":
```openscad
$fn = 64;
length = 50; width = 30; foot = 4;
post = 12; post_height = 20; hole = 5;
difference() {
    union() {
        cube([length, width, foot]);
        translate([length/2, width/2, 0]) cylinder(d = post, h = foot + post_height);
    }
    translate([length/2, width/2, -1]) cylinder(d = hole, h = foot + post_height + 2);
}
```"""


class Stopped(Exception):
    pass


class Failed(Exception):
    """OpenSCAD could not make this design; the message says why."""


@dataclass
class Shape:
    size: tuple[float, float, float]
    volume: float  # cubic millimetres
    pieces: int
    closed: bool
    holes: int = 0  # openings that go right through, as a ring has one

    def words(self) -> str:
        x, y, z = (f"{v:.2f}".rstrip("0").rstrip(".") for v in self.size)
        return f"{x} × {y} × {z} mm" + (f", {self.pieces} separate pieces" if self.pieces > 1 else "")


def program() -> Path:
    return settings.runtime_dir() / "openscad" / "openscad.com"


def available() -> bool:
    return program().is_file()


def folder() -> Path:
    return settings.DATA_ROOT / "Parts"


_ASK = re.compile(r"\s*(?:please\s+)?(?:(?:can|could|would) you\s+(?:please\s+)?)?(?:design|make|create|model|generate)\s+(?:me\s+)?"
                  r"(?:an?\s+)?3-?d[ -](?:model|part|print|printed|printable|printable model|printable part)\s+"
                  r"((?:of|for)\s+)?(.+)", re.I | re.S)


def asked_for(text: str) -> str | None:
    """What to make, if a plain message asks for it ("design a 3D printed bracket for a 20 mm pipe")."""
    m = _ASK.fullmatch(text)
    return m.group(2).strip(" .?!\n") if m else None


NUMBERS = """Someone wants a part for 3D printing. Don't design it. Work out from the request what the finished part measures, and reply with these four lines only:
size: length x width x height over everything, in mm
pieces: how many separate pieces (a box with a loose lid has 2)
holes: how many openings go right through (a tube or ring has 1; a hollow with a floor has 0)
volume: the sum that gives the material left in all pieces, in cubic mm, not worked out, with only numbers, pi, sqrt( ), + - * / ^ and brackets. A tube 30 mm long, 20 mm outside and 16 mm inside: pi/4*(20^2 - 16^2)*30
Write ? for a number that the request leaves open. 1 inch = 25.4 mm. A hexagon 10 mm across the flats and 4 mm thick has size 11.547 x 10 x 4: only across the corners it is 1.1547 times as wide. Its area is 0.866 times the width across the flats squared. A hole for a named screw is wider than its name: M3 3.4, M4 4.5, M5 5.5."""

CHECK = """Your code was run and the finished part was measured. {difference}
That is what your code really makes, not an estimate, so go through it line by line: which line makes something that wasn't asked for, or leaves something out?
Say it in one sentence and give the complete corrected code in one ```openscad block."""
MAY_KEEP = "\nOnly if every line makes what was asked for, reply with one word: KEEP"


def decimals(text: str) -> str:
    """1/4 as 0.25 and 1 1/2 as 1.5: the model read "2 x 1 x 1/4 inch" as 1 inch thick. Not in 1/4-20, a thread."""
    return re.sub(r"(?<![\d./])(?:(\d+)[ -])?(\d+)/(2|4|8|16|32|64)(?![\d/]|-\d)",
                  lambda m: f"{int(m.group(1) or 0) + int(m.group(2)) / int(m.group(3)):g}", text)


_SUMS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}


def work_out(text: str) -> float | None:
    """The result of a sum the model wrote, such as pi/4*(20^2 - 16^2)*30; None if it is anything but a sum."""
    def value(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id == "pi":
            return math.pi
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -value(n.operand)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "sqrt" and len(n.args) == 1:
            return math.sqrt(value(n.args[0]))
        if isinstance(n, ast.BinOp) and type(n.op) in _SUMS:
            a, b = value(n.left), value(n.right)
            if isinstance(n.op, ast.Pow) and abs(b) > 4:
                raise ValueError(text)
            return _SUMS[type(n.op)](a, b)
        raise ValueError(text)
    text = re.sub(r"\s*(mm|cubic).*", "", text.split("=")[0].strip(" `*"))
    for a, b in (("^", "**"), ("×", "*"), ("·", "*"), ("−", "-"), ("π", "pi"), ("²", "**2"), ("³", "**3")):
        text = text.replace(a, b)
    try:
        out = value(ast.parse(text.strip(), mode="eval").body) if len(text) < 600 else 0
        return out if isinstance(out, float) and 0 < out < 1e9 else None
    except (ValueError, SyntaxError, ArithmeticError, RecursionError):
        return None


def read_numbers(reply: str) -> dict:
    """{"size": [3.0, 40.0, 80.0], "pieces": 1, "holes": 4, "volume": 9409.0}, without what the request leaves open."""
    found = {}
    if m := re.search(r"size\W+([^\n]+)", reply, re.I):
        sizes = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", m.group(1))]
        if len(sizes) == 3 and "?" not in m.group(1):
            found["size"] = sorted(sizes)
    for what in ("pieces", "holes"):
        if m := re.search(what + r"\W+(\d+)", reply, re.I):
            found[what] = int(m.group(1))
    if (m := re.search(r"volume[ \t*:]+([^\n]+)", reply, re.I)) and (volume := work_out(m.group(1))):
        # More than the size can hold: the sum is wrong, not the design.
        if "size" not in found or found.get("pieces", 1) > 1 or volume <= math.prod(found["size"]) * 1.01:
            found["volume"] = volume
    return found


def difference(wanted: dict, shape: Shape) -> str:
    """What came out differently from what the request says; "" if nothing did."""
    out = []
    size = Shape(shape.size, 0, 1, True).words()
    alone = shape.pieces == 1 and wanted.get("pieces", 1) == 1  # how several lie side by side is the design's choice
    if alone and "size" in wanted and any(abs(a - b) > 0.15 for a, b in zip(wanted["size"], sorted(shape.size))):
        out.append(f"It measures {size}, but the request adds up to " +
                   " × ".join(f"{v:.2f}".rstrip("0").rstrip(".") for v in wanted["size"]) + " mm in some order.")
    if wanted.get("pieces", shape.pieces) != shape.pieces:
        out.append(f"It came out as {shape.pieces} separate piece{'s' * (shape.pieces != 1)} instead of {wanted['pieces']}.")
    if shape.closed and wanted.get("holes", shape.holes) != shape.holes:
        out.append(f"It has {shape.holes} hole{'s' * (shape.holes != 1)} that go{'es' * (shape.holes == 1)} right through "
                   f"instead of {wanted['holes']}.")
    if shape.closed and "volume" in wanted and abs(shape.volume / wanted["volume"] - 1) > 0.01:
        out.append(f"It has {shape.volume / 1000:.2f} cm³ of material, but the request adds up to {wanted['volume'] / 1000:.2f} cm³.")
    return " ".join(out)


def messages(want: str, code: str = "", change: str = "", problem: str = "", differs: str = "") -> list[dict]:
    """What the model is asked. ``code`` with ``change``: alter a design; with ``problem``: repair it; with
    ``differs``: look again, since it doesn't measure what the request says."""
    out = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": want}]
    if code:
        out.append({"role": "assistant", "content": f"```openscad\n{code}\n```"})
        out.append({"role": "user", "content": (
            CHECK.format(difference=differs) if differs else
            f"Change this in the design, and leave everything else as it is: {change}\nGive the complete code." if change else
            f"OpenSCAD could not make that design. It said:\n{problem}\nCorrect it. Give the complete code.")})
    return out


def read_code(reply: str, bare: bool = True) -> str:
    """The code in the model's reply; the last block when there are several (it corrects itself). ``bare``: a
    reply without a block may be code too."""
    blocks = re.findall(r"```[a-zA-Z]*[ \t]*\r?\n(.*?)(?:```|\Z)", reply, re.S)
    return (blocks[-1] if blocks else reply if bare and ";" in reply else "").strip()


def stuck(reply: str) -> bool:
    """The model is repeating itself, or writing far more than any design needs: no use waiting for the end."""
    tail = reply[-120:]
    return len(reply) > 12000 or len(reply) > 1500 and reply.count(tail, -3000) > 4


def unsure(code: str) -> bool:
    """It argued with itself in the comments instead of designing ("sides at y=30? No, ..."): think first."""
    said = sum(len(c) for c in re.findall(r"//[^\n]*|/\*.*?\*/", code, re.S))
    return said > 700 and said > len(code) / 2


def measure(stl: Path) -> Shape:
    """Size, volume, separate pieces and whether the surface is closed, from a binary .stl file."""
    data = stl.read_bytes()
    n = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else 0
    if not n or len(data) < 84 + 50 * n:
        raise Failed("The design is empty: nothing is left to print.")
    low, high, volume = [1e30] * 3, [-1e30] * 3, 0.0
    ids: dict[tuple, int] = {}
    parent: list[int] = []
    edges: dict[tuple, int] = {}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for t in range(n):
        v = struct.unpack_from("<9f", data, 84 + 50 * t + 12)
        a, b, c = v[:3], v[3:6], v[6:]
        corner = []
        for p in (a, b, c):
            for k in range(3):
                low[k], high[k] = min(low[k], p[k]), max(high[k], p[k])
            i = ids.setdefault(p, len(ids))
            if i == len(parent):
                parent.append(i)
            corner.append(i)
        volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                   + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
        for i, j in ((0, 1), (1, 2), (2, 0)):
            i, j = corner[i], corner[j]
            parent[root(i)] = root(j)
            edges[(i, j)] = edges.get((i, j), 0) + 1
    closed = all(edges.get((j, i), 0) == count for (i, j), count in edges.items())
    pieces = len({root(i) for i in range(len(parent))})
    holes = pieces - (len(ids) - len(edges) // 2 + n) // 2 if closed else 0  # Euler's formula
    return Shape(tuple(h - lo for lo, h in zip(low, high)), abs(volume), pieces, closed, max(holes, 0))


def _openscad(args: list[str], stopped=lambda: False) -> tuple[int, str]:
    proc = subprocess.Popen([str(program()), "--backend", "Manifold", *args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    end = time.monotonic() + SECONDS
    try:
        while True:
            try:
                said = proc.communicate(timeout=0.1)[0]
                return proc.returncode, said.decode("utf-8", "replace")
            except subprocess.TimeoutExpired:
                if stopped():
                    raise Stopped() from None
                if time.monotonic() > end:
                    raise Failed(f"It took longer than {SECONDS} seconds. Make the design simpler.") from None
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


def build(code: str, stem: Path, stopped=lambda: False) -> Shape:
    """Write ``stem``.scad and make ``stem``.stl and a picture of it, ``stem``.png. Raises Failed or Stopped."""
    scad, stl, png = (stem.with_name(stem.name + end) for end in ENDS)
    scad.write_text(code + "\n", encoding="utf-8")
    status, said = _openscad(["--export-format", "binstl", "-o", str(stl), str(scad)], stopped)
    # A misspelled name is only a warning to OpenSCAD: it leaves that piece out and carries on.
    wrong = [s.strip().replace(str(scad), "the design") for s in said.splitlines()
             if re.match(r"\s*(ERROR|WARNING|Current top level object is)", s)]
    if status or wrong or not stl.is_file():
        raise Failed("\n".join(wrong[:8]) or said.strip()[-400:] or f"OpenSCAD stopped with code {status}.")
    shape = measure(stl)
    _openscad(["--render", "--imgsize", "1000,800", "--viewall", "--autocenter", "-o", str(png), str(scad)], stopped)
    return shape


def _stem(want: str, private: bool) -> Path:
    from . import picture  # a private chat has one folder that is deleted when it ends
    if private:
        return picture.private_folder() / f"part {time.time_ns() // 1_000_000}"
    words = " ".join(re.sub(r"[^\w\s'-]", " ", want).split()[:8])[:60].strip(" .'-") or "part"
    base, n = f"{time.strftime('%Y-%m-%d')} {words}", 1
    while True:
        stem = folder() / (base if n == 1 else f"{base} ({n})")
        if not any(stem.with_name(stem.name + end).exists() for end in ENDS):
            return stem
        n += 1


def make(want: str, write, code: str = "", change: str = "", tell=lambda text: None, stopped=lambda: False,
         private: bool = False) -> tuple[Path, str, Shape, str]:
    """Design it and return (the .stl file, the code, its measurements, what doesn't agree with the request).
    ``write(messages, think)`` asks the model. Thinking pays off for the numbers and for a design that came out wrong;
    for the first design it takes a minute or more and seldom changes anything. The numbers to expect are worked
    out first, without the design, and compared here: asked whether its own design is right, the model says yes to wrong ones too (§83).
    Raises Stopped, or Failed with the last reason when every try went wrong."""
    final = _stem(change or want, private)
    final.parent.mkdir(parents=True, exist_ok=True)
    trial = final.with_name(f"unfinished-{time.time_ns()}")
    want, change = decimals(want), decimals(change)
    ask, why, asked, good = messages(want, code, change), "", f"{want}\n{change}".strip(), None
    try:
        numbers = [{"role": "system", "content": NUMBERS},
                   {"role": "user", "content": f"{want}\nChanged afterwards: {change}" if change else want}]
        wanted = read_numbers(write(numbers, True))
        doubt = False
        for n in range(1, TRIES + 1):
            if stopped():
                raise Stopped()
            if n == THINKS and good:
                # The sum can be wrong instead of the part: work it out once more, again without the design.
                tell("Checking the numbers again…")
                wanted = read_numbers(write(numbers, True)) or wanted
                good = (*good[:2], difference(wanted, good[1]))
                if not good[2]:
                    break
                ask = messages(asked, good[0], differs=good[2] + MAY_KEEP)
            tell("Designing…" if n == 1 else f"Correcting the design, try {n} of {TRIES}…")
            think, doubt = doubt or n == THINKS, False
            new = read_code(write(ask, think), bare=not good)
            if stopped():
                raise Stopped()
            if not new:
                if good and think:
                    break  # it stands by the design
                why = why or "The model didn't write a design."
                continue
            if n == 1 and unsure(new):
                doubt = True  # asked again, thinking this time
                continue
            tell("Making the part…")
            try:
                shape = build(new, trial, stopped)
            except Failed as e:
                if not good:
                    why = str(e)
                    ask = messages(asked, new, problem=why)
                continue
            differs = difference(wanted, shape)
            if good and differs.count("It ") > good[2].count("It "):
                continue  # worse than what there is
            good = new, shape, differs
            _keep(trial, final)
            if not differs:
                break
            ask = messages(asked, new, differs=differs)
        if not good:
            raise Failed(why)
        return final.with_name(final.name + ".stl"), *good
    except Stopped:
        for end in ENDS:
            final.with_name(final.name + end).unlink(missing_ok=True)
        raise
    finally:
        for end in ENDS:
            trial.with_name(trial.name + end).unlink(missing_ok=True)


def _keep(trial: Path, final: Path) -> None:
    for end in ENDS:
        f = trial.with_name(trial.name + end)
        if f.is_file():
            f.replace(final.with_name(final.name + end))


def install() -> None:
    """Only when the user asks: 71 MB, 230 MB unpacked, for Windows."""
    from .picture import _fetch
    home = program().parent
    home.parent.mkdir(parents=True, exist_ok=True)
    zipped, new = home.with_name("openscad.zip"), home.with_name("openscad.new")
    _fetch(URL, zipped, SHA)
    shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(zipped) as z:
        z.extractall(new)
    shutil.rmtree(home, ignore_errors=True)
    next(new.iterdir()).replace(home)
    new.rmdir()
    zipped.unlink()


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"] and not available():
        install()
    print("/part is ready." if available() else "OpenSCAD isn't installed. python -m kb.parts --install")
