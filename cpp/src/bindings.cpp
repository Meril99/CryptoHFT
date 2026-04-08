#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "orderbook.hpp"

namespace py = pybind11;

PYBIND11_MODULE(_cpp_orderbook, m) {
    m.doc() = "High-performance order book engine written in C++";

    py::enum_<hft::Side>(m, "Side")
        .value("BUY", hft::Side::BUY)
        .value("SELL", hft::Side::SELL);

    py::class_<hft::PriceLevel>(m, "PriceLevel")
        .def(py::init<double, double>(),
             py::arg("price") = 0.0, py::arg("quantity") = 0.0)
        .def_readwrite("price", &hft::PriceLevel::price)
        .def_readwrite("quantity", &hft::PriceLevel::quantity)
        .def("__repr__", [](const hft::PriceLevel& pl) {
            return "PriceLevel(price=" + std::to_string(pl.price) +
                   ", quantity=" + std::to_string(pl.quantity) + ")";
        });

    py::class_<hft::OrderBookSnapshot>(m, "OrderBookSnapshot")
        .def_readonly("symbol", &hft::OrderBookSnapshot::symbol)
        .def_readonly("exchange", &hft::OrderBookSnapshot::exchange)
        .def_readonly("bids", &hft::OrderBookSnapshot::bids)
        .def_readonly("asks", &hft::OrderBookSnapshot::asks)
        .def_readonly("mid_price", &hft::OrderBookSnapshot::mid_price)
        .def_readonly("spread", &hft::OrderBookSnapshot::spread)
        .def_readonly("bid_ask_imbalance",
                       &hft::OrderBookSnapshot::bid_ask_imbalance)
        .def_readonly("timestamp_us", &hft::OrderBookSnapshot::timestamp_us)
        .def_readonly("sequence", &hft::OrderBookSnapshot::sequence);

    py::class_<hft::OrderBook>(m, "OrderBook")
        .def(py::init<const std::string&, const std::string&>(),
             py::arg("symbol"), py::arg("exchange"))
        .def("apply_snapshot", &hft::OrderBook::apply_snapshot,
             py::arg("bids"), py::arg("asks"), py::arg("sequence") = 0)
        .def("apply_delta", &hft::OrderBook::apply_delta,
             py::arg("side"), py::arg("price"), py::arg("quantity"),
             py::arg("sequence") = 0)
        .def("snapshot", &hft::OrderBook::snapshot,
             py::arg("depth") = 20)
        .def("mid_price", &hft::OrderBook::mid_price)
        .def("spread", &hft::OrderBook::spread)
        .def("vwap", &hft::OrderBook::vwap,
             py::arg("side"), py::arg("target_quantity"))
        .def("book_imbalance", &hft::OrderBook::book_imbalance,
             py::arg("depth") = 5)
        .def("is_valid", &hft::OrderBook::is_valid)
        .def("last_sequence", &hft::OrderBook::last_sequence)
        .def("bid_count", &hft::OrderBook::bid_count)
        .def("ask_count", &hft::OrderBook::ask_count);
}
