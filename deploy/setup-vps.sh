#!/bin/bash
# =============================================================================
# VPS Setup Script — Sets up everything on a fresh Ubuntu VPS
#
# Usage (run this ON your VPS after SSHing in):
#   1. Copy the project to your VPS (see deploy/README.md)
#   2. Run: bash deploy/setup-vps.sh
#
# What it does:
#   - Creates a 'trader' user (doesn't run as root)
#   - Installs Python 3.11 and dependencies
#   - Sets up the virtual environment
#   - Installs the systemd service (auto-start, auto-restart)
#   - Sets up log rotation
#   - Sets up the watchdog as a separate service
#   - Sets up a firewall (only SSH allowed in)
# =============================================================================

set -e  # Stop on any error

echo "========================================="
echo "  Crypto HFT Bot — VPS Setup"
echo "========================================="
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo "Please run as root: sudo bash deploy/setup-vps.sh"
    exit 1
fi

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
echo "Project directory: $PROJECT_DIR"
echo ""

# --- Step 1: System packages ---
echo "[1/8] Installing system packages..."
apt-get update -qq
apt-get install -y -qq python3.11 python3.11-venv python3.11-dev g++ git ufw > /dev/null 2>&1
echo "  Done."

# --- Step 2: Create trader user ---
echo "[2/8] Creating 'trader' user..."
if id "trader" &>/dev/null; then
    echo "  User 'trader' already exists."
else
    useradd -m -s /bin/bash trader
    echo "  Created user 'trader'."
fi

# --- Step 3: Copy project to trader's home ---
echo "[3/8] Setting up project in /home/trader/trading..."
DEPLOY_DIR="/home/trader/trading"

if [ "$PROJECT_DIR" != "$DEPLOY_DIR" ]; then
    mkdir -p "$DEPLOY_DIR"
    rsync -a --exclude='.venv' --exclude='data' --exclude='.env' \
          --exclude='__pycache__' --exclude='*.pyc' --exclude='build' \
          "$PROJECT_DIR/" "$DEPLOY_DIR/"
    echo "  Copied project files."
else
    echo "  Already in correct location."
fi

mkdir -p "$DEPLOY_DIR/data/logs"
chown -R trader:trader "$DEPLOY_DIR"
echo "  Permissions set."

# --- Step 4: Virtual environment ---
echo "[4/8] Setting up Python virtual environment..."
sudo -u trader bash -c "cd $DEPLOY_DIR && python3.11 -m venv .venv"
sudo -u trader bash -c "cd $DEPLOY_DIR && source .venv/bin/activate && pip install -q -e '.[dev]'"
echo "  Done."

# --- Step 4b: Build C++ order book extension ---
echo "[4b/8] Building C++ order book extension..."
sudo -u trader bash -c "cd $DEPLOY_DIR && source .venv/bin/activate && python setup.py build_ext --inplace"
echo "  Done."

# --- Step 5: Check for .env file ---
echo "[5/8] Checking API keys..."
if [ ! -f "$DEPLOY_DIR/.env" ]; then
    cp "$DEPLOY_DIR/.env.example" "$DEPLOY_DIR/.env"
    chown trader:trader "$DEPLOY_DIR/.env"
    chmod 600 "$DEPLOY_DIR/.env"
    echo ""
    echo "  !! IMPORTANT: Edit /home/trader/trading/.env with your API keys"
    echo "  !! AND Telegram bot token + chat ID (required for alerts) !!"
    echo "  Run: sudo -u trader nano /home/trader/trading/.env"
    echo ""
else
    chmod 600 "$DEPLOY_DIR/.env"
    echo "  .env file found."
fi

# --- Step 6: Install systemd services ---
echo "[6/8] Installing systemd services..."

# Main bot service
cp "$DEPLOY_DIR/deploy/trading-bot.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable trading-bot
echo "  trading-bot.service installed and enabled."

# Watchdog service
cat > /etc/systemd/system/trading-watchdog.service << 'EOF'
[Unit]
Description=Trading Bot Watchdog
After=trading-bot.service

[Service]
Type=simple
User=trader
Group=trader
WorkingDirectory=/home/trader/trading
EnvironmentFile=/home/trader/trading/.env
ExecStart=/home/trader/trading/.venv/bin/python deploy/watchdog.py
Restart=on-failure
RestartSec=30

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable trading-watchdog
echo "  trading-watchdog.service installed and enabled."

# --- Step 7: Log rotation ---
echo "[7/8] Setting up log rotation..."
cp "$DEPLOY_DIR/deploy/logrotate.conf" /etc/logrotate.d/trading-bot
echo "  Done."

# --- Step 8: Firewall ---
echo "[8/8] Configuring firewall..."
ufw --force reset > /dev/null 2>&1
ufw default deny incoming > /dev/null 2>&1
ufw default allow outgoing > /dev/null 2>&1
ufw allow ssh > /dev/null 2>&1
ufw --force enable > /dev/null 2>&1
echo "  Firewall enabled (only SSH allowed in)."

# --- Done ---
echo ""
echo "========================================="
echo "  Setup Complete!"
echo "========================================="
echo ""
echo "Next steps:"
echo ""
echo "  1. Edit API keys:"
echo "     sudo -u trader nano /home/trader/trading/.env"
echo ""
echo "  2. Start paper trading:"
echo "     sudo systemctl start trading-bot"
echo ""
echo "  3. Watch the logs:"
echo "     sudo journalctl -u trading-bot -f"
echo ""
echo "  4. Start the watchdog:"
echo "     sudo systemctl start trading-watchdog"
echo ""
echo "  5. Check status:"
echo "     sudo systemctl status trading-bot"
echo ""
echo "  6. Switch to live trading (after 48h paper):"
echo "     Edit /etc/systemd/system/trading-bot.service"
echo "     Change 'paper' to 'live' in ExecStart"
echo "     sudo systemctl daemon-reload"
echo "     sudo systemctl restart trading-bot"
echo ""
echo "Useful commands:"
echo "  sudo systemctl stop trading-bot     # Stop the bot"
echo "  sudo systemctl restart trading-bot  # Restart the bot"
echo "  sudo journalctl -u trading-bot -f   # Live logs"
echo "  sudo systemctl status trading-bot   # Is it running?"
echo ""
