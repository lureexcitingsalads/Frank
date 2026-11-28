"""Check for and install new versions of OffLM, safely.

- With Git (the folder is a clone and git is installed): fetch, show what's
  new, fast-forward (or reset to GitHub's version if local files only differ
  in line endings and the like).
- Without Git (e.g. a USB copy on a new PC): download GitHub's ZIP of the
  main branch and copy the code files over. This needs the repository to
  be public.

Before switching, the new code must pass ``python -m kb selftest``; if it
doesn't, the old version is put back. Packs, models, downloads and settings
are never touched. The previous version is kept so "Undo update" works.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from . import settings

APP_DIR = Path(__file__).resolve().parent.parent
REPO = os.environ.get("OFFLM_REPO", "lureexcitingsalads/OffLM")
BRANCH = "main"
VERSION_FILE = APP_DIR / ".offlm-version"
BACKUPS = settings.DATA_ROOT / "runtime" / "backups"
# Never copied from an update, never backed up: user data lives here.
KEEP = {"packs", ".git", "__pycache__", ".offlm-version"}

_opener = urllib.request.build_opener()  # updates go to the internet: honour system proxies


def _git(*args, timeout=120) -> subprocess.CompletedProcess:
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    return subprocess.run(["git", "-C", str(APP_DIR), *args], capture_output=True, text=True,
                           timeout=timeout, **kw)


def uses_git() -> bool:
    if not (APP_DIR / ".git").exists():
        return False
    try:
        return _git("rev-parse", "HEAD", timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def current_version() -> dict:
    if uses_git():
        r = _git("log", "-1", "--format=%h|%cs|%s")
        if r.returncode == 0 and r.stdout.strip():
            sha, date, subject = r.stdout.strip().split("|", 2)
            return {"sha": sha, "date": date, "subject": subject, "method": "git"}
    try:
        data = json.loads(VERSION_FILE.read_text())
        return {**data, "method": "download"}
    except (OSError, ValueError):
        return {"sha": "unknown", "date": "", "subject": "", "method": "download"}


def check() -> dict:
    """What's new on GitHub? {"available": bool, "changes": [..], "error": str}"""
    try:
        if uses_git():
            r = _git("fetch", "origin", BRANCH)
            if r.returncode != 0:
                return {"available": False, "changes": [], "error": "Couldn't reach GitHub: " + r.stderr.strip()[-300:]}
            r = _git("log", f"HEAD..origin/{BRANCH}", "--format=%h|%cs|%s")
            changes = [dict(zip(("sha", "date", "subject"), l.split("|", 2))) for l in r.stdout.splitlines() if l]
            return {"available": bool(changes), "changes": changes, "error": ""}
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/commits?sha={BRANCH}&per_page=30",
                                     headers={"Accept": "application/vnd.github+json", "User-Agent": "OffLM-updater"})
        with _opener.open(req, timeout=20) as r:
            commits = json.load(r)
        have = current_version()["sha"]
        changes = []
        for c in commits:
            if have != "unknown" and c["sha"].startswith(have):
                break
            changes.append({"sha": c["sha"][:7], "date": c["commit"]["committer"]["date"][:10],
                            "subject": c["commit"]["message"].splitlines()[0]})
        return {"available": bool(changes), "changes": changes, "error": ""}
    except Exception as e:  # offline, private repo, rate limit...
        msg = str(e)
        if "404" in msg:
            msg = "GitHub said 'not found'. Without Git, updating needs the OffLM repository to be public."
        return {"available": False, "changes": [], "error": f"Couldn't check for updates: {msg}"}


def selftest(python: str = sys.executable) -> tuple[bool, str]:
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        r = subprocess.run([python, "-m", "kb", "selftest"], cwd=APP_DIR, capture_output=True,
                           text=True, timeout=180, **kw)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout + r.stderr).strip()[-1500:]


def _code_files(root: Path):
    for p in root.rglob("*"):
        rel = p.relative_to(root)
        if p.is_file() and not (set(rel.parts) & KEEP) and not p.name.endswith((".pyc", ".kbpack")):
            yield rel


def _backup(tag: str) -> Path:
    dest = BACKUPS / f"{time.strftime('%Y%m%d-%H%M%S')}-{tag}"
    for rel in _code_files(APP_DIR):
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(APP_DIR / rel, dest / rel)
    if uses_git():
        (dest / ".git-head").write_text(_git("rev-parse", "HEAD").stdout.strip())
    if VERSION_FILE.exists():
        shutil.copy2(VERSION_FILE, dest / ".offlm-version")
    return dest


def _restore(backup: Path) -> None:
    head = backup / ".git-head"
    if head.exists() and uses_git():
        _git("reset", "--hard", head.read_text().strip())
        return
    for rel in _code_files(backup):
        if rel.name == ".git-head":
            continue
        (APP_DIR / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup / rel, APP_DIR / rel)
    if (backup / ".offlm-version").exists():
        shutil.copy2(backup / ".offlm-version", VERSION_FILE)


def apply(log=print) -> tuple[bool, str]:
    """Install the newest version. Returns (ok, message). Rolls back on failure."""
    before = current_version()
    log(f"Current version: {before['sha']} ({before['date']})")
    backup = _backup(before["sha"])
    log(f"Saved a copy of the current version in {backup}")
    try:
        if uses_git():
            log("Getting the new version with Git...")
            r = _git("pull", "--ff-only", "origin", BRANCH)
            if r.returncode != 0:
                log("Plain update refused (local differences); switching to GitHub's version...")
                _git("fetch", "origin", BRANCH)
                r = _git("reset", "--hard", f"origin/{BRANCH}")
                if r.returncode != 0:
                    raise RuntimeError(r.stderr.strip()[-300:])
        else:
            log("Downloading the new version from GitHub...")
            url = f"https://github.com/{REPO}/archive/refs/heads/{BRANCH}.zip"
            with _opener.open(urllib.request.Request(url, headers={"User-Agent": "OffLM-updater"}), timeout=120) as r:
                data = r.read()
            zf = zipfile.ZipFile(io.BytesIO(data))
            sha = (zf.comment or b"").decode(errors="replace").strip()[:7] or "unknown"
            top = zf.namelist()[0].split("/")[0]
            for info in zf.infolist():
                rel = Path(info.filename).relative_to(top) if info.filename != top + "/" else Path(".")
                if info.is_dir() or not rel.parts or set(rel.parts) & KEEP:
                    continue
                target = APP_DIR / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info))
            VERSION_FILE.write_text(json.dumps({"sha": sha, "date": time.strftime("%Y-%m-%d"),
                                                "subject": "downloaded update"}))
        log("Testing the new version...")
        ok, out = selftest()
        if not ok:
            raise RuntimeError("the new version failed its self-test:\n" + out)
        after = current_version()
        log(f"Updated to {after['sha']} ({after['date']}). Restarting OffLM...")
        for old in backups()[3:]:  # keep the last 3 versions for "Undo"
            shutil.rmtree(old, ignore_errors=True)
        return True, f"Updated to {after['sha']}"
    except Exception as e:
        log(f"Update failed: {e}")
        log("Putting the previous version back...")
        _restore(backup)
        shutil.rmtree(backup, ignore_errors=True)  # nothing changed, so nothing to undo later
        return False, f"Update failed and was undone: {str(e)[:300]}"


def backups() -> list[Path]:
    return sorted((p for p in BACKUPS.glob("*") if p.is_dir()), reverse=True) if BACKUPS.exists() else []


def undo(log=print) -> tuple[bool, str]:
    found = backups()
    if not found:
        return False, "There's no earlier version to go back to."
    log(f"Going back to the version saved in {found[0]}")
    _restore(found[0])
    ok, out = selftest()
    if not ok:
        return False, "The earlier version failed its self-test:\n" + out
    shutil.rmtree(found[0], ignore_errors=True)
    return True, f"Back to {current_version()['sha']}. Restarting OffLM..."
