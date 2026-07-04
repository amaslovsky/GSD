"""Snapshot recorder tests: synchronous helper and background loop."""

from __future__ import annotations

import asyncio

import pytest

from app import db
from app.market import PriceCache
from app.snapshots import compute_total_value, record_snapshot_now, snapshot_loop


def test_compute_total_value_with_no_positions_equals_cash(db_module):
    cache = PriceCache()
    assert compute_total_value(cache=cache) == 10000.0


def test_compute_total_value_with_position_uses_cache_price(db_module):
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    db.upsert_position("default", "AAPL", 5, 190.0)
    # 5 * 195 = 975 + 10000 cash
    assert compute_total_value(cache=cache) == 10000.0 + 975.0


def test_compute_total_value_falls_back_to_avg_cost_when_no_price(db_module):
    db.upsert_position("default", "AAPL", 5, 190.0)
    cache = PriceCache()  # empty
    # 5 * 190 (avg_cost) + 10000 cash
    assert compute_total_value(cache=cache) == 10000.0 + 5 * 190.0


async def test_snapshot_loop_writes_at_least_two_rows(db_module):
    cache = PriceCache()
    cache.update("AAPL", 195.0)
    task = asyncio.create_task(snapshot_loop(cache, interval=0.05))
    try:
        await asyncio.sleep(0.2)
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    rows = db.list_snapshots("default")
    assert len(rows) >= 2


async def test_snapshot_loop_survives_exceptions_in_record(db_module, monkeypatch):
    """If record_snapshot_now raises, the loop logs and continues on the next tick."""
    cache = PriceCache()
    cache.update("AAPL", 195.0)

    # Patch record_snapshot_now in the snapshots module to fail the first call.
    real = record_snapshot_now
    call_count = {"n": 0}

    def flaky(user_id="default", cache=None):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("simulated transient failure")
        return real(user_id=user_id, cache=cache)

    import app.snapshots as snap_mod
    monkeypatch.setattr(snap_mod, "record_snapshot_now", flaky)

    # Re-bind the name snapshot_loop captured at import time.
    monkeypatch.setattr(snap_mod, "record_snapshot_now", flaky, raising=True)

    task = asyncio.create_task(snapshot_loop(cache, interval=0.05))
    try:
        await asyncio.sleep(0.2)
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    rows = db.list_snapshots("default")
    # At least one row recorded by the second call (after the first failed).
    assert call_count["n"] >= 2
    assert len(rows) >= 1