from __future__ import annotations

import uuid

import structlog

from src.core.enums import OrderType, Side
from src.core.events import SignalEvent
from src.core.models import OrderBookSnapshot
from src.infrastructure.config import ArbConfig
from src.infrastructure.event_bus import EventBus
from src.strategy.base import AbstractStrategy

logger = structlog.get_logger(__name__)


class CrossExchangeArbStrategy(AbstractStrategy):
    """Cross-exchange arbitrage strategy.

    Monitors the same symbol on two exchanges. When the best bid
    on exchange A exceeds the best ask on exchange B by more than
    fees + min_profit, executes a simultaneous sell on A and buy on B.
    """

    def __init__(self, config: ArbConfig, event_bus: EventBus) -> None:
        super().__init__(event_bus)
        self._config = config
        self._latest: dict[str, OrderBookSnapshot] = {}

    @property
    def name(self) -> str:
        return "cross_exchange_arb"

    async def on_orderbook(self, snapshot: OrderBookSnapshot) -> None:
        if not self._config.enabled:
            return
        if snapshot.exchange not in self._config.exchanges:
            return
        if not snapshot.is_valid():
            return

        self._latest[snapshot.exchange] = snapshot

        # Need data from at least two exchanges
        if len(self._latest) < 2:
            return

        # Check arbitrage in both directions
        exchanges = [e for e in self._config.exchanges if e in self._latest]
        if len(exchanges) < 2:
            return

        for i in range(len(exchanges)):
            for j in range(len(exchanges)):
                if i != j:
                    await self._check_arb(
                        self._latest[exchanges[i]],
                        self._latest[exchanges[j]],
                    )

    async def _check_arb(
        self, seller: OrderBookSnapshot, buyer: OrderBookSnapshot
    ) -> None:
        """Check if we can profit by selling on 'seller' and buying on 'buyer'."""
        if not seller.bids or not buyer.asks:
            return

        best_bid = seller.bids[0].price  # we sell here
        best_ask = buyer.asks[0].price  # we buy here

        if best_ask == 0:
            return

        spread_bps = (best_bid - best_ask) / best_ask * 10_000

        threshold = self._config.fee_estimate_bps + self._config.min_profit_bps

        if spread_bps <= threshold:
            return

        # Opportunity found — calculate quantity
        available_sell = seller.bids[0].quantity * best_bid
        available_buy = buyer.asks[0].quantity * best_ask
        qty_usd = min(self._config.max_quantity_usd, available_sell, available_buy)
        qty = qty_usd / best_ask

        if qty <= 0:
            return

        group_id = uuid.uuid4().hex[:12]

        logger.info(
            "arb_opportunity",
            sell_exchange=seller.exchange,
            buy_exchange=buyer.exchange,
            symbol=seller.symbol,
            spread_bps=round(spread_bps, 2),
            profit_bps=round(spread_bps - self._config.fee_estimate_bps, 2),
            qty=round(qty, 8),
        )

        # Sell on the exchange with the higher bid
        await self._event_bus.publish(
            SignalEvent(
                strategy=self.name,
                exchange=seller.exchange,
                symbol=seller.symbol,
                side=Side.SELL,
                price=best_bid,
                quantity=round(qty, 8),
                order_type=OrderType.LIMIT,
                group_id=group_id,
            )
        )

        # Buy on the exchange with the lower ask
        await self._event_bus.publish(
            SignalEvent(
                strategy=self.name,
                exchange=buyer.exchange,
                symbol=buyer.symbol,
                side=Side.BUY,
                price=best_ask,
                quantity=round(qty, 8),
                order_type=OrderType.LIMIT,
                group_id=group_id,
            )
        )
