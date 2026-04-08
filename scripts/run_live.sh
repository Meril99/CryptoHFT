#!/bin/bash
# Run the trading bot in LIVE mode with REAL money
# Make sure you have:
# 1. Set API keys in .env
# 2. Paper traded for at least 48 hours
# 3. Started with minimum amounts

cd "$(dirname "$0")/.."

echo "WARNING: This will trade with REAL money!"
echo "Make sure you have:"
echo "  - Set API keys in .env"
echo "  - Paper traded for at least 48 hours"
echo "  - Reviewed config/live.toml settings"
echo ""
read -p "Type 'yes' to continue: " confirm

if [ "$confirm" != "yes" ]; then
    echo "Cancelled."
    exit 1
fi

source .venv/bin/activate
python -m src live
