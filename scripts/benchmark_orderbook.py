"""Benchmark: Python vs C++ order book performance."""

import random
import time

from src.core.enums import Side
from src.orderbook._cpp_orderbook import OrderBook as CppOrderBook, PriceLevel, Side as CppSide
from src.orderbook.orderbook import PythonOrderBook


def generate_updates(n: int):
    """Generate random order book updates."""
    updates = []
    base_price = 60000.0
    for _ in range(n):
        side = random.choice(["buy", "sell"])
        offset = random.uniform(-50, 50)
        price = round(base_price + offset, 2)
        qty = round(random.uniform(0, 2.0), 4)  # 0 = delete
        updates.append((side, price, qty))
    return updates


def benchmark_python(updates):
    book = PythonOrderBook("BTC/USDT", "benchmark")
    book.apply_snapshot(
        bids=[(60000 - i * 0.01, 1.0) for i in range(100)],
        asks=[(60001 + i * 0.01, 1.0) for i in range(100)],
    )

    start = time.perf_counter()
    for side, price, qty in updates:
        book.apply_delta(Side.BUY if side == "buy" else Side.SELL, price, qty)
    for _ in range(1000):
        book.snapshot(20)
        book.mid_price
        book.spread
    elapsed = time.perf_counter() - start
    return elapsed


def benchmark_cpp(updates):
    book = CppOrderBook("BTC/USDT", "benchmark")

    book.apply_snapshot(
        [PriceLevel(60000 - i * 0.01, 1.0) for i in range(100)],
        [PriceLevel(60001 + i * 0.01, 1.0) for i in range(100)],
    )

    start = time.perf_counter()
    for side, price, qty in updates:
        book.apply_delta(CppSide.BUY if side == "buy" else CppSide.SELL, price, qty)
    for _ in range(1000):
        book.snapshot(20)
        book.mid_price()
        book.spread()
    elapsed = time.perf_counter() - start
    return elapsed


if __name__ == "__main__":
    N = 100_000
    print(f"Generating {N:,} random updates...")
    updates = generate_updates(N)

    print("Benchmarking Python order book...")
    py_time = benchmark_python(updates)
    print(f"  Python: {py_time:.3f}s")

    print("Benchmarking C++ order book...")
    cpp_time = benchmark_cpp(updates)
    print(f"  C++:    {cpp_time:.3f}s")
    print(f"  Speedup: {py_time / cpp_time:.1f}x")
