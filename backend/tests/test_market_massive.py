"""MassiveDataSource tests. Mocks the massive SDK so we don't need a network call."""

import asyncio
import importlib
import sys
import types
from types import SimpleNamespace

import pytest

from app.market import PriceCache
from app.market.massive_client import MassiveDataSource


def _install_massive_sdk(monkeypatch):
    """Inject a fake `massive` package with RESTClient + SnapshotMarketType."""
    massive = types.ModuleType("massive")
    rest = types.ModuleType("massive.rest")
    rest_models = types.ModuleType("massive.rest.models")

    class _MarketType:
        STOCKS = "stocks"

    rest_models.SnapshotMarketType = _MarketType

    class _FakeRESTClient:
        def __init__(self, api_key=None):
            self.api_key = api_key
            self.snapshots_by_call: list[list] = []
            self.raise_on_call: list[Exception] = []

        def get_snapshot_all(self, market_type=None, tickers=None, **kwargs):
            if self.raise_on_call:
                raise self.raise_on_call.pop(0)
            return self.snapshots_by_call.pop(0)

    massive.RESTClient = _FakeRESTClient
    monkeypatch.setitem(sys.modules, "massive", massive)
    monkeypatch.setitem(sys.modules, "massive.rest", rest)
    monkeypatch.setitem(sys.modules, "massive.rest.models", rest_models)
    return _FakeRESTClient


def _make_snapshot(ticker: str, day_close: float | None, last_trade_price: float | None, timestamp_ms: int | None):
    return SimpleNamespace(
        ticker=ticker,
        day=SimpleNamespace(close=day_close) if day_close is not None else None,
        last_trade=SimpleNamespace(price=last_trade_price, timestamp=timestamp_ms) if (last_trade_price is not None or timestamp_ms is not None) else None,
    )


@pytest.mark.asyncio
async def test_start_does_immediate_poll_so_cache_has_prices(monkeypatch):
    _install_massive_sdk(monkeypatch)
    cache = PriceCache()
    source = MassiveDataSource(api_key="k", cache=cache, poll_interval=10.0)
    monkeypatch.setattr(source, "_fetch_blocking", lambda: [
        _make_snapshot("AAPL", 195.0, None, None),
        _make_snapshot("MSFT", 420.0, None, None),
    ])
    await source.start(["AAPL", "MSFT"])
    assert cache.get_price("AAPL") == 195.0
    assert cache.get_price("MSFT") == 420.0
    await source.stop()


@pytest.mark.asyncio
async def test_subsequent_poll_updates_cache_with_new_prices(monkeypatch):
    _install_massive_sdk(monkeypatch)
    cache = PriceCache()
    source = MassiveDataSource(api_key="k", cache=cache, poll_interval=0.05)
    snapshots = [
        [_make_snapshot("AAPL", 195.0, None, None)],
        [_make_snapshot("AAPL", 196.5, None, None)],
    ]
    monkeypatch.setattr(source, "_fetch_blocking", lambda: snapshots.pop(0))
    await source.start(["AAPL"])
    assert cache.get_price("AAPL") == 195.0
    await asyncio.sleep(0.15)
    assert cache.get_price("AAPL") == 196.5
    await source.stop()


@pytest.mark.asyncio
async def test_poll_exception_does_not_kill_loop(monkeypatch):
    _install_massive_sdk(monkeypatch)
    cache = PriceCache()
    source = MassiveDataSource(api_key="k", cache=cache, poll_interval=0.05)
    responses = [
        Exception("boom"),
        [_make_snapshot("AAPL", 200.0, None, None)],
    ]

    def fetch():
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(source, "_fetch_blocking", fetch)
    await source.start(["AAPL"])
    # First call (immediate) raised → no price yet. Loop survived and recovered.
    assert cache.get_price("AAPL") is None
    await asyncio.sleep(0.15)
    assert cache.get_price("AAPL") == 200.0
    await source.stop()


@pytest.mark.asyncio
async def test_snapshot_with_no_usable_price_is_skipped(monkeypatch):
    _install_massive_sdk(monkeypatch)
    cache = PriceCache()
    source = MassiveDataSource(api_key="k", cache=cache, poll_interval=10.0)
    monkeypatch.setattr(source, "_fetch_blocking", lambda: [
        _make_snapshot("BAD", None, None, None),
        _make_snapshot("AAPL", 195.0, None, None),
    ])
    await source.start(["BAD", "AAPL"])
    assert cache.get_price("BAD") is None
    assert cache.get_price("AAPL") == 195.0
    await source.stop()


@pytest.mark.asyncio
async def test_add_ticker_appears_in_next_poll(monkeypatch):
    _install_massive_sdk(monkeypatch)
    cache = PriceCache()
    source = MassiveDataSource(api_key="k", cache=cache, poll_interval=0.05)
    snapshots = [
        [_make_snapshot("AAPL", 195.0, None, None)],
        [_make_snapshot("AAPL", 196.0, None, None), _make_snapshot("MSFT", 420.0, None, None)],
    ]
    monkeypatch.setattr(source, "_fetch_blocking", lambda: snapshots.pop(0))
    await source.start(["AAPL"])
    await source.add_ticker("MSFT")
    await asyncio.sleep(0.15)
    assert cache.get_price("MSFT") == 420.0
    await source.stop()


@pytest.mark.asyncio
async def test_remove_ticker_clears_cache(monkeypatch):
    _install_massive_sdk(monkeypatch)
    cache = PriceCache()
    source = MassiveDataSource(api_key="k", cache=cache, poll_interval=10.0)
    monkeypatch.setattr(source, "_fetch_blocking", lambda: [
        _make_snapshot("AAPL", 195.0, None, None),
        _make_snapshot("MSFT", 420.0, None, None),
    ])
    await source.start(["AAPL", "MSFT"])
    await source.remove_ticker("AAPL")
    assert cache.get_price("AAPL") is None
    assert cache.get_price("MSFT") == 420.0
    await source.stop()


@pytest.mark.asyncio
async def test_stop_is_idempotent(monkeypatch):
    _install_massive_sdk(monkeypatch)
    cache = PriceCache()
    source = MassiveDataSource(api_key="k", cache=cache, poll_interval=10.0)
    monkeypatch.setattr(source, "_fetch_blocking", lambda: [])
    await source.start(["AAPL"])
    await source.stop()
    await source.stop()


@pytest.mark.asyncio
async def test_extract_price_prefers_day_close_over_last_trade():
    from app.market.massive_client import _extract_price
    snap = SimpleNamespace(
        day=SimpleNamespace(close=190.0),
        last_trade=SimpleNamespace(price=191.0, timestamp=1),
    )
    assert _extract_price(snap) == 190.0

    snap2 = SimpleNamespace(day=None, last_trade=SimpleNamespace(price=191.0, timestamp=1))
    assert _extract_price(snap2) == 191.0

    snap3 = SimpleNamespace(day=SimpleNamespace(close=None), last_trade=None)
    assert _extract_price(snap3) is None


def test_extract_timestamp_ms():
    from app.market.massive_client import _extract_timestamp_ms
    snap = SimpleNamespace(last_trade=SimpleNamespace(price=1.0, timestamp=1700000000000))
    assert _extract_timestamp_ms(snap) == 1700000000000
    snap2 = SimpleNamespace(last_trade=None)
    assert _extract_timestamp_ms(snap2) is None