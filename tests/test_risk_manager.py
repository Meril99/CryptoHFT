import pytest

from src.core.enums import OrderType, Side
from src.core.events import ApprovedSignalEvent, RejectedSignalEvent, SignalEvent
from src.infrastructure.config import RiskConfig
from src.infrastructure.event_bus import EventBus
from src.risk.manager import RiskManager
from src.risk.position_tracker import PositionTracker


@pytest.fixture
def setup():
    bus = EventBus()
    pos_tracker = PositionTracker(bus)
    config = RiskConfig(
        max_position_per_symbol_usd=100.0,
        max_total_position_usd=300.0,
        max_daily_loss_usd=20.0,
        max_hourly_loss_usd=10.0,
        max_order_size_usd=50.0,
        max_open_orders=10,
    )
    risk_mgr = RiskManager(config, bus, pos_tracker)
    return bus, risk_mgr, pos_tracker


def _signal(price=60000.0, qty=0.0005, side=Side.BUY):
    """Helper to create a signal. Default notional = $30."""
    return SignalEvent(
        strategy="test",
        exchange="binance",
        symbol="BTC/USDT",
        side=side,
        price=price,
        quantity=qty,
    )


class TestRiskManager:
    async def test_approves_valid_signal(self, setup):
        bus, risk_mgr, _ = setup
        approved = []
        bus.subscribe(ApprovedSignalEvent, lambda e: approved.append(e))

        await bus.publish(_signal())  # $30 notional — well within limits

        assert len(approved) == 1
        assert risk_mgr.approved_count == 1

    async def test_rejects_oversized_order(self, setup):
        bus, risk_mgr, _ = setup
        rejected = []
        bus.subscribe(RejectedSignalEvent, lambda e: rejected.append(e))

        # $60 notional > $50 max
        await bus.publish(_signal(price=60000.0, qty=0.001))

        assert len(rejected) == 1
        assert "order_too_large" in rejected[0].reason

    async def test_rejects_when_kill_switch_active(self, setup):
        bus, risk_mgr, _ = setup
        rejected = []
        bus.subscribe(RejectedSignalEvent, lambda e: rejected.append(e))

        risk_mgr.activate_kill_switch()
        await bus.publish(_signal())

        assert len(rejected) == 1
        assert "kill_switch" in rejected[0].reason

    async def test_kill_switch_deactivate(self, setup):
        bus, risk_mgr, _ = setup
        approved = []
        bus.subscribe(ApprovedSignalEvent, lambda e: approved.append(e))

        risk_mgr.activate_kill_switch()
        risk_mgr.deactivate_kill_switch()
        await bus.publish(_signal())

        assert len(approved) == 1

    async def test_tracks_counts(self, setup):
        bus, risk_mgr, _ = setup
        assert risk_mgr.approved_count == 0
        assert risk_mgr.rejected_count == 0

        await bus.publish(_signal())
        assert risk_mgr.approved_count == 1

        risk_mgr.activate_kill_switch()
        await bus.publish(_signal())
        assert risk_mgr.rejected_count == 1
