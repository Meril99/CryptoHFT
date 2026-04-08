import os
from pathlib import Path

import pytest

from src.infrastructure.config import Config, load_config


class TestConfig:
    def test_load_default_config(self):
        config = load_config(mode="paper", config_dir="config")
        assert config.trading.mode == "paper"
        assert config.trading.symbols == ["BTC/USDT", "ETH/USDT"]
        assert "binance" in config.exchanges
        assert "bybit" in config.exchanges
        assert config.strategies.market_maker.enabled is True
        assert config.strategies.cross_exchange_arb.enabled is True
        assert config.risk.max_daily_loss_usd == 20.0
        assert config.paper.simulated_fee_rate == 0.001

    def test_exchange_config(self):
        config = load_config(mode="paper", config_dir="config")
        binance = config.exchanges["binance"]
        assert binance.enabled is True
        assert binance.type == "spot"
        assert binance.rate_limit_buffer == 0.8

    def test_risk_config(self):
        config = load_config(mode="paper", config_dir="config")
        assert config.risk.max_position_per_symbol_usd == 100.0
        assert config.risk.max_total_position_usd == 300.0
        assert config.risk.kill_switch.rapid_loss_count == 5

    def test_env_vars_injected(self, monkeypatch):
        monkeypatch.setenv("BINANCE_API_KEY", "test_key")
        monkeypatch.setenv("BINANCE_API_SECRET", "test_secret")

        config = load_config(mode="paper", config_dir="config")
        assert config.exchanges["binance"].api_key == "test_key"
        assert config.exchanges["binance"].api_secret == "test_secret"

    def test_default_config_object(self):
        config = Config()
        assert config.trading.mode == "paper"
        assert config.risk.max_daily_loss_usd == 20.0

    def test_nonexistent_config_dir(self, tmp_path):
        config = load_config(mode="paper", config_dir=tmp_path / "nonexistent")
        # Should return defaults when no config files exist
        assert config.trading.mode == "paper"
