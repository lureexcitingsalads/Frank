"""Talk to a local model over the OpenAI-compatible chat API.

Ollama, llama.cpp's ``llama-server``, LM Studio, vLLM and others all speak
this, so the same client works with whichever one you install. Stdlib only.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections import deque
from typing import Iterator

DEFAULT_URL = os.environ.get("KB_LLM_URL", "http://localhost:11434/v1")  # Ollama
DEFAULT_MODEL = os.environ.get("KB_MODEL", "qwen3:8b")


class LLMUnavailable(RuntimeError):
    pass


class ModelTooBig(LLMUnavailable):
    """The model server is running but couldn't fit this model in memory."""


_NO_MEMORY = ("unable to allocate", "failed to allocate", "out of memory", "cudamalloc failed", "bad_alloc",
              "requires more system memory", "insufficient memory", "not enough memory")


_GPU_DRIVER = ("ptx jit compilation failed", "cuda driver version is insufficient", "no kernel image is available",
               "unsupported toolchain", "cuda error: the provided ptx")


def _server_error(code: int, detail: str, model: str) -> LLMUnavailable:
    if any(k in detail.lower() for k in _GPU_DRIVER):
        return LLMUnavailable(
            "The model server crashed while setting up the graphics card: its graphics driver is probably older "
            "than this version of Ollama needs. Update the NVIDIA driver (NVIDIA App, or the latest Game Ready "
            "driver from nvidia.com), restart the PC, then try again.")
    if any(k in detail.lower() for k in _NO_MEMORY):
        return ModelTooBig(
            f"{model} doesn't fit in this PC's free memory right now. Close other programs or wait for big "
            f"pack builds to finish, then ask again. If drive C: is nearly full, free some space there: "
            f"Windows needs room on C: to lend programs extra memory.")
    return LLMUnavailable(f"model server returned {code}: {detail}")


def thinks_by_default(model: str) -> bool:
    """Models that reason before answering unless told not to (Qwen3 in all its sizes, R1)."""
    name = model.lower()
    return "qwen3" in name or "deepseek-r1" in name or "-r1" in name


def chat_parts(
    messages: list[dict], model: str = DEFAULT_MODEL, base_url: str = DEFAULT_URL,
    temperature: float | None = 0.2, timeout: float = 600, seed: int | None = None, think: bool = False,
    tools: list[dict] | None = None, calls: list | None = None,
) -> Iterator[tuple[str, str]]:
    """Stream ("think", text) and ("text", text) pieces. With ``tools``, what the model asks for is added
    to ``calls`` as (id, name, arguments); chat_with_tools runs them.

    Thinking is switched with ``reasoning_effort``: Ollama's OpenAI-style endpoint ignores a
    ``think`` field (checked against its source, openai/openai.go), so before this Frank's
    "thinking off" did nothing and models thought silently before every answer. Thinking comes
    back in ``delta.reasoning`` (Ollama) or ``delta.reasoning_content`` (llama.cpp, LM Studio), or
    inline as <think>...</think> from servers that don't separate it."""
    payload = {"model": model, "messages": messages, "stream": True}
    if temperature is not None:  # None: the model's own setting, as plain Ollama uses
        payload["temperature"] = temperature
    if think:
        payload["reasoning_effort"] = "high"
    elif thinks_by_default(model):
        payload["reasoning_effort"] = "none"  # quick answers: no hidden wait before the first word
    if tools:
        payload["tools"] = tools
    if seed is not None:
        payload["seed"] = seed  # with temperature 0: the same answer every time (repeatable tests)
    headers = {"Content-Type": "application/json", "Authorization": "Bearer local"}
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers=headers)
    # Local server: never route through an HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        resp = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        if "reasoning_effort" in payload and e.code == 400 and any(
                k in detail.lower() for k in ("think", "reason", "effort")):
            # A model or server without the thinking switch: ask again without it.
            payload.pop("reasoning_effort")
            # Fresh headers, never the first request's: they hold its Content-Length, and with a shorter
            # body the server waits for the missing bytes until the timeout (10 minutes of nothing).
            req = urllib.request.Request(req.full_url, data=json.dumps(payload).encode(), headers=headers)
            try:
                resp = opener.open(req, timeout=timeout)
            except urllib.error.HTTPError as e2:
                raise _server_error(e2.code, e2.read().decode(errors="replace")[:300], model) from e2
            except (urllib.error.URLError, ConnectionError, TimeoutError) as e2:
                raise LLMUnavailable(f"no model server at {base_url} ({e2})") from e2
        else:
            raise _server_error(e.code, detail, model) from e
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise LLMUnavailable(
            f"no model server at {base_url} ({e}).\n"
            f"  Ollama:    ollama serve   then   ollama pull {model}\n"
            f"  llama.cpp: llama-server -m model.gguf --port 8080  and pass --url http://localhost:8080/v1\n"
            f"  Or use `kb search` — it needs no model at all."
        ) from e
    inline = _InlineThink()
    with resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                delta = json.loads(data)["choices"][0].get("delta", {})
            except (json.JSONDecodeError, KeyError, IndexError):
                continue
            thought = delta.get("reasoning") or delta.get("reasoning_content")
            if thought:
                yield "think", thought
            for c in delta.get("tool_calls") or []:
                fn = c.get("function") or {}
                if calls is None:
                    continue
                if fn.get("name"):
                    calls.append([c.get("id") or f"call_{len(calls)}", fn["name"], fn.get("arguments") or ""])
                elif calls:  # servers that send the arguments piece by piece
                    calls[-1][2] += fn.get("arguments") or ""
            if delta.get("content"):
                yield from inline.feed(delta["content"])
    yield from inline.end()


MAX_ROUNDS = 6  # times the model may use its tools in one answer


def chat_with_tools(messages: list[dict], tools: list[dict], run, **kw) -> Iterator[tuple[str, str]]:
    """chat_parts, and when the model calls a tool: ``run(name, arguments)`` -> text, then it goes on.
    Text it wrote before a call stays part of the answer."""
    messages = list(messages)
    names = {t["function"]["name"] for t in tools or []}
    for round_ in range(MAX_ROUNDS + 1):
        calls: list = []
        said, thought, written = [], [], _WrittenCalls(names)
        last = round_ == MAX_ROUNDS  # has no tools, so it has to answer, and is told so
        if last:
            messages[-1] = {**messages[-1], "content": f"{messages[-1]['content']}\n\n{NO_MORE}"}
        for kind, piece in chat_parts(messages, tools=None if last else tools, calls=calls, **kw):
            if kind == "think":
                thought.append(piece)
                yield kind, piece
            elif piece := written.feed(piece):
                said.append(piece)
                yield kind, piece
        asked, rest = written.end()
        if rest:
            said.append(rest)
            yield "text", rest
        if last and asked and not "".join(said).strip():  # it still wants to search: once more, without thinking
            written = _WrittenCalls(names)
            for kind, piece in chat_parts(messages, calls=[], **{**kw, "think": False}):
                if kind == "text" and (piece := written.feed(piece)):
                    said.append(piece)
                    yield kind, piece
            if rest := written.end()[1]:
                said.append(rest)
                yield "text", rest
            if not "".join(said).strip():
                yield "text", NOT_FOUND
        calls += [[f"written_{round_}_{i}", n, a] for i, (n, a) in enumerate(asked)]
        if not calls or last:
            return
        turn = {"role": "assistant", "content": "".join(said), "tool_calls": [
            {"id": i, "type": "function", "function": {"name": n, "arguments": a or "{}"}} for i, n, a in calls]}
        if thought:
            turn["reasoning"] = "".join(thought)
        messages.append(turn)
        for i, name, raw in calls:
            try:
                args = json.loads(raw or "{}")
                result = run(name, args if isinstance(args, dict) else {})
            except ValueError:
                result = "error: the arguments weren't valid JSON"
            messages.append({"role": "tool", "tool_call_id": i, "content": result})
        if said and not said[-1].endswith("\n"):
            yield "text", "\n\n"


NO_MORE = ("That was the last look-up; no tool works any more. Answer the question now from what you found and what you know. "
           "If you didn't find the fact that was asked for, say so plainly.")
NOT_FOUND = "I searched several times and didn't find this, and I don't know it for sure myself."


class _WrittenCalls:
    """A tool call the model writes out as text. Without tools the server doesn't recognise it, and after six searches
    "<tool_call><function=search>..." was shown as the answer. It is held back, and run if there are still tools."""
    MARK = "<tool_call>"

    def __init__(self, names):
        self.names, self.buf, self.shown, self.holding = names, "", "", False

    def feed(self, piece: str) -> str:
        """What can be shown already."""
        self.buf += piece
        if self.holding or not self.names:
            out = "" if self.holding else self.buf
            self.buf = self.buf if self.holding else ""
            return out
        at = self.buf.find(self.MARK)
        if at >= 0 and (self.shown + self.buf[:at]).count("```") % 2 == 0:  # in a code block it is an example
            self.holding = True
        else:
            at = next((len(self.buf) - n for n in range(len(self.MARK) - 1, 0, -1) if self.buf.endswith(self.MARK[:n])), len(self.buf))
        out, self.buf = self.buf[:at], self.buf[at:]
        self.shown += out
        return out

    def end(self) -> tuple[list[tuple[str, str]], str]:
        """([(tool, arguments)], text that was held back but is no call)"""
        found = []
        for name, inside in re.findall(r"<function=(\w+)>(.*?)(?:</function>|</tool_call>|$)", self.buf, re.S) if self.holding else ():
            if name in self.names:
                args = re.findall(r"<parameter=(\w+)>\s*(.*?)\s*(?:</parameter>|$)", inside, re.S)
                found.append((name, json.dumps(dict(args))))
        rest, self.buf = "" if found else self.buf, ""
        return found, rest


class Circles:
    """Notices a model thinking in circles. Long thinking is fine, and so is writing a draft out twice; this is
    for when most of the last 150 words have been there, in the same order, at least twice before. Or when it has
    its answer and keeps finding "one last check": a real one said it was ready 15 times, in new words each time."""
    RUN, WINDOW, SHARE = 5, 150, 0.75
    READY, APART = 5, 25   # the fifth time it is ready, counted once per 25 words
    _READY = re.compile(r"\b(final (answer|polish|response|check)|let s write (it|the)|i m ready|ready to (write|answer)|"
                        r"i (will|ll) (now )?(output|write|proceed|provide|answer|state|incorporate|stick)|drafting|"
                        r"one (last|more|final|small|other) (check|detail|nuance|thing|point)|one (check|detail|nuance)|"
                        r"response structure)$")

    def __init__(self):
        self.part, self.last = "", deque(maxlen=self.RUN)
        self.seen: dict[tuple, int] = {}
        self.old: deque = deque(maxlen=self.WINDOW)
        self.words = self.ready = 0
        self.at = -self.APART

    def feed(self, piece: str) -> bool:
        *words, self.part = re.split(r"\W+", self.part + piece.lower())
        for word in filter(None, words):
            self.last.append(word)
            run = tuple(self.last)
            n = self.seen[run] = self.seen.get(run, 0) + 1
            self.old.append(n > 2)
            self.words += 1
            if self.words - self.at >= self.APART and self._READY.search(" ".join(run)):
                self.ready, self.at = self.ready + 1, self.words
        return self.ready >= self.READY or len(self.old) == self.WINDOW and sum(self.old) >= self.SHARE * self.WINDOW


class _InlineThink:
    """Splits <think>...</think> written into the answer text itself into "think" pieces."""
    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self):
        self.buf, self.thinking = "", False

    def feed(self, piece: str):
        self.buf += piece
        while True:
            tag = self.CLOSE if self.thinking else self.OPEN
            at = self.buf.find(tag)
            if at == -1:
                keep = len(tag) - 1  # a tag may be split across pieces
                out, self.buf = self.buf[:-keep] if len(self.buf) > keep else "", self.buf[-keep:]
                if out:
                    yield ("think" if self.thinking else "text"), out
                return
            if at:
                yield ("think" if self.thinking else "text"), self.buf[:at]
            self.buf = self.buf[at + len(tag):]
            if self.thinking:
                self.buf = self.buf.lstrip()
            self.thinking = not self.thinking

    def end(self):
        if self.buf:
            yield ("think" if self.thinking else "text"), self.buf
        self.buf = ""


def chat_stream(
    messages: list[dict], model: str = DEFAULT_MODEL, base_url: str = DEFAULT_URL,
    temperature: float = 0.2, timeout: float = 600, seed: int | None = None, think: bool = False,
) -> Iterator[str]:
    """The answer text only (thinking, if any, is left out)."""
    for kind, piece in chat_parts(messages, model, base_url, temperature, timeout, seed, think):
        if kind == "text":
            yield piece
