"""Trade execution and portfolio valuation. Contract D rules.

Concurrency: `execute_trade` reads the price from `cache` first (lock-free read),
then calls DB helpers which serialize writes via the DB module's threading.RLock.
Between the price read and the write lock the price may tick a fraction; for a
market simulator with sub-cent moves this is acceptable per MARKET_INTERFACE §9.
"""

from __future__ import annotations

from app import db
from app.market.cache import PriceCache
from app.portfolio.models import HistoryOut, PortfolioOut, PositionOut, TradeResponse
from app.snapshots import record_snapshot_now


class TradeError(Exception):
    """Raised when a trade fails validation. Mapped to HTTP 400 by the router."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class PriceUnavailable(Exception):
    """Raised when no current price exists for a ticker. Mapped to HTTP 404."""

    def __init__(self, ticker: str) -> None:
        super().__init__(ticker)
        self.ticker = ticker

    def __str__(self) -> str:
        return f"no price available for {self.ticker}"


def _normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def execute_trade(
    ticker: str,
    quantity: float,
    side: str,
    user_id: str = "default",
    cache: PriceCache | None = None,
) -> TradeResponse:
    """Validate, execute at cache price, persist, snapshot.

    Raises TradeError for validation failures and PriceUnavailable when the
    cache has no price for the ticker.
    """
    if cache is None:
        raise TradeError("price cache unavailable")
    if quantity <= 0:
        raise TradeError("quantity must be positive")
    if side not in ("buy", "sell"):
        raise TradeError("side must be 'buy' or 'sell'")

    tk = _normalize_ticker(ticker)
    price = cache.get_price(tk)
    if price is None:
        raise PriceUnavailable(tk)

    cost = quantity * price

    if side == "buy":
        cash = db.get_cash_balance(user_id)
        if cash < cost:
            raise TradeError("insufficient cash")
        db.set_cash_balance(user_id, cash - cost)
        existing = db.get_position(user_id, tk)
        if existing is not None:
            new_qty = existing["quantity"] + quantity
            new_avg = (existing["quantity"] * existing["avg_cost"] + quantity * price) / new_qty
        else:
            new_qty = quantity
            new_avg = price
        db.upsert_position(user_id, tk, new_qty, new_avg)
    else:  # sell
        existing = db.get_position(user_id, tk)
        if existing is None:
            raise TradeError("insufficient shares")
        if existing["quantity"] < quantity:
            raise TradeError("insufficient shares")
        cash = db.get_cash_balance(user_id)
        db.set_cash_balance(user_id, cash + cost)
        new_qty = existing["quantity"] - quantity
        if new_qty == 0:
            db.delete_position(user_id, tk)
        else:
            db.upsert_position(user_id, tk, new_qty, existing["avg_cost"])

    trade_id = db.record_trade(user_id, tk, side, quantity, price)
    cash_after = db.get_cash_balance(user_id)
    executed_at = _fetch_trade_executed_at(trade_id)

    record_snapshot_now(user_id=user_id, cache=cache)

    return TradeResponse(
        trade_id=trade_id,
        ticker=tk,
        side=side,  # type: ignore[arg-type]
        quantity=quantity,
        price=price,
        cash_balance_after=cash_after,
        executed_at=executed_at,
    )


def get_portfolio(user_id: str = "default", cache: PriceCache | None = None) -> PortfolioOut:
    """Cash, positions valued from `cache` (fallback: avg_cost), totals."""
    cash = db.get_cash_balance(user_id)
    raw_positions = db.get_positions(user_id)

    out: list[PositionOut] = []
    market_value_sum = 0.0
    cost_basis_sum = 0.0
    for p in raw_positions:
        cache_price = cache.get_price(p["ticker"]) if cache is not None else None
        current_price = cache_price if cache_price is not None else p["avg_cost"]
        market_value = p["quantity"] * current_price
        cost_basis = p["quantity"] * p["avg_cost"]
        unrealized_pnl = market_value - cost_basis
        change_percent = (
            ((current_price - p["avg_cost"]) / p["avg_cost"] * 100) if p["avg_cost"] else 0.0
        )
        out.append(
            PositionOut(
                ticker=p["ticker"],
                quantity=p["quantity"],
                avg_cost=p["avg_cost"],
                current_price=current_price,
                market_value=market_value,
                unrealized_pnl=unrealized_pnl,
                change_percent=change_percent,
            )
        )
        market_value_sum += market_value
        cost_basis_sum += cost_basis

    return PortfolioOut(
        cash_balance=cash,
        total_value=cash + market_value_sum,
        unrealized_pnl=market_value_sum - cost_basis_sum,
        positions=out,
    )


def get_history(user_id: str = "default") -> HistoryOut:
    """Portfolio value snapshots in chronological order."""
    rows = db.list_snapshots(user_id)
    snapshots = [{"recorded_at": r["recorded_at"], "total_value": r["total_value"]} for r in rows]
    return HistoryOut(snapshots=snapshots)


def _fetch_trade_executed_at(trade_id: str) -> str:
    """Look up the executed_at timestamp written by record_trade."""
    conn = db.get_connection()
    row = conn.execute(
        "SELECT executed_at FROM trades WHERE id = ?", (trade_id,)
    ).fetchone()
    if row is None:
        return _now()
    return row["executed_at"]


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()