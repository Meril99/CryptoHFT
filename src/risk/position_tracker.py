from __future__ import annotations

import time

import structlog

from src.core.events import FillEvent, PositionUpdateEvent
from src.core.models import Fill, Position
from src.infrastructure.event_bus import EventBus

logger = structlog.get_logger(__name__)


class PositionTracker:
    """Tracks positions per (exchange, symbol) and computes PnL."""

    def __init__(self, event_bus: EventBus) -> None:
        self._event_bus = event_bus
        self._positions: dict[tuple[str, str], Position] = {}
        self._daily_pnl: float = 0.0
        self._hourly_pnl: float = 0.0
        self._hourly_reset_time: float = time.time()
        self._total_fills: int = 0

        event_bus.subscribe(FillEvent, self._on_fill)

    def get(self, exchange: str, symbol: str) -> Position:
        key = (exchange, symbol)
        if key not in self._positions:
            self._positions[key] = Position(exchange, symbol)
        return self._positions[key]

    async def _on_fill(self, event: FillEvent) -> None:
        fill = Fill(
            order_id=event.order_id,
            exchange=event.exchange,
            symbol=event.symbol,
            side=event.side,
            price=event.price,
            quantity=event.quantity,
            fee=event.fee,
            timestamp=event.timestamp,
            is_simulated=event.is_simulated,
        )

        pos = self.get(event.exchange, event.symbol)
        rpnl = pos.apply_fill(fill)

        self._daily_pnl += rpnl
        self._check_hourly_reset()
        self._hourly_pnl += rpnl
        self._total_fills += 1

        logger.info(
            "position_update",
            exchange=event.exchange,
            symbol=event.symbol,
            quantity=round(pos.quantity, 8),
            avg_entry=round(pos.avg_entry_price, 2),
            realized_pnl=round(pos.realized_pnl, 4),
            daily_pnl=round(self._daily_pnl, 4),
        )

        await self._event_bus.publish(
            PositionUpdateEvent(
                exchange=pos.exchange,
                symbol=pos.symbol,
                quantity=pos.quantity,
                avg_entry_price=pos.avg_entry_price,
                realized_pnl=pos.realized_pnl,
            )
        )

    def _check_hourly_reset(self) -> None:
        now = time.time()
        if now - self._hourly_reset_time >= 3600:
            self._hourly_pnl = 0.0
            self._hourly_reset_time = now

    @property
    def daily_pnl(self) -> float:
        return self._daily_pnl

    @property
    def hourly_pnl(self) -> float:
        self._check_hourly_reset()
        return self._hourly_pnl

    @property
    def total_fills(self) -> int:
        return self._total_fills

    @property
    def all_positions(self) -> dict[tuple[str, str], Position]:
        return dict(self._positions)

    def total_position_usd(self) -> float:
        return sum(abs(p.net_usd) for p in self._positions.values())
