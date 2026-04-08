from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from src.core.enums import OrderStatus, OrderType, Side


@dataclass(frozen=True)
class PriceLevel:
    price: float
    quantity: float


@dataclass
class OrderBookSnapshot:
    exchange: str
    symbol: str
    bids: list[PriceLevel]
    asks: list[PriceLevel]
    timestamp: float
    sequence: int = 0

    @property
    def mid_price(self) -> float:
        if not self.bids or not self.asks:
            return 0.0
        return (self.bids[0].price + self.asks[0].price) / 2

    @property
    def spread(self) -> float:
        if not self.bids or not self.asks:
            return float("inf")
        return self.asks[0].price - self.bids[0].price

    @property
    def spread_bps(self) -> float:
        mid = self.mid_price
        if mid == 0:
            return float("inf")
        return (self.spread / mid) * 10_000

    def book_imbalance(self, depth: int = 5) -> float:
        bid_qty = sum(l.price * l.quantity for l in self.bids[:depth])
        ask_qty = sum(l.price * l.quantity for l in self.asks[:depth])
        total = bid_qty + ask_qty
        if total == 0:
            return 0.0
        return (bid_qty - ask_qty) / total

    def is_valid(self) -> bool:
        return len(self.bids) > 0 and len(self.asks) > 0


@dataclass
class Order:
    exchange: str
    symbol: str
    side: Side
    price: float
    quantity: float
    order_type: OrderType = OrderType.LIMIT
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: OrderStatus = OrderStatus.PENDING
    timestamp: float = field(default_factory=time.time)
    exchange_order_id: str = ""
    group_id: str = ""


@dataclass
class Fill:
    order_id: str
    exchange: str
    symbol: str
    side: Side
    price: float
    quantity: float
    fee: float
    timestamp: float = field(default_factory=time.time)
    is_simulated: bool = False

    @property
    def notional(self) -> float:
        return self.price * self.quantity


@dataclass
class Position:
    exchange: str
    symbol: str
    quantity: float = 0.0
    avg_entry_price: float = 0.0
    realized_pnl: float = 0.0

    @property
    def net_usd(self) -> float:
        return self.quantity * self.avg_entry_price

    def apply_fill(self, fill: Fill) -> float:
        """Update position from a fill. Returns realized PnL from this fill."""
        rpnl = 0.0
        if fill.side == Side.BUY:
            # Buying: if we're short, this closes some of the short
            if self.quantity < 0:
                close_qty = min(fill.quantity, abs(self.quantity))
                rpnl = close_qty * (self.avg_entry_price - fill.price)
                self.realized_pnl += rpnl
            new_qty = self.quantity + fill.quantity
        else:
            # Selling: if we're long, this closes some of the long
            if self.quantity > 0:
                close_qty = min(fill.quantity, self.quantity)
                rpnl = close_qty * (fill.price - self.avg_entry_price)
                self.realized_pnl += rpnl
            new_qty = self.quantity - fill.quantity

        # Update avg entry price
        if new_qty != 0 and (
            (self.quantity <= 0 and fill.side == Side.BUY)
            or (self.quantity >= 0 and fill.side == Side.SELL)
        ):
            if abs(new_qty) > abs(self.quantity):
                # Position increased or flipped — blend entry price
                old_cost = abs(self.quantity) * self.avg_entry_price
                new_cost = fill.quantity * fill.price
                self.avg_entry_price = (old_cost + new_cost) / (
                    abs(self.quantity) + fill.quantity
                )
            else:
                # Position reduced — keep old avg entry
                pass
        elif new_qty == 0:
            self.avg_entry_price = 0.0

        self.quantity = new_qty
        self.realized_pnl -= fill.fee
        return rpnl - fill.fee
