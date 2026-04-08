from __future__ import annotations

import time

import structlog

from src.core.enums import OrderType, Side
from src.core.events import SignalEvent
from src.core.models import OrderBookSnapshot
from src.infrastructure.config import MarketMakerConfig
from src.infrastructure.event_bus import EventBus
from src.risk.position_tracker import PositionTracker
from src.strategy.base import AbstractStrategy

logger = structlog.get_logger(__name__)


class MarketMakerStrategy(AbstractStrategy):
    """Market making strategy.

    Places symmetric bid/ask quotes around a fair price.
    Skews quotes based on current inventory to mean-revert position.
    """

    def __init__(
        self,
        config: MarketMakerConfig,
        event_bus: EventBus,
        position_tracker: PositionTracker,
    ) -> None:
        super().__init__(event_bus)
        self._config = config
        self._position_tracker = position_tracker
        self._last_quote_time: dict[tuple[str, str], float] = {}

    @property
    def name(self) -> str:
        return "market_maker"

    async def on_orderbook(self, snapshot: OrderBookSnapshot) -> None:
        if not self._config.enabled:
            return
        if snapshot.exchange not in self._config.exchanges:
            return
        if not snapshot.is_valid():
            return

        # Rate-limit quote updates
        key = (snapshot.exchange, snapshot.symbol)
        now = time.time()
        last = self._last_quote_time.get(key, 0)
        if (now - last) * 1000 < self._config.refresh_interval_ms:
            return
        self._last_quote_time[key] = now

        # Fair price = mid price
        fair = snapshot.mid_price

        # Inventory skew: if long, make bid less aggressive, ask more aggressive
        position = self._position_tracker.get(snapshot.exchange, snapshot.symbol)
        max_inv = self._config.max_inventory_usd
        if max_inv > 0:
            inventory_ratio = position.net_usd / max_inv
        else:
            inventory_ratio = 0.0
        # Clamp to [-1, 1]
        inventory_ratio = max(-1.0, min(1.0, inventory_ratio))
        skew = inventory_ratio * self._config.inventory_skew_factor * fair / 10_000

        # Compute quote prices
        half_spread = fair * (self._config.half_spread_bps / 10_000)
        bid_price = fair - half_spread - skew
        ask_price = fair + half_spread - skew

        # Quantity
        qty = self._config.quote_quantity_usd / fair

        # Emit signals
        await self._event_bus.publish(
            SignalEvent(
                strategy=self.name,
                exchange=snapshot.exchange,
                symbol=snapshot.symbol,
                side=Side.BUY,
                price=round(bid_price, 2),
                quantity=round(qty, 8),
                order_type=OrderType.LIMIT,
            )
        )
        await self._event_bus.publish(
            SignalEvent(
                strategy=self.name,
                exchange=snapshot.exchange,
                symbol=snapshot.symbol,
                side=Side.SELL,
                price=round(ask_price, 2),
                quantity=round(qty, 8),
                order_type=OrderType.LIMIT,
            )
        )

        logger.debug(
            "mm_quotes",
            exchange=snapshot.exchange,
            symbol=snapshot.symbol,
            fair=round(fair, 2),
            bid=round(bid_price, 2),
            ask=round(ask_price, 2),
            spread_bps=round(snapshot.spread_bps, 2),
            inventory_ratio=round(inventory_ratio, 4),
        )
