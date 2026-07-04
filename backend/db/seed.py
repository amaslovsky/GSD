"""Idempotent seed data for the FinAlly database."""

from datetime import datetime, timezone
import uuid

DEFAULT_USER_ID = "default"
DEFAULT_TICKERS = ("AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def seed(conn) -> None:
    """Insert default user profile and watchlist tickers. No-op if already present."""
    conn.execute(
        "INSERT OR IGNORE INTO users_profile (id, cash_balance, created_at) VALUES (?, ?, ?)",
        (DEFAULT_USER_ID, 10000.0, _now()),
    )
    for ticker in DEFAULT_TICKERS:
        conn.execute(
            "INSERT OR IGNORE INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
            (str(uuid.uuid4()), DEFAULT_USER_ID, ticker, _now()),
        )
    conn.commit()
