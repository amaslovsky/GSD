"""End-to-end tests for POST /api/chat.

These use a mini FastAPI app (no lifespan, no real market data source) to
exercise the full chat flow: LLM call → auto-execute → persist → respond.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db as db_mod
from app.market import PriceCache
from app.routers.chat import router as chat_router


class FakeMarketSource:
    def __init__(self) -> None:
        self.added: list[str] = []
        self.removed: list[str] = []

    async def add_ticker(self, ticker: str) -> None:
        self.added.append(ticker)

    async def remove_ticker(self, ticker: str) -> None:
        self.removed.append(ticker)


@pytest.fixture
def mini_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FINALLY_DB_PATH", str(tmp_path / "finally.db"))
    monkeypatch.setenv("LLM_MOCK", "true")
    db_mod.DB_PATH = tmp_path / "finally.db"
    db_mod._conn = None
    db_mod._initialized = False
    importlib.reload(db_mod)
    db_mod.init_db()

    app = FastAPI()
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("MSFT", 420.0)
    cache.update("GOOGL", 175.0)
    cache.update("NFLX", 500.0)
    cache.update("PYPL", 60.0)
    app.state.price_cache = cache
    app.state.market_source = FakeMarketSource()
    app.include_router(chat_router)
    return app


def test_chat_buy_executes_trade_and_persists_chat(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={"message": "buy 1 AAPL"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["user_message"] == "buy 1 AAPL"
    assert isinstance(body["assistant_message"], str)
    assert len(body["trades_executed"]) == 1
    executed = body["trades_executed"][0]
    assert executed["ticker"] == "AAPL"
    assert executed["side"] == "buy"
    assert executed["quantity"] == 1
    assert executed["price"] == 190.0
    assert "trade_id" in executed
    assert body["watchlist_changes_executed"] == []
    assert body["trade_errors"] == []

    # Portfolio reflects the buy (verified via DB, since mini_app lacks the router).
    assert db_mod.get_cash_balance("default") == 10000.0 - 190.0
    pos = db_mod.get_position("default", "AAPL")
    assert pos is not None
    assert pos["quantity"] == 1.0
    assert pos["avg_cost"] == 190.0

    # Two chat messages persisted (user + assistant).
    msgs = db_mod.list_chat_messages("default")
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["role"] == "assistant"
    assert msgs[1]["actions"] is not None
    assert "trades_executed" in msgs[1]["actions"]


def test_chat_sell_with_no_position_returns_trade_error(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={"message": "sell 5 AAPL"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["trades_executed"] == []
    assert body["watchlist_changes_executed"] == []
    assert len(body["trade_errors"]) == 1
    err = body["trade_errors"][0]
    assert err["ticker"] == "AAPL"
    assert err["side"] == "sell"
    assert "insufficient shares" in err["error"]

    # Portfolio was untouched (still $10k, no positions).
    assert db_mod.get_cash_balance("default") == 10000.0
    assert db_mod.get_positions("default") == []


def test_chat_add_calls_market_source_and_executes_change(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={"message": "add PYPL"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["trades_executed"] == []
    assert body["trade_errors"] == []
    assert len(body["watchlist_changes_executed"]) == 1
    assert body["watchlist_changes_executed"][0] == {"ticker": "PYPL", "action": "add"}
    src: FakeMarketSource = mini_app.state.market_source
    assert src.added == ["PYPL"]

    # Watchlist was actually updated (verified via DB).
    assert "PYPL" in db_mod.get_watchlist_tickers("default")


def test_chat_remove_calls_market_source_and_executes_change(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={"message": "remove GOOGL"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["trades_executed"] == []
    assert body["trade_errors"] == []
    # Note: default mock for "remove" returns ticker NFLX, not GOOGL.
    assert len(body["watchlist_changes_executed"]) == 1
    src: FakeMarketSource = mini_app.state.market_source
    # The mock uses NFLX (per the E spec) — ensure exactly that ticker was removed.
    assert src.removed == ["NFLX"]


def test_chat_no_match_returns_assistant_message_only(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={"message": "hello, what do you think?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["trades_executed"] == []
    assert body["watchlist_changes_executed"] == []
    assert body["trade_errors"] == []
    assert "Mock response to: hello, what do you think?" == body["assistant_message"]


def test_chat_empty_message_returns_422(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={"message": ""})
    assert resp.status_code == 422


def test_chat_missing_message_field_returns_422(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={})
    assert resp.status_code == 422


def test_chat_rejects_extra_fields(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={"message": "hi", "extra": "nope"})
    assert resp.status_code == 422


def test_chat_trade_error_message_is_appended(mini_app):
    """Sell-when-empty produces a trade_error that the assistant message surfaces."""
    with TestClient(mini_app) as client:
        resp = client.post("/api/chat", json={"message": "sell 5 AAPL"})
    body = resp.json()
    assert len(body["trade_errors"]) == 1
    assert "Note:" in body["assistant_message"]
    assert "insufficient shares" in body["assistant_message"]
