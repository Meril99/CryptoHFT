import pytest

from src.core.enums import OrderStatus, OrderType, Side
from src.core.events import FillEvent, OrderBookUpdateEvent, OrderPlacedEvent
from src.core.models import Order
from src.execution.order_manager import OrderManager
from src.execution.paper_executor import PaperExecutor
from src.infrastructure.config import PaperConfig
from src.infrastructure.event_bus import EventBus
from src.orderbook.manager import OrderBookManager


@pytest.fixture
def setup():
    """Set up the paper trading components."""
    bus = EventBus()
    ob_manager = OrderBookManager(bus)
    order_manager = OrderManager()
    config = PaperConfig(
        simulated_fill_delay_ms=0,  # no delay in tests
        simulated_slippage_bps=0.0,  # no slippage in tests
        simulated_fee_rate=0.001,
    )
    executor = PaperExecutor(ob_manager, order_manager, bus, config)
    return bus, ob_manager, order_manager, executor


async def _seed_orderbook(bus: EventBus):
    """Push an order book update so the executor has data."""
    await bus.publish(
        OrderBookUpdateEvent(
            exchange="binance",
            symbol="BTC/USDT",
            bids=[(60000.0, 1.0), (59999.0, 2.0)],
            asks=[(60001.0, 1.0), (60002.0, 2.0)],
            timestamp=1.0,
        )
    )


class TestPaperExecutor:
    async def test_market_buy_fills_at_best_ask(self, setup):
        bus, ob_manager, order_manager, executor = setup
        await _seed_orderbook(bus)

        fills = []
        bus.subscribe(FillEvent, lambda e: fills.append(e))

        order = Order(
            exchange="binance",
            symbol="BTC/USDT",
            side=Side.BUY,
            price=0,
            quantity=0.001,
            order_type=OrderType.MARKET,
        )
        await executor.submit_order(order)

        assert len(fills) == 1
        assert fills[0].price == pytest.approx(60001.0)
        assert fills[0].quantity == 0.001
        assert fills[0].is_simulated is True
        assert fills[0].fee == pytest.approx(0.001 * 60001.0 * 0.001)

    async def test_market_sell_fills_at_best_bid(self, setup):
        bus, ob_manager, order_manager, executor = setup
        await _seed_orderbook(bus)

        fills = []
        bus.subscribe(FillEvent, lambda e: fills.append(e))

        order = Order(
            exchange="binance",
            symbol="BTC/USDT",
            side=Side.SELL,
            price=0,
            quantity=0.001,
            order_type=OrderType.MARKET,
        )
        await executor.submit_order(order)

        assert len(fills) == 1
        assert fills[0].price == pytest.approx(60000.0)

    async def test_limit_buy_fills_when_crosses(self, setup):
        bus, ob_manager, order_manager, executor = setup
        await _seed_orderbook(bus)

        fills = []
        bus.subscribe(FillEvent, lambda e: fills.append(e))

        # Price above best ask — should fill
        order = Order(
            exchange="binance",
            symbol="BTC/USDT",
            side=Side.BUY,
            price=60002.0,
            quantity=0.001,
            order_type=OrderType.LIMIT,
        )
        await executor.submit_order(order)

        assert len(fills) == 1
        assert fills[0].price == pytest.approx(60001.0)  # fills at best ask

    async def test_limit_buy_rests_when_below_ask(self, setup):
        bus, ob_manager, order_manager, executor = setup
        await _seed_orderbook(bus)

        fills = []
        bus.subscribe(FillEvent, lambda e: fills.append(e))

        # Price below best ask — should NOT fill
        order = Order(
            exchange="binance",
            symbol="BTC/USDT",
            side=Side.BUY,
            price=59999.0,
            quantity=0.001,
            order_type=OrderType.LIMIT,
        )
        await executor.submit_order(order)

        assert len(fills) == 0
        assert order_manager.open_count == 1

    async def test_order_placed_event(self, setup):
        bus, ob_manager, order_manager, executor = setup
        await _seed_orderbook(bus)

        placed = []
        bus.subscribe(OrderPlacedEvent, lambda e: placed.append(e))

        order = Order(
            exchange="binance",
            symbol="BTC/USDT",
            side=Side.BUY,
            price=0,
            quantity=0.001,
            order_type=OrderType.MARKET,
        )
        await executor.submit_order(order)

        assert len(placed) == 1
        assert placed[0].exchange == "binance"

    async def test_cancel_order(self, setup):
        bus, ob_manager, order_manager, executor = setup
        await _seed_orderbook(bus)

        # Place a resting limit order
        order = Order(
            exchange="binance",
            symbol="BTC/USDT",
            side=Side.BUY,
            price=59000.0,
            quantity=0.001,
            order_type=OrderType.LIMIT,
        )
        await executor.submit_order(order)
        assert order_manager.open_count == 1

        result = await executor.cancel_order(order.id, "binance", "BTC/USDT")
        assert result is True
        assert order_manager.open_count == 0


class TestOrderManager:
    def test_add_and_get(self):
        mgr = OrderManager()
        order = Order("binance", "BTC/USDT", Side.BUY, 60000, 0.1)
        mgr.add(order)
        assert mgr.get(order.id) is order
        assert mgr.open_count == 1

    def test_mark_filled(self):
        mgr = OrderManager()
        order = Order("binance", "BTC/USDT", Side.BUY, 60000, 0.1)
        mgr.add(order)
        mgr.mark_filled(order.id)
        assert mgr.open_count == 0
        assert mgr.get(order.id) is None

    def test_get_open_orders_filtered(self):
        mgr = OrderManager()
        o1 = Order("binance", "BTC/USDT", Side.BUY, 60000, 0.1)
        o2 = Order("bybit", "BTC/USDT", Side.BUY, 60000, 0.1)
        o3 = Order("binance", "ETH/USDT", Side.SELL, 3000, 1.0)
        mgr.add(o1)
        mgr.add(o2)
        mgr.add(o3)

        binance_orders = mgr.get_open_orders(exchange="binance")
        assert len(binance_orders) == 2

        btc_orders = mgr.get_open_orders(symbol="BTC/USDT")
        assert len(btc_orders) == 2

    def test_cancel_all(self):
        mgr = OrderManager()
        for _ in range(5):
            mgr.add(Order("binance", "BTC/USDT", Side.BUY, 60000, 0.1))
        cancelled = mgr.cancel_all()
        assert len(cancelled) == 5
        assert mgr.open_count == 0
