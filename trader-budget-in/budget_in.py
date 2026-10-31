#!/usr/bin/env python3
"""
trader-budget-in: Position sizing & budget manager for Indian markets

Enforces capital allocation limits per trade, per day, per sector.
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

SECTORS = {
    "RELIANCE.NS": "OIL_GAS", "ONGC.NS": "OIL_GAS", "BPCL.NS": "OIL_GAS",
    "TCS.NS": "IT", "INFY.NS": "IT", "HCLTECH.NS": "IT", "WIPRO.NS": "IT",
    "HDFCBANK.NS": "BANKING", "ICICIBANK.NS": "BANKING", "KOTAKBANK.NS": "BANKING",
    "AXISBANK.NS": "BANKING", "SBIN.NS": "BANKING", "INDUSINDBK.NS": "BANKING",
    "BANKBARODA.NS": "BANKING", "PNB.NS": "BANKING", "FEDERALBNK.NS": "BANKING",
    "IDFCFIRSTB.NS": "BANKING", "RBLBANK.NS": "BANKING", "AUBANK.NS": "BANKING",
    "HINDUNILVR.NS": "FMCG", "ITC.NS": "FMCG", "NESTLEIND.NS": "FMCG", "BRITANNIA.NS": "FMCG",
    "SUNPHARMA.NS": "PHARMA", "CIPLA.NS": "PHARMA", "DRREDDY.NS": "PHARMA", "DIVISLAB.NS": "PHARMA",
    "BAJFINANCE.NS": "NBFC", "BAJAJFINSV.NS": "NBFC", "SHRIRAMFIN.NS": "NBFC",
    "MARUTI.NS": "AUTO", "TATAMOTORS.NS": "AUTO", "EICHERMOT.NS": "AUTO", "HEROMOTOCO.NS": "AUTO",
    "LT.NS": "INFRA", "GRASIM.NS": "CEMENT", "ULTRACEMCO.NS": "CEMENT",
    "ASIANPAINT.NS": "PAINTS", "TITAN.NS": "CONSUMER", "ADANIENT.NS": "CONGLOMERATE",
    "ADANIPORTS.NS": "PORTS", "JSWSTEEL.NS": "STEEL", "TATASTEEL.NS": "STEEL",
    "HINDALCO.NS": "METALS", "NTPC.NS": "POWER", "POWERGRID.NS": "POWER", "COALINDIA.NS": "MINING",
    "APOLLOHOSP.NS": "HEALTHCARE", "SBILIFE.NS": "INSURANCE", "HDFCLIFE.NS": "INSURANCE",
    "^NSEI": "INDEX", "^NSEBANK": "INDEX",
    "GOLDBEES.NS": "GOLD", "GOLDM.NS": "GOLD",
}

MARGIN_PCT = {
    "NIFTY50": 15, "BANKNIFTY": 15, "INDEX": 12,
    "GOLD": 10,
}
DEFAULT_MARGIN = 25

def get_lot_size(symbol: str) -> int:
    return LOT_SIZES.get(symbol, DEFAULT_LOT)

def get_sector(symbol: str) -> str:
    return SECTORS.get(symbol, "OTHER")

def get_margin_pct(segment: str) -> float:
    return MARGIN_PCT.get(segment, DEFAULT_MARGIN)

def load_daily_state() -> Dict:
    state_file = STATE_DIR / "budget_daily.json"
    if state_file.exists():
        try:
            return json.loads(state_file.read_text())
        except:
            pass
    return {"date": datetime.now(IST).date().isoformat(), "daily_pnl": 0, "positions": []}

def save_daily_state(state: Dict):
    state_file = STATE_DIR / "budget_daily.json"
    state_file.write_text(json.dumps(state, indent=2))

def main():
    parser = argparse.ArgumentParser(description="Indian Market Budget Manager")
    parser.add_argument("--capital", type=float, required=True, help="Total trading capital (INR)")
    parser.add_argument("--max-risk-pct", type=float, default=1.0, help="Max risk per trade % (default 1%)")
    parser.add_argument("--max-daily-risk-pct", type=float, default=3.0, help="Max daily risk % (default 3%)")
    parser.add_argument("--max-positions", type=int, default=3, help="Max concurrent positions")
    parser.add_argument("--max-sector-pct", type=float, default=30.0, help="Max sector exposure %")
    parser.add_argument("--margin-buffer", type=float, default=20.0, help="Margin buffer %")
    parser.add_argument("--symbol", help="Symbol")
    parser.add_argument("--entry", type=float, help="Entry price")
    parser.add_argument("--stop", type=float, help="Stop price")
    parser.add_argument("--direction", choices=["LONG", "SHORT"], help="Direction")
    parser.add_argument("--ticket", help="Exit ticket ID")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    # Load from exit ticket if provided
    if args.ticket:
        pass  # Would load from state

    if not all([args.symbol, args.entry, args.stop, args.direction]):
        print("Missing required: --symbol --entry --stop --direction", file=sys.stderr)
        return 1

    symbol = args.symbol.upper()
    lot_size = get_lot_size(symbol)
    sector = get_sector(symbol)
    segment = "INDEX" if symbol in ("^NSEI", "^NSEBANK") else "GOLD" if "GOLD" in sector else sector
    margin_pct = get_margin_pct(segment)

    risk_per_share = abs(args.entry - args.stop)
    if risk_per_share <= 0:
        print("Invalid: entry == stop", file=sys.stderr)
        return 1

    max_loss_per_trade = args.capital * args.max_risk_pct / 100
    max_shares = int(max_loss_per_trade / risk_per_share)
    recommended_lots = max(1, max_shares // lot_size)

    # Adjust if lots would exceed risk
    actual_risk = recommended_lots * lot_size * risk_per_share
    if actual_risk > max_loss_per_trade:
        recommended_lots = max(1, int(max_loss_per_trade / (lot_size * risk_per_share)))
        actual_risk = recommended_lots * lot_size * risk_per_share

    position_value = recommended_lots * lot_size * args.entry
    margin_required = position_value * margin_pct / 100 * (1 + args.margin_buffer / 100)

    # Check daily state
    daily_state = load_daily_state()
    today = datetime.now(IST).date().isoformat()
    if daily_state.get("date") != today:
        daily_state = {"date": today, "daily_pnl": 0, "positions": []}

    daily_risk_used = sum(p.get("risk", 0) for p in daily_state["positions"])
    daily_risk_used_pct = (daily_risk_used / args.capital) * 100

    # Check sector exposure
    sector_exposure = sum(p.get("value", 0) for p in daily_state["positions"] if p.get("sector") == sector)
    sector_exposure_pct = ((sector_exposure + position_value) / args.capital) * 100

    # Check position count
    position_count = len(daily_state["positions"])

    # Approval logic
    approved = True
    reasons = []

    if position_count >= args.max_positions:
        approved = False
        reasons.append(f"Max positions ({args.max_positions}) reached")

    if daily_risk_used_pct + args.max_risk_pct > args.max_daily_risk_pct:
        approved = False
        reasons.append(f"Daily risk limit ({args.max_daily_risk_pct}%) would be exceeded")

    if sector_exposure_pct > args.max_sector_pct:
        approved = False
        reasons.append(f"Sector exposure ({sector_exposure_pct:.1f}%) exceeds limit ({args.max_sector_pct}%)")

    if margin_required > args.capital * 0.8:  # Keep 20% free
        approved = False
        reasons.append(f"Margin required (₹{margin_required:,.0f}) exceeds 80% of capital")

    ticket = {
        "symbol": symbol,
        "capital": args.capital,
        "max_risk_per_trade_pct": args.max_risk_pct,
        "entry": args.entry,
        "stop": args.stop,
        "direction": args.direction,
        "risk_per_share": round(risk_per_share, 2),
        "max_loss_per_trade": round(max_loss_per_trade, 2),
        "max_shares": max_shares,
        "lot_size": lot_size,
        "recommended_lots": recommended_lots,
        "actual_risk": round(actual_risk, 2),
        "position_value": round(position_value, 2),
        "margin_required": round(margin_required, 2),
        "margin_pct": margin_pct,
        "remaining_capital": round(args.capital - margin_required, 2),
        "daily_risk_used_pct": round(daily_risk_used_pct, 2),
        "sector": sector,
        "sector_exposure_pct": round(sector_exposure_pct, 2),
        "approved": approved,
        "reasons": reasons,
        "ticket_id": f"budget_{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}_{symbol.replace('.NS','').replace('^','')}",
    }

    if args.json:
        print(json.dumps(ticket, indent=2))
    else:
        status = "✅ APPROVED" if approved else "❌ REJECTED"
        print(f"\n💰 BUDGET CHECK: {symbol} ({args.direction}) {status}")
        print(f"   Capital: ₹{args.capital:,.0f} | Max Risk/Trade: {args.max_risk_pct}% (₹{max_loss_per_trade:,.0f})")
        print(f"   Entry: ₹{args.entry} | Stop: ₹{args.stop} | Risk/Share: ₹{risk_per_share:.2f}")
        print(f"   Lot Size: {lot_size} | Recommended Lots: {recommended_lots}")
        print(f"   Position Value: ₹{position_value:,.0f} | Margin Required: ₹{margin_required:,.0f} ({margin_pct}% + {args.margin_buffer}% buffer)")
        print(f"   Daily Risk Used: {daily_risk_used_pct:.1f}% | Sector ({sector}): {sector_exposure_pct:.1f}%")
        if not approved:
            for r in reasons:
                print(f"   ⚠️  {r}")

    return 0

if __name__ == "__main__":
    sys.exit(main())