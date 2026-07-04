"""Tests for the LLM client. All paths exercise the deterministic LLM_MOCK
short-circuit, the no-API-key fallback, and the post-parse Pydantic validator.
The real LiteLLM path is verified via `mock.patch` so we never hit the network.
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest


def test_mock_returns_buy_trade_for_buy_keyword(monkeypatch: pytest.MonkeyPatch):
    from app.llm.client import chat_completion

    monkeypatch.setenv("LLM_MOCK", "true")
    result = chat_completion("I want to buy more AAPL", context={}, history=None)
    assert result.message.startswith("Mock response to: ")
    assert len(result.trades) == 1
    assert result.trades[0]["ticker"] == "AAPL"
    assert result.trades[0]["side"] == "buy"
    assert result.trades[0]["quantity"] == 1
    assert result.watchlist_changes == []


def test_mock_returns_sell_trade_for_sell_keyword(monkeypatch: pytest.MonkeyPatch):
    from app.llm.client import chat_completion

    monkeypatch.setenv("LLM_MOCK", "true")
    result = chat_completion("please sell 5 TSLA", context={}, history=None)
    assert len(result.trades) == 1
    assert result.trades[0]["side"] == "sell"


def test_mock_returns_watchlist_add_for_add_keyword(monkeypatch: pytest.MonkeyPatch):
    from app.llm.client import chat_completion

    monkeypatch.setenv("LLM_MOCK", "true")
    result = chat_completion("add PYPL to my watchlist", context={}, history=None)
    assert result.trades == []
    assert len(result.watchlist_changes) == 1
    assert result.watchlist_changes[0] == {"ticker": "PYPL", "action": "add"}


def test_mock_returns_watchlist_remove_for_remove_keyword(monkeypatch: pytest.MonkeyPatch):
    from app.llm.client import chat_completion

    monkeypatch.setenv("LLM_MOCK", "true")
    result = chat_completion("remove NFLX", context={}, history=None)
    assert result.trades == []
    assert len(result.watchlist_changes) == 1
    assert result.watchlist_changes[0] == {"ticker": "NFLX", "action": "remove"}


def test_mock_returns_empty_actions_for_unknown_message(monkeypatch: pytest.MonkeyPatch):
    from app.llm.client import chat_completion

    monkeypatch.setenv("LLM_MOCK", "true")
    result = chat_completion("hello there", context={}, history=None)
    assert result.trades == []
    assert result.watchlist_changes == []
    assert result.message == "Mock response to: hello there"


def test_real_path_without_api_key_returns_fallback(monkeypatch: pytest.MonkeyPatch):
    """LLM_MOCK off + OPENROUTER_API_KEY unset should NOT call litellm."""
    from app.llm import client as client_mod
    from app.llm.client import chat_completion

    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    with patch("app.llm.client.litellm.completion") as mock_path:
        result = chat_completion("buy AAPL", context={}, history=None)
    mock_path.assert_not_called()
    assert result.message == "LLM not configured."
    assert result.trades == []
    assert result.watchlist_changes == []


def test_real_path_with_api_key_calls_litellm(monkeypatch: pytest.MonkeyPatch):
    """When configured, litellm.completion is called with the expected kwargs."""
    from app.llm.client import chat_completion

    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    class _Msg:
        content = '{"message": "ok", "trades": [], "watchlist_changes": []}'

    class _Choice:
        message = _Msg()

    class _Response:
        choices = [_Choice()]

    with patch("app.llm.client.litellm.completion", return_value=_Response()) as mock_completion:
        result = chat_completion("hello", context={"foo": "bar"}, history=None)

    assert mock_completion.called
    call = mock_completion.call_args
    assert call.kwargs["model"] == "openrouter/openai/gpt-oss-120b"
    assert call.kwargs["response_format"] == {"type": "json_object"}
    assert call.kwargs["reasoning_effort"] == "low"
    assert call.kwargs["extra_body"] == {"provider": {"order": ["cerebras"]}}
    assert call.kwargs["api_key"] == "test-key"
    messages = call.kwargs["messages"]
    assert messages[0]["role"] == "system"
    assert messages[-1]["role"] == "user"
    assert messages[-1]["content"] == "hello"
    assert "foo" in messages[0]["content"]
    assert result.message == "ok"


def test_real_path_handles_litellm_exception(monkeypatch: pytest.MonkeyPatch):
    """Transport failures fall back to a user-friendly message, no exception bubbles up."""
    from app.llm.client import chat_completion

    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    with patch("app.llm.client.litellm.completion", side_effect=RuntimeError("network down")):
        result = chat_completion("buy 1 AAPL", context={}, history=None)
    assert result.message == "The assistant is temporarily unavailable."
    assert result.trades == []


def test_real_path_handles_malformed_json(monkeypatch: pytest.MonkeyPatch):
    """LLM returns non-JSON content → fallback message, no exception."""
    from app.llm.client import chat_completion

    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    class _Msg:
        content = "not json at all"

    class _Choice:
        message = _Msg()

    class _Response:
        choices = [_Choice()]

    with patch("app.llm.client.litellm.completion", return_value=_Response()):
        result = chat_completion("hello", context={}, history=None)
    assert result.message == "I encountered an error interpreting that request."
    assert result.trades == []


def test_real_path_handles_schema_violation(monkeypatch: pytest.MonkeyPatch):
    """LLM returns JSON that violates the schema → fallback message."""
    from app.llm.client import chat_completion

    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    class _Msg:
        content = json.dumps(
            {"message": "ok", "trades": [{"ticker": "X", "side": "BUY", "quantity": 1}]}
        )

    class _Choice:
        message = _Msg()

    class _Response:
        choices = [_Choice()]

    with patch("app.llm.client.litellm.completion", return_value=_Response()):
        result = chat_completion("hello", context={}, history=None)
    assert result.message == "I encountered an error interpreting that request."
