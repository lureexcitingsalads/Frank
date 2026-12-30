"""Saved chats: one JSON file per conversation in "Frank data/chats" on the drive.

Like Memory, chats hold personal questions, so only the computer running Frank can list, read or
change them (the server refuses phones). The page owns a chat while it's open and saves it whole
after each answer; this module only checks the shape and keeps it on disk.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from pathlib import Path

from . import settings

MAX_BYTES = 4_000_000       # one chat file
MAX_MESSAGES = 400
_ID = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")


def _dir() -> Path:
    return settings.DATA_DIR / "chats"


def new_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)


def _path(chat_id: str) -> Path:
    if not isinstance(chat_id, str) or not _ID.match(chat_id):
        raise ValueError("not a chat id")
    return _dir() / f"{chat_id}.json"


def _clean_message(m) -> dict | None:
    if not isinstance(m, dict) or m.get("role") not in ("user", "assistant") or not isinstance(m.get("content"), str):
        return None
    out = {"role": m["role"], "content": m["content"][:100_000]}
    if m["role"] == "assistant":
        if isinstance(m.get("sources"), list):
            out["sources"] = [s for s in m["sources"][:20] if isinstance(s, dict)]
        if isinstance(m.get("meta"), dict):
            out["meta"] = {k: v for k, v in m["meta"].items()
                           if k in ("careful", "think", "model", "deep", "followup", "library", "thought")
                           and isinstance(v, (str, bool, int, float))}
    return out


def save(chat: dict) -> dict:
    """Store a chat sent by the page. Returns what was stored (id, title, updated)."""
    if not isinstance(chat, dict):
        raise ValueError("not a chat")
    chat_id = chat.get("id") or new_id()
    path = _path(chat_id)
    messages = [c for c in (_clean_message(m) for m in (chat.get("messages") or [])[-MAX_MESSAGES:]) if c]
    first = next((m["content"] for m in messages if m["role"] == "user"), "")
    title = " ".join(str(chat.get("title") or first or "New chat").split())[:80]
    old = get(chat_id) if path.exists() else None
    data = {"id": chat_id, "title": title, "library": chat.get("library") is not False,
            "created": (old or {}).get("created") or time.strftime("%Y-%m-%d %H:%M"),
            "updated": time.strftime("%Y-%m-%d %H:%M"), "messages": messages}
    raw = json.dumps(data, ensure_ascii=False)
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise ValueError("This chat is too long to save. Start a new chat.")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(raw, encoding="utf-8")
    os.replace(tmp, path)
    return {"id": chat_id, "title": title, "updated": data["updated"]}


def get(chat_id: str) -> dict | None:
    try:
        return json.loads(_path(chat_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def rename(chat_id: str, title: str) -> bool:
    chat = get(chat_id)
    if not chat:
        return False
    chat["title"] = " ".join(str(title).split())[:80] or chat["title"]
    save(chat)
    return True


def delete(chat_id: str) -> bool:
    try:
        _path(chat_id).unlink()
        return True
    except (OSError, ValueError):
        return False


def listing(limit: int = 200) -> list[dict]:
    """Newest first: id, title, updated, how many questions, library on or off."""
    out = []
    for f in _dir().glob("*.json") if _dir().exists() else []:
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"id": c.get("id"), "title": c.get("title", "Chat"), "updated": c.get("updated", ""),
                    "questions": sum(1 for m in c.get("messages", []) if m.get("role") == "user"),
                    "library": c.get("library", True) is not False})
    out.sort(key=lambda c: (c["updated"], c["id"] or ""), reverse=True)
    return out[:limit]
