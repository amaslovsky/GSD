"""Seed idempotency tests."""

EXPECTED_TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]


def test_seed_creates_default_user_with_10k(db_module) -> None:
    profile = db_module.get_user_profile("default")
    assert profile is not None
    assert profile["id"] == "default"
    assert profile["cash_balance"] == 10000.0
    assert profile["created_at"]


def test_seed_populates_ten_watchlist_tickers_in_order(db_module) -> None:
    tickers = db_module.get_watchlist_tickers("default")
    assert tickers == sorted(EXPECTED_TICKERS)
    assert len(tickers) == 10


def test_seed_idempotent_on_reinit(db_module, temp_db_path) -> None:
    db_module.init_db(temp_db_path)
    db_module.init_db(temp_db_path)
    profile_rows = db_module.get_connection().execute(
        "SELECT COUNT(*) AS c FROM users_profile"
    ).fetchone()
    assert profile_rows["c"] == 1
    watch_rows = db_module.get_connection().execute(
        "SELECT COUNT(*) AS c FROM watchlist WHERE user_id='default'"
    ).fetchone()
    assert watch_rows["c"] == 10


def test_watchlist_rows_have_uuid_ids(db_module) -> None:
    rows = db_module.list_watchlist("default")
    import uuid as _u
    for r in rows:
        _u.UUID(r["id"])
