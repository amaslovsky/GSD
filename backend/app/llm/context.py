"""Build the portfolio context dict the LLM system prompt renders.

Reads from the DB (cash, positions, watchlist, chat history) and joins live
prices from the price cache via the existing service-layer helpers. When no
cache is supplied, prices fall back to per-position `avg_cost` and the
watchlist rows carry `price=None` per Contract C.
"""

from __future__ import annotations

from app import db
from app.market.cache import PriceCache
from app.portfolio.service import get_portfolio
from app.watchlist.service import list_watchlist_with_prices


def build_context(user_id: str = "default", cache: PriceCache | None = None) -> dict:
    """Snapshot of cash, positions (with P&L), watchlist, and recent chat.

    Returns:
        dict with keys: cash_balance, total_value, unrealized_pnl, positions,
        watchlist, recent_messages.
    """
    portfolio = get_portfolio(user_id=user_id, cache=cache)
    watchlist_rows = list_watchlist_with_prices(user_id=user_id, cache=cache)

    recent_messages = [
        {"role": m["role"], "content": m["content"], "actions": m["actions"]}
        for m in db.list_chat_messages(user_id, limit=20)
    ]

    return {
        "cash_balance": portfolio.cash_balance,
        "total_value": portfolio.total_value,
        "unrealized_pnl": portfolio.unrealized_pnl,
        "positions": [
            {
                "ticker": p.ticker,
                "quantity": p.quantity,
                "avg_cost": p.avg_cost,
                "current_price": p.current_price,
                "market_value": p.market_value,
                "unrealized_pnl": p.unrealized_pnl,
                "change_percent": p.change_percent,
            }
            for p in portfolio.positions
        ],
        "watchlist": watchlist_rows,
        "recent_messages": recent_messages,
    }
