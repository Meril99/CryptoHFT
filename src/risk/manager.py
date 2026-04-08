from __future__ import annotations

import structlog

from src.core.events import ApprovedSignalEvent, RejectedSignalEvent, SignalEvent
from src.infrastructure.config import RiskConfig
from src.infrastructure.event_bus import EventBus
from src.risk.position_tracker import PositionTracker

logger = structlog.get_logger(__name__)


class RiskManager:
    """Pre-trade risk checks. Every signal must pass through here."""

    def __init__(
        self,
        config: RiskConfig,
        event_bus: EventBus,
        position_tracker: PositionTracker,
    ) -> None:
        self._config = config
        self._event_bus = event_bus
        self._position_tracker = position_tracker
        self._kill_switch_active = False
        self._approved_count = 0
        self._rejected_count = 0

        event_bus.subscribe(SignalEvent, self._on_signal)

    async def _on_signal(self, signal: SignalEvent) -> None:
        reason = self._check(signal)
        if reason:
            self._rejected_count += 1
            logger.warning(
                "signal_rejected",
                strategy=signal.strategy,
                exchange=signal.exchange,
                symbol=signal.symbol,
                side=signal.side.name,
                reason=reason,
            )
            await self._event_bus.publish(RejectedSignalEvent(signal=signal, reason=reason))
        else:
            self._approved_count += 1
            await self._event_bus.publish(ApprovedSignalEvent(signal=signal))

    def _check(self, signal: SignalEvent) -> str | None:
        """Run all risk checks. Returns rejection reason or None if approved."""
        if self._kill_switch_active:
            return "kill_switch_active"

        # Order size check
        notional = signal.price * signal.quantity
        if notional > self._config.max_order_size_usd:
            return f"order_too_large: ${notional:.2f} > ${self._config.max_order_size_usd}"

        # Position limit per symbol
        pos = self._position_tracker.get(signal.exchange, signal.symbol)
        projected = abs(pos.net_usd) + notional
        if projected > self._config.max_position_per_symbol_usd:
            return f"position_limit: ${projected:.2f} > ${self._config.max_position_per_symbol_usd}"

        # Total position limit
        total = self._position_tracker.total_position_usd() + notional
        if total > self._config.max_total_position_usd:
            return f"total_position_limit: ${total:.2f} > ${self._config.max_total_position_usd}"

        # Daily loss limit
        if self._position_tracker.daily_pnl < -self._config.max_daily_loss_usd:
            return f"daily_loss_limit: ${self._position_tracker.daily_pnl:.2f}"

        # Hourly loss limit
        if self._position_tracker.hourly_pnl < -self._config.max_hourly_loss_usd:
            return f"hourly_loss_limit: ${self._position_tracker.hourly_pnl:.2f}"

        return None

    def activate_kill_switch(self) -> None:
        self._kill_switch_active = True
        logger.critical("kill_switch_activated_via_risk_manager")

    def deactivate_kill_switch(self) -> None:
        self._kill_switch_active = False

    @property
    def approved_count(self) -> int:
        return self._approved_count

    @property
    def rejected_count(self) -> int:
        return self._rejected_count
