import pytest

from src.core.events import OrderBookSnapshotEvent, OrderBookUpdateEvent
from src.infrastructure.event_bus import EventBus
from src.orderbook.manager import OrderBookManager


class TestOrderBookManager:
    async def test_processes_update_event(self):
        bus = EventBus()
        manager = OrderBookManager(bus)

        snapshots_received = []

        async def on_snapshot(event: OrderBookSnapshotEvent):
            snapshots_received.append(event.snapshot)

        bus.subscribe(OrderBookSnapshotEvent, on_snapshot)

        update = OrderBookUpdateEvent(
            exchange="binance",
            symbol="BTC/USDT",
            bids=[(60000.0, 1.0), (59999.0, 2.0)],
            asks=[(60001.0, 1.0), (60002.0, 0.5)],
            timestamp=1.0,
            sequence=1,
        )
        await bus.publish(update)

        assert len(snapshots_received) == 1
        snap = snapshots_received[0]
        assert snap.exchange == "binance"
        assert snap.symbol == "BTC/USDT"
        assert snap.mid_price == pytest.approx(60000.5)
        assert snap.is_valid()
        assert snap.spread == pytest.approx(1.0)
        assert manager.book_count == 1

    async def test_multiple_exchanges(self):
        bus = EventBus()
        manager = OrderBookManager(bus)

        await bus.publish(
            OrderBookUpdateEvent("binance", "BTC/USDT", [(60000, 1)], [(60001, 1)], 1.0)
        )
        await bus.publish(
            OrderBookUpdateEvent("bybit", "BTC/USDT", [(60000, 1)], [(60001, 1)], 1.0)
        )

        assert manager.book_count == 2
        assert manager.get("binance", "BTC/USDT") is not None
        assert manager.get("bybit", "BTC/USDT") is not None

    async def test_get_nonexistent(self):
        bus = EventBus()
        manager = OrderBookManager(bus)
        assert manager.get("unknown", "BTC/USDT") is None

    async def test_get_snapshot(self):
        bus = EventBus()
        manager = OrderBookManager(bus)

        # No book yet
        assert manager.get_snapshot("binance", "BTC/USDT") is None

        await bus.publish(
            OrderBookUpdateEvent(
                exchange="binance",
                symbol="BTC/USDT",
                bids=[(60000.0, 1.0), (59999.0, 2.0)],
                asks=[(60001.0, 1.0), (60002.0, 0.5)],
                timestamp=1.0,
                sequence=5,
            )
        )

        snap = manager.get_snapshot("binance", "BTC/USDT", depth=5)
        assert snap is not None
        assert snap.exchange == "binance"
        assert snap.mid_price == pytest.approx(60000.5)
        assert snap.spread_bps == pytest.approx(1.0 / 60000.5 * 10_000, rel=1e-3)

    async def test_snapshot_depth(self):
        bus = EventBus()
        manager = OrderBookManager(bus)

        bids = [(60000 - i, 1.0) for i in range(50)]
        asks = [(60001 + i, 1.0) for i in range(50)]

        await bus.publish(
            OrderBookUpdateEvent("binance", "BTC/USDT", bids, asks, 1.0)
        )

        snap = manager.get_snapshot("binance", "BTC/USDT", depth=5)
        assert len(snap.bids) == 5
        assert len(snap.asks) == 5
        # Bids highest first
        assert snap.bids[0].price == 60000.0
        # Asks lowest first
        assert snap.asks[0].price == 60001.0

    async def test_snapshot_replaces_previous(self):
        bus = EventBus()
        manager = OrderBookManager(bus)

        await bus.publish(
            OrderBookUpdateEvent("binance", "BTC/USDT", [(60000, 1)], [(60001, 1)], 1.0)
        )
        # New snapshot replaces old data
        await bus.publish(
            OrderBookUpdateEvent("binance", "BTC/USDT", [(55000, 5)], [(55001, 5)], 1.0)
        )

        snap = manager.get_snapshot("binance", "BTC/USDT")
        assert snap.mid_price == pytest.approx(55000.5)

    async def test_published_snapshot_is_python_dataclass(self):
        """Verify that published snapshots are Python OrderBookSnapshot with all properties."""
        from src.core.models import OrderBookSnapshot

        bus = EventBus()
        manager = OrderBookManager(bus)

        snapshots = []
        bus.subscribe(OrderBookSnapshotEvent, lambda e: snapshots.append(e.snapshot))

        await bus.publish(
            OrderBookUpdateEvent(
                exchange="binance",
                symbol="BTC/USDT",
                bids=[(60000.0, 10.0)],
                asks=[(60001.0, 10.0)],
                timestamp=1.0,
            )
        )

        assert len(snapshots) == 1
        snap = snapshots[0]
        assert isinstance(snap, OrderBookSnapshot)
        # Verify all Python dataclass properties work
        assert snap.mid_price == pytest.approx(60000.5)
        assert snap.spread == pytest.approx(1.0)
        assert snap.spread_bps > 0
        assert snap.is_valid()
        assert isinstance(snap.book_imbalance(), float)
