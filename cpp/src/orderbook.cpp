#include "orderbook.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <numeric>

namespace hft {

OrderBook::OrderBook(const std::string& symbol, const std::string& exchange)
    : symbol_(symbol), exchange_(exchange), sequence_(0) {}

void OrderBook::apply_snapshot(const std::vector<PriceLevel>& bids,
                               const std::vector<PriceLevel>& asks,
                               uint64_t sequence) {
    bids_.clear();
    asks_.clear();

    for (const auto& level : bids) {
        if (level.quantity > 0) {
            bids_[level.price] = level.quantity;
        }
    }
    for (const auto& level : asks) {
        if (level.quantity > 0) {
            asks_[level.price] = level.quantity;
        }
    }
    sequence_ = sequence;
}

void OrderBook::apply_delta(Side side, double price, double quantity,
                            uint64_t sequence) {
    auto& book = (side == Side::BUY) ? bids_ : asks_;

    if (quantity == 0.0) {
        book.erase(price);
    } else {
        book[price] = quantity;
    }

    if (sequence > sequence_) {
        sequence_ = sequence;
    }
}

OrderBookSnapshot OrderBook::snapshot(size_t depth) const {
    OrderBookSnapshot snap;
    snap.symbol = symbol_;
    snap.exchange = exchange_;
    snap.sequence = sequence_;
    snap.timestamp_us = now_us();

    // Bids: already sorted descending by std::greater
    size_t count = 0;
    for (const auto& [price, qty] : bids_) {
        if (count >= depth) break;
        snap.bids.emplace_back(price, qty);
        ++count;
    }

    // Asks: already sorted ascending by std::less
    count = 0;
    for (const auto& [price, qty] : asks_) {
        if (count >= depth) break;
        snap.asks.emplace_back(price, qty);
        ++count;
    }

    snap.mid_price = mid_price();
    snap.spread = spread();
    snap.bid_ask_imbalance = book_imbalance(std::min(depth, (size_t)5));

    return snap;
}

double OrderBook::mid_price() const {
    if (bids_.empty() || asks_.empty()) return 0.0;
    double best_bid = bids_.begin()->first;
    double best_ask = asks_.begin()->first;
    return (best_bid + best_ask) / 2.0;
}

double OrderBook::spread() const {
    if (bids_.empty() || asks_.empty())
        return std::numeric_limits<double>::infinity();
    double best_bid = bids_.begin()->first;
    double best_ask = asks_.begin()->first;
    return best_ask - best_bid;
}

double OrderBook::vwap(Side side, double target_quantity) const {
    const auto& book = (side == Side::BUY) ? asks_ : bids_;

    double total_cost = 0.0;
    double filled_qty = 0.0;

    for (const auto& [price, qty] : book) {
        double remaining = target_quantity - filled_qty;
        if (remaining <= 0) break;

        double fill_qty = std::min(qty, remaining);
        total_cost += fill_qty * price;
        filled_qty += fill_qty;
    }

    if (filled_qty == 0.0) return 0.0;
    return total_cost / filled_qty;
}

double OrderBook::book_imbalance(size_t depth) const {
    double bid_value = 0.0;
    double ask_value = 0.0;

    size_t count = 0;
    for (const auto& [price, qty] : bids_) {
        if (count >= depth) break;
        bid_value += price * qty;
        ++count;
    }

    count = 0;
    for (const auto& [price, qty] : asks_) {
        if (count >= depth) break;
        ask_value += price * qty;
        ++count;
    }

    double total = bid_value + ask_value;
    if (total == 0.0) return 0.0;
    return (bid_value - ask_value) / total;
}

bool OrderBook::is_valid() const {
    return !bids_.empty() && !asks_.empty();
}

uint64_t OrderBook::last_sequence() const {
    return sequence_;
}

size_t OrderBook::bid_count() const {
    return bids_.size();
}

size_t OrderBook::ask_count() const {
    return asks_.size();
}

uint64_t OrderBook::now_us() const {
    auto now = std::chrono::high_resolution_clock::now();
    return std::chrono::duration_cast<std::chrono::microseconds>(
               now.time_since_epoch())
        .count();
}

}  // namespace hft
