"""Seed prices, drift/volatility params, and sector groups for the simulator."""

SEED_PRICES: dict[str, float] = {
    "AAPL": 195.00,
    "GOOGL": 175.00,
    "MSFT": 420.00,
    "AMZN": 185.00,
    "TSLA": 250.00,
    "NVDA": 135.00,
    "META": 590.00,
    "JPM": 220.00,
    "V": 290.00,
    "NFLX": 720.00,
}

TICKER_PARAMS: dict[str, dict[str, float]] = {
    "AAPL":  {"mu": 0.10, "sigma": 0.22},
    "GOOGL": {"mu": 0.09, "sigma": 0.25},
    "MSFT":  {"mu": 0.11, "sigma": 0.20},
    "AMZN":  {"mu": 0.10, "sigma": 0.28},
    "TSLA":  {"mu": 0.05, "sigma": 0.55},
    "NVDA":  {"mu": 0.25, "sigma": 0.45},
    "META":  {"mu": 0.12, "sigma": 0.30},
    "JPM":   {"mu": 0.08, "sigma": 0.20},
    "V":     {"mu": 0.09, "sigma": 0.18},
    "NFLX":  {"mu": 0.10, "sigma": 0.32},
}

DEFAULT_PARAMS: dict[str, float] = {"mu": 0.08, "sigma": 0.30}

CORRELATION_GROUPS: dict[str, set[str]] = {
    "tech":    {"AAPL", "GOOGL", "MSFT", "AMZN", "NVDA", "META", "NFLX"},
    "finance": {"JPM", "V"},
}

DEFAULT_TICKERS: list[str] = list(SEED_PRICES.keys())