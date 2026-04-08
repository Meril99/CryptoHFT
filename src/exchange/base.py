from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod

import structlog

from src.core.events import ConnectivityEvent, OrderBookUpdateEvent
from src.core.models import Order
from src.infrastructure.event_bus import EventBus

logger = structlog.get_logger(__name__)


class BaseExchangeClient(ABC):
    """Base class for exchange clients with common reconnection logic."""

    def __init__(self, name: str, event_bus: EventBus) -> None:
        self._name = name
        self._event_bus = event_bus
        self._connected = False

    @property
    def name(self) -> str:
        return self._name

    @abstractmethod
    async def _create_exchange(self) -> None:
        """Initialize the ccxt exchange instance."""

    @abstractmethod
    async def _watch_orderbook_once(self, symbol: str) -> OrderBookUpdateEvent:
        """Fetch one order book update. Called in a loop."""

    @abstractmethod
    async def create_order(self, order: Order) -> str:
        """Place an order. Returns exchange order ID."""

    @abstractmethod
    async def cancel_order(self, order_id: str, symbol: str) -> bool:
        """Cancel an order."""

    @abstractmethod
    async def close(self) -> None:
        """Close the exchange connection."""

    async def watch_orderbook_loop(self, symbol: str) -> None:
        """Continuously watch order book data and publish updates."""
        backoff = 1
        while True:
            try:
                event = await self._watch_orderbook_once(symbol)
                await self._event_bus.publish(event)

                if not self._connected:
                    self._connected = True
                    backoff = 1
                    await self._event_bus.publish(
                        ConnectivityEvent(self._name, connected=True)
                    )
            except Exception as e:
                error_name = type(e).__name__
                logger.error(
                    "orderbook_watch_error",
                    exchange=self._name,
                    symbol=symbol,
                    error=error_name,
                    detail=str(e),
                )
                if self._connected:
                    self._connected = False
                    await self._event_bus.publish(
                        ConnectivityEvent(self._name, connected=False, error=str(e))
                    )
                await asyncio.sleep(min(backoff, 30))
                backoff *= 2
