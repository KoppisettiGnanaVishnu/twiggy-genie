"""Talks to the AI models.

Gemini and Groq both accept the same request format, so one piece of code serves both.
If a model is busy or has used up its free limit, the next one in the list is tried.
"""

import json
import os
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import anyio
import httpx2

PROVIDERS = {
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "GEMINI_API_KEY",
    ),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
}
# Tried in this order. Each model has its own free limit, so a longer list means fewer outages.
DEFAULT_MODELS = (
    "gemini:gemini-3.5-flash-lite,gemini:gemini-3.1-flash-lite,groq:openai/gpt-oss-120b,"
    "gemini:gemini-3.8-flash,gemini:gemini-3.6-flash,groq:openai/gpt-oss-20b"
)
REST_AFTER_LIMIT = 30  # seconds to leave a model alone after "too many requests"
LONGEST_WAIT = 15      # if every model is resting, wait this long at most for one to come back
QUICK = 5              # a model that sends nothing for this many seconds is skipped
PATIENT = 20           # but if every model is slow, one of them gets this long
REST_AFTER_SLOW = 60   # seconds to leave a slow model alone, so the next message skips it too
# Google's documented placeholder for a tool call that another model made.
NO_SIGNATURE = "skip_thought_signature_validator"

_resting: dict[str, float] = {}


class ModelsUnavailable(Exception):
    """Every model failed. `slow` names the ones that were only too slow."""

    def __init__(self, problems: str, slow: list[str] | None = None):
        super().__init__(problems)
        self.slow = slow or []


@dataclass
class Reply:
    """One complete answer from a model: some text, some tool calls, or both."""

    model: str
    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0

    def as_message(self) -> dict[str, Any]:
        message: dict[str, Any] = {"role": "assistant", "content": self.text or None}
        if self.tool_calls:
            message["tool_calls"] = self.tool_calls
        return message | {"_model": self.model}  # our own note, removed before sending


def available_models() -> list[str]:
    models = os.environ.get("GENIE_MODELS", DEFAULT_MODELS).split(",")
    return [m.strip() for m in models if os.environ.get(PROVIDERS[m.split(":")[0].strip()][1])]


def _messages_for(model: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gemini signs its tool calls and refuses a request if a signature is missing.
    Groq doesn't know about signatures. This gives each of them what it expects."""
    prepared = []
    for message in messages:
        message = dict(message)
        made_by = message.pop("_model", None)
        if message.get("tool_calls"):
            calls = [dict(call) for call in message["tool_calls"]]
            if made_by != model:
                for call in calls:
                    call.pop("extra_content", None)
                if model.startswith("gemini:"):
                    calls[0]["extra_content"] = {"google": {"thought_signature": NO_SIGNATURE}}
            message["tool_calls"] = calls
        prepared.append(message)
    return prepared


def _add_tool_call_piece(calls: list[dict], positions: dict[int, int], piece: dict) -> None:
    """Tool calls arrive in pieces. This joins each piece to the call it belongs to."""
    index = piece.get("index") or 0
    function = piece.get("function") or {}
    call_id = piece.get("id")
    known = positions.get(index)
    # Some replies number every call 0, so a new id also means a new call.
    if known is None or (call_id and call_id != calls[known]["id"] and function.get("name")):
        positions[index] = len(calls)
        calls.append({
            "id": call_id or f"call_{len(calls)}", "type": "function",
            "function": {"name": "", "arguments": ""},
        })
        known = positions[index]
    call = calls[known]
    call["function"]["name"] += function.get("name") or ""
    call["function"]["arguments"] += function.get("arguments") or ""
    if piece.get("extra_content"):
        call["extra_content"] = piece["extra_content"]


async def _ask_one(
    http: httpx2.AsyncClient, model: str, messages: list[dict], tools: list[dict], patience: float
) -> AsyncIterator[str | Reply]:
    provider, name = model.split(":", 1)
    url, key_name = PROVIDERS[provider]
    body = {
        "model": name,
        "messages": _messages_for(model, messages),
        "tools": tools,
        "reasoning_effort": "low",
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    headers = {"Authorization": f"Bearer {os.environ[key_name].strip()}"}
    reply = Reply(model)
    positions: dict[int, int] = {}
    timeout = httpx2.Timeout(patience, connect=min(patience, 4))
    async with http.stream("POST", url, json=body, headers=headers, timeout=timeout) as response:
        if response.status_code != 200:
            detail = (await response.aread()).decode(errors="replace")[:1000]
            raise httpx2.HTTPStatusError(
                f"{response.status_code}: {detail}", request=response.request, response=response
            )
        async for line in response.aiter_lines():
            if not line.startswith("data:") or line.strip() == "data: [DONE]":
                continue
            chunk = json.loads(line[5:])
            if chunk.get("error"):
                raise httpx2.RemoteProtocolError(str(chunk["error"])[:300])
            if usage := chunk.get("usage"):
                reply.input_tokens = usage.get("prompt_tokens") or 0
                reply.output_tokens = usage.get("completion_tokens") or 0
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                for piece in delta.get("tool_calls") or []:
                    _add_tool_call_piece(reply.tool_calls, positions, piece)
                if text := delta.get("content"):
                    reply.text += text
                    yield text
    if not reply.text and not reply.tool_calls:
        raise httpx2.RemoteProtocolError("The model sent an empty reply.")
    yield reply


# Small models sometimes write their private reasoning into the answer. It always starts by
# talking ABOUT the user, so the first words are checked before anything is shown.
_THINKING_ALOUD = re.compile(
    r"\W*(the user\b|user (wants|asked|said|is)\b|according to (the|my) (instructions|prompt)|"
    r"(as per|based on) (the|my) instructions|let me think|<?think)", re.IGNORECASE,
)
FIRST_WORDS = 40  # characters held back for that check


async def _without_thinking(pieces: AsyncIterator[str | Reply]) -> AsyncIterator[str | Reply]:
    held: str | None = ""  # None once the start has been checked
    async for item in pieces:
        if held is None:
            yield item
            continue
        if isinstance(item, str):
            held += item
            if len(held) < FIRST_WORDS:
                continue
        if _THINKING_ALOUD.match(held):
            raise httpx2.RemoteProtocolError("The model wrote its reasoning into the answer.")
        if held:
            yield held
        held = None
        if not isinstance(item, str):
            yield item


def _seconds_to_rest(error: Exception) -> float | None:
    """How long a provider asks us to wait. None if this wasn't a "too many requests" error."""
    response = getattr(error, "response", None)
    if response is None or response.status_code != 429:
        return None
    if (header := response.headers.get("retry-after", "")).replace(".", "", 1).isdigit():
        return float(header) + 0.5
    written = re.search(r"retry in ([\d.]+)s", str(error))  # Gemini puts it in the message
    return float(written.group(1)) + 0.5 if written else REST_AFTER_LIMIT


async def ask(
    http: httpx2.AsyncClient, messages: list[dict], tools: list[dict]
) -> AsyncIterator[str | Reply]:
    """Yields pieces of text as they arrive, then one complete Reply at the end.

    A slow model is skipped quickly. If every model is slow, the first of them gets more time.
    If every model is over its limit but one is free again soon, waits for it once.
    """
    started = False
    try:
        async for item in _ask_each(http, messages, tools, _awake(), QUICK):
            started = True
            yield item
        return
    except ModelsUnavailable as error:
        if started:
            raise
        second_try = error.slow[:1]
        if not second_try:
            back_in = min((_resting.get(m, 0) for m in available_models()), default=0)
            back_in -= time.monotonic()
            if not 0 < back_in <= LONGEST_WAIT:
                raise
            await anyio.sleep(back_in)
    async for item in _ask_each(http, messages, tools, second_try or _awake(), PATIENT):
        yield item


def _awake() -> list[str]:
    models = available_models()
    return [m for m in models if _resting.get(m, 0) <= time.monotonic()] or models


async def _ask_each(
    http: httpx2.AsyncClient, messages: list[dict], tools: list[dict],
    models: list[str], patience: float,
) -> AsyncIterator[str | Reply]:
    problems, slow = [], []
    for model in models:
        started = False
        try:
            async for item in _without_thinking(_ask_one(http, model, messages, tools, patience)):
                started = True
                yield item
            return
        except (httpx2.HTTPError, json.JSONDecodeError) as error:
            problems.append(f"{model}: {error!r}")
            if isinstance(error, httpx2.TimeoutException):
                slow.append(model)
                _resting[model] = time.monotonic() + REST_AFTER_SLOW
            elif (rest := _seconds_to_rest(error)) is not None:
                _resting[model] = time.monotonic() + rest
            if started:
                break  # the user has already seen part of this answer
    raise ModelsUnavailable(" | ".join(problems) or "No API key is set.", slow)
