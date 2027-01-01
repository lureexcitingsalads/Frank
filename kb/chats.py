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
import sqlite3
import threading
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
    data = {"id": chat_id, "title": title,
            "library": "on" if chat.get("library") == "on" else chat.get("library") is not False,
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
        from . import improve  # imports half of Frank, so only when needed
        improve.forget_chat(chat_id)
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


# -- cross-referencing: every answer can draw on the user's other chats ------------------------------
# A small in-memory full-text index of all saved exchanges, rebuilt when a chat file changes. Chats
# are personal, so the server only uses this for questions asked on the PC itself.

_index = {"sig": None, "db": None}
_index_lock = threading.Lock()
CONTEXT_EXCHANGES = 3        # past exchanges put beside a question
RECENT_TITLES = 8            # recent chat titles the model is told about
_WORD = re.compile(r"[^\W_]+", re.U)


def _exchanges(chat: dict):
    """(question, answer) pairs of a saved chat, in order."""
    msgs = chat.get("messages") or []
    for i, m in enumerate(msgs):
        if m.get("role") == "user":
            nxt = msgs[i + 1] if i + 1 < len(msgs) and msgs[i + 1].get("role") == "assistant" else {}
            yield m.get("content", ""), nxt.get("content", "")


def _db():
    files = sorted(_dir().glob("*.json")) if _dir().exists() else []
    sig = tuple((f.name, f.stat().st_mtime_ns) for f in files)
    if _index["sig"] == sig and _index["db"] is not None:
        return _index["db"]
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.execute("CREATE VIRTUAL TABLE ex USING fts5(q, a, chat UNINDEXED, title UNINDEXED, "
               "updated UNINDEXED, n UNINDEXED, tokenize='unicode61 remove_diacritics 2')")
    for f in files:
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for n, (q, a) in enumerate(_exchanges(c)):
            db.execute("INSERT INTO ex VALUES (?,?,?,?,?,?)",
                       (q[:4000], a[:8000], c.get("id"), c.get("title", ""), c.get("updated", ""), n))
    db.commit()
    if _index["db"] is not None:
        _index["db"].close()
    _index.update(sig=sig, db=db)
    return db


def _terms(text: str) -> list[str]:
    from .retrieve import STOPWORDS
    out = []
    for w in _WORD.findall(text.lower()):
        if len(w) > 2 and w not in STOPWORDS and w not in out:
            out.append(w)
    return out[:24]


def search(question: str, exclude: str | None = None, limit: int = CONTEXT_EXCHANGES) -> list[dict]:
    """Past exchanges from other chats that share real words with the question, best first.
    An exchange needs two of the question's words (one if the question has only one), so a chat
    that merely shares a common word doesn't come along."""
    terms = _terms(question)
    if not terms:
        return []
    need = min(2, len(terms))
    match = " OR ".join('"' + t.replace('"', "") + '"' for t in terms)
    with _index_lock:
        try:
            rows = _db().execute("SELECT q, a, chat, title, updated, n, bm25(ex, 2.0, 1.0) FROM ex "
                                 "WHERE ex MATCH ? ORDER BY bm25(ex, 2.0, 1.0) LIMIT 60", (match,)).fetchall()
        except sqlite3.Error:
            return []
    out, per_chat = [], {}
    for q, a, chat, title, updated, n, _score in rows:
        if chat == exclude or per_chat.get(chat, 0) >= 2:
            continue
        words = set(_WORD.findall((q + " " + a).lower()))
        if sum(1 for t in terms if t in words) < need:
            continue
        per_chat[chat] = per_chat.get(chat, 0) + 1
        out.append({"chat": chat, "title": title, "updated": updated, "question": q, "answer": a})
        if len(out) >= limit:
            break
    return out


def _clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " …"


def context(question: str, exclude: str | None = None) -> tuple[str, list[str]]:
    """Text for the model about the user's other chats, and the titles of chats it quotes from."""
    others = [c for c in listing(RECENT_TITLES + 1) if c["id"] != exclude][:RECENT_TITLES]
    if not others:
        return "", []
    found = search(question, exclude)
    lines = ["EARLIER CHATS: the user's own past conversations with you, saved on this PC. Use them when "
             "they help (the user may refer to them), say which chat you mean, and don't bring them up "
             "when they're unrelated.",
             "Recent chats: " + "; ".join(f'"{c["title"]}" ({c["updated"][:10]})' for c in others)]
    for f in found:
        lines.append(f'From "{f["title"]}" ({f["updated"][:10]}):\n  User: {_clip(f["question"], 300)}\n'
                     f'  You: {_clip(f["answer"], 700)}')
    titles = []
    for f in found:
        if f["title"] not in titles:
            titles.append(f["title"])
    return "\n".join(lines), titles
