"""Pytest fixtures for the database layer."""

import importlib
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def temp_db_path(tmp_path: Path) -> Path:
    return tmp_path / "finally.db"


@pytest.fixture
def db_module(temp_db_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Reload app.db with FINALLY_DB_PATH pointed at a temp file."""
    monkeypatch.setenv("FINALLY_DB_PATH", str(temp_db_path))
    import app.db as db_mod

    # Force a fresh module state: drop any cached connection from a prior test.
    db_mod.DB_PATH = temp_db_path
    db_mod._conn = None
    db_mod._initialized = False
    importlib.reload(db_mod)
    db_mod.init_db()
    return db_mod


@pytest.fixture
def client(db_module) -> TestClient:
    from app.main import app

    return TestClient(app)
