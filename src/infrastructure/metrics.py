from __future__ import annotations

import time

from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table

from src.core.events import FillEvent, OrderBookSnapshotEvent, SignalEvent
from src.infrastructure.event_bus import EventBus
from src.risk.position_tracker import PositionTracker


class MetricsCollector:
    """Collects and displays trading metrics."""

    def __init__(
        self,
        event_bus: EventBus,
        position_tracker: PositionTracker,
    ) -> None:
        self._event_bus = event_bus
        self._position_tracker = position_tracker
        self._start_time = time.time()
        self._signal_count = 0
        self._fill_count = 0
        self._ob_update_count = 0
        self._last_prices: dict[tuple[str, str], float] = {}

        event_bus.subscribe(SignalEvent, self._on_signal)
        event_bus.subscribe(FillEvent, self._on_fill)
        event_bus.subscribe(OrderBookSnapshotEvent, self._on_ob)

    async def _on_signal(self, event: SignalEvent) -> None:
        self._signal_count += 1

    async def _on_fill(self, event: FillEvent) -> None:
        self._fill_count += 1

    async def _on_ob(self, event: OrderBookSnapshotEvent) -> None:
        self._ob_update_count += 1
        snap = event.snapshot
        self._last_prices[(snap.exchange, snap.symbol)] = snap.mid_price

    def render_dashboard(self) -> Layout:
        layout = Layout()
        layout.split_column(
            Layout(self._status_panel(), name="status", size=5),
            Layout(name="middle", size=12),
            Layout(self._stats_panel(), name="stats", size=7),
        )
        layout["middle"].split_row(
            Layout(self._positions_table(), name="positions"),
            Layout(self._prices_table(), name="prices"),
        )
        return layout

    def _status_panel(self) -> Panel:
        uptime = time.time() - self._start_time
        hours = int(uptime // 3600)
        minutes = int((uptime % 3600) // 60)
        seconds = int(uptime % 60)

        text = (
            f"Uptime: {hours:02d}:{minutes:02d}:{seconds:02d}  |  "
            f"Daily PnL: ${self._position_tracker.daily_pnl:.4f}  |  "
            f"Fills: {self._fill_count}  |  "
            f"Signals: {self._signal_count}  |  "
            f"OB Updates: {self._ob_update_count}"
        )
        return Panel(text, title="HFT Bot Status")

    def _positions_table(self) -> Panel:
        table = Table(title="Positions")
        table.add_column("Exchange", style="cyan")
        table.add_column("Symbol", style="white")
        table.add_column("Qty", justify="right")
        table.add_column("Avg Entry", justify="right")
        table.add_column("PnL", justify="right")

        for (exch, sym), pos in self._position_tracker.all_positions.items():
            pnl_style = "green" if pos.realized_pnl >= 0 else "red"
            table.add_row(
                exch,
                sym,
                f"{pos.quantity:.8f}",
                f"${pos.avg_entry_price:.2f}",
                f"[{pnl_style}]${pos.realized_pnl:.4f}[/{pnl_style}]",
            )

        return Panel(table)

    def _prices_table(self) -> Panel:
        table = Table(title="Live Prices")
        table.add_column("Exchange", style="cyan")
        table.add_column("Symbol", style="white")
        table.add_column("Mid Price", justify="right", style="yellow")

        for (exch, sym), price in sorted(self._last_prices.items()):
            table.add_row(exch, sym, f"${price:,.2f}")

        return Panel(table)

    def _stats_panel(self) -> Panel:
        uptime = max(time.time() - self._start_time, 1)
        text = (
            f"Fill Rate: {self._fill_count / uptime:.2f}/s  |  "
            f"Signal Rate: {self._signal_count / uptime:.2f}/s  |  "
            f"Total Fills: {self._position_tracker.total_fills}  |  "
            f"Total Position USD: ${self._position_tracker.total_position_usd():.2f}"
        )
        return Panel(text, title="Statistics")
