from __future__ import annotations

from src.core.events import OrderBookSnapshotEvent, OrderBookUpdateEvent
from src.core.models import OrderBookSnapshot, PriceLevel
from src.infrastructure.event_bus import EventBus
from src.orderbook._cpp_orderbook import OrderBook as CppOrderBook, PriceLevel as CppPriceLevel


def _to_snapshot(cpp_snap: object) -> OrderBookSnapshot:
    """Convert a C++ OrderBookSnapshot to the Python dataclass."""
    return OrderBookSnapshot(
        exchange=cpp_snap.exchange,
        symbol=cpp_snap.symbol,
        bids=[PriceLevel(pl.price, pl.quantity) for pl in cpp_snap.bids],
        asks=[PriceLevel(pl.price, pl.quantity) for pl in cpp_snap.asks],
        timestamp=cpp_snap.timestamp_us / 1_000_000,
        sequence=cpp_snap.sequence,
    )


class OrderBookManager:
    """Manages order books for all (exchange, symbol) pairs.

    Subscribes to raw order book updates, maintains the book state,
    and publishes snapshots for strategies to consume.
    Uses the C++ order book engine for performance.
    """

    def __init__(self, event_bus: EventBus) -> None:
        self._event_bus = event_bus
        self._books: dict[tuple[str, str], CppOrderBook] = {}

        # Subscribe to raw updates
        event_bus.subscribe(OrderBookUpdateEvent, self._on_update)

    def get(self, exchange: str, symbol: str) -> CppOrderBook | None:
        """Get the raw C++ order book for an (exchange, symbol) pair."""
        return self._books.get((exchange, symbol))

    def get_or_create(self, exchange: str, symbol: str) -> CppOrderBook:
        """Get or create an order book for an (exchange, symbol) pair."""
        key = (exchange, symbol)
        if key not in self._books:
            self._books[key] = CppOrderBook(symbol, exchange)
        return self._books[key]

    def get_snapshot(
        self, exchange: str, symbol: str, depth: int = 20
    ) -> OrderBookSnapshot | None:
        """Get a snapshot converted to the Python dataclass."""
        book = self.get(exchange, symbol)
        if book is None:
            return None
        return _to_snapshot(book.snapshot(depth))

    async def _on_update(self, event: OrderBookUpdateEvent) -> None:
        """Handle a raw order book update from an exchange."""
        book = self.get_or_create(event.exchange, event.symbol)

        # Convert tuples to C++ PriceLevel objects
        bids = [CppPriceLevel(p, q) for p, q in event.bids]
        asks = [CppPriceLevel(p, q) for p, q in event.asks]

        # Apply as full snapshot (ccxt watch_order_book returns full books)
        book.apply_snapshot(bids, asks, event.sequence)

        # Convert C++ snapshot to Python dataclass and publish
        snapshot = _to_snapshot(book.snapshot(depth=20))
        await self._event_bus.publish(OrderBookSnapshotEvent(snapshot=snapshot))

    @property
    def book_count(self) -> int:
        return len(self._books)
