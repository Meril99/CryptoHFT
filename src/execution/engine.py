from __future__ import annotations

import structlog

from src.core.enums import OrderType
from src.core.events import ApprovedSignalEvent
from src.core.models import Order
from src.execution.order_manager import OrderManager
from src.execution.paper_executor import PaperExecutor
from src.infrastructure.event_bus import EventBus

logger = structlog.get_logger(__name__)


class ExecutionEngine:
    """Takes approved signals and routes them to the executor."""

    def __init__(
        self,
        executor: PaperExecutor,  # Will be union with LiveExecutor later
        order_manager: OrderManager,
        event_bus: EventBus,
    ) -> None:
        self._executor = executor
        self._order_manager = order_manager
        self._event_bus = event_bus

        event_bus.subscribe(ApprovedSignalEvent, self._on_approved_signal)

    async def _on_approved_signal(self, event: ApprovedSignalEvent) -> None:
        signal = event.signal
        order = Order(
            exchange=signal.exchange,
            symbol=signal.symbol,
            side=signal.side,
            price=signal.price,
            quantity=signal.quantity,
            order_type=signal.order_type,
            group_id=signal.group_id,
        )

        logger.info(
            "executing_signal",
            strategy=signal.strategy,
            exchange=signal.exchange,
            symbol=signal.symbol,
            side=signal.side.name,
            price=signal.price,
            quantity=signal.quantity,
        )

        await self._executor.submit_order(order)

    async def cancel_all(self, exchange: str | None = None) -> int:
        """Cancel all open orders."""
        orders = self._order_manager.cancel_all(exchange=exchange)
        for order in orders:
            await self._executor.cancel_order(
                order.id, order.exchange, order.symbol
            )
        return len(orders)
