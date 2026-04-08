from __future__ import annotations

import os
import tomllib
from pathlib import Path

from pydantic import BaseModel, Field


class ExchangeConfig(BaseModel):
    enabled: bool = True
    type: str = "spot"
    api_key: str = ""
    api_secret: str = ""
    rate_limit_buffer: float = 0.8


class MarketMakerConfig(BaseModel):
    enabled: bool = True
    exchanges: list[str] = ["binance"]
    half_spread_bps: float = 10.0
    quote_quantity_usd: float = 20.0
    max_inventory_usd: float = 100.0
    inventory_skew_factor: float = 0.5
    refresh_interval_ms: int = 1000
    order_layers: int = 1


class ArbConfig(BaseModel):
    enabled: bool = True
    exchanges: list[str] = ["binance", "bybit"]
    min_profit_bps: float = 5.0
    max_quantity_usd: float = 30.0
    fee_estimate_bps: float = 20.0


class StrategiesConfig(BaseModel):
    market_maker: MarketMakerConfig = MarketMakerConfig()
    cross_exchange_arb: ArbConfig = ArbConfig()


class KillSwitchConfig(BaseModel):
    rapid_loss_count: int = 5
    rapid_loss_window_seconds: int = 60
    connectivity_timeout_seconds: int = 30


class RiskConfig(BaseModel):
    max_position_per_symbol_usd: float = 100.0
    max_total_position_usd: float = 300.0
    max_daily_loss_usd: float = 20.0
    max_hourly_loss_usd: float = 10.0
    max_order_size_usd: float = 50.0
    max_open_orders: int = 10
    max_orderbook_age_ms: int = 5000
    kill_switch: KillSwitchConfig = KillSwitchConfig()


class PaperConfig(BaseModel):
    simulated_fill_delay_ms: int = 50
    simulated_slippage_bps: float = 2.0
    simulated_fee_rate: float = 0.001


class LoggingConfig(BaseModel):
    level: str = "INFO"
    json_output: bool = False
    log_dir: str = "data/logs"


class PersistenceConfig(BaseModel):
    db_path: str = "data/trades.db"


class TradingConfig(BaseModel):
    mode: str = "paper"
    symbols: list[str] = ["BTC/USDT", "ETH/USDT"]


class Config(BaseModel):
    trading: TradingConfig = TradingConfig()
    exchanges: dict[str, ExchangeConfig] = {}
    strategies: StrategiesConfig = StrategiesConfig()
    risk: RiskConfig = RiskConfig()
    paper: PaperConfig = PaperConfig()
    logging: LoggingConfig = LoggingConfig()
    persistence: PersistenceConfig = PersistenceConfig()


def _deep_merge(base: dict, overrides: dict) -> dict:
    """Recursively merge overrides into base dict."""
    result = base.copy()
    for key, value in overrides.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(mode: str = "paper", config_dir: str | Path = "config") -> Config:
    """Load configuration from TOML files and environment variables."""
    base = Path(config_dir)

    # Load default config
    default_file = base / "default.toml"
    if default_file.exists():
        with open(default_file, "rb") as f:
            data = tomllib.load(f)
    else:
        data = {}

    # Merge mode-specific overrides
    mode_file = base / f"{mode}.toml"
    if mode_file.exists():
        with open(mode_file, "rb") as f:
            overrides = tomllib.load(f)
        data = _deep_merge(data, overrides)

    # Inject API keys from environment variables
    for exch_name in data.get("exchanges", {}):
        prefix = exch_name.upper()
        data["exchanges"][exch_name]["api_key"] = os.environ.get(
            f"{prefix}_API_KEY", ""
        )
        data["exchanges"][exch_name]["api_secret"] = os.environ.get(
            f"{prefix}_API_SECRET", ""
        )

    return Config(**data)
