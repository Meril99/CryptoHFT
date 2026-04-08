import pytest

from src.core.enums import Side
from src.core.models import Fill, OrderBookSnapshot, Position, PriceLevel


class TestOrderBookSnapshot:
    def test_mid_price(self, sample_orderbook):
        assert sample_orderbook.mid_price == pytest.approx(60000.5)

    def test_spread(self, sample_orderbook):
        assert sample_orderbook.spread == pytest.approx(1.0)

    def test_spread_bps(self, sample_orderbook):
        expected = (1.0 / 60000.5) * 10_000
        assert sample_orderbook.spread_bps == pytest.approx(expected, rel=1e-4)

    def test_is_valid(self, sample_orderbook):
        assert sample_orderbook.is_valid()

    def test_empty_book_invalid(self):
        book = OrderBookSnapshot("binance", "BTC/USDT", [], [], 0.0)
        assert not book.is_valid()
        assert book.mid_price == 0.0
        assert book.spread == float("inf")

    def test_book_imbalance(self, sample_orderbook):
        imbalance = sample_orderbook.book_imbalance(depth=3)
        bid_val = 60000 * 1.0 + 59999 * 2.0 + 59998 * 0.5
        ask_val = 60001 * 1.0 + 60002 * 2.0 + 60003 * 0.5
        expected = (bid_val - ask_val) / (bid_val + ask_val)
        assert imbalance == pytest.approx(expected, rel=1e-6)


class TestPosition:
    def test_initial_buy(self):
        pos = Position("binance", "BTC/USDT")
        fill = Fill("o1", "binance", "BTC/USDT", Side.BUY, 60000.0, 0.1, fee=6.0)
        pos.apply_fill(fill)

        assert pos.quantity == pytest.approx(0.1)
        assert pos.avg_entry_price == pytest.approx(60000.0)
        assert pos.realized_pnl == pytest.approx(-6.0)  # fee deducted

    def test_buy_then_sell_profit(self):
        pos = Position("binance", "BTC/USDT")

        buy = Fill("o1", "binance", "BTC/USDT", Side.BUY, 60000.0, 0.1, fee=6.0)
        pos.apply_fill(buy)

        sell = Fill("o2", "binance", "BTC/USDT", Side.SELL, 61000.0, 0.1, fee=6.1)
        rpnl = pos.apply_fill(sell)

        assert pos.quantity == pytest.approx(0.0)
        # Profit: (61000 - 60000) * 0.1 = 100, minus fee 6.1
        assert rpnl == pytest.approx(100.0 - 6.1)

    def test_buy_then_sell_loss(self):
        pos = Position("binance", "BTC/USDT")

        buy = Fill("o1", "binance", "BTC/USDT", Side.BUY, 60000.0, 0.1, fee=6.0)
        pos.apply_fill(buy)

        sell = Fill("o2", "binance", "BTC/USDT", Side.SELL, 59000.0, 0.1, fee=5.9)
        rpnl = pos.apply_fill(sell)

        assert pos.quantity == pytest.approx(0.0)
        # Loss: (59000 - 60000) * 0.1 = -100, minus fee 5.9
        assert rpnl == pytest.approx(-100.0 - 5.9)

    def test_partial_close(self):
        pos = Position("binance", "BTC/USDT")

        buy = Fill("o1", "binance", "BTC/USDT", Side.BUY, 60000.0, 0.2, fee=12.0)
        pos.apply_fill(buy)

        sell = Fill("o2", "binance", "BTC/USDT", Side.SELL, 61000.0, 0.1, fee=6.1)
        pos.apply_fill(sell)

        assert pos.quantity == pytest.approx(0.1)
        assert pos.avg_entry_price == pytest.approx(60000.0)

    def test_net_usd(self):
        pos = Position("binance", "BTC/USDT", quantity=0.5, avg_entry_price=60000.0)
        assert pos.net_usd == pytest.approx(30000.0)
