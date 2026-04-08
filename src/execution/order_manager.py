from __future__ import annotations

import structlog

from src.core.enums import OrderStatus
from src.core.models import Order

logger = structlog.get_logger(__name__)


class OrderManager:
    """Tracks all open and recently closed orders."""

    def __init__(self) -> None:
        self._open_orders: dict[str, Order] = {}
        self._filled_orders: list[Order] = []
        self._total_orders: int = 0

    def add(self, order: Order) -> None:
        self._open_orders[order.id] = order
        self._total_orders += 1

    def get(self, order_id: str) -> Order | None:
        return self._open_orders.get(order_id)

    def mark_filled(self, order_id: str) -> Order | None:
        order = self._open_orders.pop(order_id, None)
        if order:
            order.status = OrderStatus.FILLED
            self._filled_orders.append(order)
        return order

    def mark_cancelled(self, order_id: str) -> Order | None:
        order = self._open_orders.pop(order_id, None)
        if order:
            order.status = OrderStatus.CANCELLED
        return order

    def get_open_orders(
        self, exchange: str | None = None, symbol: str | None = None
    ) -> list[Order]:
        orders = list(self._open_orders.values())
        if exchange:
            orders = [o for o in orders if o.exchange == exchange]
        if symbol:
            orders = [o for o in orders if o.symbol == symbol]
        return orders

    def cancel_all(self, exchange: str | None = None) -> list[Order]:
        """Cancel all open orders, optionally filtered by exchange."""
        to_cancel = self.get_open_orders(exchange=exchange)
        cancelled = []
        for order in to_cancel:
            if self.mark_cancelled(order.id):
                cancelled.append(order)
        return cancelled

    @property
    def open_count(self) -> int:
        return len(self._open_orders)

    @property
    def total_orders(self) -> int:
        return self._total_orders
