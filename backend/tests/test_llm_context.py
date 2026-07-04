"""Tests for build_context — joins DB state + price cache into the LLM's
working memory."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from app import db as db_mod
from app.market.cache import PriceCache


@pytest.fixture
def fresh_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FINALLY_DB_PATH", str(tmp_path / "finally.db"))
    db_mod.DB_PATH = tmp_path / "finally.db"
    db_mod._conn = None
    db_mod._initialized = False
    importlib.reload(db_mod)
    db_mod.init_db()
    return db_mod


def test_build_context_with_price_cache(fresh_db):
    """Seeded watchlist + a couple positions → expected dict shape, prices populated from cache."""
    fresh_db.add_position("default", "AAPL", 10.0, 100.0)
    fresh_db.add_position("default", "MSFT", 5.0, 400.0)
    fresh_db.add_chat_message("default", "user", "hi", None)
    fresh_db.add_chat_message("default", "assistant", "hello", None)

    cache = PriceCache()
    cache.update("AAPL", 110.0)
    cache.update("MSFT", 420.0)
    cache.update("GOOGL", 175.0)

    from app.llm.context import build_context

    ctx = build_context(user_id="default", cache=cache)

    assert ctx["cash_balance"] == 10000.0
    assert set(ctx.keys()) == {
        "cash_balance",
        "total_value",
        "unrealized_pnl",
        "positions",
        "watchlist",
        "recent_messages",
    }
    # Positions valued at cache prices.
    aapl = next(p for p in ctx["positions"] if p["ticker"] == "AAPL")
    assert aapl["current_price"] == 110.0
    assert aapl["market_value"] == 10 * 110.0
    assert aapl["unrealized_pnl"] == 100.0
    # Watchlist has all 10 seeded tickers with price info.
    assert len(ctx["watchlist"]) == 10
    googl = next(w for w in ctx["watchlist"] if w["ticker"] == "GOOGL")
    assert googl["price"] == 175.0
    assert googl["direction"] == "flat"  # first tick, no previous price
    # Chat history is chronological.
    assert [m["role"] for m in ctx["recent_messages"]] == ["user", "assistant"]


def test_build_context_without_cache_uses_avg_cost_and_nulls(fresh_db):
    """No cache → positions fall back to avg_cost, watchlist rows have price=None."""
    fresh_db.add_position("default", "AAPL", 10.0, 100.0)

    from app.llm.context import build_context

    ctx = build_context(user_id="default", cache=None)

    aapl = next(p for p in ctx["positions"] if p["ticker"] == "AAPL")
    assert aapl["current_price"] == 100.0
    assert aapl["unrealized_pnl"] == 0.0
    assert aapl["change_percent"] == 0.0

    assert all(w["price"] is None for w in ctx["watchlist"])
    assert all(w["direction"] is None for w in ctx["watchlist"])


def test_build_context_recent_messages_chronological(fresh_db):
    """list_chat_messages returns chronological — build_context is a passthrough."""
    fresh_db.add_chat_message("default", "user", "first", None)
    fresh_db.add_chat_message("default", "assistant", "second", None)
    fresh_db.add_chat_message("default", "user", "third", None)

    from app.llm.context import build_context

    ctx = build_context(user_id="default", cache=None)
    contents = [m["content"] for m in ctx["recent_messages"]]
    assert contents == ["first", "second", "third"]
