from __future__ import annotations

import asyncio
import signal

import structlog
from rich.live import Live

from src.core.events import KillSwitchEvent
from src.execution.engine import ExecutionEngine
from src.execution.order_manager import OrderManager
from src.execution.paper_executor import PaperExecutor
from src.exchange.factory import create_exchange_client
from src.infrastructure.config import Config
from src.infrastructure.event_bus import EventBus
from src.infrastructure.logger import setup_logging
from src.infrastructure.metrics import MetricsCollector
from src.infrastructure.persistence import TradeJournal
from src.orderbook.manager import OrderBookManager
from src.risk.kill_switch import KillSwitch
from src.risk.manager import RiskManager
from src.risk.position_tracker import PositionTracker
from src.strategy.cross_exchange_arb import CrossExchangeArbStrategy
from src.strategy.market_maker import MarketMakerStrategy

logger = structlog.get_logger(__name__)


class Application:
    """Main application orchestrator. Wires all components together."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._shutdown = False

        # Core infrastructure
        self._event_bus = EventBus()
        self._ob_manager = OrderBookManager(self._event_bus)
        self._order_manager = OrderManager()
        self._position_tracker = PositionTracker(self._event_bus)

        # Risk management
        self._risk_manager = RiskManager(
            config.risk, self._event_bus, self._position_tracker
        )
        self._kill_switch = KillSwitch(
            config.risk.kill_switch, self._event_bus, self._position_tracker
        )

        # Execution
        self._executor = PaperExecutor(
            self._ob_manager, self._order_manager, self._event_bus, config.paper
        )
        self._exec_engine = ExecutionEngine(
            self._executor, self._order_manager, self._event_bus
        )

        # Persistence
        self._journal = TradeJournal(config.persistence.db_path, self._event_bus)

        # Metrics
        self._metrics = MetricsCollector(self._event_bus, self._position_tracker)

        # Exchange clients
        self._exchanges = {}
        for name, exch_config in config.exchanges.items():
            if exch_config.enabled:
                client = create_exchange_client(name, exch_config, self._event_bus)
                self._exchanges[name] = client

        # Strategies
        self._strategies = []
        if config.strategies.market_maker.enabled:
            self._strategies.append(
                MarketMakerStrategy(
                    config.strategies.market_maker,
                    self._event_bus,
                    self._position_tracker,
                )
            )
        if config.strategies.cross_exchange_arb.enabled:
            self._strategies.append(
                CrossExchangeArbStrategy(
                    config.strategies.cross_exchange_arb, self._event_bus
                )
            )

        # Kill switch handler
        self._event_bus.subscribe(KillSwitchEvent, self._on_kill_switch)

    async def run(self) -> None:
        """Start the trading bot."""
        logger.info(
            "app_starting",
            mode=self._config.trading.mode,
            symbols=self._config.trading.symbols,
            exchanges=list(self._exchanges.keys()),
            strategies=[s.name for s in self._strategies],
            orderbook_engine="C++",
        )

        # Initialize persistence
        await self._journal.initialize()

        # Start strategies
        for strategy in self._strategies:
            await strategy.start()

        # Launch exchange WebSocket tasks
        tasks = []
        for name, client in self._exchanges.items():
            for symbol in self._config.trading.symbols:
                task = asyncio.create_task(
                    client.watch_orderbook_loop(symbol),
                    name=f"ob_{name}_{symbol}",
                )
                tasks.append(task)

        # Launch dashboard
        tasks.append(
            asyncio.create_task(self._dashboard_loop(), name="dashboard")
        )

        logger.info("app_running", task_count=len(tasks))

        # Handle shutdown signals
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, lambda: asyncio.create_task(self.shutdown()))

        # Run until shutdown
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            pass
        finally:
            await self._cleanup()

    async def shutdown(self) -> None:
        """Graceful shutdown."""
        if self._shutdown:
            return
        self._shutdown = True
        logger.info("app_shutting_down")

        # Cancel all orders
        cancelled = await self._exec_engine.cancel_all()
        logger.info("orders_cancelled", count=cancelled)

        # Stop strategies
        for strategy in self._strategies:
            await strategy.stop()

        # Cancel all running tasks
        for task in asyncio.all_tasks():
            if task is not asyncio.current_task():
                task.cancel()

    async def _cleanup(self) -> None:
        """Clean up resources."""
        for client in self._exchanges.values():
            try:
                await client.close()
            except Exception:
                pass
        await self._journal.close()

        logger.info(
            "app_stopped",
            total_fills=self._position_tracker.total_fills,
            daily_pnl=round(self._position_tracker.daily_pnl, 4),
            signals_approved=self._risk_manager.approved_count,
            signals_rejected=self._risk_manager.rejected_count,
        )

    async def _on_kill_switch(self, event: KillSwitchEvent) -> None:
        """Handle kill switch activation."""
        self._risk_manager.activate_kill_switch()
        cancelled = await self._exec_engine.cancel_all()
        logger.critical(
            "kill_switch_response",
            reason=event.reason,
            orders_cancelled=cancelled,
        )

    async def _dashboard_loop(self) -> None:
        """Update the terminal dashboard."""
        try:
            with Live(self._metrics.render_dashboard(), refresh_per_second=2) as live:
                while not self._shutdown:
                    live.update(self._metrics.render_dashboard())
                    await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            pass
