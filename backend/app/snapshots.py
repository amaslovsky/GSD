"""Background portfolio snapshot recorder (Contract D: every 30s)."""

from __future__ import annotations

import asyncio
import logging

from app import db
from app.market.cache import PriceCache

logger = logging.getLogger(__name__)


def compute_total_value(user_id: str = "default", cache: PriceCache | None = None) -> float:
    """cash + sum(qty * price). Cache fallback: avg_cost (per MARKET_INTERFACE §9)."""
    cash = db.get_cash_balance(user_id)
    total = cash
    for pos in db.get_positions(user_id):
        price = cache.get_price(pos["ticker"]) if cache is not None else None
        if price is None:
            price = pos["avg_cost"]
        total += pos["quantity"] * price
    return total


def record_snapshot_now(user_id: str = "default", cache: PriceCache | None = None) -> str:
    """Synchronous helper called from execute_trade after each fill."""
    total = compute_total_value(user_id=user_id, cache=cache)
    return db.record_snapshot(user_id, total)


async def snapshot_loop(
    cache: PriceCache,
    interval: float = 30.0,
    user_id: str = "default",
) -> None:
    """Record a snapshot every `interval` seconds. Catches exceptions so it doesn't die."""
    while True:
        try:
            record_snapshot_now(user_id=user_id, cache=cache)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("snapshot loop iteration failed: %s", exc)
        await asyncio.sleep(interval)