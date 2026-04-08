#pragma once

#include <cstdint>

namespace hft {

enum class Side { BUY, SELL };

struct PriceLevel {
    double price;
    double quantity;

    PriceLevel() : price(0.0), quantity(0.0) {}
    PriceLevel(double p, double q) : price(p), quantity(q) {}
};

}  // namespace hft
