"""Pictures from a description (/picture), drawn on this PC without internet.

Uses stable-diffusion.cpp (one program, no Python packages) and an openly licensed picture model, both in
Program/runtime/pictures. About 8 GB, so Frank never installs them by itself:
    python -m kb.picture --install
The program takes whatever graphics memory is free, so the answer model stays loaded: 30 seconds for a
1024x1024 picture beside it, 28 without it (RTX 2070 8 GB, PROJECT_LOG §77).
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


def forget_private() -> bool:
    """Delete a private chat's pictures. False if one is still there (open in another program)."""
    shutil.rmtree(private_folder(), ignore_errors=True)
    return not private_folder().exists()


def make(prompt: str, size: str = "square", seed: int | None = None, on_step=None, stopped=lambda: False,
         private: bool = False) -> Path:
    """Draw it and return the file. on_step(done, of) while it draws; stopped() is asked several times a second.
    Raises Stopped, or RuntimeError with a reason."""
    if not available():
        raise RuntimeError("the picture program isn't on this drive")
    final = _name(prompt, private)
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_name(f"unfinished-{os.getpid()}-{time.time_ns()}.png")
    proc = subprocess.Popen(_command(prompt, size, random.randrange(2**31) if seed is None else seed, part),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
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
    """Only when the user asks: about 8 GB, for a Windows PC with an NVIDIA card."""
    models, bin_ = home() / "models", home() / "bin"
    models.mkdir(parents=True, exist_ok=True)
    bin_.mkdir(exist_ok=True)
    for name, url, sha in MODELS:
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
    print("/picture is ready." if available() else "Pictures aren't installed. python -m kb.picture --install")
