"""The drive's folder layout, and the one-time tidy-up from the old one.

New layout (S:\\OLLM is the drive's Frank folder):

    Start Frank.bat          the one thing to click
    Library\\Downloads\\       Kiwix .zim files and Wikipedia dumps
    Library\\My documents\\    your own folders of PDFs/notes (each folder becomes a pack)
    Library\\Packs\\           built .kbpack files
    Saved from the web\\       pages Frank saved (Web search) and research you approved (Research)
    Frank data\\               settings, memory, feedback, quality tests, reports, caches
    models\\                   AI models
    Program\\                  Frank's code (Program\\Frank) and its Python + Ollama (Program\\runtime)

This module imports nothing from Frank that reads paths, so it can run before them. Files are only
ever renamed (same drive: instant). Nothing is deleted; a file that can't be moved stays where it is,
and Frank keeps finding it there.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent

DATA = "Frank data"
LIBRARY = "Library"
SAVED = "Saved from the web"
UPLOADS = "From the chat"

_TO_DATA = ["frank-settings.json", "offlm-settings.json", "frank-memory.sqlite3", "frank-memory.sqlite3-wal",
            "frank-memory.sqlite3-shm", "frank-feedback.jsonl", "frank-tests.json", "frank-improve.json",
            "evals", "ocr-cache", "autopilot"]
_STARTERS = {"mechanical-starter", "programming-starter"}  # shipped with Frank, stay in Program\Frank\packs-src


def is_frank_drive(root: Path) -> bool:
    """Only tidy a drive set up for Frank, never the folder above a developer's checkout."""
    return any((root / p).exists() for p in ("runtime/python", "Program", DATA, "frank-settings.json",
                                             "offlm-settings.json"))


def _shipped_sources() -> set[str]:
    """Folders in packs-src that come with Frank (tracked by git): they stay with the program."""
    try:
        out = subprocess.run(["git", "-C", str(APP_DIR), "ls-files", "packs-src"], capture_output=True,
                             text=True, timeout=10).stdout
        names = {line.split("/")[1] for line in out.splitlines() if line.count("/") >= 2}
        return names or set(_STARTERS)
    except (OSError, subprocess.SubprocessError):
        return set(_STARTERS)


def _move(src: Path, dest: Path, done: list, failed: list) -> None:
    if not src.exists():
        return
    if dest.exists():
        failed.append(f"{src}  (left in place: {dest} already exists)")
        return
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(src, dest)
        done.append(f"{src}  ->  {dest}")
    except OSError as e:
        failed.append(f"{src}  (left in place: {e.strerror or e})")


def _rmdir_if_empty(p: Path) -> None:
    try:
        p.rmdir()
    except OSError:
        pass


def migrate(root: Path, app_dir: Path = APP_DIR) -> dict:
    """Move the old flat layout into the new folders. Safe to run every start: once tidy, it does nothing."""
    done: list[str] = []
    failed: list[str] = []
    data, lib, saved = root / DATA, root / LIBRARY, root / SAVED
    for d in (data, lib / "Downloads", lib / "My documents", lib / "Packs"):
        d.mkdir(parents=True, exist_ok=True)

    for name in _TO_DATA:
        _move(root / name, data / name, done, failed)
    _move(root / "web", saved / "Web search", done, failed)
    _move(root / "research", saved / "Research", done, failed)

    downloads = lib / "Downloads"
    for folder in (root, root / "zims", root / "dumps"):
        if not folder.is_dir():
            continue
        for f in sorted(folder.iterdir()):
            if not f.is_file():
                continue
            low = f.name.lower()
            download = (low.endswith((".zim", ".zim.part", ".zim.partial"))
                        or ("pages-articles" in low and ".xml.bz2" in low))
            if download or folder != root:
                _move(f, downloads / f.name, done, failed)
    for folder in (root / "zims", root / "dumps"):
        _rmdir_if_empty(folder)

    old_packs = app_dir / "packs"
    if old_packs.is_dir():
        for f in sorted(old_packs.iterdir()):
            _move(f, lib / "Packs" / f.name, done, failed)
        _rmdir_if_empty(old_packs)

    src = app_dir / "packs-src"
    if src.is_dir():
        shipped = _shipped_sources()
        for d in sorted(p for p in src.iterdir() if p.is_dir() and p.name not in shipped):
            name = UPLOADS if d.name == "Your documents" else d.name
            _move(d, lib / "My documents" / name, done, failed)

    if done:  # (a file left in place is retried quietly at the next start, without a new note)
        note = data / f"Files moved {time.strftime('%Y-%m-%d %H%M')}.txt"
        note.write_text(
            "Frank tidied this drive into Library, Saved from the web, Frank data and Program.\n"
            "Nothing was deleted. Each line is old place -> new place.\n\n" + "\n".join(done)
            + ("\n\nNot moved (Frank still uses them where they are):\n" + "\n".join(failed) if failed else "")
            + "\n", encoding="utf-8")
    return {"moved": done, "failed": failed}


# -- the launcher in the top folder ---------------------------------------------------------
LAUNCHER_BODY = (
    "if defined FRANK_APP exit /b\r\n"
    "rem Start Frank. Your files: Library, Saved from the web, Frank data. The program is in Program.\r\n"
    'if exist "%~dp0Program\\Frank\\Frank.bat" call "%~dp0Program\\Frank\\Frank.bat" %* & exit /b\r\n'
    'if exist "%~dp0Frank\\Frank.bat" call "%~dp0Frank\\Frank.bat" %* & exit /b\r\n'
    "echo Frank's program folder is missing (Program\\Frank).& pause\r\n"
)
_OLD_LAUNCHER = re.compile(r'^@echo off\r?\ncall "%~dp0[^"\\]+\\(Frank|OffLM)\.bat" %\*\r?\n?$')


def launcher_text(resume_at: int = 0) -> str:
    """The top-folder launcher. Windows keeps reading a .bat file while it runs, by position: if the old
    launcher is running Frank right now, it will carry on reading at ``resume_at`` once Frank closes. The
    padding puts the harmless 'exit if Frank just ran' line exactly there."""
    head = "@echo off\r\n"
    pad = resume_at - len(head) - len("rem \r\n")
    return head + ("rem " + "-" * pad + "\r\n" if pad >= 0 else "") + LAUNCHER_BODY


def update_launcher(root: Path) -> bool:
    """Replace the old one-line top launcher (it only knew the old program folder). A launcher the
    user wrote themselves is left alone."""
    f = root / "Start Frank.bat"
    try:
        old = f.read_bytes().decode("ascii")
    except (OSError, UnicodeDecodeError):
        return False
    if not _OLD_LAUNCHER.match(old):
        return False
    tmp = f.with_suffix(".tmp")
    tmp.write_bytes(launcher_text(len(old)).encode("ascii"))
    os.replace(tmp, f)
    return True


CHAT_NAME = "Chat with a model.bat"
CHAT_MARK = "rem Made by Frank: chat with a model on this drive directly, without Frank."
CHAT_LINES = [
    "@echo off",
    CHAT_MARK,
    "rem Frank rewrites this file when it starts. To keep your own changes, save them under another name.",
    "setlocal enabledelayedexpansion",
    'set "OLL=%~dp0Program\\runtime\\ollama\\ollama.exe"',
    'if not exist "%OLL%" set "OLL=%~dp0runtime\\ollama\\ollama.exe"',
    'if not exist "%OLL%" (echo Can\'t find the drive\'s Ollama. Start Frank once first. & pause & exit /b 1)',
    "rem The drive's own Ollama: its own port and the models on this drive, as Frank uses them",
    'set "OLLAMA_HOST=127.0.0.1:11435"',
    'set "OLLAMA_MODELS=%~dp0models"',
    'set "OLLAMA_CONTEXT_LENGTH=8192"',
    '"%OLL%" list >nul 2>&1 && goto ready',
    "echo Starting the model server...",
    'start "" /b "%OLL%" serve >nul 2>&1',
    'for /l %%i in (1,1,20) do (timeout /t 1 /nobreak >nul & "%OLL%" list >nul 2>&1 && goto ready)',
    "echo The model server didn't start. & pause & exit /b 1",
    ":ready",
    "echo.",
    "echo Models on this drive:",
    "set n=0",
    'for /f "skip=1 tokens=1" %%m in (\'""%OLL%" list"\') do (',
    '  echo %%m| find /i "embed" >nul || (set /a n+=1 & set "m!n!=%%m" & echo   !n!. %%m)',
    ")",
    "if %n%==0 (echo No chat models found. Download one in Frank: Setup. & pause & exit /b 1)",
    "echo.",
    'set "pick=1"',
    'if %n% GTR 1 set /p "pick=Type a number and press Enter: "',
    'set "model=!m%pick%!"',
    'if not defined model (echo That isn\'t one of the numbers. & pause & exit /b 1)',
    "echo.",
    "echo Chatting with !model!",
    "echo The first reply takes a minute or two while it loads. /bye quits, /clear starts over,",
    "echo /set nothink turns its thinking off, /set think back on.",
    "echo.",
    '"%OLL%" run "!model!"',
]


def write_chat_launcher(root: Path) -> bool:
    """Put "Chat with a model.bat" at the top of the drive: plain Ollama with the drive's models,
    no Frank. Rewritten each start unless someone replaced it with their own file."""
    f = root / CHAT_NAME
    text = "\r\n".join(CHAT_LINES) + "\r\n"
    try:
        if f.exists():
            old = f.read_bytes().decode("utf-8", "replace")
            if CHAT_MARK not in old or old == text:
                return False
        f.write_bytes(text.encode("ascii"))
        return True
    except OSError:
        return False


def prepare() -> dict | None:
    """Run by `python -m kb serve` before anything opens a file. Only on a Frank drive started by its
    launcher (which sets KB_DATA_ROOT)."""
    root = os.environ.get("KB_DATA_ROOT")
    if not root or not is_frank_drive(Path(root)):
        return None
    root = Path(root)
    result = migrate(root)
    result["launcher"] = update_launcher(root)
    result["chat"] = write_chat_launcher(root)
    return result
