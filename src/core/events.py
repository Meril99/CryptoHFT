from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.core.enums import OrderStatus, OrderType, Side

if TYPE_CHECKING:
    from src.core.models import OrderBookSnapshot


@dataclass(frozen=True)
class Event:
    """Base event class."""


@dataclass(frozen=True)
class OrderBookUpdateEvent(Event):
    exchange: str
    symbol: str
    bids: list[tuple[float, float]]  # (price, quantity)
    asks: list[tuple[float, float]]
    timestamp: float
    sequence: int = 0


@dataclass(frozen=True)
class OrderBookSnapshotEvent(Event):
    snapshot: OrderBookSnapshot


@dataclass(frozen=True)
class SignalEvent(Event):
    strategy: str
    exchange: str
    symbol: str
    side: Side
    price: float
    quantity: float
    order_type: OrderType = OrderType.LIMIT
    group_id: str = ""


@dataclass(frozen=True)
class ApprovedSignalEvent(Event):
    signal: SignalEvent


@dataclass(frozen=True)
class RejectedSignalEvent(Event):
    signal: SignalEvent
    reason: str


@dataclass(frozen=True)
class OrderPlacedEvent(Event):
    order_id: str
    exchange: str
    symbol: str
    side: Side
    price: float
    quantity: float
    exchange_order_id: str = ""


@dataclass(frozen=True)
class FillEvent(Event):
    order_id: str
    exchange: str
    symbol: str
    side: Side
    price: float
    quantity: float
    fee: float
    timestamp: float = 0.0
    is_simulated: bool = False


@dataclass(frozen=True)
class OrderCancelledEvent(Event):
    order_id: str
    exchange: str
    symbol: str
    reason: str = ""


@dataclass(frozen=True)
class PositionUpdateEvent(Event):
    exchange: str
    symbol: str
    quantity: float
    avg_entry_price: float
    realized_pnl: float


@dataclass(frozen=True)
class KillSwitchEvent(Event):
    reason: str


@dataclass(frozen=True)
class ConnectivityEvent(Event):
    exchange: str
    connected: bool
    error: str = ""
