"""Schema shape and PRAGMA foreign_keys tests."""

EXPECTED_TABLES = {
    "users_profile",
    "watchlist",
    "positions",
    "trades",
    "portfolio_snapshots",
    "chat_messages",
}


def test_all_six_tables_present(db_module) -> None:
    conn = db_module.get_connection()
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = {r["name"] for r in rows}
    assert EXPECTED_TABLES.issubset(names), f"missing tables: {EXPECTED_TABLES - names}"


def test_users_profile_columns(db_module) -> None:
    conn = db_module.get_connection()
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users_profile)").fetchall()}
    assert cols == {"id", "cash_balance", "created_at"}


def test_watchlist_columns_and_unique(db_module) -> None:
    conn = db_module.get_connection()
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(watchlist)").fetchall()}
    assert cols == {"id", "user_id", "ticker", "added_at"}
    indexes = conn.execute("PRAGMA index_list(watchlist)").fetchall()
    unique_idx = [i for i in indexes if i["unique"] == 1]
    assert unique_idx, "watchlist should have a unique index"


def test_positions_columns(db_module) -> None:
    conn = db_module.get_connection()
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(positions)").fetchall()}
    assert cols == {"id", "user_id", "ticker", "quantity", "avg_cost", "updated_at"}


def test_trades_check_constraint(db_module) -> None:
    conn = db_module.get_connection()
    import sqlite3 as sql
    import pytest as _pt
    with _pt.raises(sql.IntegrityError):
        conn.execute(
            "INSERT INTO trades (id, user_id, ticker, side, quantity, price, executed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("t1", "default", "AAPL", "short", 1, 1.0, "2025-01-01T00:00:00+00:00"),
        )


def test_chat_messages_check_constraint(db_module) -> None:
    conn = db_module.get_connection()
    import sqlite3 as sql
    import pytest as _pt
    with _pt.raises(sql.IntegrityError):
        conn.execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("c1", "default", "system", "x", None, "2025-01-01T00:00:00+00:00"),
        )


def test_foreign_keys_on(db_module) -> None:
    conn = db_module.get_connection()
    val = conn.execute("PRAGMA foreign_keys").fetchone()
    assert val[0] == 1
