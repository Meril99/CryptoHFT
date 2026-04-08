from __future__ import annotations

import time
from typing import Literal

from src.core.enums import Side
from src.core.models import OrderBookSnapshot, PriceLevel


class PythonOrderBook:
    """Pure Python order book implementation.

    Maintains sorted bid/ask price levels and computes derived metrics.
    Used as fallback when C++ extension is not available.
    """

    def __init__(self, symbol: str, exchange: str) -> None:
        self.symbol = symbol
        self.exchange = exchange
        self._bids: dict[float, float] = {}  # price -> quantity
        self._asks: dict[float, float] = {}  # price -> quantity
        self._sequence: int = 0
        self._timestamp: float = 0.0

    def apply_snapshot(
        self,
        bids: list[tuple[float, float]],
        asks: list[tuple[float, float]],
        sequence: int = 0,
    ) -> None:
        """Replace all levels with a full snapshot."""
        self._bids.clear()
        self._asks.clear()
        for price, qty in bids:
            if qty > 0:
                self._bids[price] = qty
        for price, qty in asks:
            if qty > 0:
                self._asks[price] = qty
        self._sequence = sequence
        self._timestamp = time.time()

    def apply_delta(
        self, side: Side, price: float, quantity: float, sequence: int = 0
    ) -> None:
        """Apply an incremental update. quantity=0 means delete."""
        book = self._bids if side == Side.BUY else self._asks
        if quantity == 0:
            book.pop(price, None)
        else:
            book[price] = quantity
        self._sequence = max(self._sequence, sequence)
        self._timestamp = time.time()

    def snapshot(self, depth: int = 20) -> OrderBookSnapshot:
        """Return a snapshot of the top N levels."""
        sorted_bids = sorted(self._bids.items(), key=lambda x: -x[0])[:depth]
        sorted_asks = sorted(self._asks.items(), key=lambda x: x[0])[:depth]

        return OrderBookSnapshot(
            exchange=self.exchange,
            symbol=self.symbol,
            bids=[PriceLevel(p, q) for p, q in sorted_bids],
            asks=[PriceLevel(p, q) for p, q in sorted_asks],
            timestamp=self._timestamp,
            sequence=self._sequence,
        )

    @property
    def mid_price(self) -> float:
        if not self._bids or not self._asks:
            return 0.0
        best_bid = max(self._bids.keys())
        best_ask = min(self._asks.keys())
        return (best_bid + best_ask) / 2

    @property
    def spread(self) -> float:
        if not self._bids or not self._asks:
            return float("inf")
        return min(self._asks.keys()) - max(self._bids.keys())

    @property
    def is_valid(self) -> bool:
        return len(self._bids) > 0 and len(self._asks) > 0

    @property
    def last_sequence(self) -> int:
        return self._sequence
