"""End-to-end integration test: full pipeline in paper mode."""

import pytest

from src.core.enums import Side
from src.core.events import (
    ApprovedSignalEvent,
    FillEvent,
    OrderBookSnapshotEvent,
    OrderBookUpdateEvent,
    PositionUpdateEvent,
    RejectedSignalEvent,
    SignalEvent,
)
from src.core.models import OrderBookSnapshot, PriceLevel
from src.execution.engine import ExecutionEngine
from src.execution.order_manager import OrderManager
from src.execution.paper_executor import PaperExecutor
from src.infrastructure.config import (
    ArbConfig,
    MarketMakerConfig,
    PaperConfig,
    RiskConfig,
)
from src.infrastructure.event_bus import EventBus
from src.orderbook.manager import OrderBookManager
from src.risk.manager import RiskManager
from src.risk.position_tracker import PositionTracker
from src.strategy.cross_exchange_arb import CrossExchangeArbStrategy
from src.strategy.market_maker import MarketMakerStrategy


@pytest.fixture
def full_system():
    """Wire up the complete trading system for testing."""
    bus = EventBus()
    ob_manager = OrderBookManager(bus)
    order_manager = OrderManager()
    position_tracker = PositionTracker(bus)

    risk_config = RiskConfig(
        max_position_per_symbol_usd=100.0,
        max_total_position_usd=300.0,
        max_daily_loss_usd=20.0,
        max_hourly_loss_usd=10.0,
        max_order_size_usd=50.0,
    )
    risk_manager = RiskManager(risk_config, bus, position_tracker)

    paper_config = PaperConfig(
        simulated_fill_delay_ms=0,
        simulated_slippage_bps=0.0,
        simulated_fee_rate=0.001,
    )
    executor = PaperExecutor(ob_manager, order_manager, bus, paper_config)
    exec_engine = ExecutionEngine(executor, order_manager, bus)

    mm_config = MarketMakerConfig(
        enabled=True,
        exchanges=["binance"],
        half_spread_bps=10.0,
        quote_quantity_usd=20.0,
        max_inventory_usd=100.0,
        refresh_interval_ms=0,
    )
    mm_strategy = MarketMakerStrategy(mm_config, bus, position_tracker)

    arb_config = ArbConfig(
        enabled=True,
        exchanges=["binance", "bybit"],
        min_profit_bps=5.0,
        max_quantity_usd=30.0,
        fee_estimate_bps=20.0,
    )
    arb_strategy = CrossExchangeArbStrategy(arb_config, bus)

    return {
        "bus": bus,
        "ob_manager": ob_manager,
        "order_manager": order_manager,
        "position_tracker": position_tracker,
        "risk_manager": risk_manager,
        "executor": executor,
        "exec_engine": exec_engine,
        "mm_strategy": mm_strategy,
        "arb_strategy": arb_strategy,
    }


class TestFullPipeline:
    async def test_market_maker_end_to_end(self, full_system):
        """Market maker receives orderbook -> emits signals -> risk approves -> orders placed."""
        bus = full_system["bus"]
        mm = full_system["mm_strategy"]
        order_manager = full_system["order_manager"]
        risk_mgr = full_system["risk_manager"]

        await mm.start()

        approved = []
        bus.subscribe(ApprovedSignalEvent, lambda e: approved.append(e))

        # Push order book data — this triggers the entire pipeline
        await bus.publish(
            OrderBookUpdateEvent(
                exchange="binance",
                symbol="BTC/USDT",
                bids=[(60000.0, 10.0), (59999.0, 20.0)],
                asks=[(60001.0, 10.0), (60002.0, 20.0)],
                timestamp=1.0,
            )
        )

        # MM generates 2 signals (buy + sell), both approved by risk manager
        assert len(approved) == 2
        assert risk_mgr.approved_count == 2

        # Limit orders rest in the book (quotes are wider than market)
        assert order_manager.open_count == 2

        sides = {a.signal.side for a in approved}
        assert sides == {Side.BUY, Side.SELL}

        await mm.stop()

    async def test_arb_end_to_end(self, full_system):
        """Arb detects cross-exchange opportunity and executes."""
        bus = full_system["bus"]
        arb = full_system["arb_strategy"]

        await arb.start()

        fills = []
        bus.subscribe(FillEvent, lambda e: fills.append(e))

        # Create a significant price difference between exchanges
        # Binance bid 60200 vs Bybit ask 60000
        # Spread: (60200-60000)/60000 * 10000 = 33.3 bps > 25 bps threshold
        await bus.publish(
            OrderBookUpdateEvent(
                exchange="binance",
                symbol="BTC/USDT",
                bids=[(60200.0, 1.0)],
                asks=[(60201.0, 1.0)],
                timestamp=1.0,
            )
        )
        await bus.publish(
            OrderBookUpdateEvent(
                exchange="bybit",
                symbol="BTC/USDT",
                bids=[(59999.0, 1.0)],
                asks=[(60000.0, 1.0)],
                timestamp=1.0,
            )
        )

        # Should have sell on binance + buy on bybit = 2 fills
        assert len(fills) == 2
        exchanges = {f.exchange for f in fills}
        assert "binance" in exchanges
        assert "bybit" in exchanges

        await arb.stop()

    async def test_risk_rejection(self, full_system):
        """Risk manager rejects signal that breaches limits."""
        bus = full_system["bus"]
        risk_mgr = full_system["risk_manager"]

        rejected = []
        bus.subscribe(RejectedSignalEvent, lambda e: rejected.append(e))

        # Emit a signal with too-large notional ($60 > $50 max)
        await bus.publish(
            SignalEvent(
                strategy="test",
                exchange="binance",
                symbol="BTC/USDT",
                side=Side.BUY,
                price=60000.0,
                quantity=0.001,  # $60 notional
            )
        )

        assert len(rejected) == 1
        assert risk_mgr.rejected_count == 1

    async def test_both_strategies_simultaneously(self, full_system):
        """Both MM and arb run at the same time without interference."""
        bus = full_system["bus"]
        mm = full_system["mm_strategy"]
        arb = full_system["arb_strategy"]

        await mm.start()
        await arb.start()

        fills = []
        bus.subscribe(FillEvent, lambda e: fills.append(e))

        # Push data that triggers both strategies
        await bus.publish(
            OrderBookUpdateEvent(
                exchange="binance",
                symbol="BTC/USDT",
                bids=[(60200.0, 10.0), (60199.0, 20.0)],
                asks=[(60201.0, 10.0), (60202.0, 20.0)],
                timestamp=1.0,
            )
        )
        await bus.publish(
            OrderBookUpdateEvent(
                exchange="bybit",
                symbol="BTC/USDT",
                bids=[(59999.0, 10.0)],
                asks=[(60000.0, 10.0)],
                timestamp=1.0,
            )
        )

        # MM generates 2 signals (buy+sell on binance)
        # Arb generates 2 signals (sell binance, buy bybit)
        # All should be filled (within risk limits)
        assert len(fills) >= 2  # at least the MM fills

        await mm.stop()
        await arb.stop()

    async def test_event_bus_stats(self, full_system):
        """Event bus correctly counts events."""
        bus = full_system["bus"]
        mm = full_system["mm_strategy"]

        await mm.start()

        await bus.publish(
            OrderBookUpdateEvent(
                exchange="binance",
                symbol="BTC/USDT",
                bids=[(60000.0, 10.0)],
                asks=[(60001.0, 10.0)],
                timestamp=1.0,
            )
        )

        assert bus.event_count > 0
        assert bus.handler_count > 0

        await mm.stop()
