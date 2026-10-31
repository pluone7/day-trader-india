#!/usr/bin/env python3
"""
trader-exit-in: Exit planner for Indian markets (Nifty 50, Bank Nifty, Gold)

Sets stop-loss and target before entry. Compatible with F&O lot sizes, tick sizes.
"""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))

# Lot sizes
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
    "BANKBARODA.NS": 3400, "PNB.NS": 7000, "FEDERALBNK.NS": 4000, "IDFCFIRSTB.NS": 4500,
    "RBLBANK.NS": 2500, "AUBANK.NS": 400,
    "^NSEI": 50, "^NSEBANK": 15,
    "GOLDBEES.NS": 1, "GOLDM.NS": 100,
}
DEFAULT_LOT = 1

# Tick sizes by price range (NSE)
def get_tick_size(price: float) -> float:
    if price < 15:
        return 0.05
    elif price < 50:
        return 0.10
    elif price < 100:
        return 0.25
    else:
        return 0.50

def round_to_tick(price: float, tick: float) -> float:
    return round(round(price / tick) * tick, 2)

def get_lot_size(symbol: str) -> int:
    return LOT_SIZES.get(symbol, DEFAULT_LOT)

def calc_stop_target(symbol: str, direction: str, entry: float, method: str,
                     orb_high: float = 0, orb_low: float = 0, vwap: float = 0,
                     atr: float = 0, swing_low: float = 0, swing_high: float = 0,
                     fixed_stop_pct: float = 1.0, fixed_target_pct: float = 2.0) -> Dict:
    """Calculate stop and target based on method."""
    tick = get_tick_size(entry)

    if direction == "LONG":
        if method == "orb_mid" and orb_high and orb_low:
            stop = (orb_high + orb_low) / 2
            target = entry + (entry - stop) * 1.5
        elif method == "vwap" and vwap:
            stop = vwap
            target = entry + (entry - stop) * 2.0
        elif method == "atr" and atr:
            stop = entry - 1.5 * atr
            target = entry + 2.0 * atr
        elif method == "support_resistance" and swing_low:
            stop = swing_low * 0.998  # Slightly below swing low
            target = swing_high if swing_high else entry * 1.03
        elif method == "index_points":
            if "^NSEI" in symbol:  # Nifty
                stop = entry - 30
                target = entry + 50
            elif "^NSEBANK" in symbol:  # Bank Nifty
                stop = entry - 50
                target = entry + 100
            else:
                stop = entry * (1 - fixed_stop_pct / 100)
                target = entry * (1 + fixed_target_pct / 100)
        else:  # fixed_pct
            stop = entry * (1 - fixed_stop_pct / 100)
            target = entry * (1 + fixed_target_pct / 100)
    else:  # SHORT
        if method == "orb_mid" and orb_high and orb_low:
            stop = (orb_high + orb_low) / 2
            target = entry - (stop - entry) * 1.5
        elif method == "vwap" and vwap:
            stop = vwap
            target = entry - (stop - entry) * 2.0
        elif method == "atr" and atr:
            stop = entry + 1.5 * atr
            target = entry - 2.0 * atr
        elif method == "support_resistance" and swing_high:
            stop = swing_high * 1.002
            target = swing_low if swing_low else entry * 0.97
        elif method == "index_points":
            if "^NSEI" in symbol:
                stop = entry + 30
                target = entry - 50
            elif "^NSEBANK" in symbol:
                stop = entry + 50
                target = entry - 100
            else:
                stop = entry * (1 + fixed_stop_pct / 100)
                target = entry * (1 - fixed_target_pct / 100)
        else:
            stop = entry * (1 + fixed_stop_pct / 100)
            target = entry * (1 - fixed_target_pct / 100)

    # Round to tick size
    stop = round_to_tick(stop, tick)
    target = round_to_tick(target, tick)

    risk = abs(entry - stop)
    reward = abs(target - entry)
    rr = reward / risk if risk > 0 else 0

    lot_size = get_lot_size(symbol)
    max_loss = risk * lot_size

    # Estimate costs (STT + brokerage approx)
    stt_rate = 0.00025 if "GOLD" not in symbol else 0.0001  # Equity vs commodity
    brokerage = 20  # Flat per order (discount broker)
    est_stt = target * lot_size * stt_rate

    return {
        "stop_price": stop,
        "target_price": target,
        "risk_per_share": round(risk, 2),
        "reward_per_share": round(reward, 2),
        "risk_reward": f"1:{rr:.2f}" if rr > 0 else "N/A",
        "lot_size": lot_size,
        "max_loss_per_lot": round(max_loss, 2),
        "est_stt": round(est_stt, 2),
        "est_brokerage": brokerage,
        "tick_size": tick,
    }

def main():
    parser = argparse.ArgumentParser(description="Indian Market Exit Planner")
    parser.add_argument("--symbol", required=True, help="Symbol (e.g., RELIANCE.NS)")
    parser.add_argument("--entry", type=float, required=True, help="Entry price")
    parser.add_argument("--direction", choices=["LONG", "SHORT"], required=True)
    parser.add_argument("--setup", help="Setup type (orb_5m, vwap_reclaim, breakout_20d, etc.)")
    parser.add_argument("--method", choices=["orb_mid", "vwap", "atr", "fixed_pct", "support_resistance", "index_points"],
                        default="orb_mid", help="Stop/target method")
    parser.add_argument("--lot-size", type=int, help="Override lot size")
    parser.add_argument("--orb-high", type=float, help="ORB high")
    parser.add_argument("--orb-low", type=float, help="ORB low")
    parser.add_argument("--vwap", type=float, help="VWAP value")
    parser.add_argument("--atr", type=float, help="ATR value")
    parser.add_argument("--swing-low", type=float, help="Swing low for support")
    parser.add_argument("--swing-high", type=float, help="Swing high for resistance")
    parser.add_argument("--stop-pct", type=float, default=1.0, help="Fixed stop %")
    parser.add_argument("--target-pct", type=float, default=2.0, help="Fixed target %")
    parser.add_argument("--ticket", help="Entry ticket ID to link")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    # Determine segment
    symbol = args.symbol.upper()
    if symbol in ("^NSEI", "^NSEBANK"):
        segment = "INDEX"
    elif symbol in ("GOLDBEES.NS", "GOLDM.NS"):
        segment = "GOLD"
    elif any(s in symbol for s in ["BANK", "BARODA", "PNB", "FEDERAL", "IDFC", "RBL", "AU"]):
        segment = "BANKNIFTY"
    else:
        segment = "NIFTY50"

    # Auto-select method based on setup
    method = args.method
    if args.setup:
        if args.setup in ("orb_5m", "orb_5m_short", "gap_up", "gap_down"):
            method = "orb_mid"
        elif args.setup == "vwap_reclaim":
            method = "vwap"
        elif args.setup in ("breakout_20d", "bull_flag", "oversold_bounce"):
            method = "atr"
        elif "NSEI" in symbol or "NSEBANK" in symbol:
            method = "index_points"

    result = calc_stop_target(
        symbol, args.direction, args.entry, method,
        orb_high=args.orb_high or 0,
        orb_low=args.orb_low or 0,
        vwap=args.vwap or 0,
        atr=args.atr or 0,
        swing_low=args.swing_low or 0,
        swing_high=args.swing_high or 0,
        fixed_stop_pct=args.stop_pct,
        fixed_target_pct=args.target_pct,
    )

    if args.lot_size:
        result["lot_size"] = args.lot_size
        result["max_loss_per_lot"] = round(result["risk_per_share"] * args.lot_size, 2)

    ticket = {
        "symbol": symbol,
        "name": symbol.replace(".NS", ""),
        "segment": segment,
        "direction": args.direction,
        "entry_price": args.entry,
        "stop_method": method,
        "target_method": "1.5R" if method in ("orb_mid", "atr") else "2R" if method == "vwap" else "fixed",
        "ticket_id": f"exit_{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}_{symbol.replace('.NS','').replace('^','')}",
        "linked_entry_ticket": args.ticket,
        **result,
    }

    if args.json:
        print(json.dumps(ticket, indent=2))
    else:
        print(f"\n📋 EXIT PLAN: {ticket['symbol']} ({ticket['direction']})")
        print(f"   Entry: ₹{ticket['entry_price']} | Stop: ₹{ticket['stop_price']} | Target: ₹{ticket['target_price']}")
        print(f"   Risk/Share: ₹{ticket['risk_per_share']} | Reward/Share: ₹{ticket['reward_per_share']} | R:R {ticket['risk_reward']}")
        print(f"   Lot Size: {ticket['lot_size']} | Max Loss/Lot: ₹{ticket['max_loss_per_lot']}")
        print(f"   Est. STT: ₹{ticket['est_stt']} | Brokerage: ₹{ticket['est_brokerage']}")
        print(f"   Method: {ticket['stop_method']}/{ticket['target_method']} | Ticket: {ticket['ticket_id']}")

    return 0

if __name__ == "__main__":
    sys.exit(main())