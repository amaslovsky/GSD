"""Watchlist service unit tests."""

from __future__ import annotations

import pytest

from app import db
from app.market import PriceCache
from app.watchlist.service import (
    add_ticker,
    list_watchlist_with_prices,
    remove_ticker,
)


def test_list_watchlist_returns_ten_default_tickers_with_prices(db_module):
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    cache.update("GOOGL", 175.0)
    rows = list_watchlist_with_prices(cache=cache)
    tickers = [r["ticker"] for r in rows]
    assert tickers == sorted(tickers)
    assert len(tickers) == 10
    apple = next(r for r in rows if r["ticker"] == "AAPL")
    assert apple["price"] == 195.0
    assert apple["direction"] == "flat"  # first write, no previous price


def test_list_watchlist_with_no_cache_returns_null_prices(db_module):
    rows = list_watchlist_with_prices()
    assert all(r["price"] is None for r in rows)
    assert all(r["direction"] is None for r in rows)
    assert len(rows) == 10


async def test_add_ticker_inserts_and_returns_added(db_module):
    result = await add_ticker("PYPL")
    assert result == {"ticker": "PYPL", "added": True}
    assert "PYPL" in db.get_watchlist_tickers("default")


async def test_add_ticker_duplicate_raises_value_error(db_module):
    await add_ticker("PYPL")
    with pytest.raises(ValueError):
        await add_ticker("PYPL")


async def test_add_ticker_invalid_raises_value_error(db_module):
    with pytest.raises(ValueError):
        await add_ticker("TOO LONG TICKER!!")


async def test_remove_ticker_deletes_and_returns_removed(db_module):
    await add_ticker("PYPL")
    result = await remove_ticker("PYPL")
    assert result == {"ticker": "PYPL", "removed": True}
    assert "PYPL" not in db.get_watchlist_tickers("default")


async def test_remove_ticker_missing_raises_key_error(db_module):
    await remove_ticker("AAPL")  # first remove: success (AAPL in default seed)
    with pytest.raises(KeyError):
        await remove_ticker("AAPL")  # second remove: KeyError


async def test_add_ticker_calls_market_source_add_ticker(db_module):
    calls: list[str] = []

    class FakeSource:
        async def add_ticker(self, ticker: str) -> None:
            calls.append(ticker)

        async def remove_ticker(self, ticker: str) -> None:
            calls.append(f"remove:{ticker}")

    src = FakeSource()
    await add_ticker("PYPL", market_source=src)
    assert calls == ["PYPL"]


async def test_remove_ticker_calls_market_source_remove_ticker(db_module):
    calls: list[str] = []

    class FakeSource:
        async def add_ticker(self, ticker: str) -> None:
            calls.append(f"add:{ticker}")

        async def remove_ticker(self, ticker: str) -> None:
            calls.append(ticker)

    src = FakeSource()
    await remove_ticker("AAPL", market_source=src)
    assert calls == ["AAPL"]


async def test_add_ticker_normalizes_case(db_module):
    result = await add_ticker("pypl")
    assert result["ticker"] == "PYPL"