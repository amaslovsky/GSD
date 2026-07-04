"""Portfolio router tests using a mini FastAPI app (no lifespan, no DB lifecycle)."""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db as db_mod
from app.market import PriceCache
from app.routers.portfolio import router as portfolio_router


@pytest.fixture
def mini_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Mini-app with portfolio router, fresh DB, and a price cache on state."""
    monkeypatch.setenv("FINALLY_DB_PATH", str(tmp_path / "finally.db"))
    db_mod.DB_PATH = tmp_path / "finally.db"
    db_mod._conn = None
    db_mod._initialized = False
    importlib.reload(db_mod)
    db_mod.init_db()

    app = FastAPI()
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    cache.update("MSFT", 420.0)
    app.state.price_cache = cache
    app.include_router(portfolio_router)
    return app


def test_get_portfolio_empty_state_returns_10k_cash(mini_app):
    with TestClient(mini_app) as client:
        resp = client.get("/api/portfolio")
    assert resp.status_code == 200
    body = resp.json()
    assert body["cash_balance"] == 10000.0
    assert body["total_value"] == 10000.0
    assert body["unrealized_pnl"] == 0.0
    assert body["positions"] == []


def test_post_trade_buy_succeeds_and_records_position(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post(
            "/api/portfolio/trade",
            json={"ticker": "AAPL", "quantity": 5, "side": "buy"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert body["side"] == "buy"
    assert body["quantity"] == 5
    assert body["price"] == 195.0
    assert body["cash_balance_after"] == 10000.0 - 5 * 195.0
    assert "trade_id" in body
    assert "executed_at" in body


def test_post_trade_insufficient_cash_returns_400(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post(
            "/api/portfolio/trade",
            json={"ticker": "MSFT", "quantity": 1000, "side": "buy"},
        )
    assert resp.status_code == 400
    assert resp.json() == {"detail": "insufficient cash"}


def test_post_trade_ticker_not_in_cache_returns_404(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post(
            "/api/portfolio/trade",
            json={"ticker": "XYZ", "quantity": 1, "side": "buy"},
        )
    assert resp.status_code == 404
    assert resp.json() == {"detail": "no price available for XYZ"}


def test_get_portfolio_history_includes_post_trade_snapshot(mini_app):
    with TestClient(mini_app) as client:
        client.post(
            "/api/portfolio/trade",
            json={"ticker": "AAPL", "quantity": 1, "side": "buy"},
        )
        resp = client.get("/api/portfolio/history")
    assert resp.status_code == 200
    body = resp.json()
    assert "snapshots" in body
    assert len(body["snapshots"]) >= 1
    snap = body["snapshots"][0]
    assert "recorded_at" in snap
    assert "total_value" in snap


def test_get_portfolio_after_buy_shows_position(mini_app):
    with TestClient(mini_app) as client:
        client.post(
            "/api/portfolio/trade",
            json={"ticker": "AAPL", "quantity": 3, "side": "buy"},
        )
        resp = client.get("/api/portfolio")
    body = resp.json()
    assert body["cash_balance"] == 10000.0 - 3 * 195.0
    assert len(body["positions"]) == 1
    pos = body["positions"][0]
    assert pos["ticker"] == "AAPL"
    assert pos["quantity"] == 3
    assert pos["avg_cost"] == 195.0
    assert pos["current_price"] == 195.0


def test_post_trade_rejects_extra_fields(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post(
            "/api/portfolio/trade",
            json={"ticker": "AAPL", "quantity": 1, "side": "buy", "extra": "no"},
        )
    assert resp.status_code == 422