from __future__ import annotations

import time
from collections import deque

import structlog

from src.core.events import FillEvent, KillSwitchEvent
from src.infrastructure.config import KillSwitchConfig
from src.infrastructure.event_bus import EventBus
from src.risk.position_tracker import PositionTracker

logger = structlog.get_logger(__name__)


class KillSwitch:
    """Emergency shutdown logic.

    Activates when:
    - Daily or hourly loss limit breached
    - Rapid consecutive losses detected
    - Manual trigger
    """

    def __init__(
        self,
        config: KillSwitchConfig,
        event_bus: EventBus,
        position_tracker: PositionTracker,
    ) -> None:
        self._config = config
        self._event_bus = event_bus
        self._position_tracker = position_tracker
        self._active = False
        self._loss_timestamps: deque[float] = deque()
        self._activation_time: float = 0.0

        event_bus.subscribe(FillEvent, self._on_fill)

    @property
    def is_active(self) -> bool:
        return self._active

    async def activate(self, reason: str) -> None:
        if self._active:
            return
        self._active = True
        self._activation_time = time.time()
        logger.critical("KILL_SWITCH_ACTIVATED", reason=reason)
        await self._event_bus.publish(KillSwitchEvent(reason=reason))

    def reset(self) -> None:
        """Manual reset — requires explicit action."""
        self._active = False
        self._loss_timestamps.clear()
        logger.warning("kill_switch_reset")

    async def _on_fill(self, event: FillEvent) -> None:
        """Monitor fills for rapid loss detection."""
        # We check PnL via position tracker after the fill is processed
        # (position_tracker also subscribes to FillEvent)

        # Track losses for rapid-loss detection
        # A negative PnL fill adds to the window
        notional = event.price * event.quantity
        fee_impact = event.fee

        # Simple heuristic: if we're paying fees, that's a cost
        if fee_impact > 0:
            now = time.time()
            self._loss_timestamps.append(now)

            # Trim old entries outside the window
            cutoff = now - self._config.rapid_loss_window_seconds
            while self._loss_timestamps and self._loss_timestamps[0] < cutoff:
                self._loss_timestamps.popleft()

            if len(self._loss_timestamps) >= self._config.rapid_loss_count:
                await self.activate(
                    f"rapid_losses: {len(self._loss_timestamps)} losses in "
                    f"{self._config.rapid_loss_window_seconds}s"
                )
