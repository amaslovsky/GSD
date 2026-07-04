"""Factory env-driven selection tests."""

import sys
import types

from app.market import PriceCache, factory
from app.market.massive_client import MassiveDataSource
from app.market.simulator import SimulatorDataSource


def test_no_env_returns_simulator(monkeypatch):
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    cache = PriceCache()
    src = factory.create_market_data_source(cache)
    assert isinstance(src, SimulatorDataSource)


def test_empty_env_returns_simulator(monkeypatch):
    monkeypatch.setenv("MASSIVE_API_KEY", "")
    cache = PriceCache()
    src = factory.create_market_data_source(cache)
    assert isinstance(src, SimulatorDataSource)


def test_set_key_returns_massive(monkeypatch):
    # Provide a fake massive SDK so the import inside create_market_data_source succeeds.
    fake_massive = types.ModuleType("massive")
    fake_rest = types.ModuleType("massive.rest")
    fake_models = types.ModuleType("massive.rest.models")

    class _MarketType:
        STOCKS = "stocks"

    class _FakeClient:
        def __init__(self, api_key=None):
            self.api_key = api_key

    fake_models.SnapshotMarketType = _MarketType
    fake_massive.RESTClient = _FakeClient
    monkeypatch.setitem(sys.modules, "massive", fake_massive)
    monkeypatch.setitem(sys.modules, "massive.rest", fake_rest)
    monkeypatch.setitem(sys.modules, "massive.rest.models", fake_models)

    monkeypatch.setenv("MASSIVE_API_KEY", "test-key")
    cache = PriceCache()
    src = factory.create_market_data_source(cache)
    assert isinstance(src, MassiveDataSource)
    assert src._api_key == "test-key"


def test_whitespace_only_env_returns_simulator(monkeypatch):
    monkeypatch.setenv("MASSIVE_API_KEY", "   ")
    cache = PriceCache()
    src = factory.create_market_data_source(cache)
    assert isinstance(src, SimulatorDataSource)