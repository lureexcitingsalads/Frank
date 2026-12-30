"""Settings that travel with the drive (no Windows environment variables needed).

Stored as JSON in the data root, the folder that holds the Frank folder,
e.g. S:\\OLLM\\frank-settings.json. The phone-access password is stored only as
a salted PBKDF2 hash.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
# The drive's Frank folder (S:\\OLLM). The program sits in Program\\Frank on a tidied drive.
DATA_ROOT = Path(os.environ.get("KB_DATA_ROOT")
                 or (APP_DIR.parent.parent if APP_DIR.parent.name.lower() == "program" else APP_DIR.parent))
# Tidied drives keep Frank's own files in "Frank data", downloads and packs in "Library" (kb/layout.py).
# Older drives (and tests) have them loose in DATA_ROOT; both work.
DATA_DIR = DATA_ROOT / "Frank data" if (DATA_ROOT / "Frank data").is_dir() else DATA_ROOT
LIBRARY = DATA_ROOT / "Library" if (DATA_ROOT / "Library").is_dir() else None
_SAVED = DATA_ROOT / "Saved from the web"
_TIDY = _SAVED.is_dir() or LIBRARY is not None  # a tidied drive: new saves go to the new folders
WEB_DIR = _SAVED / "Web search" if _TIDY else DATA_ROOT / "web"
RESEARCH_DIR = _SAVED / "Research" if _TIDY else DATA_ROOT / "research"
FILE = DATA_DIR / "frank-settings.json"
LEGACY_FILE = DATA_DIR / "offlm-settings.json"


def runtime_dir() -> Path:
    """The drive's own Python and Ollama (Program\\runtime, or runtime on an older drive)."""
    new = DATA_ROOT / "Program" / "runtime"
    return new if new.is_dir() else DATA_ROOT / "runtime"

_lock = threading.Lock()
_ok_cache: set[str] = set()  # Authorization headers already verified (hashing is slow on purpose)


def load() -> dict:
    for path in (FILE, LEGACY_FILE):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return {}


def save(data: dict) -> None:
    with _lock:
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, FILE)


def update(**changes) -> None:
    """Change some settings without losing a change another thread saves at the same moment."""
    with _lock:
        data = load()
        data.update(changes)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, FILE)


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000).hex()


def set_password(password: str | None) -> None:
    """Turn phone access on with this password, or off with None."""
    data = load()
    if password:
        salt = secrets.token_bytes(16)
        data["phone_password"] = {"salt": salt.hex(), "hash": _hash(password, salt)}
    else:
        data.pop("phone_password", None)
    save(data)
    _ok_cache.clear()


def phone_enabled() -> bool:
    return bool(os.environ.get("KB_PASSWORD") or load().get("phone_password") or load().get("devices")
                or any(exp > time.time() for exp in _pairing.values()))


# -- phones connected by QR code (no password to type) ------------------------------------
_pairing: dict[str, float] = {}  # one-time code -> expiry time (kept in memory only)
PAIRING_MINUTES = 10


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_pairing_code() -> str:
    for code, exp in list(_pairing.items()):
        if exp < time.time():
            del _pairing[code]
    code = secrets.token_urlsafe(18)
    _pairing[code] = time.time() + PAIRING_MINUTES * 60
    return code


def redeem_pairing(code: str, device_name: str) -> str | None:
    """Swap a valid one-time code for a long-lived device key (stored hashed)."""
    exp = _pairing.pop(code, None)
    if not exp or exp < time.time():
        return None
    token = secrets.token_urlsafe(32)
    data = load()
    data.setdefault("devices", []).append({
        "id": secrets.token_hex(4), "name": device_name[:60], "hash": _sha(token),
        "added": time.strftime("%Y-%m-%d %H:%M"), "last_seen": time.strftime("%Y-%m-%d %H:%M")})
    save(data)
    return token


_seen_written: dict[str, float] = {}


def check_device(token: str | None) -> bool:
    if not token:
        return False
    h = _sha(token)
    data = load()
    for d in data.get("devices", []):
        if hmac.compare_digest(d["hash"], h):
            if time.time() - _seen_written.get(d["id"], 0) > 3600:  # note "last used", at most hourly
                d["last_seen"] = time.strftime("%Y-%m-%d %H:%M")
                _seen_written[d["id"]] = time.time()
                save(data)
            return True
    return False


def clear_devices() -> None:
    data = load()
    data["devices"] = []
    save(data)


def devices() -> list[dict]:
    return [{k: d[k] for k in ("id", "name", "added", "last_seen")} for d in load().get("devices", [])]


def remove_device(device_id: str) -> bool:
    data = load()
    before = len(data.get("devices", []))
    data["devices"] = [d for d in data.get("devices", []) if d["id"] != device_id]
    save(data)
    return len(data["devices"]) < before


def check_header(header: str | None) -> bool:
    """HTTP Basic auth: any username; the password must match."""
    if not header or not header.startswith("Basic "):
        return False
    if header in _ok_cache:
        return True
    try:
        _, _, given = base64.b64decode(header[6:]).decode("utf-8", "replace").partition(":")
    except ValueError:
        return False
    ok = False
    env_pw = os.environ.get("KB_PASSWORD")
    if env_pw:
        ok = hmac.compare_digest(given.encode(), env_pw.encode())
    stored = load().get("phone_password")
    if not ok and stored:
        ok = hmac.compare_digest(_hash(given, bytes.fromhex(stored["salt"])), stored["hash"])
    if ok:
        if len(_ok_cache) > 50:
            _ok_cache.clear()
        _ok_cache.add(header)
    return ok
