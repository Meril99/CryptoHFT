#!/bin/bash
# Run the trading bot in paper (simulated) mode
cd "$(dirname "$0")/.."
source .venv/bin/activate
python -m src paper
