#!/usr/bin/env python3
"""
trader-broker-in: Order executor for Indian markets

Paper trading default. Real broker integration requires API keys in env vars only.
Three gates: Risk PASS + User "yes" + Claude approval.
"""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))

BROKER_STATE_FILE = STATE_DIR / "broker_in.json"
RISK_STATE_FILE = STATE_DIR / "risk_passes.json"

# Paper trading config
PAPER_SLIPPAGE_PCT = 0.1  # 0.1%
PAPER_LATENCY_MS = 100

def ist_now() -> datetime:
    return datetime.now(IST)

def load_state() -> Dict:
    if BROKER_STATE_FILE.exists():
        try:
            return json.loads(BROKER_STATE_FILE.read_text())
        except:
            pass
    return {"positions": [], "orders": [], "daily_pnl": 0.0}

def save_state(state: Dict):
    BROKER_STATE_FILE.write_text(json.dumps(state, indent=2))

def load_risk_passes() -> Dict:
    if RISK_STATE_FILE.exists():
        try:
            return json.loads(RISK_STATE_FILE.read_text())
        except:
            pass
    return {"passes": []}

def verify_risk_pass(symbol: str, entry: float, stop: float, target: float, direction: str) -> bool:
    """Verify risk PASS exists with matching fingerprint."""
    risk_data = load_risk_passes()
    today = ist_now().date().isoformat()
    fp_data = f"{symbol}|{entry}|{stop}|{target}|{direction}|{today}"
    import hashlib
    fingerprint = "sha256:" + hashlib.sha256(fp_data.encode()).hexdigest()[:16]

    for p in risk_data.get("passes", []):
        if p.get("fingerprint") == fingerprint and p.get("overall") == "PASS":
            return True
    return False

def paper_fill(symbol: str, direction: str, lots: int, entry: float, lot_size: int) -> Dict:
    """Simulate paper fill with slippage."""
    import random
    slippage = entry * (PAPER_SLIPPAGE_PCT / 100) * (1 if direction == "LONG" else -1)
    fill_price = round(entry + slippage * random.uniform(0.5, 1.5), 2)
    qty = lots * lot_size
    return {
        "order_id": f"PAPER_{uuid.uuid4().hex[:8].upper()}",
        "symbol": symbol,
        "direction": direction,
        "lots": lots,
        "qty": qty,
        "requested_price": entry,
        "fill_price": fill_price,
        "slippage": round(fill_price - entry, 2),
        "status": "FILLED",
        "timestamp": ist_now().isoformat(),
    }

def place_order(args, state: Dict) -> Dict:
    """Place order after verifying gates."""
    symbol = args.symbol.upper()
    direction = args.direction
    entry = args.entry
    stop = args.stop
    target = args.target
    lots = args.lots

    # Gate 1: Risk PASS
    if not verify_risk_pass(symbol, entry, stop, target, direction):
        return {"error": "Risk PASS not found or fingerprint mismatch. Run trader-risk-in first."}

    # Gate 2: User "yes" (simulated by --yes flag)
    if not args.yes:
        return {"error": "Gate 2 failed: User must type explicit 'yes' (use --yes flag)"}

    # Gate 3: Claude approval (simulated by --allow flag)
    if not args.allow:
        return {"error": "Gate 3 failed: Must click Allow on approval card (use --allow flag)"}

    # Paper trading (default)
    if args.mode == "paper" or True:  # Force paper for safety
        lot_size = get_lot_size(symbol)
        fill = paper_fill(symbol, direction, lots, entry, lot_size)

        # Create position
        position = {
            "position_id": f"POS_{uuid.uuid4().hex[:8].upper()}",
            "symbol": symbol,
            "direction": direction,
            "lots": lots,
            "qty": fill["qty"],
            "entry_price": fill["fill_price"],
            "stop_price": stop,
            "target_price": target,
            "unrealized_pnl": 0.0,
            "entry_time": fill["timestamp"],
            "order_id": fill["order_id"],
        }
        state["positions"].append(position)
        state["orders"].append(fill)
        save_state(state)

        return {
            "mode": "paper",
            "fill": fill,
            "position": position,
            "message": f"Paper fill: {lots} lots of {symbol} @ ₹{fill['fill_price']}",
        }

    # Real broker (placeholder - would integrate with actual APIs)
    return {"error": "Real broker integration not implemented. Use --mode paper."}

def get_lot_size(symbol: str) -> int:
    LOT_SIZES = {
        "RELIANCE.NS": 250, "TCS.NS": 175, "HDFCBANK.NS": 550, "ICICIBANK.NS": 700,
        "INFY.NS": 400, "HINDUNILVR.NS": 300, "ITC.NS": 1600, "SBIN.NS": 3000,
        "BHARTIARTL.NS": 950, "KOTAKBANK.NS": 400, "LT.NS": 375, "AXISBANK.NS": 625,
        "ASIANPAINT.NS": 300, "MARUTI.NS": 100, "SUNPHARMA.NS": 700, "TITAN.NS": 375,
        "ULTRACEMCO.NS": 100, "WIPRO.NS": 1500, "ONGC.NS": 2700, "NTPC.NS": 5700,
        "POWERGRID.NS": 2700, "COALINDIA.NS": 2200, "BAJFINANCE.NS": 125, "HCLTECH.NS": 350,
        "^NSEI": 50, "^NSEBANK": 15, "GOLDBEES.NS": 1, "GOLDM.NS": 100,
    }
    return LOT_SIZES.get(symbol, 1)

def flatten_positions(args, state: Dict) -> Dict:
    """Close all open positions (paper)."""
    closed = []
    for pos in state["positions"]:
        # Simulate exit at current price (would fetch live price)
        exit_price = pos["entry_price"]  # Placeholder
        pnl = (exit_price - pos["entry_price"]) * pos["qty"] * (1 if pos["direction"] == "LONG" else -1)
        closed.append({**pos, "exit_price": exit_price, "realized_pnl": pnl, "exit_time": ist_now().isoformat()})
        state["daily_pnl"] += pnl

    state["positions"] = []
    save_state(state)
    return {"closed": closed, "daily_pnl": state["daily_pnl"]}

def main():
    parser = argparse.ArgumentParser(description="Indian Market Broker")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # Place order
    order_p = sub.add_parser("order", help="Place order")
    order_p.add_argument("--symbol", required=True)
    order_p.add_argument("--entry", type=float, required=True)
    order_p.add_argument("--stop", type=float, required=True)
    order_p.add_argument("--target", type=float, required=True)
    order_p.add_argument("--direction", choices=["LONG", "SHORT"], required=True)
    order_p.add_argument("--lots", type=int, default=1)
    order_p.add_argument("--mode", choices=["paper", "zerodha", "upstox"], default="paper")
    order_p.add_argument("--yes", action="store_true", help="Gate 2: User confirmation")
    order_p.add_argument("--allow", action="store_true", help="Gate 3: Approval card")
    order_p.add_argument("--ticket", help="Risk ticket ID")

    sub.add_parser("flatten", help="Close all positions")
    sub.add_parser("status", help="Show open positions")

    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    state = load_state()

    if args.cmd == "order":
        result = place_order(args, state)
    elif args.cmd == "flatten":
        result = flatten_positions(args, state)
    elif args.cmd == "status":
        result = {"positions": state["positions"], "daily_pnl": state["daily_pnl"]}
    else:
        result = {"error": "Unknown command"}

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if "error" in result:
            print(f"❌ {result['error']}")
        elif args.cmd == "order":
            fill = result["fill"]
            pos = result["position"]
            print(f"\n📝 ORDER PLACED (PAPER)")
            print(f"   {fill['symbol']} {fill['direction']} x{fill['lots']} lots")
            print(f"   Fill: ₹{fill['fill_price']} (slippage: ₹{fill['slippage']})")
            print(f"   Stop: ₹{pos['stop_price']} | Target: ₹{pos['target_price']}")
            print(f"   Position ID: {pos['position_id']}")
        elif args.cmd == "flatten":
            print(f"\n📋 FLATTENED {len(result['closed'])} positions")
            print(f"   Daily P&L: ₹{result['daily_pnl']:,.2f}")
        elif args.cmd == "status":
            print(f"\n📊 OPEN POSITIONS: {len(result['positions'])}")
            for p in result["positions"]:
                print(f"   {p['symbol']} {p['direction']} x{p['lots']} @ ₹{p['entry_price']} | Stop: ₹{p['stop_price']} | Target: ₹{p['target_price']}")
            print(f"   Daily P&L: ₹{result['daily_pnl']:,.2f}")

    return 0

if __name__ == "__main__":
    sys.exit(main())