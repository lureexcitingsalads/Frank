"""Settings that travel with the drive (no Windows environment variables needed).

Stored as JSON in the data root, the folder that holds the OffLM folder,
e.g. S:\\OLLM\\offlm-settings.json. The phone-access password is stored only as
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
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
DATA_ROOT = Path(os.environ.get("KB_DATA_ROOT") or APP_DIR.parent)
FILE = DATA_ROOT / "offlm-settings.json"

_lock = threading.Lock()
_ok_cache: set[str] = set()  # Authorization headers already verified (hashing is slow on purpose)


def load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(data: dict) -> None:
    with _lock:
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
    return bool(os.environ.get("KB_PASSWORD") or load().get("phone_password"))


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
