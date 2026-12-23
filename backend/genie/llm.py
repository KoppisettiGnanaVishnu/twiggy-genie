"""Talks to the AI models.

Gemini and Groq both accept the same request format, so one piece of code serves both.
If a model is busy or has used up its free limit, the next one in the list is tried.
"""

import json
import os
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx2

PROVIDERS = {
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "GEMINI_API_KEY",
    ),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
}
# Tried in this order. The first has by far the largest free daily limit.
DEFAULT_MODELS = (
    "gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-120b,"
    "gemini:gemini-3.8-flash,groq:openai/gpt-oss-20b"
)
REST_AFTER_LIMIT = 30  # seconds before trying a model again after it says "too many requests"
# Google's documented placeholder for a tool call that another model made.
NO_SIGNATURE = "skip_thought_signature_validator"

_resting: dict[str, float] = {}


class ModelsUnavailable(Exception):
    """Every model failed."""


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
    http: httpx2.AsyncClient, model: str, messages: list[dict], tools: list[dict]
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
    async with http.stream("POST", url, json=body, headers=headers) as response:
        if response.status_code != 200:
            detail = (await response.aread()).decode(errors="replace")[:300]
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


async def ask(
    http: httpx2.AsyncClient, messages: list[dict], tools: list[dict]
) -> AsyncIterator[str | Reply]:
    """Yields pieces of text as they arrive, then one complete Reply at the end."""
    problems = []
    models = available_models()
    awake = [m for m in models if _resting.get(m, 0) <= time.monotonic()]
    for model in awake or models:
        started = False
        try:
            async for item in _ask_one(http, model, messages, tools):
                started = True
                yield item
            return
        except (httpx2.HTTPError, json.JSONDecodeError) as error:
            problems.append(f"{model}: {error}")
            response = getattr(error, "response", None)
            if response is not None and response.status_code == 429:
                _resting[model] = time.monotonic() + REST_AFTER_LIMIT
            if started:
                break  # the user has already seen part of this answer
    raise ModelsUnavailable(" | ".join(problems) or "No API key is set.")
