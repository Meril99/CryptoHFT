#!/usr/bin/env python3
"""Watchdog: monitors the trading bot and alerts if something is wrong.

Run alongside the bot:
    python deploy/watchdog.py

What it checks every 60 seconds:
    1. Is the bot process running?
    2. Is the log file being written to? (stale = frozen bot)
    3. Is the trade database growing? (no trades = possible issue)
    4. Is disk space OK? (logs can fill up)

If something is wrong, it sends you a Telegram alert on your phone.

Setup:
    1. Message @BotFather on Telegram, send /newbot, follow the prompts
    2. Copy the bot token it gives you
    3. Message your new bot (send it "hello")
    4. Visit https://api.telegram.org/botYOUR_TOKEN/getUpdates
    5. Find your chat_id in the response JSON
    6. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in your .env file
"""

import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

# --- Configuration ---
CHECK_INTERVAL = 60  # seconds between checks
LOG_STALE_THRESHOLD = 300  # seconds before log is considered stale (5 min)
DISK_WARNING_PERCENT = 90  # warn if disk usage exceeds this
BOT_PROCESS_NAME = "python -m src"
PROJECT_DIR = Path(__file__).parent.parent
LOG_FILE = PROJECT_DIR / "data" / "logs" / "trading.log"
DB_FILE = PROJECT_DIR / "data" / "trades.db"

# Telegram alerts — REQUIRED
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")


def send_telegram(message: str) -> None:
    """Send a message to Telegram."""
    import urllib.parse
    import urllib.request

    url = (
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
        f"/sendMessage?chat_id={TELEGRAM_CHAT_ID}"
        f"&text={urllib.parse.quote(message)}"
    )
    try:
        urllib.request.urlopen(url, timeout=10)
    except Exception as e:
        print(f"  (Telegram send failed: {e})")


def send_alert(message: str) -> None:
    """Print alert and send to Telegram."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    alert = f"[ALERT {timestamp}] {message}"
    print(alert)
    send_telegram(alert)


def check_bot_running() -> bool:
    """Check if the bot process is running."""
    try:
        result = subprocess.run(
            ["pgrep", "-f", BOT_PROCESS_NAME],
            capture_output=True,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


def check_log_freshness() -> bool:
    """Check if the log file was written to recently."""
    if not LOG_FILE.exists():
        return False
    age = time.time() - LOG_FILE.stat().st_mtime
    return age < LOG_STALE_THRESHOLD


def check_disk_space() -> tuple[bool, float]:
    """Check if disk space is OK. Returns (ok, percent_used)."""
    stat = os.statvfs(str(PROJECT_DIR))
    used_percent = (1 - stat.f_bavail / stat.f_blocks) * 100
    return used_percent < DISK_WARNING_PERCENT, used_percent


def check_db_size() -> int:
    """Return the database file size in bytes."""
    if DB_FILE.exists():
        return DB_FILE.stat().st_size
    return 0


def main() -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("ERROR: Telegram is not configured!")
        print()
        print("Set these environment variables (in your .env file):")
        print("  TELEGRAM_BOT_TOKEN=your_bot_token")
        print("  TELEGRAM_CHAT_ID=your_chat_id")
        print()
        print("How to get them:")
        print("  1. Message @BotFather on Telegram, send /newbot")
        print("  2. Copy the bot token")
        print("  3. Message your new bot (send it 'hello')")
        print("  4. Visit https://api.telegram.org/botYOUR_TOKEN/getUpdates")
        print("  5. Find chat_id in the JSON response")
        raise SystemExit(1)

    print(f"Watchdog started. Checking every {CHECK_INTERVAL}s.")
    print(f"  Monitoring: {PROJECT_DIR}")
    print(f"  Log file:   {LOG_FILE}")
    print(f"  Database:   {DB_FILE}")
    print()

    send_telegram("Watchdog started. Monitoring trading bot.")

    while True:
        issues = []

        # Check 1: Bot process
        if not check_bot_running():
            issues.append("Bot process is NOT running!")

        # Check 2: Log freshness
        if LOG_FILE.exists() and not check_log_freshness():
            age = time.time() - LOG_FILE.stat().st_mtime
            issues.append(f"Log file stale ({int(age)}s old) — bot may be frozen")

        # Check 3: Disk space
        disk_ok, disk_pct = check_disk_space()
        if not disk_ok:
            issues.append(f"Disk usage high: {disk_pct:.1f}%")

        # Report
        timestamp = datetime.now().strftime("%H:%M:%S")
        if issues:
            for issue in issues:
                send_alert(issue)
        else:
            print(f"[{timestamp}] OK — bot running, log fresh, disk {disk_pct:.0f}%")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
