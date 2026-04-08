#pragma once

#include <chrono>
#include <functional>
#include <map>
#include <string>
#include <vector>

#include "types.hpp"

namespace hft {

struct OrderBookSnapshot {
    std::string symbol;
    std::string exchange;
    std::vector<PriceLevel> bids;
    std::vector<PriceLevel> asks;
    double mid_price;
    double spread;
    double bid_ask_imbalance;
    uint64_t timestamp_us;
    uint64_t sequence;
};

class OrderBook {
public:
    OrderBook(const std::string& symbol, const std::string& exchange);

    // Apply a full snapshot (replaces all levels)
    void apply_snapshot(const std::vector<PriceLevel>& bids,
                        const std::vector<PriceLevel>& asks,
                        uint64_t sequence = 0);

    // Apply an incremental delta (quantity=0 means delete)
    void apply_delta(Side side, double price, double quantity,
                     uint64_t sequence = 0);

    // Queries
    OrderBookSnapshot snapshot(size_t depth = 20) const;
    double mid_price() const;
    double spread() const;
    double vwap(Side side, double target_quantity) const;
    double book_imbalance(size_t depth = 5) const;

    // State
    bool is_valid() const;
    uint64_t last_sequence() const;
    size_t bid_count() const;
    size_t ask_count() const;

private:
    std::string symbol_;
    std::string exchange_;
    std::map<double, double, std::greater<double>> bids_;  // descending
    std::map<double, double, std::less<double>> asks_;     // ascending
    uint64_t sequence_;

    uint64_t now_us() const;
};

}  // namespace hft
