"""Tests for the system prompt builder."""

from __future__ import annotations

import json


def test_system_prompt_contains_persona_and_context():
    from app.llm.prompts import build_system_prompt

    context = {
        "cash_balance": 8500.0,
        "total_value": 10300.0,
        "unrealized_pnl": 50.0,
        "positions": [
            {"ticker": "AAPL", "quantity": 5, "avg_cost": 100.0, "current_price": 110.0,
             "market_value": 550.0, "unrealized_pnl": 50.0, "change_percent": 10.0}
        ],
        "watchlist": [{"ticker": "MSFT", "price": 420.0, "change_percent": 0.5, "direction": "up"}],
        "recent_messages": [],
    }
    prompt = build_system_prompt(context)
    assert "FinAlly" in prompt
    assert "AI trading assistant" in prompt
    # context JSON is rendered literally so the LLM can parse it.
    assert json.dumps(context, indent=2, default=str) in prompt
    assert "\"AAPL\"" in prompt
    # structured output spec mentions the array fields and their enums.
    assert "\"trades\"" in prompt
    assert "\"watchlist_changes\"" in prompt
    assert "\"buy\" | \"sell\"" in prompt
    assert "\"add\" | \"remove\"" in prompt


def test_system_prompt_empty_context_still_valid():
    from app.llm.prompts import build_system_prompt

    prompt = build_system_prompt(
        {
            "cash_balance": 10000.0,
            "total_value": 10000.0,
            "unrealized_pnl": 0.0,
            "positions": [],
            "watchlist": [],
            "recent_messages": [],
        }
    )
    assert isinstance(prompt, str)
    assert len(prompt) > 100
    assert "FinAlly" in prompt
    assert "\"positions\"" in prompt  # reflects empty array in the rendered JSON
