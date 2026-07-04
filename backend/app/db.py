"""SQLite connection and helper functions for FinAlly.

Single in-process sqlite3.Connection per process, opened with check_same_thread=False
so FastAPI's threadpool can share it. A threading.RLock serializes writes; reads are
lock-free because each statement runs in its own transaction. Schema is loaded lazily
the first time get_connection() is called.

DB_PATH is resolved from FINALLY_DB_PATH env var, defaulting to <repo>/db/finally.db
where <repo> is two parents above this file's parent's parent.
"""

from datetime import datetime, timezone
import os
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Iterator

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_DB_PATH = _REPO_ROOT / "db" / "finally.db"

DB_PATH: Path = Path(os.environ.get("FINALLY_DB_PATH", str(_DEFAULT_DB_PATH)))

_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"

_write_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
_initialized: bool = False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _open_connection(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _load_schema(conn: sqlite3.Connection) -> None:
    sql = _SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(sql)


def init_db(db_path: Path | None = None) -> None:
    """Create DB at db_path, run schema, run seed. Idempotent."""
    global _conn, _initialized
    target = Path(db_path) if db_path is not None else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with _write_lock:
        if _conn is None:
            _conn = _open_connection(target)
        _load_schema(_conn)
        from db.seed import seed
        seed(_conn)
        _initialized = True


def get_connection() -> sqlite3.Connection:
    """Return the process-wide connection, initializing the schema on first call."""
    global _conn, _initialized
    if _conn is None or not _initialized:
        init_db()
    assert _conn is not None and _initialized
    return _conn


def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def _rows_to_dicts(rows) -> list[dict]:
    return [dict(r) for r in rows]


# ---------- users_profile ----------

def get_user_profile(user_id: str = "default") -> dict | None:
    row = get_connection().execute(
        "SELECT id, cash_balance, created_at FROM users_profile WHERE id = ?", (user_id,)
    ).fetchone()
    return _row_to_dict(row)


def get_cash_balance(user_id: str = "default") -> float:
    row = get_connection().execute(
        "SELECT cash_balance FROM users_profile WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        return 0.0
    return float(row["cash_balance"])


def set_cash_balance(user_id: str, balance: float) -> None:
    with _write_lock:
        conn = get_connection()
        existing = conn.execute(
            "SELECT id FROM users_profile WHERE id = ?", (user_id,)
        ).fetchone()
        if existing is None:
            conn.execute(
                "INSERT INTO users_profile (id, cash_balance, created_at) VALUES (?, ?, ?)",
                (user_id, balance, _now()),
            )
        else:
            conn.execute(
                "UPDATE users_profile SET cash_balance = ? WHERE id = ?", (balance, user_id)
            )


# ---------- positions ----------

def get_positions(user_id: str = "default") -> list[dict]:
    rows = get_connection().execute(
        "SELECT id, user_id, ticker, quantity, avg_cost, updated_at "
        "FROM positions WHERE user_id = ? ORDER BY ticker",
        (user_id,),
    ).fetchall()
    return _rows_to_dicts(rows)


def get_position(user_id: str, ticker: str) -> dict | None:
    row = get_connection().execute(
        "SELECT id, user_id, ticker, quantity, avg_cost, updated_at "
        "FROM positions WHERE user_id = ? AND ticker = ?",
        (user_id, ticker),
    ).fetchone()
    return _row_to_dict(row)


def add_position(user_id: str, ticker: str, quantity: float, avg_cost: float) -> None:
    with _write_lock:
        conn = get_connection()
        conn.execute(
            "INSERT INTO positions (id, user_id, ticker, quantity, avg_cost, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), user_id, ticker, quantity, avg_cost, _now()),
        )


def upsert_position(user_id: str, ticker: str, quantity: float, avg_cost: float) -> None:
    with _write_lock:
        conn = get_connection()
        conn.execute(
            "INSERT INTO positions (id, user_id, ticker, quantity, avg_cost, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id, ticker) DO UPDATE SET "
            "  quantity = excluded.quantity, "
            "  avg_cost = excluded.avg_cost, "
            "  updated_at = excluded.updated_at",
            (str(uuid.uuid4()), user_id, ticker, quantity, avg_cost, _now()),
        )


def delete_position(user_id: str, ticker: str) -> None:
    with _write_lock:
        get_connection().execute(
            "DELETE FROM positions WHERE user_id = ? AND ticker = ?", (user_id, ticker)
        )


# ---------- watchlist ----------

def list_watchlist(user_id: str = "default") -> list[dict]:
    rows = get_connection().execute(
        "SELECT id, user_id, ticker, added_at FROM watchlist "
        "WHERE user_id = ? ORDER BY ticker",
        (user_id,),
    ).fetchall()
    return _rows_to_dicts(rows)


def get_watchlist_tickers(user_id: str = "default") -> list[str]:
    rows = get_connection().execute(
        "SELECT ticker FROM watchlist WHERE user_id = ? ORDER BY ticker", (user_id,)
    ).fetchall()
    return [r["ticker"] for r in rows]


def add_watchlist_ticker(user_id: str, ticker: str) -> bool:
    with _write_lock:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
                (str(uuid.uuid4()), user_id, ticker, _now()),
            )
            return True
        except sqlite3.IntegrityError:
            return False


def remove_watchlist_ticker(user_id: str, ticker: str) -> bool:
    with _write_lock:
        cur = get_connection().execute(
            "DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker)
        )
        return cur.rowcount > 0


# ---------- trades ----------

def record_trade(user_id: str, ticker: str, side: str, quantity: float, price: float) -> str:
    trade_id = str(uuid.uuid4())
    with _write_lock:
        get_connection().execute(
            "INSERT INTO trades (id, user_id, ticker, side, quantity, price, executed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (trade_id, user_id, ticker, side, quantity, price, _now()),
        )
    return trade_id


def list_trades(user_id: str = "default", limit: int = 100) -> list[dict]:
    rows = get_connection().execute(
        "SELECT id, user_id, ticker, side, quantity, price, executed_at "
        "FROM trades WHERE user_id = ? ORDER BY executed_at DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return _rows_to_dicts(rows)


# ---------- portfolio_snapshots ----------

def record_snapshot(user_id: str, total_value: float) -> str:
    snap_id = str(uuid.uuid4())
    with _write_lock:
        get_connection().execute(
            "INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) "
            "VALUES (?, ?, ?, ?)",
            (snap_id, user_id, total_value, _now()),
        )
    return snap_id


def list_snapshots(user_id: str = "default") -> list[dict]:
    rows = get_connection().execute(
        "SELECT id, user_id, total_value, recorded_at FROM portfolio_snapshots "
        "WHERE user_id = ? ORDER BY recorded_at",
        (user_id,),
    ).fetchall()
    return _rows_to_dicts(rows)


# ---------- chat_messages ----------

def add_chat_message(user_id: str, role: str, content: str, actions: str | None) -> str:
    msg_id = str(uuid.uuid4())
    with _write_lock:
        get_connection().execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (msg_id, user_id, role, content, actions, _now()),
        )
    return msg_id


def list_chat_messages(user_id: str = "default", limit: int = 20) -> list[dict]:
    rows = get_connection().execute(
        "SELECT id, user_id, role, content, actions, created_at FROM chat_messages "
        "WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    # Reverse so callers receive chronological order.
    return list(reversed(_rows_to_dicts(rows)))
