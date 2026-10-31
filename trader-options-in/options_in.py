#!/usr/bin/env python3
"""
trader-options-in: Options skill for Indian markets (Nifty 50, Bank Nifty, MCX Gold)

Fetches NSE option chains, selects strikes by delta, calculates Greeks,
provides entry/exit for directional option buying.
"""

import argparse
import http.cookiejar
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add trader directory to path for angel_data import
TRADER_DIR = Path(__file__).parent.parent / "trader"
sys.path.insert(0, str(TRADER_DIR))

ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))

# Index configurations
INDICES = {
    "^NSEI": {
        "name": "Nifty 50",
        "lot_size": 75,
        "tick_size": 0.05,
        "strike_interval": 50,
        "expiry_day": 3,  # Thursday (0=Mon)
        "segment": "NIFTY",
        "underlying_yahoo": "^NSEI",
    },
    "^NSEBANK": {
        "name": "Bank Nifty",
        "lot_size": 15,
        "tick_size": 0.05,
        "strike_interval": 100,
        "expiry_day": 2,  # Wednesday
        "segment": "BANKNIFTY",
        "underlying_yahoo": "^NSEBANK",
    },
}

# Gold (MCX) - monthly options on GOLDM
GOLD_CONFIG = {
    "symbol": "GOLDM.NS",
    "name": "MCX Gold Mini",
    "lot_size": 100,
    "tick_size": 1.0,
    "strike_interval": 100,
    "expiry_day": -1,  # Last Thursday of month
    "segment": "GOLD",
    "underlying_yahoo": "GOLDM.NS",
}

NSE_OPTION_CHAIN_URL = "https://www.nseindia.com/api/option-chain-indices?symbol={}"
NSE_EQUITY_OPTION_CHAIN_URL = "https://www.nseindia.com/api/option-chain-equities?symbol={}"

# Correct symbol mapping for NSE API
NSE_INDEX_SYMBOLS = {
    "^NSEI": "NIFTY",
    "^NSEBANK": "BANKNIFTY",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.nseindia.com/option-chain",
    "Connection": "keep-alive",
}

# Fixture directory for offline/testing mode
FIXTURE_DIR = STATE_DIR / "fixtures"
FIXTURE_DIR.mkdir(exist_ok=True)


def ist_now() -> datetime:
    return datetime.now(IST)


def _fixture_filename(symbol: str) -> str:
    """Get fixture filename for symbol."""
    if symbol in NSE_INDEX_SYMBOLS:
        return f"{NSE_INDEX_SYMBOLS[symbol]}_chain.json"
    return f"{symbol.replace('^', '').replace('.NS', '')}_chain.json"


def _load_fixture(symbol: str) -> Optional[Dict]:
    """Load option chain from fixture file."""
    fixture_file = FIXTURE_DIR / _fixture_filename(symbol)
    if fixture_file.exists():
        try:
            return json.loads(fixture_file.read_text())
        except:
            pass
    return None


def _save_fixture(symbol: str, data: Dict):
    """Save option chain to fixture file."""
    fixture_file = FIXTURE_DIR / _fixture_filename(symbol)
    fixture_file.write_text(json.dumps(data, indent=2))


def _try_nsepython(symbol: str) -> Optional[Dict]:
    """Try fetching option chain using nsepython library if available."""
    try:
        from nsepython import nse_optionchain_scrapper
        nse_symbol = NSE_INDEX_SYMBOLS.get(symbol, symbol.replace("^", "").replace("NSE", "").replace(".NS", "").upper())
        raw = nse_optionchain_scrapper(nse_symbol)
        if not raw or "data" not in raw:
            return None

        # Convert nsepython format to NSE API format
        nse_data = raw["data"]
        if not nse_data:
            return None

        # Extract unique expiry dates
        expiries = []
        seen = set()
        for item in nse_data:
            exp = item.get("expiryDate")
            if exp and exp not in seen:
                expiries.append(exp)
                seen.add(exp)

        # Convert each item
        converted_data = []
        for item in nse_data:
            strike = item.get("strikePrice")
            if isinstance(strike, str):
                strike = float(strike.strip())

            ce = item.get("CE") or {}
            pe = item.get("PE") or {}

            converted_data.append({
                "strikePrice": strike,
                "expiryDate": item.get("expiryDate"),
                "CE": {
                    "lastPrice": ce.get("lastPrice"),
                    "impliedVolatility": ce.get("impliedVolatility") or ce.get("iv"),
                    "delta": ce.get("delta"),
                    "gamma": ce.get("gamma"),
                    "theta": ce.get("theta"),
                    "vega": ce.get("vega"),
                    "openInterest": ce.get("openInterest"),
                    "totalTradedVolume": ce.get("totalTradedVolume"),
                    "bidprice": ce.get("bidprice") or ce.get("bid"),
                    "askPrice": ce.get("askPrice") or ce.get("ask"),
                },
                "PE": {
                    "lastPrice": pe.get("lastPrice"),
                    "impliedVolatility": pe.get("impliedVolatility") or pe.get("iv"),
                    "delta": pe.get("delta"),
                    "gamma": pe.get("gamma"),
                    "theta": pe.get("theta"),
                    "vega": pe.get("vega"),
                    "openInterest": pe.get("openInterest"),
                    "totalTradedVolume": pe.get("totalTradedVolume"),
                    "bidprice": pe.get("bidprice") or pe.get("bid"),
                    "askPrice": pe.get("askPrice") or pe.get("ask"),
                }
            })

        return {"records": {"expiryDates": expiries, "data": converted_data}}
    except ImportError:
        return None
    except Exception as e:
        print(f"nsepython error for {symbol}: {e}", file=sys.stderr)
        return None


def _try_angel_one(symbol: str) -> Optional[Dict]:
    """Try fetching option chain using Angel One SmartAPI if available."""
    try:
        from angel_data import fetch_angel_option_chain
        data = fetch_angel_option_chain(symbol)
        if data:
            print(f"Loaded {symbol} chain from Angel One", file=sys.stderr)
            return data
    except ImportError:
        pass
    except Exception as e:
        print(f"Angel One option chain error for {symbol}: {e}", file=sys.stderr)
    return None


def _try_angel_ltp(symbol: str) -> Optional[float]:
    """Try fetching LTP using Angel One SmartAPI if available."""
    try:
        from angel_data import fetch_angel_ltp
        ltp = fetch_angel_ltp(symbol)
        if ltp:
            print(f"Loaded {symbol} LTP from Angel One: {ltp}", file=sys.stderr)
            return ltp
    except ImportError:
        pass
    except Exception as e:
        print(f"Angel One LTP error for {symbol}: {e}", file=sys.stderr)
    return None


# Global opener with cookie jar for persistent session
_cookie_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cookie_jar))
_opener.addheaders = [(k, v) for k, v in HEADERS.items()]


def _init_nse_session() -> bool:
    """Initialize NSE session by visiting required pages."""
    try:
        # Step 1: Hit main page
        _opener.open("https://www.nseindia.com", timeout=10)
        # Step 2: Hit option chain page (sets more cookies)
        _opener.open("https://www.nseindia.com/option-chain", timeout=10)
        return True
    except Exception as e:
        print(f"NSE session init failed: {e}", file=sys.stderr)
        return False


def fetch_option_chain(symbol: str, use_fixture: bool = False) -> Optional[Dict]:
    """Fetch option chain from NSE for index or equity with multiple fallbacks."""
    # 1. Try fixture if requested or offline mode
    if use_fixture or os.environ.get("NSE_OFFLINE"):
        fixture = _load_fixture(symbol)
        if fixture:
            print(f"Loaded {symbol} chain from fixture", file=sys.stderr)
            return fixture

    # 2. Try nsepython library (most reliable)
    data = _try_nsepython(symbol)
    if data:
        _save_fixture(symbol, data)
        return data

    # 3. Try Angel One SmartAPI
    data = _try_angel_one(symbol)
    if data:
        _save_fixture(symbol, data)
        return data

    # 4. Try direct NSE API with session
    if symbol in INDICES:
        nse_symbol = NSE_INDEX_SYMBOLS.get(symbol, symbol.replace("^", "").replace("NSE", "").upper())
        url = NSE_OPTION_CHAIN_URL.format(nse_symbol)
    elif symbol == "GOLDM.NS":
        url = NSE_EQUITY_OPTION_CHAIN_URL.format("GOLDM")
    else:
        url = NSE_EQUITY_OPTION_CHAIN_URL.format(symbol.replace(".NS", "").upper())

    # Ensure session is initialized
    if not _cookie_jar._cookies:
        _init_nse_session()

    try:
        response = _opener.open(url, timeout=15)
        data = json.loads(response.read().decode("utf-8"))
        _save_fixture(symbol, data)
        return data
    except urllib.error.HTTPError as e:
        if e.code == 403:
            print(f"NSE 403, trying fallback...", file=sys.stderr)
            # Try fixture as last resort
            fixture = _load_fixture(symbol)
            if fixture:
                return fixture
        print(f"Option chain fetch error for {symbol}: HTTP {e.code}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"Option chain fetch error for {symbol}: {e}", file=sys.stderr)
        return None


def get_live_underlying(symbol: str) -> Optional[float]:
    """Get live underlying price from Angel One, then Yahoo fallback."""
    # 1. Try Angel One SmartAPI first
    ltp = _try_angel_ltp(symbol)
    if ltp:
        return ltp

    # 2. Fallback to Yahoo Finance
    yahoo_symbol = INDICES.get(symbol, {}).get("underlying_yahoo") or GOLD_CONFIG.get("underlying_yahoo")
    if not yahoo_symbol:
        return None

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_symbol}?interval=1m&range=1d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            if data.get("chart", {}).get("result"):
                return data["chart"]["result"][0]["meta"].get("regularMarketPrice")
    except:
        pass
    return None


def parse_option_chain(raw: Dict, underlying: float) -> Dict:
    """Parse NSE option chain into structured data."""
    if not raw or "records" not in raw:
        return {"expiries": [], "chain": []}

    expiries = raw["records"].get("expiryDates", [])
    data = raw["records"].get("data", [])

    chain = []
    for item in data:
        strike = item.get("strikePrice")
        if strike is None:
            continue

        ce = item.get("CE", {})
        pe = item.get("PE", {})

        chain.append({
            "strike": strike,
            "expiry": item.get("expiryDate"),
            "ce": {
                "ltp": ce.get("lastPrice"),
                "iv": ce.get("impliedVolatility"),
                "delta": ce.get("delta"),
                "gamma": ce.get("gamma"),
                "theta": ce.get("theta"),
                "vega": ce.get("vega"),
                "oi": ce.get("openInterest"),
                "vol": ce.get("totalTradedVolume"),
                "bid": ce.get("bidprice"),
                "ask": ce.get("askPrice"),
            },
            "pe": {
                "ltp": pe.get("lastPrice"),
                "iv": pe.get("impliedVolatility"),
                "delta": pe.get("delta"),
                "gamma": pe.get("gamma"),
                "theta": pe.get("theta"),
                "vega": pe.get("vega"),
                "oi": pe.get("openInterest"),
                "vol": pe.get("totalTradedVolume"),
                "bid": pe.get("bidprice"),
                "ask": pe.get("askPrice"),
            },
        })

    return {"expiries": expiries, "chain": chain, "underlying": underlying}


def find_atm_strike(chain: List[Dict], underlying: float, strike_interval: int) -> float:
    """Find ATM strike closest to underlying."""
    return round(underlying / strike_interval) * strike_interval


def select_strikes_by_delta(chain: List[Dict], expiry: str, direction: str,
                            target_delta: float = 0.5, strike_interval: int = 50) -> Dict:
    """Select strike closest to target delta for given expiry."""
    # Filter by expiry
    expiry_chain = [c for c in chain if c["expiry"] == expiry]
    if not expiry_chain:
        return {}

    best_strike = None
    best_diff = float('inf')
    best_option = None

    for item in expiry_chain:
        strike = item["strike"]
        if direction == "LONG":  # Buy CE
            delta = item["ce"].get("delta") or 0
            option = item["ce"]
        else:  # Buy PE
            delta = abs(item["pe"].get("delta") or 0)
            option = item["pe"]

        diff = abs(delta - target_delta)
        if diff < best_diff:
            best_diff = diff
            best_strike = strike
            best_option = option
            best_option["strike"] = strike
            best_option["type"] = "CE" if direction == "LONG" else "PE"

    return best_option or {}


def get_nearest_expiry(expiries: List[str]) -> Optional[str]:
    """Get nearest weekly expiry (not more than 7 days out)."""
    if not expiries:
        return None
    today = ist_now().date()
    for exp in expiries:
        try:
            exp_date = datetime.strptime(exp, "%d-%b-%Y").date()
            if exp_date >= today and (exp_date - today).days <= 7:
                return exp
        except:
            continue
    return expiries[0] if expiries else None


def calc_greeks_approx(underlying: float, strike: float, premium: float,
                        days_to_expiry: int, iv: float, option_type: str) -> Dict:
    """Approximate Greeks using Black-Scholes (simplified)."""
    import math

    if days_to_expiry <= 0 or iv <= 0 or premium <= 0:
        return {"delta": 0.5, "gamma": 0, "theta": 0, "vega": 0}

    r = 0.065  # Risk-free rate ~6.5%
    T = days_to_expiry / 365
    sigma = iv / 100

    d1 = (math.log(underlying / strike) + (r + 0.5 * sigma**2) * T) / (sigma * math.sqrt(T))

    # Standard normal PDF
    pdf = math.exp(-0.5 * d1**2) / math.sqrt(2 * math.pi)
    # Standard normal CDF
    cdf = 0.5 * (1 + math.erf(d1 / math.sqrt(2)))

    if option_type == "CE":
        delta = cdf
    else:
        delta = cdf - 1

    gamma = pdf / (underlying * sigma * math.sqrt(T))
    theta = (-underlying * pdf * sigma / (2 * math.sqrt(T)) - r * strike * math.exp(-r * T) * (cdf if option_type == "CE" else 1 - cdf)) / 365
    vega = underlying * pdf * math.sqrt(T) / 100

    return {
        "delta": round(delta, 3),
        "gamma": round(gamma, 5),
        "theta": round(theta, 3),
        "vega": round(vega, 3),
    }


# Fallback underlying prices for fixture/offline mode
FIXTURE_UNDERLYING = {
    "^NSEI": 24350.0,
    "^NSEBANK": 51350.0,
    "GOLDM.NS": 73200.0,
}


def scan_options(args) -> List[Dict]:
    """Scan indices for option setups."""
    hits = []
    use_fixture = getattr(args, 'fixture', False)

    for symbol, config in INDICES.items():
        print(f"Scanning {config['name']} options...", file=sys.stderr)

        # Get live underlying (or fallback for fixture mode)
        underlying = get_live_underlying(symbol)
        if not underlying and use_fixture:
            underlying = FIXTURE_UNDERLYING.get(symbol)
            print(f"  Using fixture underlying: {underlying}", file=sys.stderr)
        if not underlying:
            print(f"  No live price for {symbol}", file=sys.stderr)
            continue

        # Fetch option chain
        chain_raw = fetch_option_chain(symbol, use_fixture=use_fixture)
        if not chain_raw:
            print(f"  No option chain for {symbol}", file=sys.stderr)
            continue

        parsed = parse_option_chain(chain_raw, underlying)
        expiries = parsed["expiries"]
        chain = parsed["chain"]

        if not expiries:
            continue

        # Get nearest weekly expiry
        expiry = get_nearest_expiry(expiries)
        if not expiry:
            continue

        # Days to expiry
        exp_date = datetime.strptime(expiry, "%d-%b-%Y").date()
        days_to_expiry = (exp_date - ist_now().date()).days

        # ATM strike
        atm_strike = find_atm_strike(chain, underlying, config["strike_interval"])

        # Select strikes for delta ~0.5 (ATM) and ~0.3 (OTM)
        for target_delta in [0.5, 0.3]:
            ce_option = select_strikes_by_delta(chain, expiry, "LONG", target_delta, config["strike_interval"])
            pe_option = select_strikes_by_delta(chain, expiry, "SHORT", target_delta, config["strike_interval"])

            for opt, direction in [(ce_option, "LONG"), (pe_option, "SHORT")]:
                if not opt or not opt.get("ltp"):
                    continue

                ltp = opt["ltp"]
                iv = opt.get("iv") or 15

                # Calculate Greeks if missing
                greeks = opt
                if not opt.get("delta"):
                    greeks = calc_greeks_approx(underlying, opt["strike"], ltp, days_to_expiry, iv, opt["type"])

                # Risk/Reward for option buying
                # Target: 1.5x premium, Stop: 0.5x premium (adjustable)
                target_premium = ltp * 1.5
                stop_premium = ltp * 0.5
                rr = (target_premium - ltp) / (ltp - stop_premium) if ltp != stop_premium else 0

                # Daily theta decay
                daily_theta = greeks.get("theta", 0) * config["lot_size"]

                hits.append({
                    "symbol": symbol,
                    "name": config["name"],
                    "expiry": expiry,
                    "days_to_expiry": days_to_expiry,
                    "strike": opt["strike"],
                    "type": opt["type"],
                    "direction": direction,
                    "underlying": round(underlying, 2),
                    "premium": round(ltp, 2),
                    "target_premium": round(target_premium, 2),
                    "stop_premium": round(stop_premium, 2),
                    "risk_reward": f"1:{rr:.2f}" if rr > 0 else "N/A",
                    "iv": round(iv, 1),
                    "delta": greeks.get("delta", 0),
                    "gamma": greeks.get("gamma", 0),
                    "theta": greeks.get("theta", 0),
                    "vega": greeks.get("vega", 0),
                    "daily_theta_cost": round(daily_theta, 2),
                    "lot_size": config["lot_size"],
                    "margin_per_lot": round(ltp * config["lot_size"], 2),
                    "timestamp": ist_now().isoformat(),
                })

    # Gold options (MCX) - using equity-style chain
    print(f"Scanning Gold options...", file=sys.stderr)
    gold_underlying = get_live_underlying("GOLDM.NS")
    if not gold_underlying and use_fixture:
        gold_underlying = FIXTURE_UNDERLYING.get("GOLDM.NS")
        print(f"  Using fixture underlying: {gold_underlying}", file=sys.stderr)
    if gold_underlying:
        chain_raw = fetch_option_chain("GOLDM.NS", use_fixture=use_fixture)
        if chain_raw:
            parsed = parse_option_chain(chain_raw, gold_underlying)
            expiries = parsed["expiries"]
            chain = parsed["chain"]

            if expiries:
                expiry = get_nearest_expiry(expiries)
                if expiry:
                    exp_date = datetime.strptime(expiry, "%d-%b-%Y").date()
                    days_to_expiry = (exp_date - ist_now().date()).days
                    atm_strike = find_atm_strike(chain, gold_underlying, GOLD_CONFIG["strike_interval"])

                    for target_delta in [0.5, 0.3]:
                        ce_option = select_strikes_by_delta(chain, expiry, "LONG", target_delta, GOLD_CONFIG["strike_interval"])
                        pe_option = select_strikes_by_delta(chain, expiry, "SHORT", target_delta, GOLD_CONFIG["strike_interval"])

                        for opt, direction in [(ce_option, "LONG"), (pe_option, "SHORT")]:
                            if not opt or not opt.get("ltp"):
                                continue

                            ltp = opt["ltp"]
                            iv = opt.get("iv") or 15
                            greeks = opt
                            if not opt.get("delta"):
                                greeks = calc_greeks_approx(gold_underlying, opt["strike"], ltp, days_to_expiry, iv, opt["type"])

                            target_premium = ltp * 1.5
                            stop_premium = ltp * 0.5
                            rr = (target_premium - ltp) / (ltp - stop_premium) if ltp != stop_premium else 0
                            daily_theta = greeks.get("theta", 0) * GOLD_CONFIG["lot_size"]

                            hits.append({
                                "symbol": "GOLDM.NS",
                                "name": "MCX Gold Mini",
                                "expiry": expiry,
                                "days_to_expiry": days_to_expiry,
                                "strike": opt["strike"],
                                "type": opt["type"],
                                "direction": direction,
                                "underlying": round(gold_underlying, 1),
                                "premium": round(ltp, 1),
                                "target_premium": round(target_premium, 1),
                                "stop_premium": round(stop_premium, 1),
                                "risk_reward": f"1:{rr:.2f}" if rr > 0 else "N/A",
                                "iv": round(iv, 1),
                                "delta": greeks.get("delta", 0),
                                "gamma": greeks.get("gamma", 0),
                                "theta": greeks.get("theta", 0),
                                "vega": greeks.get("vega", 0),
                                "daily_theta_cost": round(daily_theta, 2),
                                "lot_size": GOLD_CONFIG["lot_size"],
                                "margin_per_lot": round(ltp * GOLD_CONFIG["lot_size"], 2),
                                "timestamp": ist_now().isoformat(),
                            })

    return hits


def calc_options_exit(args) -> Dict:
    """Calculate options exit (stop/target premium)."""
    entry_premium = args.entry
    direction = args.direction
    method = args.method or "fixed_pct"

    if direction == "LONG":
        if method == "fixed_pct":
            stop_pct = args.stop_pct or 50  # 50% loss
            target_pct = args.target_pct or 100  # 100% gain
            stop_premium = entry_premium * (1 - stop_pct / 100)
            target_premium = entry_premium * (1 + target_pct / 100)
        elif method == "greeks":
            # Greeks-based: stop at -1 sigma, target at +2 sigma
            # Simplified
            stop_premium = entry_premium * 0.5
            target_premium = entry_premium * 2.0
        else:  # premium_points
            stop_premium = max(0.05, entry_premium - args.stop_points)
            target_premium = entry_premium + args.target_points
    else:  # SHORT
        if method == "fixed_pct":
            stop_pct = args.stop_pct or 50
            target_pct = args.target_pct or 100
            stop_premium = entry_premium * (1 + stop_pct / 100)
            target_premium = entry_premium * (1 - target_pct / 100)
        elif method == "greeks":
            stop_premium = entry_premium * 2.0
            target_premium = entry_premium * 0.5
        else:
            stop_premium = entry_premium + args.stop_points
            target_premium = max(0.05, entry_premium - args.target_points)

    risk = abs(entry_premium - stop_premium)
    reward = abs(target_premium - entry_premium)
    rr = reward / risk if risk > 0 else 0

    lot_size = args.lot_size or 75
    max_loss = risk * lot_size
    max_profit = reward * lot_size

    # Estimate STT + brokerage
    stt = target_premium * lot_size * 0.00125  # STT on premium for options
    brokerage = 20

    return {
        "entry_premium": round(entry_premium, 2),
        "stop_premium": round(stop_premium, 2),
        "target_premium": round(target_premium, 2),
        "risk_per_lot": round(risk, 2),
        "reward_per_lot": round(reward, 2),
        "risk_reward": f"1:{rr:.2f}" if rr > 0 else "N/A",
        "lot_size": lot_size,
        "max_loss_per_lot": round(max_loss, 2),
        "max_profit_per_lot": round(max_profit, 2),
        "est_stt": round(stt, 2),
        "est_brokerage": brokerage,
    }


def calc_position_size(args) -> Dict:
    """Calculate position size for options."""
    capital = args.capital
    max_risk_pct = args.max_risk_pct
    entry_premium = args.entry
    stop_premium = args.stop
    lot_size = args.lot_size or 75

    risk_per_lot = abs(entry_premium - stop_premium) * lot_size
    max_loss = capital * max_risk_pct / 100

    if risk_per_lot <= 0:
        return {"error": "Invalid risk per lot"}

    recommended_lots = max(1, int(max_loss / risk_per_lot))
    actual_risk = recommended_lots * risk_per_lot
    premium_paid = recommended_lots * lot_size * entry_premium

    return {
        "capital": capital,
        "max_risk_per_trade": round(max_loss, 2),
        "entry_premium": entry_premium,
        "stop_premium": stop_premium,
        "risk_per_lot": round(risk_per_lot, 2),
        "recommended_lots": recommended_lots,
        "actual_risk": round(actual_risk, 2),
        "premium_paid": round(premium_paid, 2),
        "margin_required": round(premium_paid * 1.1, 2),  # 10% buffer
    }


def main():
    parser = argparse.ArgumentParser(description="Indian Market Options Skill")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # Scan
    scan_p = sub.add_parser("scan", help="Scan indices for option setups")
    scan_p.add_argument("--delta", type=float, default=0.5, help="Target delta (0.3-0.5)")
    scan_p.add_argument("--fixture", action="store_true", help="Use cached fixture data (offline mode)")

    # Exit
    exit_p = sub.add_parser("exit", help="Options exit calculator")
    exit_p.add_argument("--entry", type=float, required=True, help="Entry premium")
    exit_p.add_argument("--direction", choices=["LONG", "SHORT"], required=True)
    exit_p.add_argument("--method", choices=["fixed_pct", "greeks", "premium_points"], default="fixed_pct")
    exit_p.add_argument("--stop-pct", type=float, help="Stop loss % of premium")
    exit_p.add_argument("--target-pct", type=float, help="Target % of premium")
    exit_p.add_argument("--stop-points", type=float, help="Stop points (premium)")
    exit_p.add_argument("--target-points", type=float, help="Target points (premium)")
    exit_p.add_argument("--lot-size", type=int, help="Lot size")

    # Position sizing
    size_p = sub.add_parser("size", help="Options position sizing")
    size_p.add_argument("--capital", type=float, required=True)
    size_p.add_argument("--max-risk-pct", type=float, default=1.0)
    size_p.add_argument("--entry", type=float, required=True)
    size_p.add_argument("--stop", type=float, required=True)
    size_p.add_argument("--lot-size", type=int, required=True)

    # Chain
    chain_p = sub.add_parser("chain", help="Show option chain for symbol")
    chain_p.add_argument("--symbol", choices=["^NSEI", "^NSEBANK", "GOLDM.NS"], required=True)
    chain_p.add_argument("--expiry", help="Specific expiry (DD-MMM-YYYY)")
    chain_p.add_argument("--fixture", action="store_true", help="Use cached fixture data (offline mode)")

    # Bank Nifty Buy Setups (LONG CE only)
    bn_buy_p = sub.add_parser("bn-buy", help="Show Bank Nifty BUY setups (LONG CE only)")
    bn_buy_p.add_argument("--fixture", action="store_true", help="Use cached fixture data (offline mode)")
    bn_buy_p.add_argument("--delta", type=float, default=0.5, help="Target delta (0.3-0.5)")

    # Generic Buy Setups (LONG only for any symbol)
    buy_p = sub.add_parser("buy", help="Show BUY setups (LONG only) for symbol")
    buy_p.add_argument("--symbol", choices=["^NSEI", "^NSEBANK", "GOLDM.NS"], required=True)
    buy_p.add_argument("--fixture", action="store_true", help="Use cached fixture data (offline mode)")
    buy_p.add_argument("--delta", type=float, default=0.5, help="Target delta (0.3-0.5)")

    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    if args.cmd == "scan":
        hits = scan_options(args)

        if args.json:
            print(json.dumps(hits, indent=2))
        else:
            if not hits:
                print("No option setups found")
            else:
                for h in hits:
                    print(f"\n📊 OPTION SETUP: {h['name']} {h['expiry']} {h['strike']}{h['type']} ({h['direction']})")
                    print(f"   Underlying: ₹{h['underlying']} | Premium: ₹{h['premium']} | IV: {h['iv']}%")
                    print(f"   Target: ₹{h['target_premium']} | Stop: ₹{h['stop_premium']} | R:R {h['risk_reward']}")
                    print(f"   Greeks: Δ{h['delta']} Γ{h['gamma']} θ{h['theta']} ν{h['vega']}")
                    print(f"   Daily θ cost: ₹{h['daily_theta_cost']}/lot | Margin: ₹{h['margin_per_lot']}/lot")
                    print(f"   DTE: {h['days_to_expiry']} | Time: {h['timestamp'][11:19]}")

    elif args.cmd == "exit":
        result = calc_options_exit(args)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"\n📋 OPTIONS EXIT PLAN")
            print(f"   Entry Premium: ₹{result['entry_premium']} | Stop: ₹{result['stop_premium']} | Target: ₹{result['target_premium']}")
            print(f"   Risk/Lot: ₹{result['risk_per_lot']} | Reward/Lot: ₹{result['reward_per_lot']} | R:R {result['risk_reward']}")
            print(f"   Lot Size: {result['lot_size']} | Max Loss/Lot: ₹{result['max_loss_per_lot']} | Max Profit/Lot: ₹{result['max_profit_per_lot']}")
            print(f"   Est. STT: ₹{result['est_stt']} | Brokerage: ₹{result['est_brokerage']}")

    elif args.cmd == "size":
        result = calc_position_size(args)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            if "error" in result:
                print(f"Error: {result['error']}")
            else:
                print(f"\n💰 OPTIONS POSITION SIZE")
                print(f"   Capital: ₹{result['capital']:,.0f} | Max Risk: {args.max_risk_pct}% (₹{result['max_risk_per_trade']:,.0f})")
                print(f"   Entry: ₹{result['entry_premium']} | Stop: ₹{result['stop_premium']} | Risk/Lot: ₹{result['risk_per_lot']:,.0f}")
                print(f"   Recommended Lots: {result['recommended_lots']} | Actual Risk: ₹{result['actual_risk']:,.0f}")
                print(f"   Premium Paid: ₹{result['premium_paid']:,.0f} | Margin Required: ₹{result['margin_required']:,.0f}")

    elif args.cmd == "chain":
        underlying = get_live_underlying(args.symbol)
        if not underlying:
            print(f"No live price for {args.symbol}")
            return 1

        use_fixture = getattr(args, 'fixture', False)
        chain_raw = fetch_option_chain(args.symbol, use_fixture=use_fixture)
        if not chain_raw:
            print(f"No option chain for {args.symbol}")
            return 1

        parsed = parse_option_chain(chain_raw, underlying)
        expiries = parsed["expiries"]
        chain = parsed["chain"]

        target_expiry = args.expiry or get_nearest_expiry(expiries)
        if not target_expiry:
            print("No expiry found")
            return 1

        expiry_chain = [c for c in chain if c["expiry"] == target_expiry]

        if args.json:
            print(json.dumps({"expiry": target_expiry, "underlying": underlying, "chain": expiry_chain}, indent=2))
        else:
            print(f"\n📈 OPTION CHAIN: {args.symbol} | Expiry: {target_expiry} | Spot: ₹{underlying}")
            print(f"{'Strike':>10} | {'CE LTP':>8} {'CE IV':>6} {'CE Δ':>6} {'CE OI':>10} | {'PE LTP':>8} {'PE IV':>6} {'PE Δ':>6} {'PE OI':>10}")
            print("-" * 100)
            for item in sorted(expiry_chain, key=lambda x: x["strike"]):
                ce = item["ce"]
                pe = item["pe"]
                print(f"{item['strike']:>10} | {ce.get('ltp',0):>8} {ce.get('iv',0):>6} {ce.get('delta',0):>6} {ce.get('oi',0):>10} | {pe.get('ltp',0):>8} {pe.get('iv',0):>6} {pe.get('delta',0):>6} {pe.get('oi',0):>10}")

    elif args.cmd == "bn-buy":
        # Bank Nifty BUY setups only (LONG CE)
        hits = scan_options(args)
        buy_hits = [h for h in hits if h["symbol"] == "^NSEBANK" and h["direction"] == "LONG" and h["type"] == "CE"]

        if args.json:
            print(json.dumps(buy_hits, indent=2))
        else:
            if not buy_hits:
                print("No Bank Nifty BUY setups found")
            else:
                print(f"\n🟢 BANK NIFTY BUY SETUPS ({len(buy_hits)} found)")
                for h in buy_hits:
                    print(f"\n📊 BUY: {h['name']} {h['expiry']} {h['strike']}CE")
                    print(f"   Underlying: ₹{h['underlying']} | Premium: ₹{h['premium']} | IV: {h['iv']}%")
                    print(f"   Target: ₹{h['target_premium']} | Stop: ₹{h['stop_premium']} | R:R {h['risk_reward']}")
                    print(f"   Greeks: Δ{h['delta']} Γ{h['gamma']} θ{h['theta']} ν{h['vega']}")
                    print(f"   Daily θ cost: ₹{h['daily_theta_cost']}/lot | Margin: ₹{h['margin_per_lot']}/lot")
                    print(f"   DTE: {h['days_to_expiry']} | Lot Size: {h['lot_size']} | Time: {h['timestamp'][11:19]}")

    elif args.cmd == "buy":
        # Generic BUY setups (LONG only) for specified symbol
        hits = scan_options(args)
        buy_hits = [h for h in hits if h["symbol"] == args.symbol and h["direction"] == "LONG" and h["type"] == "CE"]

        if args.json:
            print(json.dumps(buy_hits, indent=2))
        else:
            if not buy_hits:
                print(f"No BUY setups found for {args.symbol}")
            else:
                symbol_name = INDICES.get(args.symbol, {}).get("name", args.symbol)
                print(f"\n🟢 {symbol_name} BUY SETUPS ({len(buy_hits)} found)")
                for h in buy_hits:
                    print(f"\n📊 BUY: {h['name']} {h['expiry']} {h['strike']}CE")
                    print(f"   Underlying: ₹{h['underlying']} | Premium: ₹{h['premium']} | IV: {h['iv']}%")
                    print(f"   Target: ₹{h['target_premium']} | Stop: ₹{h['stop_premium']} | R:R {h['risk_reward']}")
                    print(f"   Greeks: Δ{h['delta']} Γ{h['gamma']} θ{h['theta']} ν{h['vega']}")
                    print(f"   Daily θ cost: ₹{h['daily_theta_cost']}/lot | Margin: ₹{h['margin_per_lot']}/lot")
                    print(f"   DTE: {h['days_to_expiry']} | Lot Size: {h['lot_size']} | Time: {h['timestamp'][11:19]}")

    return 0


if __name__ == "__main__":
    sys.exit(main())