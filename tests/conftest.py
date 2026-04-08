# Mock the C++ order book module before any test imports it.
# This must happen at module level, before pytest imports test files.
import sys
import time
import types

_fake_cpp = types.ModuleType("src.orderbook._cpp_orderbook")


class _FakePriceLevel:
    """Test stand-in for the C++ PriceLevel."""

    def __init__(self, price: float = 0.0, quantity: float = 0.0) -> None:
        self.price = price
        self.quantity = quantity


class _FakeSnapshot:
    """Test stand-in for the C++ OrderBookSnapshot."""

    __slots__ = (
        "symbol", "exchange", "bids", "asks",
        "mid_price", "spread", "bid_ask_imbalance",
        "timestamp_us", "sequence",
    )

    def __init__(self) -> None:
        self.symbol = ""
        self.exchange = ""
        self.bids: list[_FakePriceLevel] = []
        self.asks: list[_FakePriceLevel] = []
        self.mid_price = 0.0
        self.spread = float("inf")
        self.bid_ask_imbalance = 0.0
        self.timestamp_us = 0
        self.sequence = 0


class _FakeOrderBook:
    """Test stand-in for the C++ OrderBook — same interface, pure Python."""

    def __init__(self, symbol: str, exchange: str) -> None:
        self._symbol = symbol
        self._exchange = exchange
        self._bids: dict[float, float] = {}
        self._asks: dict[float, float] = {}
        self._sequence = 0

    def apply_snapshot(self, bids, asks, sequence=0):
        self._bids.clear()
        self._asks.clear()
        for pl in bids:
            if pl.quantity > 0:
                self._bids[pl.price] = pl.quantity
        for pl in asks:
            if pl.quantity > 0:
                self._asks[pl.price] = pl.quantity
        self._sequence = sequence

    def apply_delta(self, side, price, quantity, sequence=0):
        # side: 0=BUY, 1=SELL (matching C++ enum)
        book = self._bids if side == 0 else self._asks
        if quantity == 0:
            book.pop(price, None)
        else:
            book[price] = quantity
        self._sequence = max(self._sequence, sequence)

    def snapshot(self, depth=20):
        snap = _FakeSnapshot()
        snap.symbol = self._symbol
        snap.exchange = self._exchange
        snap.sequence = self._sequence
        snap.timestamp_us = int(time.time() * 1_000_000)

        sorted_bids = sorted(self._bids.items(), key=lambda x: -x[0])[:depth]
        sorted_asks = sorted(self._asks.items(), key=lambda x: x[0])[:depth]

        snap.bids = [_FakePriceLevel(p, q) for p, q in sorted_bids]
        snap.asks = [_FakePriceLevel(p, q) for p, q in sorted_asks]

        if sorted_bids and sorted_asks:
            snap.mid_price = (sorted_bids[0][0] + sorted_asks[0][0]) / 2
            snap.spread = sorted_asks[0][0] - sorted_bids[0][0]
            bid_val = sum(p * q for p, q in sorted_bids[:5])
            ask_val = sum(p * q for p, q in sorted_asks[:5])
            total = bid_val + ask_val
            snap.bid_ask_imbalance = (bid_val - ask_val) / total if total else 0.0

        return snap

    def is_valid(self):
        return len(self._bids) > 0 and len(self._asks) > 0

    def mid_price(self):
        if not self._bids or not self._asks:
            return 0.0
        return (max(self._bids.keys()) + min(self._asks.keys())) / 2

    def spread(self):
        if not self._bids or not self._asks:
            return float("inf")
        return min(self._asks.keys()) - max(self._bids.keys())


_fake_cpp.OrderBook = _FakeOrderBook
_fake_cpp.PriceLevel = _FakePriceLevel
_fake_cpp.Side = type("Side", (), {"BUY": 0, "SELL": 1})
sys.modules["src.orderbook._cpp_orderbook"] = _fake_cpp

# --- Normal test fixtures below ---

import pytest

from src.core.enums import Side
from src.core.models import Fill, OrderBookSnapshot, PriceLevel
from src.infrastructure.event_bus import EventBus


@pytest.fixture
def event_bus():
    return EventBus()


@pytest.fixture
def sample_orderbook():
    return OrderBookSnapshot(
        exchange="binance",
        symbol="BTC/USDT",
        bids=[
            PriceLevel(60000.0, 1.0),
            PriceLevel(59999.0, 2.0),
            PriceLevel(59998.0, 0.5),
        ],
        asks=[
            PriceLevel(60001.0, 1.0),
            PriceLevel(60002.0, 2.0),
            PriceLevel(60003.0, 0.5),
        ],
        timestamp=1700000000.0,
        sequence=1,
    )


@pytest.fixture
def sample_fill():
    return Fill(
        order_id="abc123",
        exchange="binance",
        symbol="BTC/USDT",
        side=Side.BUY,
        price=60000.0,
        quantity=0.001,
        fee=0.06,
    )
