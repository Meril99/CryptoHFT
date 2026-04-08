import pytest

from src.core.enums import Side
from src.core.events import OrderBookSnapshotEvent, SignalEvent
from src.core.models import OrderBookSnapshot, PriceLevel
from src.infrastructure.config import MarketMakerConfig
from src.infrastructure.event_bus import EventBus
from src.risk.position_tracker import PositionTracker
from src.strategy.market_maker import MarketMakerStrategy


@pytest.fixture
def setup():
    bus = EventBus()
    pos_tracker = PositionTracker(bus)
    config = MarketMakerConfig(
        enabled=True,
        exchanges=["binance"],
        half_spread_bps=10.0,
        quote_quantity_usd=20.0,
        max_inventory_usd=100.0,
        inventory_skew_factor=0.5,
        refresh_interval_ms=0,  # no rate limiting in tests
    )
    strategy = MarketMakerStrategy(config, bus, pos_tracker)
    return bus, strategy, pos_tracker


def _make_snapshot(exchange="binance", mid=60000.0):
    half = 0.50
    return OrderBookSnapshot(
        exchange=exchange,
        symbol="BTC/USDT",
        bids=[PriceLevel(mid - half, 1.0)],
        asks=[PriceLevel(mid + half, 1.0)],
        timestamp=1.0,
    )


class TestMarketMakerStrategy:
    async def test_emits_buy_and_sell_signals(self, setup):
        bus, strategy, _ = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        snapshot = _make_snapshot()
        await bus.publish(OrderBookSnapshotEvent(snapshot=snapshot))

        assert len(signals) == 2
        sides = {s.side for s in signals}
        assert sides == {Side.BUY, Side.SELL}

    async def test_quotes_around_mid(self, setup):
        bus, strategy, _ = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        snapshot = _make_snapshot(mid=60000.0)
        await bus.publish(OrderBookSnapshotEvent(snapshot=snapshot))

        buy_signal = next(s for s in signals if s.side == Side.BUY)
        sell_signal = next(s for s in signals if s.side == Side.SELL)

        # With 10bps half spread on $60000: spread = $6 each side
        assert buy_signal.price < 60000.0
        assert sell_signal.price > 60000.0
        assert sell_signal.price > buy_signal.price

    async def test_ignores_wrong_exchange(self, setup):
        bus, strategy, _ = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        snapshot = _make_snapshot(exchange="bybit")
        await bus.publish(OrderBookSnapshotEvent(snapshot=snapshot))

        assert len(signals) == 0

    async def test_ignores_when_disabled(self, setup):
        bus, strategy, _ = setup
        strategy._config.enabled = False
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        snapshot = _make_snapshot()
        await bus.publish(OrderBookSnapshotEvent(snapshot=snapshot))

        assert len(signals) == 0

    async def test_quantity_based_on_usd(self, setup):
        bus, strategy, _ = setup
        await strategy.start()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        snapshot = _make_snapshot(mid=60000.0)
        await bus.publish(OrderBookSnapshotEvent(snapshot=snapshot))

        # quote_quantity_usd=20 / price=60000 = ~0.000333
        for s in signals:
            expected_qty = 20.0 / 60000.0
            assert s.quantity == pytest.approx(expected_qty, rel=0.01)

    async def test_stop_unsubscribes(self, setup):
        bus, strategy, _ = setup
        await strategy.start()
        await strategy.stop()

        signals = []
        bus.subscribe(SignalEvent, lambda e: signals.append(e))

        snapshot = _make_snapshot()
        await bus.publish(OrderBookSnapshotEvent(snapshot=snapshot))

        assert len(signals) == 0
