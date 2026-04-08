from __future__ import annotations

import asyncio
import time


class TokenBucketRateLimiter:
    """Token bucket rate limiter for exchange API calls."""

    def __init__(self, max_tokens: float, refill_rate: float, buffer: float = 0.8):
        """
        Args:
            max_tokens: Maximum tokens in the bucket.
            refill_rate: Tokens added per second.
            buffer: Use only this fraction of capacity (safety margin).
        """
        self._max_tokens = max_tokens * buffer
        self._refill_rate = refill_rate * buffer
        self._tokens = self._max_tokens
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self._max_tokens, self._tokens + elapsed * self._refill_rate)
        self._last_refill = now

    async def acquire(self, cost: float = 1.0) -> None:
        """Wait until enough tokens are available, then consume them."""
        async with self._lock:
            self._refill()
            if self._tokens >= cost:
                self._tokens -= cost
                return

            # Wait for enough tokens
            deficit = cost - self._tokens
            wait_time = deficit / self._refill_rate
            await asyncio.sleep(wait_time)
            self._refill()
            self._tokens -= cost

    @property
    def available_tokens(self) -> float:
        self._refill()
        return self._tokens
