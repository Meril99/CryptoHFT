from __future__ import annotations

import time

import ccxt.pro
import structlog

from src.core.events import OrderBookUpdateEvent
from src.core.models import Order
from src.exchange.base import BaseExchangeClient
from src.exchange.rate_limiter import TokenBucketRateLimiter
from src.infrastructure.config import ExchangeConfig
from src.infrastructure.event_bus import EventBus

logger = structlog.get_logger(__name__)


class BybitClient(BaseExchangeClient):
    """Bybit exchange client using ccxt.pro WebSocket."""

    def __init__(self, config: ExchangeConfig, event_bus: EventBus) -> None:
        super().__init__("bybit", event_bus)
        self._config = config
        self._exchange: ccxt.pro.bybit | None = None
        # Bybit: ~50 requests/second
        self._rate_limiter = TokenBucketRateLimiter(
            max_tokens=50, refill_rate=50, buffer=config.rate_limit_buffer
        )

    async def _create_exchange(self) -> None:
        if self._exchange is not None:
            return
        self._exchange = ccxt.pro.bybit(
            {
                "apiKey": self._config.api_key or None,
                "secret": self._config.api_secret or None,
                "enableRateLimit": True,
                "options": {"defaultType": "spot"},
            }
        )

    async def _watch_orderbook_once(self, symbol: str) -> OrderBookUpdateEvent:
        await self._create_exchange()
        assert self._exchange is not None

        # Bybit supports depth: 1, 50, 200 (not arbitrary values)
        ob = await self._exchange.watch_order_book(symbol, limit=50)
        return OrderBookUpdateEvent(
            exchange="bybit",
            symbol=symbol,
            bids=[(p, q) for p, q in ob["bids"][:20]],
            asks=[(p, q) for p, q in ob["asks"][:20]],
            timestamp=ob.get("timestamp", time.time() * 1000) / 1000,
            sequence=ob.get("nonce", 0),
        )

    async def create_order(self, order: Order) -> str:
        await self._create_exchange()
        await self._rate_limiter.acquire(cost=1)
        assert self._exchange is not None

        result = await self._exchange.create_order(
            symbol=order.symbol,
            type=order.order_type.name.lower(),
            side=order.side.name.lower(),
            amount=order.quantity,
            price=order.price,
        )
        logger.info(
            "order_placed",
            exchange="bybit",
            order_id=result["id"],
            symbol=order.symbol,
            side=order.side.name,
            price=order.price,
            quantity=order.quantity,
        )
        return result["id"]

    async def cancel_order(self, order_id: str, symbol: str) -> bool:
        await self._create_exchange()
        await self._rate_limiter.acquire(cost=1)
        assert self._exchange is not None

        try:
            await self._exchange.cancel_order(order_id, symbol)
            return True
        except Exception as e:
            logger.warning("cancel_failed", order_id=order_id, error=str(e))
            return False

    async def close(self) -> None:
        if self._exchange is not None:
            await self._exchange.close()
            self._exchange = None
