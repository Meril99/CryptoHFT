# Crypto HFT Bot

High-frequency crypto trading bot with market-making and cross-exchange arbitrage on Binance and Bybit.

## Architecture

```
Exchange WebSockets (Binance, Bybit)
        │
        ▼
  C++ Order Book Engine (pybind11, 10-50x vs pure Python)
        │
        ▼
  Strategies ──► Market Maker (spread capture + inventory skew)
        │    └─► Cross-Exchange Arb (price dislocation detection)
        ▼
  Risk Manager (position limits, daily loss cap, kill switch)
        │
        ▼
  Executor (paper / live) ──► SQLite trade journal
```

Event-driven async architecture — all components communicate via pub/sub event bus, fully decoupled.

## Structure

```
src/
├── core/           Data models (Order, Fill, Position, OrderBookSnapshot)
├── exchange/       Binance & Bybit WebSocket clients (ccxt.pro)
├── orderbook/      Order book manager + C++ bridge
├── strategy/       Market maker & cross-exchange arbitrage
├── execution/      Paper & live order executors
├── risk/           Position tracking, loss limits, kill switch
├── infrastructure/ Event bus, config loader, logging, persistence, dashboard
└── app.py          Main orchestrator
cpp/
├── include/        Order book header + types (C++20)
└── src/            Implementation + pybind11 bindings
```

## Setup

```bash
pip install -e ".[dev]"
python setup.py build_ext --inplace   # build C++ order book
cp .env.example .env                  # add exchange API keys
```

## Usage

```bash
python -m src paper    # paper trading (simulated execution, real market data)
python -m src live     # live trading
```

## Configuration

TOML configs in `config/` with Pydantic validation. Key parameters:

| Parameter | Description |
|-----------|-------------|
| `half_spread_bps` | Quote distance from mid-price (basis points) |
| `quote_quantity_usd` | Size per quote |
| `min_profit_bps` | Arb threshold after fees |
| `max_daily_loss_usd` | Kill switch trigger |
| `max_position_per_symbol_usd` | Per-symbol position cap |

## Tests

```bash
pytest tests/ -v    # 64 tests — models, strategies, risk, execution, integration
```

## Stack

Python 3.11 | C++20 | ccxt.pro | pybind11 | asyncio | Pydantic | structlog | SQLite | Rich | pytest