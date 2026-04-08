from __future__ import annotations

from typing import Protocol, runtime_checkable

from src.core.enums import Side
from src.core.models import Order, OrderBookSnapshot


@runtime_checkable
class ExchangeClient(Protocol):
    @property
    def name(self) -> str: ...

    async def watch_orderbook(self, symbol: str) -> OrderBookSnapshot: ...

    async def create_order(self, order: Order) -> str:
        """Place an order. Returns exchange order ID."""
        ...

    async def cancel_order(self, order_id: str, symbol: str) -> bool: ...

    async def close(self) -> None: ...


@runtime_checkable
class Executor(Protocol):
    async def submit_order(self, order: Order) -> Order:
        """Submit an order. Returns updated order with status."""
        ...

    async def cancel_order(self, order_id: str, exchange: str, symbol: str) -> bool: ...


@runtime_checkable
class Strategy(Protocol):
    @property
    def name(self) -> str: ...

    async def on_orderbook(self, snapshot: OrderBookSnapshot) -> None: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...
