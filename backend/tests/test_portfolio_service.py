"""Portfolio service unit tests: trade executor, valuation, history."""

from __future__ import annotations

from app import db
from app.market import PriceCache
from app.portfolio.service import (
    PriceUnavailable,
    TradeError,
    execute_trade,
    get_history,
    get_portfolio,
)


def _seed_default_cache() -> PriceCache:
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    cache.update("GOOGL", 175.0)
    cache.update("MSFT", 420.0)
    return cache


def test_buy_deducts_cash_and_creates_position(db_module):
    cache = _seed_default_cache()
    resp = execute_trade("AAPL", 5, "buy", cache=cache)
    assert resp.side == "buy"
    assert resp.ticker == "AAPL"
    assert resp.quantity == 5
    assert resp.price == 195.0
    assert resp.cash_balance_after == 10000.0 - 5 * 195.0

    pos = db.get_position("default", "AAPL")
    assert pos is not None
    assert pos["quantity"] == 5
    assert pos["avg_cost"] == 195.0

    cash = db.get_cash_balance("default")
    assert cash == 10000.0 - 5 * 195.0


def test_buy_with_insufficient_cash_raises(db_module):
    cache = _seed_default_cache()
    cache.update("BRKB", 500.0)
    with __import__("pytest").raises(TradeError) as exc_info:
        execute_trade("BRKB", 1000, "buy", cache=cache)
    assert "insufficient cash" in str(exc_info.value)


def test_buy_with_no_price_in_cache_raises_price_unavailable(db_module):
    cache = PriceCache()
    with __import__("pytest").raises(PriceUnavailable):
        execute_trade("XYZ", 1, "buy", cache=cache)


def test_sell_more_than_owned_raises(db_module):
    cache = _seed_default_cache()
    execute_trade("AAPL", 2, "buy", cache=cache)
    with __import__("pytest").raises(TradeError) as exc_info:
        execute_trade("AAPL", 5, "sell", cache=cache)
    assert "insufficient shares" in str(exc_info.value)


def test_sell_exact_quantity_deletes_position(db_module):
    cache = _seed_default_cache()
    execute_trade("AAPL", 4, "buy", cache=cache)
    resp = execute_trade("AAPL", 4, "sell", cache=cache)
    assert resp.cash_balance_after == 10000.0  # full round trip
    assert db.get_position("default", "AAPL") is None


def test_sell_partial_keeps_position_with_unchanged_avg_cost(db_module):
    cache = _seed_default_cache()
    execute_trade("AAPL", 10, "buy", cache=cache)  # 10 @ 195
    cache.update("AAPL", 200.0)  # price drifts up
    resp = execute_trade("AAPL", 3, "sell", cache=cache)
    assert resp.price == 200.0
    pos = db.get_position("default", "AAPL")
    assert pos is not None
    assert pos["quantity"] == 7
    assert pos["avg_cost"] == 195.0  # avg_cost unchanged on sell


def test_two_buys_weighted_average_avg_cost(db_module):
    cache = PriceCache()
    cache.update("X", 100.0)
    execute_trade("X", 5, "buy", cache=cache)
    cache.update("X", 200.0)
    execute_trade("X", 5, "buy", cache=cache)
    pos = db.get_position("default", "X")
    assert pos is not None
    assert pos["quantity"] == 10
    assert pos["avg_cost"] == 150.0


def test_trade_records_portfolio_snapshot(db_module):
    cache = _seed_default_cache()
    execute_trade("AAPL", 5, "buy", cache=cache)
    snaps = db.list_snapshots("default")
    assert len(snaps) >= 1
    latest = snaps[-1]
    # After buying 5 @ 195 = 975 of AAPL, cash=9025; total stays 10000 because
    # market value of position equals cost basis (no price drift yet).
    assert latest["total_value"] == 10000.0


def test_record_snapshot_now_writes_a_row(db_module):
    cache = _seed_default_cache()
    from app.snapshots import record_snapshot_now
    snap_id = record_snapshot_now(cache=cache)
    rows = db.list_snapshots("default")
    assert any(r["id"] == snap_id for r in rows)


def test_get_portfolio_empty_state(db_module):
    cache = _seed_default_cache()
    p = get_portfolio(cache=cache)
    assert p.cash_balance == 10000.0
    assert p.total_value == 10000.0
    assert p.unrealized_pnl == 0.0
    assert p.positions == []


def test_get_portfolio_after_buy_total_value_unchanged_at_cost(db_module):
    cache = _seed_default_cache()
    execute_trade("AAPL", 5, "buy", cache=cache)
    p = get_portfolio(cache=cache)
    assert p.cash_balance == 10000.0 - 5 * 195.0
    assert len(p.positions) == 1
    pos = p.positions[0]
    assert pos.ticker == "AAPL"
    assert pos.quantity == 5
    assert pos.avg_cost == 195.0
    assert pos.current_price == 195.0
    assert pos.market_value == 5 * 195.0
    assert pos.unrealized_pnl == 0.0
    assert p.total_value == 10000.0


def test_get_portfolio_with_price_drift_shows_pnl(db_module):
    cache = _seed_default_cache()
    execute_trade("AAPL", 5, "buy", cache=cache)
    cache.update("AAPL", 205.0)  # +$10/share
    p = get_portfolio(cache=cache)
    assert p.unrealized_pnl == 5 * 10.0
    assert p.total_value == 10000.0 + 5 * 10.0
    assert p.positions[0].change_percent == pytest_approx(10.0 / 195.0 * 100)


def test_get_portfolio_without_cache_uses_avg_cost(db_module):
    cache = _seed_default_cache()
    execute_trade("AAPL", 5, "buy", cache=cache)
    p = get_portfolio()  # no cache
    assert p.positions[0].current_price == 195.0
    assert p.positions[0].market_value == 5 * 195.0


def test_get_history_returns_snapshots_in_chronological_order(db_module):
    cache = _seed_default_cache()
    execute_trade("AAPL", 1, "buy", cache=cache)
    execute_trade("MSFT", 1, "buy", cache=cache)
    h = get_history()
    times = [s["recorded_at"] for s in h.snapshots]
    assert times == sorted(times)
    assert len(h.snapshots) >= 2


def test_execute_trade_normalizes_ticker_case(db_module):
    cache = _seed_default_cache()
    resp = execute_trade("aapl", 1, "buy", cache=cache)
    assert resp.ticker == "AAPL"
    assert db.get_position("default", "AAPL") is not None


# Local helper to avoid importing pytest at module top.
def pytest_approx(value):
    import pytest
    return pytest.approx(value)