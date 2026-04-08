from __future__ import annotations

import asyncio
import time

import structlog

from src.core.enums import OrderStatus, OrderType, Side
from src.core.events import FillEvent, OrderCancelledEvent, OrderPlacedEvent
from src.core.models import Order
from src.execution.order_manager import OrderManager
from src.infrastructure.config import PaperConfig
from src.infrastructure.event_bus import EventBus
from src.orderbook.manager import OrderBookManager

logger = structlog.get_logger(__name__)


class PaperExecutor:
    """Simulates order execution against the live order book.

    Market orders fill immediately at best available price.
    Limit orders fill if the price crosses the book.
    """

    def __init__(
        self,
        ob_manager: OrderBookManager,
        order_manager: OrderManager,
        event_bus: EventBus,
        config: PaperConfig,
    ) -> None:
        self._ob_manager = ob_manager
        self._order_manager = order_manager
        self._event_bus = event_bus
        self._fill_delay_ms = config.simulated_fill_delay_ms
        self._slippage_bps = config.simulated_slippage_bps
        self._fee_rate = config.simulated_fee_rate

    async def submit_order(self, order: Order) -> Order:
        """Submit an order for simulated execution."""
        self._order_manager.add(order)
        order.status = OrderStatus.OPEN

        await self._event_bus.publish(
            OrderPlacedEvent(
                order_id=order.id,
                exchange=order.exchange,
                symbol=order.symbol,
                side=order.side,
                price=order.price,
                quantity=order.quantity,
            )
        )

        # Simulate network/exchange delay
        if self._fill_delay_ms > 0:
            await asyncio.sleep(self._fill_delay_ms / 1000)

        # Get current order book snapshot
        snapshot = self._ob_manager.get_snapshot(order.exchange, order.symbol, depth=5)
        if snapshot is None:
            logger.warning("no_orderbook", exchange=order.exchange, symbol=order.symbol)
            return order

        if not snapshot.is_valid():
            return order

        # Determine fill price
        if order.order_type == OrderType.MARKET:
            fill_price = self._market_fill_price(order, snapshot)
        else:
            fill_price = self._limit_fill_price(order, snapshot)
            if fill_price is None:
                # Limit order doesn't cross — stays open
                logger.debug(
                    "limit_order_resting",
                    order_id=order.id,
                    price=order.price,
                )
                return order

        # Apply slippage
        if order.side == Side.BUY:
            fill_price *= 1 + self._slippage_bps / 10_000
        else:
            fill_price *= 1 - self._slippage_bps / 10_000

        # Calculate fee
        fee = order.quantity * fill_price * self._fee_rate

        # Publish fill
        fill = FillEvent(
            order_id=order.id,
            exchange=order.exchange,
            symbol=order.symbol,
            side=order.side,
            price=fill_price,
            quantity=order.quantity,
            fee=fee,
            timestamp=time.time(),
            is_simulated=True,
        )
        self._order_manager.mark_filled(order.id)
        await self._event_bus.publish(fill)

        logger.info(
            "paper_fill",
            order_id=order.id,
            exchange=order.exchange,
            symbol=order.symbol,
            side=order.side.name,
            price=round(fill_price, 2),
            quantity=order.quantity,
            fee=round(fee, 4),
        )
        return order

    async def cancel_order(
        self, order_id: str, exchange: str, symbol: str
    ) -> bool:
        order = self._order_manager.mark_cancelled(order_id)
        if order:
            await self._event_bus.publish(
                OrderCancelledEvent(order_id=order_id, exchange=exchange, symbol=symbol)
            )
            return True
        return False

    def _market_fill_price(self, order: Order, snapshot) -> float:
        if order.side == Side.BUY:
            return snapshot.asks[0].price
        else:
            return snapshot.bids[0].price

    def _limit_fill_price(self, order: Order, snapshot) -> float | None:
        if order.side == Side.BUY:
            # Buy limit fills if our price >= best ask
            if order.price >= snapshot.asks[0].price:
                return snapshot.asks[0].price
        else:
            # Sell limit fills if our price <= best bid
            if order.price <= snapshot.bids[0].price:
                return snapshot.bids[0].price
        return None
