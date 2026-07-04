"""Watchlist CRUD with market-source sync (Contract C + MARKET_INTERFACE §11)."""

from __future__ import annotations

import re

from app import db
from app.market.cache import PriceCache
from app.market.interface import MarketDataSource

_TICKER_RE = re.compile(r"^[A-Z0-9.\-]{1,10}$")


def _normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def list_watchlist_with_prices(
    user_id: str = "default",
    cache: PriceCache | None = None,
) -> list[dict]:
    """One row per ticker with price/change_percent/direction per Contract C."""
    tickers = db.get_watchlist_tickers(user_id)
    rows: list[dict] = []
    for ticker in tickers:
        update = cache.get(ticker) if cache is not None else None
        if update is None:
            rows.append(
                {"ticker": ticker, "price": None, "change_percent": None, "direction": None}
            )
        else:
            rows.append(
                {
                    "ticker": ticker,
                    "price": update.price,
                    "change_percent": update.change_percent,
                    "direction": update.direction,
                }
            )
    return rows


async def add_ticker(
    ticker: str,
    user_id: str = "default",
    market_source: MarketDataSource | None = None,
) -> dict:
    """Validate, insert, sync market source. Raises ValueError on duplicate."""
    tk = _normalize_ticker(ticker)
    if not _TICKER_RE.match(tk):
        raise ValueError("invalid ticker")
    inserted = db.add_watchlist_ticker(user_id, tk)
    if not inserted:
        raise ValueError(f"{tk} already on watchlist")
    if market_source is not None:
        await market_source.add_ticker(tk)
    return {"ticker": tk, "added": True}


async def remove_ticker(
    ticker: str,
    user_id: str = "default",
    market_source: MarketDataSource | None = None,
) -> dict:
    """Delete, sync market source. Raises KeyError when absent."""
    tk = _normalize_ticker(ticker)
    removed = db.remove_watchlist_ticker(user_id, tk)
    if not removed:
        raise KeyError(tk)
    if market_source is not None:
        await market_source.remove_ticker(tk)
    return {"ticker": tk, "removed": True}