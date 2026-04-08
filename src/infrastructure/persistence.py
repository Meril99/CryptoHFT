from __future__ import annotations

import aiosqlite
import structlog

from src.core.events import FillEvent
from src.infrastructure.event_bus import EventBus

logger = structlog.get_logger(__name__)


class TradeJournal:
    """Persists trades to SQLite for analysis."""

    def __init__(self, db_path: str, event_bus: EventBus) -> None:
        self._db_path = db_path
        self._event_bus = event_bus
        self._db: aiosqlite.Connection | None = None

        event_bus.subscribe(FillEvent, self._on_fill)

    async def initialize(self) -> None:
        self._db = await aiosqlite.connect(self._db_path)
        await self._db.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                exchange TEXT NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                price REAL NOT NULL,
                quantity REAL NOT NULL,
                fee REAL NOT NULL,
                timestamp REAL NOT NULL,
                is_simulated INTEGER NOT NULL DEFAULT 1
            )
        """)
        await self._db.commit()
        logger.info("trade_journal_initialized", db_path=self._db_path)

    async def _on_fill(self, event: FillEvent) -> None:
        if self._db is None:
            return
        await self._db.execute(
            """INSERT INTO trades
               (order_id, exchange, symbol, side, price, quantity, fee, timestamp, is_simulated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                event.order_id,
                event.exchange,
                event.symbol,
                event.side.name,
                event.price,
                event.quantity,
                event.fee,
                event.timestamp,
                1 if event.is_simulated else 0,
            ),
        )
        await self._db.commit()

    async def get_trade_count(self) -> int:
        if self._db is None:
            return 0
        async with self._db.execute("SELECT COUNT(*) FROM trades") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None
