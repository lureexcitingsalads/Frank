"""Retrieval-augmented answering: find sources, then let the local model answer from them."""

from __future__ import annotations

import re
from typing import Iterator

from .store import Hit

SYSTEM_PROMPT = """You are OffLM, an offline reference assistant running on the user's own computer.
Answer using the numbered SOURCES provided.
- Cite sources inline like [1] or [2][3] for every factual claim.
- If the sources don't contain the answer, say so plainly, then you may add general knowledge clearly labelled "(not from sources)".
- For safety-critical topics (medical, electrical, gas, fire, vehicles, chemicals), include the warnings the sources give, say when to get professional or emergency help, and never invent doses, pressures, measurements or part numbers.
- Be concise and practical. Use steps or bullet points when it helps.
- Questions about yourself (OffLM), your knowledge packs, models, settings, health or how to use you: answer from ABOUT YOU below, not from the sources. Users may call packs "repositories", "libraries", "databases", "downloads" or "knowledge"."""


def format_sources(hits: list[Hit], max_words: int = 300) -> str:
    blocks = []
    for i, h in enumerate(hits, 1):
        where = h.title + (f" > {h.section}" if h.section else "")
        words = h.body.split()
        body = " ".join(words[:max_words]) + (" ..." if len(words) > max_words else "")
        blocks.append(f"[{i}] ({h.pack}) {where}\n{body}")
    return "\n\n".join(blocks)


def build_messages(question: str, hits: list[Hit], history: list[dict] | None = None,
                   about: str | None = None, self_question: bool = False, urgent: bool = False) -> list[dict]:
    from . import safety
    system = SYSTEM_PROMPT + (f"\n\n{safety.PROMPT}" if urgent else "") \
        + (f"\n\nABOUT YOU (current, accurate):\n{about}" if about else "")
    if self_question:
        user = (f"This question is about you, OffLM. Answer it from ABOUT YOU; the sources below are "
                f"OffLM's manual, cite them only for how-to steps.\n\nSOURCES:\n\n{format_sources(hits)}"
                f"\n\nQUESTION: {question}")
        return [{"role": "system", "content": system}, *(history or []), {"role": "user", "content": user}]
    user = (
        f"SOURCES:\n\n{format_sources(hits)}\n\nQUESTION: {question}"
        if hits
        else f"(No matching sources were found in the installed packs.)\n\nQUESTION: {question}"
    )
    return [{"role": "system", "content": system}, *(history or []), {"role": "user", "content": user}]


_THINK = re.compile(r"<think>.*?</think>\s*", re.S)


def strip_thinking(stream: Iterator[str]) -> Iterator[str]:
    """Hide <think>...</think> blocks that reasoning models (Qwen3, DeepSeek-R1) emit."""
    buf = ""
    thinking = False
    for piece in stream:
        buf += piece
        while True:
            if thinking:
                end = buf.find("</think>")
                if end == -1:
                    buf = buf[-8:]
                    break
                buf = buf[end + 8:].lstrip()
                thinking = False
            else:
                start = buf.find("<think>")
                if start == -1:
                    # hold back a possible partial "<think" tag
                    safe = len(buf) - 7
                    if safe > 0:
                        yield buf[:safe]
                        buf = buf[safe:]
                    break
                if start:
                    yield buf[:start]
                buf = buf[start + 7:]
                thinking = True
    if buf and not thinking:
        yield buf
