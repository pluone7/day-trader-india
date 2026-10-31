#!/usr/bin/env python3
"""
Alert script for Bank Nifty / Nifty / Gold BUY setups.

Run via cron/Task Scheduler to get notified when buy setups appear.
Usage:
  python alert_buy_setups.py --symbol ^NSEBANK --webhook-url <discord/slack/webhook>
  python alert_buy_setups.py --symbol ^NSEI --telegram-bot <token> --chat-id <id>
  python alert_buy_setups.py --symbol ^NSEBANK --print-only  # Just print to console

Schedule example (cron):
  */5 9-15 * * 1-5 python /path/alert_buy_setups.py --symbol ^NSEBANK --webhook-url $WEBHOOK
  (Every 5 minutes during market hours Mon-Fri)
"""

import argparse
import json
import os
import sys
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

# Add trader directories to path
ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
sys.path.insert(0, str(TRADER_DIR))
sys.path.insert(0, str(ROOT / "trader-options-in"))

from options_in import scan_options, INDICES, GOLD_CONFIG

IST = timezone(timedelta(hours=5, minutes=30))


def ist_now():
    return datetime.now(IST)


def is_market_hours():
    """Check if current time is within NSE market hours (9:15-15:30 IST, Mon-Fri)."""
    now = ist_now()
    if now.weekday() >= 5:  # Sat=5, Sun=6
        return False
    market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now <= market_close


def send_webhook(webhook_url: str, message: str):
    """Send alert to webhook (Discord/Slack/Generic)."""
    try:
        import urllib.request
        data = json.dumps({"content": message}).encode()
        req = urllib.request.Request(webhook_url, data=data, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)
        return True
    except Exception as e:
        print(f"Webhook error: {e}", file=sys.stderr)
        return False


def send_telegram(bot_token: str, chat_id: str, message: str):
    """Send alert via Telegram bot."""
    try:
        import urllib.request
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        data = json.dumps({"chat_id": chat_id, "text": message, "parse_mode": "HTML"}).encode()
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)
        return True
    except Exception as e:
        print(f"Telegram error: {e}", file=sys.stderr)
        return False


def format_buy_alert(symbol: str, hits: list) -> str:
    """Format buy setups for alert message."""
    if not hits:
        return ""

    name = INDICES.get(symbol, {}).get("name", symbol) if symbol in INDICES else GOLD_CONFIG.get("name", symbol)

    lines = [f"🟢 <b>{name} BUY SETUPS ALERT</b>", f"⏰ {ist_now().strftime('%H:%M:%S IST')}", ""]

    for h in hits:
        lines.append(f"📊 <b>{h['expiry']} {h['strike']}{h['type']}</b>")
        lines.append(f"   Spot: ₹{h['underlying']} | Premium: ₹{h['premium']} | IV: {h['iv']}%")
        lines.append(f"   Target: ₹{h['target_premium']} | Stop: ₹{h['stop_premium']} | R:R {h['risk_reward']}")
        lines.append(f"   Δ{h['delta']} Γ{h['gamma']} θ{h['theta']} ν{h['vega']}")
        lines.append(f"   θ cost: ₹{h['daily_theta_cost']:.0f}/lot | Margin: ₹{h['margin_per_lot']:.0f}/lot")
        lines.append(f"   DTE: {h['days_to_expiry']} | Lot: {h['lot_size']}")
        lines.append("")

    return "\n".join(lines)


def check_buy_setups(symbol: str, use_fixture: bool = False, delta: float = 0.5) -> list:
    """Scan for BUY setups (LONG CE) for given symbol."""
    # Create a mock args object for scan_options
    class Args:
        def __init__(self):
            self.fixture = use_fixture
            self.delta = delta

    args = Args()
    all_hits = scan_options(args)

    # Filter for BUY setups (LONG CE) for the specified symbol
    buy_hits = [h for h in all_hits
                if h["symbol"] == symbol
                and h["direction"] == "LONG"
                and h["type"] == "CE"]

    return buy_hits


def main():
    parser = argparse.ArgumentParser(description="Alert on BUY setups for Indian indices")
    parser.add_argument("--symbol", choices=["^NSEI", "^NSEBANK", "GOLDM.NS"], required=True,
                        help="Symbol to monitor")
    parser.add_argument("--fixture", action="store_true", help="Use fixture data (testing)")
    parser.add_argument("--delta", type=float, default=0.5, help="Target delta")
    parser.add_argument("--webhook-url", help="Discord/Slack webhook URL")
    parser.add_argument("--telegram-bot", help="Telegram bot token")
    parser.add_argument("--chat-id", help="Telegram chat ID")
    parser.add_argument("--print-only", action="store_true", help="Print to console only")
    parser.add_argument("--only-if-new", action="store_true", help="Only alert if different from last check")

    args = parser.parse_args()

    # Check market hours (skip if not trading hours and not fixture mode)
    if not args.fixture and not is_market_hours():
        print(f"Outside market hours, skipping...")
        return 0

    # Scan for buy setups
    print(f"Scanning {args.symbol} for BUY setups...", file=sys.stderr)
    buy_hits = check_buy_setups(args.symbol, use_fixture=args.fixture, delta=args.delta)

    if not buy_hits:
        print(f"No BUY setups found for {args.symbol}", file=sys.stderr)
        return 0

    # Format message
    message = format_buy_alert(args.symbol, buy_hits)

    # Handle "only if new" - compare with last state
    if args.only_if_new:
        state_file = Path(f"/tmp/buy_alert_{args.symbol.replace('^', '').replace('.', '_')}.json")
        last_hits = []
        if state_file.exists():
            try:
                last_hits = json.loads(state_file.read_text())
            except:
                pass

        # Simple comparison - check if strikes changed
        current_strikes = set((h['expiry'], h['strike']) for h in buy_hits)
        last_strikes = set((h['expiry'], h['strike']) for h in last_hits)

        if current_strikes == last_strikes:
            print("No change from last check, skipping alert", file=sys.stderr)
            return 0

        # Save current state
        state_file.write_text(json.dumps(buy_hits))

    # Send alerts
    if args.print_only or (not args.webhook_url and not args.telegram_bot):
        print(message)
    else:
        if args.webhook_url:
            send_webhook(args.webhook_url, message)
        if args.telegram_bot and args.chat_id:
            send_telegram(args.telegram_bot, args.chat_id, message)

    return 0


if __name__ == "__main__":
    sys.exit(main())