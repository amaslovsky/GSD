"""LiteLLM-backed chat completion with LLM_MOCK short-circuit.

When the `LLM_MOCK` env var is truthy the call is intercepted and a deterministic
structured response is returned (no network IO). Otherwise the call goes
through LiteLLM → OpenRouter → Cerebras using the model the cerebras-inference
skill specifies. Response format uses `{"type": "json_object"}` (loose JSON
mode, supported across OpenAI-compatible providers); the system prompt and
the post-parse Pydantic validator enforce the exact schema.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any

import litellm
from pydantic import BaseModel, ConfigDict, Field, ValidationError

_LOG = logging.getLogger(__name__)

_MODEL = "openrouter/openai/gpt-oss-120b"
_EXTRA_BODY = {"provider": {"order": ["cerebras"]}}
_REASONING_EFFORT = "low"

_RESPONSE_FORMAT = {"type": "json_object"}


class _TradeOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    side: str = Field(pattern="^(buy|sell)$")
    quantity: float


class _WatchlistChangeOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    action: str = Field(pattern="^(add|remove)$")


class _StructuredChatOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str
    trades: list[_TradeOut] = Field(default_factory=list)
    watchlist_changes: list[_WatchlistChangeOut] = Field(default_factory=list)


@dataclass
class ChatResult:
    """Parsed LLM response. The chat router auto-executes trades and watchlist changes."""

    message: str
    trades: list[dict] = field(default_factory=list)
    watchlist_changes: list[dict] = field(default_factory=list)


def _is_mock() -> bool:
    return str(os.environ.get("LLM_MOCK", "")).lower() in ("1", "true", "yes", "on")


def _mock_completion(user_message: str) -> ChatResult:
    """Deterministic mock for tests and offline development.

    Keyword-driven so the E2E suite can drive fixtures without a real LLM.
    """
    lower = user_message.lower()
    if "buy" in lower:
        return ChatResult(
            message=f"Mock response to: {user_message}",
            trades=[{"ticker": "AAPL", "side": "buy", "quantity": 1}],
        )
    if "sell" in lower:
        return ChatResult(
            message=f"Mock response to: {user_message}",
            trades=[{"ticker": "AAPL", "side": "sell", "quantity": 1}],
        )
    if "add" in lower:
        return ChatResult(
            message=f"Mock response to: {user_message}",
            watchlist_changes=[{"ticker": "PYPL", "action": "add"}],
        )
    if "remove" in lower:
        return ChatResult(
            message=f"Mock response to: {user_message}",
            watchlist_changes=[{"ticker": "NFLX", "action": "remove"}],
        )
    return ChatResult(message=f"Mock response to: {user_message}")


def _build_messages(user_message: str, history: list[dict] | None) -> list[dict]:
    """ChatML-style message list. The system prompt is injected by the caller via build_system_prompt."""
    msgs: list[dict] = []
    for h in history or []:
        role = h.get("role")
        if role in ("user", "assistant") and h.get("content") is not None:
            msgs.append({"role": role, "content": h["content"]})
    msgs.append({"role": "user", "content": user_message})
    return msgs


def _parse_response(content: Any) -> ChatResult:
    """Parse and validate LLM response content; never raises — returns a fallback ChatResult on failure."""
    if not isinstance(content, str):
        return ChatResult(message="I encountered an error interpreting that request.")
    try:
        raw = json.loads(content)
    except (TypeError, ValueError):
        return ChatResult(message="I encountered an error interpreting that request.")
    try:
        parsed = _StructuredChatOut.model_validate(raw)
    except ValidationError:
        return ChatResult(message="I encountered an error interpreting that request.")
    return ChatResult(
        message=parsed.message,
        trades=[t.model_dump() for t in parsed.trades],
        watchlist_changes=[w.model_dump() for w in parsed.watchlist_changes],
    )


def chat_completion(
    user_message: str,
    context: dict,
    history: list[dict] | None = None,
) -> ChatResult:
    """Run a chat completion. Honors LLM_MOCK env var (deterministic) and falls back gracefully.

    Args:
        user_message: latest user turn (rendered after the system prompt).
        context: dict from `build_context`.
        history: optional chronological list of prior turns
            (each `{"role": ..., "content": ...}`).

    Returns:
        ChatResult. Never raises; on parse/transport failure, returns a
        fallback with a user-friendly error message and empty actions.
    """
    from app.llm.prompts import build_system_prompt

    if _is_mock():
        return _mock_completion(user_message)

    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        return ChatResult(message="LLM not configured.")

    system_prompt = build_system_prompt(context)
    messages = [{"role": "system", "content": system_prompt}] + _build_messages(user_message, history)

    try:
        response = litellm.completion(
            model=_MODEL,
            messages=messages,
            response_format=_RESPONSE_FORMAT,
            reasoning_effort=_REASONING_EFFORT,
            extra_body=_EXTRA_BODY,
            api_key=api_key,
        )
    except Exception as exc:
        _LOG.warning("LLM call failed: %s", exc)
        return ChatResult(message="The assistant is temporarily unavailable.")

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, KeyError):
        return ChatResult(message="I encountered an error interpreting that request.")
    return _parse_response(content)
