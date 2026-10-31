#!/usr/bin/env python3
"""
trader-gold-in: Gold-specific skill for Indian markets

MCX Gold Mini, Gold ETFs, Gold Futures — specialized scans, entry, exit, risk.
"""

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))

# Gold symbols
GOLD_SYMBOLS = {
    "GOLDM.NS": {"name": "MCX Gold Mini (Yahoo proxy)", "segment": "MCX_MINI", "lot_size": 100, "tick_size": 10, "margin_pct": 5},
    "GOLD.NS": {"name": "MCX Gold 1kg (Yahoo proxy)", "segment": "MCX_GOLD", "lot_size": 1, "tick_size": 1, "margin_pct": 5},
    "GOLDBEES.NS": {"name": "Nippon India Gold ETF", "segment": "ETF", "lot_size": 1, "tick_size": 0.01, "margin_pct": 100},
    "GOLDIETF.NS": {"name": "ICICI Prudential Gold ETF", "segment": "ETF", "lot_size": 1, "tick_size": 0.01, "margin_pct": 100},
    "GC=F": {"name": "COMEX Gold Futures", "segment": "COMEX", "lot_size": 100, "tick_size": 0.10, "margin_pct": 5},
    "USDINR=X": {"name": "USD/INR", "segment": "FX", "lot_size": 1, "tick_size": 0.0025, "margin_pct": 2},
}

def fetch_yahoo(symbols: List[str], interval: str = "5m", range_: str = "1d") -> Dict:
    sym_str = ",".join(symbols)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym_str}?interval={interval}&range={range_}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())
    except:
        return {}

def fetch_spark(symbols: List[str]) -> Dict:
    sym_str = ",".join(symbols)
    url = f"https://query1.finance.yahoo.com/v8/finance/spark?symbols={sym_str}&range=1mo&interval=1d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())
    except:
        return {}

def parse_chart(raw: Dict, symbol: str) -> Optional[Dict]:
    try:
        for item in raw.get("chart", {}).get("result", []):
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
    except:
        pass
    return None

def calc_vwap(highs: List, lows: List, closes: List, volumes: List) -> List[Optional[float]]:
    result = []
    cum_pv = 0.0
    cum_vol = 0.0
    for h, l, c, v in zip(highs, lows, closes, volumes):
        if v and v > 0 and h and l and c:
            typical = (h + l + c) / 3
            cum_pv += typical * v
            cum_vol += v
            result.append(cum_pv / cum_vol if cum_vol > 0 else None)
        else:
            result.append(None)
    return result

def get_live_price(symbol: str) -> Optional[float]:
    data = fetch_yahoo([symbol], "1m", "1d")
    parsed = parse_chart(data, symbol)
    if parsed and parsed["close"]:
        return parsed["close"][-1]
    return None

def scan_gold_mcx(args) -> List[Dict]:
    """Scan MCX Gold (GOLDM) for ORB, VWAP, trend."""
    hits = []
    data = fetch_yahoo(["GOLDM.NS"], "5m", "1d")
    bars = parse_chart(data, "GOLDM.NS")
    if not bars:
        return hits

    closes = bars["close"]
    highs = bars["high"]
    lows = bars["low"]
    opens = bars["open"]
    volumes = bars["volume"]
    timestamps = bars["timestamps"]

    if len(closes) < 10:
        return hits

    # ORB (MCX opens 09:00, ORB 09:00-09:20)
    orb_high = max([h for h, ts in zip(highs, timestamps)
                    if datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST).hour == 9
                    and datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST).minute < 20], default=0)
    orb_low = min([l for l, ts in zip(lows, timestamps)
                   if datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST).hour == 9
                   and datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST).minute < 20], default=float('inf'))

    last_close = closes[-1]
    last_ts = timestamps[-1] if timestamps else int(time.time())
    dt = datetime.fromtimestamp(last_ts, tz=timezone.utc).astimezone(IST)

    # Long ORB break
    if orb_high and last_close > orb_high:
        hits.append({
            "symbol": "GOLDM.NS",
            "name": "MCX Gold Mini",
            "segment": "MCX_MINI",
            "setup": "orb_mcx",
            "direction": "LONG",
            "trigger_price": round(last_close, 1),
            "orb_high": round(orb_high, 1),
            "orb_low": round(orb_low, 1) if orb_low != float('inf') else None,
            "timestamp": dt.isoformat(),
        })

    # Short ORB break
    if orb_low != float('inf') and last_close < orb_low:
        hits.append({
            "symbol": "GOLDM.NS",
            "name": "MCX Gold Mini",
            "segment": "MCX_MINI",
            "setup": "orb_mcx_short",
            "direction": "SHORT",
            "trigger_price": round(last_close, 1),
            "orb_high": round(orb_high, 1) if orb_high else None,
            "orb_low": round(orb_low, 1),
            "timestamp": dt.isoformat(),
        })

    # VWAP reclaim
    vwap_vals = calc_vwap(highs, lows, closes, volumes)
    if len(vwap_vals) >= 2 and vwap_vals[-1] and vwap_vals[-2] and closes[-1] and closes[-2]:
        if closes[-2] < vwap_vals[-2] and closes[-1] > vwap_vals[-1]:
            hits.append({
                "symbol": "GOLDM.NS",
                "name": "MCX Gold Mini",
                "segment": "MCX_MINI",
                "setup": "vwap_reclaim",
                "direction": "LONG",
                "trigger_price": round(closes[-1], 1),
                "vwap": round(vwap_vals[-1], 1),
                "timestamp": dt.isoformat(),
            })

    return hits

def scan_gold_etf(args) -> List[Dict]:
    """Scan Gold ETFs for ORB (equity hours)."""
    hits = []
    for sym in ["GOLDBEES.NS", "GOLDIETF.NS"]:
        data = fetch_yahoo([sym], "5m", "1d")
        bars = parse_chart(data, sym)
        if not bars:
            continue

        closes = bars["close"]
        highs = bars["high"]
        lows = bars["low"]
        timestamps = bars["timestamps"]

        if len(closes) < 10:
            continue

        # ORB (09:15-09:35)
        orb_high = max([h for h, ts in zip(highs, timestamps)
                        if datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST).hour == 9
                        and datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST).minute < 35], default=0)
        orb_low = min([l for l, ts in zip(lows, timestamps)
                       if datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST).hour == 9
                       and datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST).minute < 35], default=float('inf'))

        last_close = closes[-1]
        last_ts = timestamps[-1] if timestamps else int(time.time())
        dt = datetime.fromtimestamp(last_ts, tz=timezone.utc).astimezone(IST)

        if orb_high and last_close > orb_high:
            hits.append({
                "symbol": sym,
                "name": GOLD_SYMBOLS[sym]["name"],
                "segment": "ETF",
                "setup": "orb_etf",
                "direction": "LONG",
                "trigger_price": round(last_close, 2),
                "orb_high": round(orb_high, 2),
                "orb_low": round(orb_low, 2) if orb_low != float('inf') else None,
                "timestamp": dt.isoformat(),
            })

    return hits

def check_usdinr_correlation(args) -> Dict:
    """Check USD/INR vs Gold correlation."""
    data = fetch_yahoo(["GC=F", "USDINR=X"], "5m", "1d")
    gold_bars = parse_chart(data, "GC=F")
    fx_bars = parse_chart(data, "USDINR=X")

    if not gold_bars or not fx_bars:
        return {"error": "No data"}

    gold_closes = gold_bars["close"][-20:]
    fx_closes = fx_bars["close"][-20:]

    if len(gold_closes) != len(fx_closes) or len(gold_closes) < 10:
        return {"error": "Insufficient data"}

    # Calculate correlation
    gold_ret = [(gold_closes[i] - gold_closes[i-1])/gold_closes[i-1] for i in range(1, len(gold_closes))]
    fx_ret = [(fx_closes[i] - fx_closes[i-1])/fx_closes[i-1] for i in range(1, len(fx_closes))]

    n = len(gold_ret)
    gold_mean = sum(gold_ret)/n
    fx_mean = sum(fx_ret)/n
    cov = sum((g - gold_mean) * (f - fx_mean) for g, f in zip(gold_ret, fx_ret)) / n
    gold_std = (sum((g - gold_mean)**2 for g in gold_ret)/n)**0.5
    fx_std = (sum((f - fx_mean)**2 for f in fx_ret)/n)**0.5

    corr = cov / (gold_std * fx_std) if gold_std * fx_std != 0 else 0

    return {
        "correlation": round(corr, 3),
        "gold_change_pct": round(gold_ret[-1]*100, 2) if gold_ret else 0,
        "usdinr_change_pct": round(fx_ret[-1]*100, 2) if fx_ret else 0,
        "interpretation": "Negative correlation expected (USD↑ → Gold↓)" if corr < -0.3 else "Correlation breakdown",
    }

def calc_gold_exit(args) -> Dict:
    """Calculate gold-specific stop/target."""
    symbol = args.symbol.upper()
    info = GOLD_SYMBOLS.get(symbol, {"lot_size": 100, "tick_size": 10, "margin_pct": 5})
    lot_size = info["lot_size"]
    tick_size = info["tick_size"]
    margin_pct = info["margin_pct"]

    entry = args.entry
    direction = args.direction
    method = args.method or "atr"

    # Gold ATR typically higher - use wider stops
    atr = args.atr or (entry * 0.015)  # Default 1.5% ATR

    if direction == "LONG":
        if method == "atr":
            stop = entry - 2 * atr
            target = entry + 3 * atr
        elif method == "fixed":
            stop = entry * 0.99
            target = entry * 1.02
        elif method == "support":
            stop = args.support or entry * 0.985
            target = args.resistance or entry * 1.03
    else:
        if method == "atr":
            stop = entry + 2 * atr
            target = entry - 3 * atr
        elif method == "fixed":
            stop = entry * 1.01
            target = entry * 0.98
        elif method == "support":
            stop = args.resistance or entry * 1.015
            target = args.support or entry * 0.97

    # Round to tick
    stop = round(round(stop / tick_size) * tick_size, 1)
    target = round(round(target / tick_size) * tick_size, 1)

    risk_per_unit = abs(entry - stop)
    reward_per_unit = abs(target - entry)
    rr = reward_per_unit / risk_per_unit if risk_per_unit > 0 else 0

    notional = entry * lot_size
    margin = notional * margin_pct / 100
    ctt = target * lot_size * 0.0001  # CTT 0.01%

    return {
        "symbol": symbol,
        "name": info["name"],
        "segment": info["segment"],
        "direction": direction,
        "entry": entry,
        "stop": stop,
        "target": target,
        "risk_per_unit": round(risk_per_unit, 1),
        "reward_per_unit": round(reward_per_unit, 1),
        "risk_reward": f"1:{rr:.2f}",
        "lot_size": lot_size,
        "tick_size": tick_size,
        "margin_per_lot": round(margin, 2),
        "ctt_per_lot": round(ctt, 2),
        "notional_per_lot": round(notional, 2),
    }

def main():
    parser = argparse.ArgumentParser(description="Gold India Skill")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("scan", help="Scan gold (MCX + ETF)")
    sub.add_parser("usdinr", help="USD/INR vs Gold correlation")

    exit_p = sub.add_parser("exit", help="Gold exit calculator")
    exit_p.add_argument("--symbol", required=True, choices=list(GOLD_SYMBOLS.keys()))
    exit_p.add_argument("--entry", type=float, required=True)
    exit_p.add_argument("--direction", choices=["LONG", "SHORT"], required=True)
    exit_p.add_argument("--method", choices=["atr", "fixed", "support"])
    exit_p.add_argument("--atr", type=float)
    exit_p.add_argument("--support", type=float)
    exit_p.add_argument("--resistance", type=float)

    risk_p = sub.add_parser("risk", help="Gold risk check")
    risk_p.add_argument("--symbol", required=True, choices=list(GOLD_SYMBOLS.keys()))
    risk_p.add_argument("--entry", type=float, required=True)
    risk_p.add_argument("--stop", type=float, required=True)
    risk_p.add_argument("--target", type=float, required=True)
    risk_p.add_argument("--direction", choices=["LONG", "SHORT"], required=True)

    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    if args.cmd == "scan":
        print("Scanning MCX Gold Mini...", file=sys.stderr)
        mcx_hits = scan_gold_mcx(args)
        print("Scanning Gold ETFs...", file=sys.stderr)
        etf_hits = scan_gold_etf(args)
        all_hits = mcx_hits + etf_hits

        if args.json:
            print(json.dumps(all_hits, indent=2))
        else:
            for h in all_hits:
                print(f"\n🥇 GOLD SCAN: {h['symbol']} ({h['direction']})")
                print(f"   Setup: {h['setup']} | Trigger: ₹{h['trigger_price']}")
                if 'orb_high' in h:
                    print(f"   ORB: High ₹{h['orb_high']} | Low ₹{h['orb_low']}")
                if 'vwap' in h:
                    print(f"   VWAP: ₹{h['vwap']}")
                print(f"   Time: {h['timestamp'][11:19]}")

    elif args.cmd == "usdinr":
        result = check_usdinr_correlation(args)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"\n💱 USD/INR vs GOLD CORRELATION")
            print(f"   Correlation (20 bars): {result.get('correlation', 'N/A')}")
            print(f"   Gold 5m change: {result.get('gold_change_pct', 0)}%")
            print(f"   USDINR 5m change: {result.get('usdinr_change_pct', 0)}%")
            print(f"   {result.get('interpretation', '')}")

    elif args.cmd == "exit":
        result = calc_gold_exit(args)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"\n🥇 GOLD EXIT: {result['symbol']} ({result['direction']})")
            print(f"   Entry: ₹{result['entry']} | Stop: ₹{result['stop']} | Target: ₹{result['target']}")
            print(f"   Risk/Unit: ₹{result['risk_per_unit']} | Reward/Unit: ₹{result['reward_per_unit']} | R:R {result['risk_reward']}")
            print(f"   Lot: {result['lot_size']} | Tick: ₹{result['tick_size']} | Margin/Lot: ₹{result['margin_per_lot']:,.0f}")
            print(f"   CTT/Lot: ₹{result['ctt_per_lot']:.2f} | Notional: ₹{result['notional_per_lot']:,.0f}")

    elif args.cmd == "risk":
        # Quick risk check
        info = GOLD_SYMBOLS[args.symbol.upper()]
        risk_per_unit = abs(args.entry - args.stop)
        reward_per_unit = abs(args.target - args.entry)
        rr = reward_per_unit / risk_per_unit if risk_per_unit > 0 else 0
        margin = args.entry * info["lot_size"] * info["margin_pct"] / 100

        result = {
            "symbol": args.symbol.upper(),
            "risk_per_unit": risk_per_unit,
            "reward_per_unit": reward_per_unit,
            "risk_reward": f"1:{rr:.2f}",
            "margin_per_lot": margin,
            "ctt_per_lot": args.target * info["lot_size"] * 0.0001,
        }

        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"\n🛡️  GOLD RISK: {args.symbol.upper()}")
            print(f"   R:R {result['risk_reward']} | Margin/Lot: ₹{result['margin_per_lot']:,.0f}")

    return 0

if __name__ == "__main__":
    sys.exit(main())