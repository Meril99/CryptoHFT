from __future__ import annotations

from src.exchange.base import BaseExchangeClient
from src.exchange.binance_client import BinanceClient
from src.exchange.bybit_client import BybitClient
from src.infrastructure.config import ExchangeConfig
from src.infrastructure.event_bus import EventBus

_EXCHANGE_MAP = {
    "binance": BinanceClient,
    "bybit": BybitClient,
}


def create_exchange_client(
    name: str, config: ExchangeConfig, event_bus: EventBus
) -> BaseExchangeClient:
    """Create an exchange client by name."""
    cls = _EXCHANGE_MAP.get(name)
    if cls is None:
        raise ValueError(f"Unknown exchange: {name}. Available: {list(_EXCHANGE_MAP)}")
    return cls(config, event_bus)
