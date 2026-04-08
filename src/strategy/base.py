from __future__ import annotations

from abc import ABC, abstractmethod

import structlog

from src.core.events import OrderBookSnapshotEvent
from src.core.models import OrderBookSnapshot
from src.infrastructure.event_bus import EventBus

logger = structlog.get_logger(__name__)


class AbstractStrategy(ABC):
    """Base class for trading strategies."""

    def __init__(self, event_bus: EventBus) -> None:
        self._event_bus = event_bus
        self._running = False

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    async def on_orderbook(self, snapshot: OrderBookSnapshot) -> None: ...

    async def start(self) -> None:
        self._running = True
        self._event_bus.subscribe(OrderBookSnapshotEvent, self._on_snapshot_event)
        logger.info("strategy_started", strategy=self.name)

    async def stop(self) -> None:
        self._running = False
        self._event_bus.unsubscribe(OrderBookSnapshotEvent, self._on_snapshot_event)
        logger.info("strategy_stopped", strategy=self.name)

    async def _on_snapshot_event(self, event: OrderBookSnapshotEvent) -> None:
        if self._running:
            await self.on_orderbook(event.snapshot)
