"""Watchlist service. Phase 3 (LLM) will await add_ticker/remove_ticker."""

from app.watchlist.service import (
    add_ticker,
    list_watchlist_with_prices,
    remove_ticker,
)

__all__ = ["add_ticker", "remove_ticker", "list_watchlist_with_prices"]