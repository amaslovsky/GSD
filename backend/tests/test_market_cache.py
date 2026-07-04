"""PriceCache unit tests."""

import time

from app.market import PriceCache, PriceUpdate


def test_update_adds_ticker_and_get_returns_it():
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    snap = cache.get("AAPL")
    assert snap is not None
    assert snap.ticker == "AAPL"
    assert snap.price == 195.0


def test_second_update_sets_previous_price_to_first_price():
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    cache.update("AAPL", 196.0)
    snap = cache.get("AAPL")
    assert snap is not None
    assert snap.price == 196.0
    assert snap.previous_price == 195.0
    assert snap.change == 1.0
    assert snap.direction == "up"


def test_flat_price_yields_zero_change_and_flat_direction():
    cache = PriceCache()
    cache.update("AAPL", 0.0)
    cache.update("AAPL", 0.0)
    snap = cache.get("AAPL")
    assert snap is not None
    assert snap.previous_price == 0.0
    assert snap.change == 0.0
    assert snap.change_percent == 0.0
    assert snap.direction == "flat"


def test_remove_clears_ticker():
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    assert cache.get("AAPL") is not None
    cache.remove("AAPL")
    assert cache.get("AAPL") is None
    assert cache.get_price("AAPL") is None


def test_version_increments_on_update_and_remove_not_on_get():
    cache = PriceCache()
    v0 = cache.version
    cache.update("AAPL", 195.0)
    v1 = cache.version
    assert v1 == v0 + 1
    cache.update("AAPL", 196.0)
    v2 = cache.version
    assert v2 == v1 + 1
    _ = cache.get("AAPL")
    assert cache.version == v2
    cache.remove("AAPL")
    v3 = cache.version
    assert v3 == v2 + 1


def test_get_all_returns_snapshot_isolated_from_internal_state():
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    cache.update("MSFT", 420.0)
    snapshot = cache.get_all()
    assert set(snapshot.keys()) == {"AAPL", "MSFT"}
    assert isinstance(snapshot["AAPL"], PriceUpdate)

    # Mutating the snapshot dict must not affect cache state.
    snapshot.pop("AAPL")
    snapshot["FAKE"] = PriceUpdate("FAKE", 1.0, 0.0, time.time())
    fresh = cache.get_all()
    assert set(fresh.keys()) == {"AAPL", "MSFT"}


def test_update_with_explicit_timestamp_uses_it():
    cache = PriceCache()
    cache.update("AAPL", 195.0, timestamp=1234567890.5)
    snap = cache.get("AAPL")
    assert snap is not None
    assert snap.timestamp == 1234567890.5