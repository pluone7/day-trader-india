#!/usr/bin/env python3
"""
trader-entry-in: Entry timer for Indian markets (Nifty 50, Bank Nifty, Gold)

Watches 1-min/5-min bars for trigger conditions on scanner hits.
"""

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# ─── Configuration ───
ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
WATCHLIST_FILE = TRADER_DIR / "watchlist_in.json"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))

# Lot sizes for Indian F&O (approximate, update periodically)
LOT_SIZES = {
    "RELIANCE.NS": 250, "TCS.NS": 175, "HDFCBANK.NS": 550, "ICICIBANK.NS": 700,
    "INFY.NS": 400, "HINDUNILVR.NS": 300, "ITC.NS": 1600, "SBIN.NS": 3000,
    "BHARTIARTL.NS": 950, "KOTAKBANK.NS": 400, "LT.NS": 375, "AXISBANK.NS": 625,
    "ASIANPAINT.NS": 300, "MARUTI.NS": 100, "SUNPHARMA.NS": 700, "TITAN.NS": 375,
    "ULTRACEMCO.NS": 100, "WIPRO.NS": 1500, "ONGC.NS": 2700, "NTPC.NS": 5700,
    "POWERGRID.NS": 2700, "COALINDIA.NS": 2200, "BAJFINANCE.NS": 125, "HCLTECH.NS": 350,
    "ADANIENT.NS": 800, "ADANIPORTS.NS": 1250, "JSWSTEEL.NS": 900, "TATAMOTORS.NS": 1425,
    "TATASTEEL.NS": 2500, "BAJAJFINSV.NS": 125, "NESTLEIND.NS": 50, "BRITANNIA.NS": 200,
    "CIPLA.NS": 650, "DRREDDY.NS": 125, "EICHERMOT.NS": 50, "GRASIM.NS": 475,
    "HEROMOTOCO.NS": 150, "HINDALCO.NS": 1300, "INDUSINDBK.NS": 400, "BPCL.NS": 1800,
    "TATACONSUM.NS": 550, "DIVISLAB.NS": 200, "APOLLOHOSP.NS": 200, "SHRIRAMFIN.NS": 600,
    "SBILIFE.NS": 500, "HDFCLIFE.NS": 550,
    # Bank Nifty
    "BANKBARODA.NS": 3400, "PNB.NS": 7000, "FEDERALBNK.NS": 4000, "IDFCFIRSTB.NS": 4500,
    "RBLBANK.NS": 2500, "AUBANK.NS": 400,
    # Indices (futures lot sizes)
    "^NSEI": 50,      # Nifty 50
    "^NSEBANK": 15,   # Bank Nifty
    # Gold
    "GOLDBEES.NS": 1,     # ETF - 1 unit
    "GOLDM.NS": 100,      # Gold Mini - 100g
}

DEFAULT_LOT = 1

REQUEST_PAUSE = 0.5

def ist_now() -> datetime:
    return datetime.now(IST)

def is_market_hours(dt: Optional[datetime] = None) -> bool:
    dt = dt or ist_now()
    if dt.weekday() >= 5:
        return False
    market_open = dt.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = dt.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= dt <= market_close

def fetch_url(url: str) -> Optional[str]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.read().decode("utf-8")
    except Exception:
        return None

def fetch_json(url: str) -> Optional[Dict]:
    text = fetch_url(url)
    if text:
        try:
            return json.loads(text)
        except:
            pass
    return None

def fetch_intraday_1m(symbols: List[str]) -> Dict[str, Dict]:
    """Fetch 1-min bars from Yahoo v8 (limited availability for Indian symbols)."""
    sym_str = ",".join(symbols)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym_str}?interval=1m&range=1d"
    return fetch_json(url) or {}

def fetch_intraday_5m(symbols: List[str]) -> Dict[str, Dict]:
    """Fetch 5-min bars from Yahoo v8."""
    sym_str = ",".join(symbols)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym_str}?interval=5m&range=1d"
    return fetch_json(url) or {}

def parse_chart_data(raw: Dict, symbol: str) -> Optional[Dict]:
    """Parse Yahoo v8 chart response."""
    try:
        result = raw.get("chart", {}).get("result", [])
        for item in result:
            if item.get("meta", {}).get("symbol") == symbol:
                ts = item.get("timestamp", [])
                ind = item.get("indicators", {}).get("quote", [{}])[0]
                return {
                    "timestamps": ts,
                    "open": ind.get("open", []),
                    "high": ind.get("high", []),
                    "low": ind.get("low", []),
                    "close": ind.get("close", []),
                    "volume": ind.get("volume", []),
                }
    except Exception:
        pass
    return None

def load_watchlist() -> List[Dict]:
    if WATCHLIST_FILE.exists():
        try:
            return json.loads(WATCHLIST_FILE.read_text())
        except:
            pass
    return []

def get_lot_size(symbol: str) -> int:
    return LOT_SIZES.get(symbol, DEFAULT_LOT)

def calc_stop_target(symbol: str, setup: str, direction: str, trigger: float,
                     orb_high: float, orb_low: float, vwap: Optional[float] = None) -> Dict:
    """Calculate suggested stop and target based on setup."""
    if direction == "LONG":
        if setup == "orb_5m":
            stop = orb_low
            target = trigger + (trigger - stop) * 1.5  # 1.5R
        elif setup == "vwap_reclaim":
            stop = vwap if vwap else trigger * 0.995
            target = trigger + (trigger - stop) * 2.0
        elif setup == "breakout_20d":
            stop = trigger * 0.98
            target = trigger * 1.04
        elif setup in ("gap_up", "bull_flag"):
            stop = trigger * 0.99
            target = trigger * 1.03
        else:
            stop = trigger * 0.99
            target = trigger * 1.02
    else:  # SHORT
        if setup == "orb_5m_short":
            stop = orb_high
            target = trigger - (stop - trigger) * 1.5
        elif setup == "gap_down":
            stop = trigger * 1.01
            target = trigger * 0.97
        else:
            stop = trigger * 1.01
            target = trigger * 0.98

    rr = abs(target - trigger) / abs(trigger - stop) if trigger != stop else 0
    return {
        "suggested_stop": round(stop, 2),
        "suggested_target": round(target, 2),
        "risk_reward": f"1:{rr:.1f}" if rr > 0 else "N/A",
    }

def check_orb_trigger(symbol: str, setup_data: Dict, bars_1m: Dict) -> Optional[Dict]:
    """Check ORB trigger on 1-min bars."""
    orb_high = setup_data.get("orb_high")
    orb_low = setup_data.get("orb_low")
    if not orb_high or not orb_low:
        return None

    closes = bars_1m.get("close", [])
    highs = bars_1m.get("high", [])
    lows = bars_1m.get("low", [])
    timestamps = bars_1m.get("timestamps", [])

    if len(closes) < 2:
        return None

    # Check most recent completed 1-min bar
    last_close = closes[-2]  # -1 is current forming bar
    last_high = highs[-2]
    last_low = lows[-2]
    last_ts = timestamps[-2] if timestamps else int(time.time())

    if last_close is None:
        return None

    dt = datetime.fromtimestamp(last_ts, tz=timezone.utc).astimezone(IST)

    # Long trigger: close > ORB high
    if last_close > orb_high:
        stop_target = calc_stop_target(symbol, "orb_5m", "LONG", last_close, orb_high, orb_low)
        return {
            "symbol": symbol,
            "name": setup_data.get("name", symbol),
            "segment": setup_data.get("segment", ""),
            "setup": "orb_5m",
            "direction": "LONG",
            "trigger_price": round(last_close, 2),
            "trigger_time": dt.isoformat(),
            "orb_high": orb_high,
            "orb_low": orb_low,
            **stop_target,
            "lot_size": get_lot_size(symbol),
            "ticket_id": f"entry_{dt.strftime('%Y%m%d_%H%M%S')}_{symbol.replace('.NS','')}",
        }

    # Short trigger: close < ORB low
    if last_close < orb_low:
        stop_target = calc_stop_target(symbol, "orb_5m_short", "SHORT", last_close, orb_high, orb_low)
        return {
            "symbol": symbol,
            "name": setup_data.get("name", symbol),
            "segment": setup_data.get("segment", ""),
            "setup": "orb_5m_short",
            "direction": "SHORT",
            "trigger_price": round(last_close, 2),
            "trigger_time": dt.isoformat(),
            "orb_high": orb_high,
            "orb_low": orb_low,
            **stop_target,
            "lot_size": get_lot_size(symbol),
            "ticket_id": f"entry_{dt.strftime('%Y%m%d_%H%M%S')}_{symbol.replace('.NS','')}",
        }

    return None

def check_vwap_trigger(symbol: str, setup_data: Dict, bars_1m: Dict, vwap_vals: List[float]) -> Optional[Dict]:
    """Check VWAP reclaim trigger."""
    closes = bars_1m.get("close", [])
    timestamps = bars_1m.get("timestamps", [])

    if len(closes) < 2 or len(vwap_vals) < 2:
        return None

    last_close = closes[-2]
    prev_close = closes[-3] if len(closes) > 2 else None
    last_vwap = vwap_vals[-2]
    prev_vwap = vwap_vals[-3] if len(vwap_vals) > 2 else None
    last_ts = timestamps[-2] if timestamps else int(time.time())

    if not all([last_close, prev_close, last_vwap, prev_vwap]):
        return None

    dt = datetime.fromtimestamp(last_ts, tz=timezone.utc).astimezone(IST)

    # Long: was below VWAP, now above
    if prev_close < prev_vwap and last_close > last_vwap:
        stop_target = calc_stop_target(symbol, "vwap_reclaim", "LONG", last_close, 0, 0, last_vwap)
        return {
            "symbol": symbol,
            "name": setup_data.get("name", symbol),
            "segment": setup_data.get("segment", ""),
            "setup": "vwap_reclaim",
            "direction": "LONG",
            "trigger_price": round(last_close, 2),
            "trigger_time": dt.isoformat(),
            "vwap": last_vwap,
            **stop_target,
            "lot_size": get_lot_size(symbol),
            "ticket_id": f"entry_{dt.strftime('%Y%m%d_%H%M%S')}_{symbol.replace('.NS','')}",
        }

    return None

def main():
    parser = argparse.ArgumentParser(description="Indian Market Entry Timer")
    parser.add_argument("--symbol", help="Specific symbol to watch")
    parser.add_argument("--setup", help="Filter by setup type")
    parser.add_argument("--tf", choices=["1m", "5m"], default="5m", help="Timeframe")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    if not is_market_hours():
        print("Market closed", file=sys.stderr)
        return 1

    watchlist = load_watchlist()
    if not watchlist:
        print("No watchlist. Run scanner first.", file=sys.stderr)
        return 1

    # Filter watchlist
    if args.symbol:
        watchlist = [w for w in watchlist if w.get("symbol") == args.symbol.upper()]
    if args.setup:
        watchlist = [w for w in watchlist if w.get("setup") == args.setup]

    if not watchlist:
        print("No matching watchlist items", file=sys.stderr)
        return 1

    symbols = list(set(w.get("symbol") for w in watchlist))

    print(f"Watching {len(symbols)} symbols for entry triggers ({args.tf})...", file=sys.stderr)

    # Fetch 1-min bars for triggers
    if args.tf == "1m":
        raw_data = fetch_intraday_1m(symbols)
    else:
        raw_data = fetch_intraday_5m(symbols)

    # Also fetch 5m for VWAP calculation
    raw_5m = fetch_intraday_5m(symbols)

    triggers = []

    for item in watchlist:
        sym = item.get("symbol")
        setup = item.get("setup")

        bars_1m = parse_chart_data(raw_data, sym)
        bars_5m = parse_chart_data(raw_5m, sym)

        if not bars_1m:
            continue

        # Calculate VWAP from 5m bars
        vwap_vals = []
        if bars_5m:
            highs = bars_5m.get("high", [])
            lows = bars_5m.get("low", [])
            closes = bars_5m.get("close", [])
            volumes = bars_5m.get("volume", [])
            if all(len(arr) == len(closes) for arr in [highs, lows, volumes]):
                cum_pv = 0.0
                cum_vol = 0.0
                for h, l, c, v in zip(highs, lows, closes, volumes):
                    if v and v > 0 and h and l and c:
                        typical = (h + l + c) / 3
                        cum_pv += typical * v
                        cum_vol += v
                        vwap_vals.append(cum_pv / cum_vol if cum_vol > 0 else None)
                    else:
                        vwap_vals.append(None)

        # Check triggers based on setup
        trigger = None
        if setup in ("orb_5m", "orb_5m_short"):
            trigger = check_orb_trigger(sym, item, bars_1m)
        elif setup == "vwap_reclaim":
            trigger = check_vwap_trigger(sym, item, bars_1m, vwap_vals)

        if trigger:
            triggers.append(trigger)

    # Output
    if args.json:
        print(json.dumps(triggers, indent=2))
    else:
        for t in triggers:
            print(f"\n🎯 ENTRY TRIGGER: {t['symbol']} ({t['direction']})")
            print(f"   Setup: {t['setup']} | Trigger: ₹{t['trigger_price']} @ {t['trigger_time'][11:19]}")
            print(f"   Stop: ₹{t['suggested_stop']} | Target: ₹{t['suggested_target']} | R:R {t['risk_reward']}")
            print(f"   Lot Size: {t['lot_size']} | Ticket: {t['ticket_id']}")

    if not triggers:
        print("No triggers yet. Re-run to monitor.", file=sys.stderr)

    return 0

if __name__ == "__main__":
    sys.exit(main())