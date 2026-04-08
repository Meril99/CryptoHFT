from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any, Callable, Coroutine

from src.core.events import Event

logger = logging.getLogger(__name__)

# Type alias for async event handlers
Handler = Callable[[Any], Coroutine[Any, Any, None]]


class EventBus:
    """Async pub/sub event bus. Components communicate through typed events."""

    def __init__(self) -> None:
        self._handlers: dict[type[Event], list[Handler]] = defaultdict(list)
        self._event_count: int = 0

    def subscribe(self, event_type: type[Event], handler: Handler) -> None:
        """Subscribe a handler to an event type."""
        self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: type[Event], handler: Handler) -> None:
        """Unsubscribe a handler from an event type."""
        handlers = self._handlers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)

    async def publish(self, event: Event) -> None:
        """Publish an event to all subscribed handlers."""
        self._event_count += 1
        event_type = type(event)
        handlers = self._handlers.get(event_type, [])

        for handler in handlers:
            try:
                await handler(event)
            except Exception:
                logger.exception(
                    "Handler %s failed for event %s",
                    handler.__qualname__,
                    event_type.__name__,
                )

    async def publish_concurrent(self, event: Event) -> None:
        """Publish an event, running all handlers concurrently."""
        self._event_count += 1
        event_type = type(event)
        handlers = self._handlers.get(event_type, [])

        if not handlers:
            return

        tasks = [asyncio.create_task(h(event)) for h in handlers]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result, handler in zip(results, handlers):
            if isinstance(result, Exception):
                logger.exception(
                    "Handler %s failed for event %s: %s",
                    handler.__qualname__,
                    event_type.__name__,
                    result,
                )

    @property
    def event_count(self) -> int:
        return self._event_count

    @property
    def handler_count(self) -> int:
        return sum(len(h) for h in self._handlers.values())
