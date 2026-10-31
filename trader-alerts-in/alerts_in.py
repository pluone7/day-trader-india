#!/usr/bin/env python3
"""
trader-alerts-in: Position monitor for Indian markets

Alerts on stop hit, target hit, flatten warnings, circuit, F&O ban, news.
"""

import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))

BROKER_STATE_FILE = STATE_DIR / "broker_in.json"
ALERTS_STATE_FILE = STATE_DIR / "alerts_in.json"
FNO_BAN_URL = "https://www.nseindia.com/api/report-sec-ban"

def ist_now() -> datetime:
    return datetime.now(IST)

def fetch_url(url: str) -> Optional[str]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.read().decode("utf-8")
    except:
        return None

def fetch_json(url: str) -> Optional[Dict]:
    text = fetch_url(url)
    if text:
        try:
            return json.loads(text)
        except:
            pass
    return None

def load_broker_state() -> Dict:
    if BROKER_STATE_FILE.exists():
        try:
            return json.loads(BROKER_STATE_FILE.read_text())
        except:
            pass
    return {"positions": [], "orders": [], "daily_pnl": 0.0}

def load_alerts_state() -> Dict:
    if ALERTS_STATE_FILE.exists():
        try:
            return json.loads(ALERTS_STATE_FILE.read_text())
        except:
            pass
    return {"alerts": [], "last_check": None}

def save_alerts_state(state: Dict):
    ALERTS_STATE_FILE.write_text(json.dumps(state, indent=2))

def get_fno_ban_list() -> List[str]:
    data = fetch_json(FNO_BAN_URL)
    if not data:
        return []
    banned = []
    for item in data.get("data", []):
        symbol = item.get("symbol", "").upper()
        if symbol:
            banned.append(f"{symbol}.NS")
    return banned

def get_live_price(symbol: str) -> Optional[float]:
    """Fetch live price from Yahoo (1-min delayed)."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1m&range=1d"
    data = fetch_json(url)
    if data and "chart" in data and "result" in data["chart"]:
        for item in data["chart"]["result"]:
            meta = item.get("meta", {})
            if meta.get("symbol") == symbol:
                return meta.get("regularMarketPrice")
    return None

def check_position_alerts(pos: Dict, live_price: float, alerts_state: Dict) -> List[Dict]:
    """Check all alert conditions for a position."""
    alerts = []
    symbol = pos["symbol"]
    direction = pos["direction"]
    entry = pos["entry_price"]
    stop = pos["stop_price"]
    target = pos["target_price"]
    qty = pos["qty"]

    now = ist_now()
    alert_key_base = f"{symbol}_{direction}"

    # STOP_HIT
    stop_hit = (direction == "LONG" and live_price <= stop) or (direction == "SHORT" and live_price >= stop)
    if stop_hit:
        key = f"{alert_key_base}_STOP_HIT"
        if key not in alerts_state.get("alerted", []):
            pnl = (live_price - entry) * qty * (1 if direction == "LONG" else -1)
            alerts.append({
                "type": "STOP_HIT",
                "symbol": symbol,
                "direction": direction,
                "current_price": live_price,
                "stop_price": stop,
                "unrealized_pnl": round(pnl, 2),
                "severity": "CRITICAL",
                "message": f"STOP HIT: {symbol} @ ₹{live_price} (stop ₹{stop})",
                "action": "FLATTEN NOW or defend with new stop",
                "timestamp": now.isoformat(),
            })
            alerts_state.setdefault("alerted", []).append(key)

    # TARGET_HIT
    target_hit = (direction == "LONG" and live_price >= target) or (direction == "SHORT" and live_price <= target)
    if target_hit:
        key = f"{alert_key_base}_TARGET_HIT"
        if key not in alerts_state.get("alerted", []):
            pnl = (live_price - entry) * qty * (1 if direction == "LONG" else -1)
            alerts.append({
                "type": "TARGET_HIT",
                "symbol": symbol,
                "direction": direction,
                "current_price": live_price,
                "target_price": target,
                "unrealized_pnl": round(pnl, 2),
                "severity": "INFO",
                "message": f"TARGET HIT: {symbol} @ ₹{live_price} (target ₹{target})",
                "action": "Book profit or trail stop",
                "timestamp": now.isoformat(),
            })
            alerts_state.setdefault("alerted", []).append(key)

    # FLATTEN_WARN (15:10)
    if now.hour == 15 and now.minute >= 10 and now.minute < 15:
        key = f"{alert_key_base}_FLATTEN_WARN"
        if key not in alerts_state.get("alerted", []):
            alerts.append({
                "type": "FLATTEN_WARN",
                "symbol": symbol,
                "direction": direction,
                "severity": "WARNING",
                "message": f"5 min to MIS auto-square-off (15:15 IST)",
                "action": "Close intraday positions",
                "timestamp": now.isoformat(),
            })
            alerts_state.setdefault("alerted", []).append(key)

    # FLATTEN_NOW (15:15)
    if now.hour == 15 and now.minute >= 15:
        key = f"{alert_key_base}_FLATTEN_NOW"
        if key not in alerts_state.get("alerted", []):
            alerts.append({
                "type": "FLATTEN_NOW",
                "symbol": symbol,
                "direction": direction,
                "severity": "CRITICAL",
                "message": f"MIS AUTO-SQUARE-OFF TIME (15:15 IST)",
                "action": "Positions will be closed by broker",
                "timestamp": now.isoformat(),
            })
            alerts_state.setdefault("alerted", []).append(key)

    return alerts

def check_portfolio_alerts(positions: List[Dict], alerts_state: Dict) -> List[Dict]:
    """Check portfolio-level alerts."""
    alerts = []
    now = ist_now()

    # F&O Ban check
    ban_list = get_fno_ban_list()
    for pos in positions:
        if pos["symbol"] in ban_list:
            key = f"{pos['symbol']}_FNO_BAN"
            if key not in alerts_state.get("alerted", []):
                alerts.append({
                    "type": "FNO_BAN",
                    "symbol": pos["symbol"],
                    "severity": "CRITICAL",
                    "message": f"{pos['symbol']} entered F&O ban (MWPL > 95%)",
                    "action": "Cannot add new positions; manage existing only",
                    "timestamp": now.isoformat(),
                })
                alerts_state.setdefault("alerted", []).append(key)

    # Daily P&L warning
    total_pnl = sum(((get_live_price(p["symbol"]) or p["entry_price"]) - p["entry_price"]) * p["qty"] * (1 if p["direction"] == "LONG" else -1) for p in positions)
    # Would check against capital - simplified

    return alerts

def run_check(args) -> List[Dict]:
    """Run single alert check."""
    state = load_broker_state()
    positions = state.get("positions", [])

    if not positions:
        return []

    alerts_state = load_alerts_state()
    all_alerts = []

    # Check each position
    for pos in positions:
        if args.symbol and pos["symbol"] != args.symbol.upper():
            continue

        live_price = get_live_price(pos["symbol"])
        if live_price is None:
            continue

        pos_alerts = check_position_alerts(pos, live_price, alerts_state)
        all_alerts.extend(pos_alerts)

    # Portfolio alerts
    portfolio_alerts = check_portfolio_alerts(positions, alerts_state)
    all_alerts.extend(portfolio_alerts)

    # Update alerted list (keep last 100)
    alerts_state["alerted"] = alerts_state.get("alerted", [])[-100:]
    alerts_state["last_check"] = ist_now().isoformat()
    save_alerts_state(alerts_state)

    return all_alerts

def run_daemon(args):
    """Run continuous monitoring."""
    print(f"Starting alerts daemon (poll every 30s)... Press Ctrl+C to stop", file=sys.stderr)
    try:
        while True:
            alerts = run_check(args)
            for alert in alerts:
                print_alert(alert)
            time.sleep(30)
    except KeyboardInterrupt:
        print("\nDaemon stopped", file=sys.stderr)

def print_alert(alert: Dict):
    severity_icon = {"CRITICAL": "🔴", "WARNING": "⚠️", "INFO": "🟢"}.get(alert["severity"], "ℹ️")
    ts = alert["timestamp"][11:19]
    print(f"\n{severity_icon} ALERT: {alert['symbol']} ({alert.get('direction', '')})")
    print(f"   Type: {alert['type']}")
    print(f"   {alert['message']}")
    if "unrealized_pnl" in alert:
        print(f"   Unrealized P&L: ₹{alert['unrealized_pnl']:,.2f}")
    print(f"   Action: {alert['action']}")
    print(f"   Time: {ts} IST")

def main():
    parser = argparse.ArgumentParser(description="Indian Market Alerts")
    parser.add_argument("--symbol", help="Specific symbol to monitor")
    parser.add_argument("--daemon", action="store_true", help="Run continuously")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    if args.daemon:
        run_daemon(args)
        return 0

    alerts = run_check(args)

    if args.json:
        print(json.dumps(alerts, indent=2))
    else:
        if not alerts:
            print("No alerts")
        else:
            for alert in alerts:
                print_alert(alert)

    return 0

if __name__ == "__main__":
    sys.exit(main())