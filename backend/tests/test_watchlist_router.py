"""Watchlist router tests using a mini FastAPI app."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db as db_mod
from app.market import PriceCache
from app.routers.watchlist import router as watchlist_router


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
    db_mod.DB_PATH = tmp_path / "finally.db"
    db_mod._conn = None
    db_mod._initialized = False
    importlib.reload(db_mod)
    db_mod.init_db()

    app = FastAPI()
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    cache.update("GOOGL", 175.0)
    app.state.price_cache = cache
    app.state.market_source = FakeMarketSource()
    app.include_router(watchlist_router)
    return app


def test_get_watchlist_returns_ten_tickers_with_prices(mini_app):
    with TestClient(mini_app) as client:
        resp = client.get("/api/watchlist")
    assert resp.status_code == 200
    body = resp.json()
    assert "watchlist" in body
    assert len(body["watchlist"]) == 10
    apple = next(r for r in body["watchlist"] if r["ticker"] == "AAPL")
    assert apple["price"] == 195.0


def test_post_watchlist_adds_and_calls_market_source(mini_app):
    with TestClient(mini_app) as client:
        resp = client.post("/api/watchlist", json={"ticker": "PYPL"})
    assert resp.status_code == 200
    assert resp.json() == {"ticker": "PYPL", "added": True}
    src: FakeMarketSource = mini_app.state.market_source
    assert src.added == ["PYPL"]


def test_post_watchlist_duplicate_returns_400(mini_app):
    with TestClient(mini_app) as client:
        first = client.post("/api/watchlist", json={"ticker": "PYPL"})
        second = client.post("/api/watchlist", json={"ticker": "PYPL"})
    assert first.status_code == 200
    assert second.status_code == 400
    assert "PYPL" in second.json()["detail"]


def test_delete_watchlist_removes_and_calls_market_source(mini_app):
    with TestClient(mini_app) as client:
        resp = client.delete("/api/watchlist/AAPL")
    assert resp.status_code == 200
    assert resp.json() == {"ticker": "AAPL", "removed": True}
    src: FakeMarketSource = mini_app.state.market_source
    assert src.removed == ["AAPL"]


def test_delete_watchlist_missing_returns_404(mini_app):
    with TestClient(mini_app) as client:
        first = client.delete("/api/watchlist/AAPL")  # success
        second = client.delete("/api/watchlist/AAPL")  # not present
    assert first.status_code == 200
    assert second.status_code == 404
    assert "AAPL" in second.json()["detail"]


def test_delete_watchlist_uppercases_ticker_in_path(mini_app):
    with TestClient(mini_app) as client:
        resp = client.delete("/api/watchlist/aapl")
    assert resp.status_code == 200
    assert resp.json()["ticker"] == "AAPL"