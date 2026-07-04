"""Env-driven factory: MassiveDataSource when MASSIVE_API_KEY is set, SimulatorDataSource otherwise."""

import os

from .cache import PriceCache
from .interface import MarketDataSource


def create_market_data_source(cache: PriceCache) -> MarketDataSource:
    """Pick the data source from MASSIVE_API_KEY. Caller must await source.start(tickers)."""
    api_key = os.environ.get("MASSIVE_API_KEY", "").strip()
    if api_key:
        from .massive_client import MassiveDataSource
        return MassiveDataSource(api_key=api_key, cache=cache)
    from .simulator import SimulatorDataSource
    return SimulatorDataSource(cache=cache)