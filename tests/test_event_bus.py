import pytest

from src.core.events import (
    Event,
    FillEvent,
    OrderBookUpdateEvent,
    SignalEvent,
)
from src.core.enums import Side, OrderType
from src.infrastructure.event_bus import EventBus


class TestEventBus:
    @pytest.fixture
    def bus(self):
        return EventBus()

    async def test_subscribe_and_publish(self, bus):
        received = []

        async def handler(event):
            received.append(event)

        bus.subscribe(OrderBookUpdateEvent, handler)

        event = OrderBookUpdateEvent(
            exchange="binance",
            symbol="BTC/USDT",
            bids=[(60000.0, 1.0)],
            asks=[(60001.0, 1.0)],
            timestamp=1.0,
        )
        await bus.publish(event)

        assert len(received) == 1
        assert received[0] is event

    async def test_multiple_handlers(self, bus):
        count = {"a": 0, "b": 0}

        async def handler_a(event):
            count["a"] += 1

        async def handler_b(event):
            count["b"] += 1

        bus.subscribe(OrderBookUpdateEvent, handler_a)
        bus.subscribe(OrderBookUpdateEvent, handler_b)

        event = OrderBookUpdateEvent("binance", "BTC/USDT", [], [], 1.0)
        await bus.publish(event)

        assert count["a"] == 1
        assert count["b"] == 1

    async def test_type_isolation(self, bus):
        ob_count = 0
        signal_count = 0

        async def ob_handler(event):
            nonlocal ob_count
            ob_count += 1

        async def signal_handler(event):
            nonlocal signal_count
            signal_count += 1

        bus.subscribe(OrderBookUpdateEvent, ob_handler)
        bus.subscribe(SignalEvent, signal_handler)

        await bus.publish(OrderBookUpdateEvent("binance", "BTC/USDT", [], [], 1.0))
        await bus.publish(
            SignalEvent("mm", "binance", "BTC/USDT", Side.BUY, 60000.0, 0.1)
        )

        assert ob_count == 1
        assert signal_count == 1

    async def test_unsubscribe(self, bus):
        count = 0

        async def handler(event):
            nonlocal count
            count += 1

        bus.subscribe(OrderBookUpdateEvent, handler)
        await bus.publish(OrderBookUpdateEvent("binance", "BTC/USDT", [], [], 1.0))
        assert count == 1

        bus.unsubscribe(OrderBookUpdateEvent, handler)
        await bus.publish(OrderBookUpdateEvent("binance", "BTC/USDT", [], [], 2.0))
        assert count == 1  # not called again

    async def test_handler_error_doesnt_crash(self, bus):
        results = []

        async def bad_handler(event):
            raise ValueError("oops")

        async def good_handler(event):
            results.append("ok")

        bus.subscribe(OrderBookUpdateEvent, bad_handler)
        bus.subscribe(OrderBookUpdateEvent, good_handler)

        await bus.publish(OrderBookUpdateEvent("binance", "BTC/USDT", [], [], 1.0))

        # Good handler still ran despite bad handler crashing
        assert results == ["ok"]

    async def test_event_count(self, bus):
        async def noop(event):
            pass

        bus.subscribe(OrderBookUpdateEvent, noop)
        assert bus.event_count == 0

        await bus.publish(OrderBookUpdateEvent("binance", "BTC/USDT", [], [], 1.0))
        await bus.publish(OrderBookUpdateEvent("binance", "BTC/USDT", [], [], 2.0))
        assert bus.event_count == 2

    async def test_publish_concurrent(self, bus):
        import asyncio

        order = []

        async def slow_handler(event):
            await asyncio.sleep(0.01)
            order.append("slow")

        async def fast_handler(event):
            order.append("fast")

        bus.subscribe(OrderBookUpdateEvent, slow_handler)
        bus.subscribe(OrderBookUpdateEvent, fast_handler)

        await bus.publish_concurrent(
            OrderBookUpdateEvent("binance", "BTC/USDT", [], [], 1.0)
        )

        # Both ran; fast should finish before slow since they're concurrent
        assert set(order) == {"slow", "fast"}

    async def test_handler_count(self, bus):
        async def h1(e):
            pass

        async def h2(e):
            pass

        assert bus.handler_count == 0
        bus.subscribe(OrderBookUpdateEvent, h1)
        assert bus.handler_count == 1
        bus.subscribe(SignalEvent, h2)
        assert bus.handler_count == 2
