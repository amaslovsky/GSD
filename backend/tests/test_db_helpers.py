"""Helper-function round-trip tests."""

import uuid


def test_add_then_get_position(db_module) -> None:
    db_module.add_position("default", "AAPL", 10.0, 150.0)
    rows = db_module.get_positions("default")
    assert len(rows) == 1
    assert rows[0]["ticker"] == "AAPL"
    assert rows[0]["quantity"] == 10.0
    assert rows[0]["avg_cost"] == 150.0


def test_get_position_returns_none_when_absent(db_module) -> None:
    assert db_module.get_position("default", "MSFT") is None


def test_upsert_position_replaces_existing(db_module) -> None:
    db_module.add_position("default", "AAPL", 5.0, 100.0)
    db_module.upsert_position("default", "AAPL", 7.0, 110.0)
    pos = db_module.get_position("default", "AAPL")
    assert pos["quantity"] == 7.0
    assert pos["avg_cost"] == 110.0
    rows = db_module.get_positions("default")
    assert len(rows) == 1


def test_upsert_position_inserts_when_absent(db_module) -> None:
    db_module.upsert_position("default", "TSLA", 3.0, 200.0)
    pos = db_module.get_position("default", "TSLA")
    assert pos is not None
    assert pos["quantity"] == 3.0


def test_delete_position_removes_row(db_module) -> None:
    db_module.add_position("default", "NVDA", 2.0, 500.0)
    db_module.delete_position("default", "NVDA")
    assert db_module.get_position("default", "NVDA") is None


def test_add_watchlist_returns_false_on_duplicate(db_module) -> None:
    assert db_module.add_watchlist_ticker("default", "AAPL") is False


def test_add_watchlist_returns_true_when_new(db_module) -> None:
    assert db_module.add_watchlist_ticker("default", "PYPL") is True
    assert "PYPL" in db_module.get_watchlist_tickers("default")


def test_remove_watchlist_returns_false_when_absent(db_module) -> None:
    assert db_module.remove_watchlist_ticker("default", "ZZZZ") is False


def test_remove_watchlist_returns_true_when_present(db_module) -> None:
    assert db_module.remove_watchlist_ticker("default", "AAPL") is True
    assert "AAPL" not in db_module.get_watchlist_tickers("default")


def test_record_trade_returns_uuid_and_persists(db_module) -> None:
    trade_id = db_module.record_trade("default", "AAPL", "buy", 5.0, 150.0)
    uuid.UUID(trade_id)
    trades = db_module.list_trades("default")
    assert len(trades) == 1
    assert trades[0]["ticker"] == "AAPL"
    assert trades[0]["side"] == "buy"
    assert trades[0]["quantity"] == 5.0
    assert trades[0]["price"] == 150.0


def test_record_snapshot_returns_uuid_and_persists(db_module) -> None:
    snap_id = db_module.record_snapshot("default", 10100.0)
    uuid.UUID(snap_id)
    snaps = db_module.list_snapshots("default")
    assert len(snaps) == 1
    assert snaps[0]["total_value"] == 10100.0


def test_add_chat_message_returns_uuid_and_persists(db_module) -> None:
    msg_id = db_module.add_chat_message("default", "user", "hello", None)
    uuid.UUID(msg_id)
    msgs = db_module.list_chat_messages("default")
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == "hello"
    assert msgs[0]["actions"] is None


def test_chat_actions_stored_as_json_string(db_module) -> None:
    db_module.add_chat_message("default", "assistant", "done", '[{"foo":1}]')
    msgs = db_module.list_chat_messages("default")
    assert msgs[0]["actions"] == '[{"foo":1}]'


def test_get_set_cash_balance(db_module) -> None:
    assert db_module.get_cash_balance("default") == 10000.0
    db_module.set_cash_balance("default", 8500.0)
    assert db_module.get_cash_balance("default") == 8500.0


def test_set_cash_balance_creates_profile_if_absent(db_module) -> None:
    db_module.set_cash_balance("secondary", 250.0)
    assert db_module.get_cash_balance("secondary") == 250.0
