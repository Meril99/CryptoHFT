from __future__ import annotations

import time

import structlog

from src.core.enums import OrderStatus
from src.core.events import FillEvent, OrderCancelledEvent, OrderPlacedEvent
from src.core.models import Order
from src.exchange.base import BaseExchangeClient
from src.execution.order_manager import OrderManager
from src.infrastructure.event_bus import EventBus

logger = structlog.get_logger(__name__)


class LiveExecutor:
    """Real exchange order execution."""

    def __init__(
        self,
        exchanges: dict[str, BaseExchangeClient],
        order_manager: OrderManager,
        event_bus: EventBus,
    ) -> None:
        self._exchanges = exchanges
        self._order_manager = order_manager
        self._event_bus = event_bus

    async def submit_order(self, order: Order) -> Order:
        """Submit a real order to the exchange."""
        client = self._exchanges.get(order.exchange)
        if client is None:
            logger.error("unknown_exchange", exchange=order.exchange)
            order.status = OrderStatus.REJECTED
            return order

        self._order_manager.add(order)

        try:
            exchange_order_id = await client.create_order(order)
            order.exchange_order_id = exchange_order_id
            order.status = OrderStatus.OPEN

            await self._event_bus.publish(
                OrderPlacedEvent(
                    order_id=order.id,
                    exchange=order.exchange,
                    symbol=order.symbol,
                    side=order.side,
                    price=order.price,
                    quantity=order.quantity,
                    exchange_order_id=exchange_order_id,
                )
            )

            # For simplicity, assume immediate fill for market orders
            # A production system would listen to WebSocket fill events
            fill = FillEvent(
                order_id=order.id,
                exchange=order.exchange,
                symbol=order.symbol,
                side=order.side,
                price=order.price,
                quantity=order.quantity,
                fee=order.price * order.quantity * 0.001,  # estimate
                timestamp=time.time(),
                is_simulated=False,
            )
            self._order_manager.mark_filled(order.id)
            await self._event_bus.publish(fill)

        except Exception as e:
            error_name = type(e).__name__
            logger.error(
                "order_failed",
                exchange=order.exchange,
                error=error_name,
                detail=str(e),
            )
            order.status = OrderStatus.REJECTED
            self._order_manager.mark_cancelled(order.id)

        return order

    async def cancel_order(
        self, order_id: str, exchange: str, symbol: str
    ) -> bool:
        client = self._exchanges.get(exchange)
        if client is None:
            return False

        order = self._order_manager.get(order_id)
        if order is None:
            return False

        exchange_oid = order.exchange_order_id
        if not exchange_oid:
            self._order_manager.mark_cancelled(order_id)
            return True

        success = await client.cancel_order(exchange_oid, symbol)
        if success:
            self._order_manager.mark_cancelled(order_id)
            await self._event_bus.publish(
                OrderCancelledEvent(order_id=order_id, exchange=exchange, symbol=symbol)
            )
        return success
