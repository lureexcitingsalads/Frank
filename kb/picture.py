"""Pictures from a description, and changes to the user's own (/picture), made on this PC without internet.

Uses stable-diffusion.cpp (one program, no Python packages) and an openly licensed picture model, both in
Program/runtime/pictures. About 10 GB, so Frank never installs them by itself:
    python -m kb.picture --install
The program takes whatever graphics memory is free, so the answer model stays loaded: 30 seconds for a
1024x1024 picture beside it, 28 without it (RTX 2070 8 GB, PROJECT_LOG §77). Changing a picture needs a
second model that looks at the original (§82).
"""

from __future__ import annotations

import hashlib
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from . import settings

SIZES = {"square": (1024, 1024), "wide": (1344, 768), "tall": (768, 1344), "small": (512, 512)}
STEPS = 8  # the model is made for 8
_HF = "https://huggingface.co/"
_SD = "https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1352-400a530/"
# (file, address, SHA-256): exact versions, checked after the download
MODEL, TEXT, VAE = "z_image_turbo-Q4_K.gguf", "Qwen3-4B-Q4_K_M.gguf", "ae.safetensors"
MODELS = [
    (MODEL, _HF + "leejet/Z-Image-Turbo-GGUF/resolve/main/" + MODEL,
     "14b375ab4f226bc5378f68f37e899ef3c2242b8541e61e2bc1aff40976086fbd"),
    (TEXT, _HF + "unsloth/Qwen3-4B-GGUF/resolve/main/" + TEXT,
     "f6f851777709861056efcdad3af01da38b31223a3ba26e61a4f8bf3a2195813a"),
    (VAE, _HF + "Comfy-Org/Z-Image-Turbo/resolve/main/split_files/vae/" + VAE,
     "afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38"),
]
# for changing a picture; it reads the request with the same TEXT model
EDIT_MODEL, EDIT_VAE, EDIT_STEPS = "flux-2-klein-4b-Q4_0.gguf", "flux2-vae.safetensors", 4
EDIT_MODELS = [
    (EDIT_MODEL, _HF + "leejet/FLUX.2-klein-4B-GGUF/resolve/main/" + EDIT_MODEL,
     "d1023499ef3f2f82ff7c50e6778495195c1b6cc34835741778868428111f9ff4"),
    (EDIT_VAE, _HF + "black-forest-labs/FLUX.2-klein-4B/resolve/main/vae/diffusion_pytorch_model.safetensors",
     "ca70d2202afe6415bdbcb8793ba8cd99fd159cfe6192381504d6c4d3036e0f04"),
]
KINDS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic", ".heif", ".avif")
PROGRAM = [
    ("sd-master-400a530-bin-win-cuda12-x64.zip", "5418d1f04722f90dcbe6355371769899b677ada42e02af088ad62c6f86093b54"),
    ("cudart-sd-bin-win-cu12-x64.zip", "fe20366827d357c00797eebb58244dddab7fd9a348d70090c3871004c320f38d"),
]


class Stopped(Exception):
    pass


def home() -> Path:
    return settings.runtime_dir() / "pictures"


def program() -> Path:
    return home() / "bin" / "sd-cli.exe"


def available() -> bool:
    return program().is_file() and all((home() / "models" / name).is_file() for name, _, _ in MODELS)


def can_edit() -> bool:
    return available() and all((home() / "models" / name).is_file() for name, _, _ in EDIT_MODELS)


def folder() -> Path:
    """Where pictures are kept: a folder the user can find, next to Library."""
    return settings.DATA_ROOT / "Pictures"


def read_request(text: str) -> tuple[str, str]:
    """("wide", "a red truck") from "-wide a red truck". The size may stand at either end."""
    m = re.match(r"\s*--?(square|wide|tall|small)\b\s*(.*)", text, re.I | re.S)
    if m:
        return m.group(1).lower(), m.group(2).strip()
    m = re.match(r"(.*\S)\s+--?(square|wide|tall|small)\s*$", text, re.I | re.S)
    return (m.group(2).lower(), m.group(1).strip()) if m else ("square", text.strip())


_ASK = re.compile(r"\s*(?:please\s+)?(?:(?:can|could|would) you\s+(?:please\s+)?)?(?:draw|paint|make|create|generate)\s+(?:me\s+)?"
                  r"(?:an?|another)\s+(?:picture|image|photo|photograph|painting|drawing)\s+(?:of|showing)\s+(.+)", re.I | re.S)
_ABLE = re.compile(r"\s*(?:can|could) you\s+(?:(?:draw|paint)|(?:draw|paint|make|create|generate)\s+(?:me\s+)?(?:an?\s+)?"
                   r"(?:pictures?|images?|photos?|paintings?|drawings?))\s*\??\s*", re.I)


def asked_for(text: str) -> str | None:
    """What to draw, if a plain message asks for a picture ("draw me a picture of a barn"). "" for "can you
    draw pictures?", which the model itself answers wrongly. None for anything else."""
    if _ABLE.fullmatch(text):
        return ""
    m = _ASK.fullmatch(text)
    return m.group(1).strip(" .?!\n") if m else None


def read_edit(text: str) -> tuple[Path | None, str]:
    """(the picture, what to change) from '"C:\\My photos\\a b.jpg" make the truck blue'. None if the text doesn't
    start with a picture on this PC; then all of it is the change."""
    text = text.strip()
    kinds = "|".join(k[1:] for k in KINDS)
    m = re.match(r"(?:\"([^\"]+)\"|'([^']+)')\s*(.*)", text, re.S)
    tries = [(m.group(1) or m.group(2), m.group(3))] if m else \
        [(text[:k.end()], text[k.end():]) for k in re.finditer(rf"\.(?:{kinds})(?=\s|$)", text, re.I)]
    for name, change in tries:
        path = Path(name)
        try:
            if path.suffix.lower() in KINDS and path.is_absolute() and path.is_file():
                return path, change.strip()
        except (OSError, ValueError):
            pass
    return None, text


def private_folder() -> Path:
    """Pictures of a private chat: deleted when it ends, or when Frank next starts."""
    return settings.DATA_DIR / "private pictures"


def _name(prompt: str, private: bool = False) -> Path:
    if private:  # the description isn't written down either
        return private_folder() / f"picture {time.time_ns() // 1_000_000}.png"
    words = " ".join(re.sub(r"[^\w\s'-]", " ", prompt).split()[:8])[:60].strip(" .'-") or "picture"
    base = f"{time.strftime('%Y-%m-%d')} {words}"
    path, n = folder() / f"{base}.png", 2
    while path.exists():
        path, n = folder() / f"{base} ({n}).png", n + 1
    return path


def _command(prompt: str, size: str, seed: int, out: Path) -> list[str]:
    w, h = SIZES[size]
    m = home() / "models"
    return [str(program()), "--diffusion-model", str(m / MODEL), "--llm", str(m / TEXT), "--vae", str(m / VAE),
            "--cfg-scale", "1.0", "--steps", str(STEPS), "-W", str(w), "-H", str(h), "-s", str(seed),
            "--offload-to-cpu", "-o", str(out), "-p", prompt]


def _edit_command(change: str, size: tuple[int, int], seed: int, out: Path, source: Path) -> list[str]:
    m = home() / "models"
    return [str(program()), "--diffusion-model", str(m / EDIT_MODEL), "--llm", str(m / TEXT), "--vae", str(m / EDIT_VAE),
            "--cfg-scale", "1.0", "--steps", str(EDIT_STEPS), "-W", str(size[0]), "-H", str(size[1]), "-s", str(seed),
            "--offload-to-cpu", "-r", str(source), "-o", str(out), "-p", change]


# Windows reads the picture: every kind it can show, also .heic and .webp when their extensions are there. A
# phone stores a picture sideways with a note how to turn it, which the picture program doesn't look at.
# About a million pixels is what the model is made for. The file names come in as environment variables, so
# nothing in a name can run as a command.
_PREPARE = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore
$from = [IO.File]::OpenRead($env:FRANK_FROM)
$d = [Windows.Media.Imaging.BitmapDecoder]::Create($from, 'PreservePixelFormat', 'OnLoad')
$f = $d.Frames[0]; $from.Close()
$turn = 0
if ($d.CodecInfo.FriendlyName -match 'JPEG|TIFF') {
  try { $turn = @{3=180; 6=90; 8=270}[[int]$f.Metadata.GetQuery('System.Photo.Orientation')] } catch { }
}
if (-not $turn) { $turn = 0 }
$w, $h = $f.PixelWidth, $f.PixelHeight
if ($turn % 180) { $w, $h = $h, $w }
$k = [Math]::Sqrt(1048576 / ($w * $h))
$nw, $nh = ($w, $h | ForEach-Object { [Math]::Max(256, 16 * [Math]::Round($_ * $k / 16)) })
$g = New-Object Windows.Media.TransformGroup
$g.Children.Add((New-Object Windows.Media.RotateTransform $turn))
$g.Children.Add((New-Object Windows.Media.ScaleTransform ($nw / $w), ($nh / $h)))
$rgb = New-Object Windows.Media.Imaging.FormatConvertedBitmap $f, ([Windows.Media.PixelFormats]::Bgr24), $null, 0
$t = New-Object Windows.Media.Imaging.TransformedBitmap $rgb, $g
$e = New-Object Windows.Media.Imaging.PngBitmapEncoder
$e.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($t))
$to = [IO.File]::Create($env:FRANK_TO); $e.Save($to); $to.Close()
"SIZE $nw $nh"
"""


def _prepare(source: Path, out: Path) -> tuple[int, int]:
    """A copy of the picture, upright and the right size for the model. The picture itself isn't touched."""
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PREPARE], capture_output=True,
                          env={**os.environ, "FRANK_FROM": str(source), "FRANK_TO": str(out)}, timeout=120,
                          stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    m = re.search(rb"SIZE (\d+) (\d+)", done.stdout)
    if done.returncode or not m:
        raise RuntimeError(f"Windows can't open {source.name}. Save it as .jpg or .png and try that" +
                           (" (or get HEIF Image Extensions, free in the Microsoft Store)"
                            if source.suffix.lower() in (".heic", ".heif") else ""))
    return int(m.group(1)), int(m.group(2))


def forget_private() -> bool:
    """Delete a private chat's pictures. False if one is still there (open in another program)."""
    shutil.rmtree(private_folder(), ignore_errors=True)
    return not private_folder().exists()


def make(prompt: str, size: str = "square", seed: int | None = None, on_step=None, stopped=lambda: False,
         private: bool = False, source: Path | None = None) -> Path:
    """Draw it and return the file; with ``source``, a copy of that picture with ``prompt`` changed in it.
    on_step(done, of) while it draws; stopped() is asked several times a second.
    Raises Stopped, or RuntimeError with a reason."""
    if not (can_edit() if source else available()):
        raise RuntimeError("the picture program isn't on this drive")
    final = _name(prompt, private)
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_name(f"unfinished-{os.getpid()}-{time.time_ns()}.png")
    copy = part.with_name(part.stem + "-original.png")
    seed = random.randrange(2**31) if seed is None else seed
    try:
        command = _edit_command(prompt, _prepare(source, copy), seed, part, copy) if source else \
            _command(prompt, size, seed, part)
        return _run(command, part, final, on_step, stopped)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Windows took too long to open {source.name}") from None
    finally:
        copy.unlink(missing_ok=True)


def _run(command: list[str], part: Path, final: Path, on_step, stopped) -> Path:
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    said = bytearray()

    def listen():
        while chunk := proc.stdout.read1(4096):
            said.extend(chunk)
            steps = re.findall(rb"(\d+)/(\d+) -\s+[\d.]+(?:s/it|it/s)", bytes(said[-400:]))
            if steps and on_step:
                on_step(int(steps[-1][0]), int(steps[-1][1]))
    ear = threading.Thread(target=listen, daemon=True)
    ear.start()
    try:
        while proc.poll() is None:
            if stopped():
                raise Stopped()
            time.sleep(0.1)
        ear.join(5)
        if proc.returncode or not part.is_file():
            raise RuntimeError(_reason(said.decode("utf-8", "replace"), proc.returncode))
        part.replace(final)
        return final
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        ear.join(5)
        proc.stdout.close()
        part.unlink(missing_ok=True)


def _reason(log: str, code: int) -> str:
    if re.search(r"out of memory|failed to allocate|alloc\w* failed", log, re.I):
        return "there isn't enough free memory for it right now. Close a game or browser and try again, or use -small"
    errors = re.findall(r"^\s*\[E\]\s*(.+?)(?:\s+---.*)?$", log, re.M)
    return (errors[-1] if errors else f"the picture program stopped with code {code}")[:200]


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 22):
            h.update(block)
    return h.hexdigest()


def _fetch(url: str, dest: Path, sha: str) -> None:
    if dest.is_file() and _sha(dest) == sha:
        return
    print(f"Downloading {dest.name}...", flush=True)
    part = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as f:
        while block := r.read(1 << 20):
            f.write(block)
    if _sha(part) != sha:
        part.unlink()
        raise SystemExit(f"{dest.name} is not the file it should be, so it was thrown away. Nothing was installed.")
    part.replace(dest)


def install() -> None:
    """Only when the user asks: about 10 GB, for a Windows PC with an NVIDIA card."""
    models, bin_ = home() / "models", home() / "bin"
    models.mkdir(parents=True, exist_ok=True)
    bin_.mkdir(exist_ok=True)
    for name, url, sha in MODELS + EDIT_MODELS:
        _fetch(url, models / name, sha)
    if not program().is_file():
        for name, sha in PROGRAM:
            _fetch(_SD + name, home() / name, sha)
            with zipfile.ZipFile(home() / name) as z:
                z.extractall(bin_)
            (home() / name).unlink()


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        install()
    print("/picture is ready." if can_edit() else "Pictures aren't installed, or not all of it. python -m kb.picture --install")
