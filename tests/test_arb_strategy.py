import pytest

from src.core.enums import Side
from src.core.events import OrderBookSnapshotEvent, SignalEvent
from src.core.models import OrderBookSnapshot, PriceLevel
from src.infrastructure.config import ArbConfig
from src.infrastructure.event_bus import EventBus
from src.strategy.cross_exchange_arb import CrossExchangeArbStrategy


@pytest.fixture
def setup():
    bus = EventBus()
    config = ArbConfig(
        enabled=True,
        exchanges=["binance", "bybit"],
        min_profit_bps=5.0,
        max_quantity_usd=30.0,
        fee_estimate_bps=20.0,
    )
    strategy = CrossExchangeArbStrategy(config, bus)
    return bus, strategy


def _snapshot(exchange, bid_price, ask_price, qty=1.0):
    return OrderBookSnapshot(
        exchange=exchange,
        symbol="BTC/USDT",
        bids=[PriceLevel(bid_price, qty)],
        asks=[PriceLevel(ask_price, qty)],
        timestamp=1.0,
    )


class TestCrossExchangeArbStrategy:
    async def test_detects_arb_opportunity(self, setup):
        bus, strategy = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        # Binance bid is much higher than Bybit ask
        # Spread = (60100 - 60000) / 60000 * 10000 = ~16.67 bps
        # With 20 bps fees + 5 bps min profit = 25 bps threshold
        # 16.67 < 25 — no trade with these prices

        # Make the spread bigger: 60200 bid on binance, 60000 ask on bybit
        # Spread = (60200 - 60000) / 60000 * 10000 = ~33.3 bps > 25 threshold
        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("binance", 60200.0, 60201.0))
        )
        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("bybit", 59999.0, 60000.0))
        )

        # Should emit sell on binance + buy on bybit
        assert len(signals) == 2
        sell = next(s for s in signals if s.side == Side.SELL)
        buy = next(s for s in signals if s.side == Side.BUY)

        assert sell.exchange == "binance"
        assert sell.price == 60200.0
        assert buy.exchange == "bybit"
        assert buy.price == 60000.0
        assert sell.group_id == buy.group_id  # paired

    async def test_no_signal_when_spread_too_small(self, setup):
        bus, strategy = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        # Tiny price difference — not enough to cover fees
        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("binance", 60001.0, 60002.0))
        )
        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("bybit", 60000.0, 60001.0))
        )

        assert len(signals) == 0

    async def test_needs_both_exchanges(self, setup):
        bus, strategy = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        # Only one exchange — should not trade
        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("binance", 60200.0, 60201.0))
        )

        assert len(signals) == 0

    async def test_ignores_wrong_exchange(self, setup):
        bus, strategy = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("okx", 60200.0, 60201.0))
        )
        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("binance", 59999.0, 60000.0))
        )

        assert len(signals) == 0

    async def test_respects_max_quantity(self, setup):
        bus, strategy = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        # Big spread, large available quantity
        await bus.publish(
            OrderBookSnapshotEvent(
                _snapshot("binance", 60200.0, 60201.0, qty=10.0)
            )
        )
        await bus.publish(
            OrderBookSnapshotEvent(
                _snapshot("bybit", 59999.0, 60000.0, qty=10.0)
            )
        )

        # Quantity should be capped by max_quantity_usd=30
        for s in signals:
            notional = s.price * s.quantity
            assert notional <= 31.0  # small tolerance for rounding

    async def test_disabled(self, setup):
        bus, strategy = setup
        strategy._config.enabled = False
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("binance", 60200.0, 60201.0))
        )
        await bus.publish(
            OrderBookSnapshotEvent(_snapshot("bybit", 59999.0, 60000.0))
        )

        assert len(signals) == 0
