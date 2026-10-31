#!/usr/bin/env python3
"""
trader-scanner-in: Chart scanner for Indian markets (Nifty 50, Bank Nifty, Gold/MCX)

Commands:
  universe          - Build trader/universe_in.txt from NSE CSV + Yahoo
  daily             - Pre-market daily scan → trader/watchlist_in.json
  orb               - Intraday 5-min ORB scan after 09:35 IST
  vwap              - VWAP reclaim scan
  gap               - Gap up/down scan at market open

Data: NSE India public CSV, Yahoo Finance (query1/query2), MCX Gold
Timezone: IST (Asia/Kolkata) with NSE holiday calendar
"""

import argparse
import csv
import gzip
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ─── Configuration ───
ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
TRADER_DIR.mkdir(exist_ok=True)

UNIVERSE_FILE = TRADER_DIR / "universe_in.txt"
WATCHLIST_FILE = TRADER_DIR / "watchlist_in.json"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

# IST timezone
IST = timezone(timedelta(hours=5, minutes=30))

# NSE Holidays 2024-2025 (update annually)
NSE_HOLIDAYS = {
    "2024-01-26", "2024-03-08", "2024-03-25", "2024-03-29", "2024-04-11",
    "2024-04-17", "2024-05-01", "2024-06-17", "2024-07-17", "2024-08-15",
    "2024-10-02", "2024-11-01", "2024-11-15", "2024-12-25",
    "2025-01-26", "2025-02-26", "2025-03-14", "2025-03-31", "2025-04-10",
    "2025-04-14", "2025-04-18", "2025-05-01", "2025-06-07", "2025-08-15",
    "2025-08-27", "2025-10-02", "2025-10-21", "2025-11-05", "2025-12-25",
}

# Rate limiting
REQUEST_PAUSE = 0.5  # seconds between requests
BATCH_SIZE = 20

# ─── Universe Definitions ───
NIFTY50_URL = "https://archives.nseindia.com/content/indices/ind_nifty50list.csv"
BANKNIFTY_URL = "https://archives.nseindia.com/content/indices/ind_niftybanklist.csv"

# Yahoo symbols for indices and gold
INDEX_SYMBOLS = {
    "^NSEI": {"name": "Nifty 50", "segment": "INDEX"},
    "^NSEBANK": {"name": "Bank Nifty", "segment": "INDEX"},
}
GOLD_SYMBOLS = {
    "GOLDBEES.NS": {"name": "Nippon India Gold ETF", "segment": "GOLD"},
    "GOLDM.NS": {"name": "MCX Gold Mini (Yahoo proxy)", "segment": "GOLD"},
}

# ─── Utilities ───

def ist_now() -> datetime:
    return datetime.now(IST)

def is_trading_day(dt: Optional[datetime] = None) -> bool:
    dt = dt or ist_now()
    if dt.weekday() >= 5:  # Sat/Sun
        return False
    return dt.strftime("%Y-%m-%d") not in NSE_HOLIDAYS

def is_market_hours(dt: Optional[datetime] = None) -> bool:
    dt = dt or ist_now()
    if not is_trading_day(dt):
        return False
    # 09:15 - 15:30 IST
    market_open = dt.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = dt.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= dt <= market_close

def fetch_url(url: str, headers: Optional[Dict] = None, retries: int = 3) -> Optional[str]:
    """Fetch URL with retries and polite pause."""
    hdr = {"User-Agent": "Mozilla/5.0 (compatible; trader-scanner-in/1.0)"}
    if headers:
        hdr.update(headers)
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 2 ** attempt * 5
                print(f"  Rate limited (429), waiting {wait}s...")
                time.sleep(wait)
                continue
            print(f"  HTTP {e.code} for {url}")
            return None
        except Exception as e:
            print(f"  Error fetching {url}: {e}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    return None

def fetch_json(url: str, retries: int = 3) -> Optional[Dict]:
    text = fetch_url(url, retries=retries)
    if text:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    return None

def pause():
    time.sleep(REQUEST_PAUSE)

def load_universe() -> List[Dict]:
    if not UNIVERSE_FILE.exists():
        return []
    with open(UNIVERSE_FILE) as f:
        return [json.loads(line) for line in f if line.strip()]

def save_universe(universe: List[Dict]):
    with open(UNIVERSE_FILE, "w") as f:
        for item in universe:
            f.write(json.dumps(item) + "\n")

def save_watchlist(hits: List[Dict]):
    WATCHLIST_FILE.write_text(json.dumps(hits, indent=2))

# ─── Universe Building ───

def build_universe() -> List[Dict]:
    """Fetch Nifty 50 and Bank Nifty constituents from NSE CSV."""
    universe = []

    # Nifty 50
    print("Fetching Nifty 50 constituents...")
    csv_text = fetch_url(NIFTY50_URL)
    if csv_text:
        reader = csv.DictReader(csv_text.splitlines())
        for row in reader:
            symbol = row.get("Symbol", "").strip()
            if symbol:
                universe.append({
                    "symbol": f"{symbol}.NS",
                    "name": row.get("Company Name", symbol).strip(),
                    "segment": "NIFTY50",
                    "isin": row.get("ISIN Code", "").strip(),
                    "industry": row.get("Industry", "").strip(),
                })
        print(f"  Found {len([u for u in universe if u['segment']=='NIFTY50'])} Nifty 50 stocks")
    else:
        print("  Failed to fetch Nifty 50, using fallback")
        # Fallback: major Nifty 50 stocks
        fallback_nifty = [
            ("RELIANCE.NS", "Reliance Industries"), ("TCS.NS", "Tata Consultancy Services"),
            ("HDFCBANK.NS", "HDFC Bank"), ("ICICIBANK.NS", "ICICI Bank"),
            ("INFY.NS", "Infosys"), ("HINDUNILVR.NS", "Hindustan Unilever"),
            ("ITC.NS", "ITC"), ("SBIN.NS", "State Bank of India"),
            ("BHARTIARTL.NS", "Bharti Airtel"), ("KOTAKBANK.NS", "Kotak Mahindra Bank"),
            ("LT.NS", "Larsen & Toubro"), ("AXISBANK.NS", "Axis Bank"),
            ("ASIANPAINT.NS", "Asian Paints"), ("MARUTI.NS", "Maruti Suzuki"),
            ("SUNPHARMA.NS", "Sun Pharma"), ("TITAN.NS", "Titan Company"),
            ("ULTRACEMCO.NS", "UltraTech Cement"), ("WIPRO.NS", "Wipro"),
            ("ONGC.NS", "Oil & Natural Gas Corp"), ("NTPC.NS", "NTPC"),
            ("POWERGRID.NS", "Power Grid"), ("COALINDIA.NS", "Coal India"),
            ("BAJFINANCE.NS", "Bajaj Finance"), ("HCLTECH.NS", "HCL Technologies"),
            ("ADANIENT.NS", "Adani Enterprises"), ("ADANIPORTS.NS", "Adani Ports"),
            ("JSWSTEEL.NS", "JSW Steel"), ("TATAMOTORS.NS", "Tata Motors"),
            ("TATASTEEL.NS", "Tata Steel"), ("BAJAJFINSV.NS", "Bajaj Finserv"),
            ("NESTLEIND.NS", "Nestle India"), ("BRITANNIA.NS", "Britannia Industries"),
            ("CIPLA.NS", "Cipla"), ("DRREDDY.NS", "Dr Reddy's Labs"),
            ("EICHERMOT.NS", "Eicher Motors"), ("GRASIM.NS", "Grasim Industries"),
            ("HEROMOTOCO.NS", "Hero MotoCorp"), ("HINDALCO.NS", "Hindalco Industries"),
            ("INDUSINDBK.NS", "IndusInd Bank"), ("BPCL.NS", "Bharat Petroleum"),
            ("TATACONSUM.NS", "Tata Consumer"), ("DIVISLAB.NS", "Divi's Laboratories"),
            ("APOLLOHOSP.NS", "Apollo Hospitals"), ("SHRIRAMFIN.NS", "Shriram Finance"),
            ("SBILIFE.NS", "SBI Life Insurance"), ("HDFCLIFE.NS", "HDFC Life Insurance"),
        ]
        for sym, name in fallback_nifty:
            universe.append({"symbol": sym, "name": name, "segment": "NIFTY50", "isin": "", "industry": ""})

    # Bank Nifty
    print("Fetching Bank Nifty constituents...")
    csv_text = fetch_url(BANKNIFTY_URL)
    bank_symbols = set()
    if csv_text:
        reader = csv.DictReader(csv_text.splitlines())
        for row in reader:
            symbol = row.get("Symbol", "").strip()
            if symbol:
                bank_symbols.add(f"{symbol}.NS")
                universe.append({
                    "symbol": f"{symbol}.NS",
                    "name": row.get("Company Name", symbol).strip(),
                    "segment": "BANKNIFTY",
                    "isin": row.get("ISIN Code", "").strip(),
                    "industry": row.get("Industry", "").strip(),
                })
        print(f"  Found {len(bank_symbols)} Bank Nifty stocks")
    else:
        print("  Failed to fetch Bank Nifty, using fallback")
        fallback_bank = [
            ("HDFCBANK.NS", "HDFC Bank"), ("ICICIBANK.NS", "ICICI Bank"),
            ("KOTAKBANK.NS", "Kotak Mahindra Bank"), ("AXISBANK.NS", "Axis Bank"),
            ("SBIN.NS", "State Bank of India"), ("INDUSINDBK.NS", "IndusInd Bank"),
            ("BANKBARODA.NS", "Bank of Baroda"), ("PNB.NS", "Punjab National Bank"),
            ("FEDERALBNK.NS", "Federal Bank"), ("IDFCFIRSTB.NS", "IDFC First Bank"),
            ("RBLBANK.NS", "RBL Bank"), ("AUBANK.NS", "AU Small Finance Bank"),
        ]
        for sym, name in fallback_bank:
            if sym not in bank_symbols:
                universe.append({"symbol": sym, "name": name, "segment": "BANKNIFTY", "isin": "", "industry": ""})
                bank_symbols.add(sym)

    # Add indices
    for sym, info in INDEX_SYMBOLS.items():
        universe.append({"symbol": sym, "name": info["name"], "segment": info["segment"], "isin": "", "industry": "Index"})

    # Add gold
    for sym, info in GOLD_SYMBOLS.items():
        universe.append({"symbol": sym, "name": info["name"], "segment": info["segment"], "isin": "", "industry": "Commodity"})

    # Deduplicate by symbol
    seen = set()
    deduped = []
    for u in universe:
        if u["symbol"] not in seen:
            seen.add(u["symbol"])
            deduped.append(u)

    print(f"Total universe: {len(deduped)} symbols")
    return deduped

# ─── Yahoo Finance Data Fetching ───

def fetch_spark(symbols: List[str]) -> Dict[str, Dict]:
    """Fetch daily closes via Yahoo spark endpoint (chart data)."""
    # Yahoo spark: https://query1.finance.yahoo.com/v8/finance/spark?symbols=RELIANCE.NS,TCS.NS
    # Returns: {symbol: {close: [...], timestamp: [...], ...}}
    sym_str = ",".join(symbols)
    url = f"https://query1.finance.yahoo.com/v8/finance/spark?symbols={sym_str}&range=1mo&interval=1d"
    data = fetch_json(url)
    result = {}
    if data and "spark" in data and "result" in data["spark"]:
        for item in data["spark"]["result"]:
            sym = item.get("symbol", "")
            if sym and "close" in item and item["close"]:
                result[sym] = {
                    "closes": item["close"],
                    "timestamps": item.get("timestamp", []),
                    "high": item.get("high", []),
                    "low": item.get("low", []),
                    "open": item.get("open", []),
                    "volume": item.get("volume", []),
                }
    return result

def fetch_v8_intraday(symbols: List[str], interval: str = "5m", range_: str = "1d") -> Dict[str, Dict]:
    """Fetch intraday bars via Yahoo v8 chart endpoint."""
    sym_str = ",".join(symbols)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym_str}?interval={interval}&range={range_}"
    data = fetch_json(url)
    result = {}
    if data and "chart" in data and "result" in data["chart"]:
        for item in data["chart"]["result"]:
            sym = item.get("meta", {}).get("symbol", "")
            if not sym:
                continue
            ts = item.get("timestamp", [])
            if not ts or "indicators" not in item:
                continue
            ind = item["indicators"]["quote"][0]
            result[sym] = {
                "timestamps": ts,
                "open": ind.get("open", []),
                "high": ind.get("high", []),
                "low": ind.get("low", []),
                "close": ind.get("close", []),
                "volume": ind.get("volume", []),
            }
    return result

# ─── Technical Indicators ───

def sma(values: List[float], period: int) -> List[Optional[float]]:
    if len(values) < period:
        return [None] * len(values)
    result = [None] * (period - 1)
    for i in range(period - 1, len(values)):
        result.append(sum(values[i - period + 1:i + 1]) / period)
    return result

def rsi(values: List[float], period: int = 14) -> List[Optional[float]]:
    if len(values) < period + 1:
        return [None] * len(values)
    gains = []
    losses = []
    for i in range(1, len(values)):
        diff = values[i] - values[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    result = [None] * period
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        rs = avg_gain / avg_loss if avg_loss != 0 else 100
        result.append(100 - (100 / (1 + rs)))
    return result

def vwap(highs: List[float], lows: List[float], closes: List[float], volumes: List[float]) -> List[Optional[float]]:
    """Calculate session VWAP (cumulative)."""
    if not all(len(arr) == len(closes) for arr in [highs, lows, volumes]):
        return [None] * len(closes)
    result = []
    cum_pv = 0.0
    cum_vol = 0.0
    for h, l, c, v in zip(highs, lows, closes, volumes):
        if v is None or v == 0:
            result.append(None)
            continue
        typical = (h + l + c) / 3
        cum_pv += typical * v
        cum_vol += v
        result.append(cum_pv / cum_vol if cum_vol > 0 else None)
    return result

# ─── Scan Logic ───

def find_daily_setups(symbol: str, data: Dict) -> List[Dict]:
    """Find setups on daily timeframe."""
    closes = data.get("closes", [])
    highs = data.get("high", [])
    lows = data.get("low", [])
    volumes = data.get("volume", [])

    if len(closes) < 25:
        return []

    hits = []
    last_close = closes[-1]
    last_volume = volumes[-1] if volumes else 0

    # 20-day breakout
    if last_close > max(closes[-21:-1]):
        hits.append({"setup": "breakout_20d", "price": last_close, "volume": last_volume})

    # Bull flag: >10% run over 10 days, then 5-day range <5%
    if len(closes) >= 15:
        run_pct = (closes[-11] - closes[-21]) / closes[-21] * 100 if closes[-21] else 0
        flag_range = (max(closes[-6:-1]) - min(closes[-6:-1])) / closes[-6] * 100 if closes[-6] else 0
        if run_pct > 10 and flag_range < 5:
            hits.append({"setup": "bull_flag", "price": last_close, "volume": last_volume})

    # Reclaim MA20
    ma20 = sma(closes, 20)
    if ma20[-1] and closes[-2] < ma20[-2] and last_close > ma20[-1]:
        hits.append({"setup": "reclaim_ma20", "price": last_close, "volume": last_volume})

    # RSI oversold
    rsi_vals = rsi(closes, 14)
    if rsi_vals[-1] and rsi_vals[-1] < 30:
        hits.append({"setup": "oversold_rsi", "price": last_close, "volume": last_volume, "rsi": round(rsi_vals[-1], 1)})

    # Oversold bounce
    if len(rsi_vals) >= 2 and rsi_vals[-2] and rsi_vals[-2] < 30 and last_close > closes[-2]:
        hits.append({"setup": "oversold_bounce", "price": last_close, "volume": last_volume})

    return hits

def find_orb_setups(symbol: str, data: Dict, orb_end_minute: int = 35) -> List[Dict]:
    """Find opening range breakout on 5-min bars."""
    timestamps = data.get("timestamps", [])
    opens = data.get("open", [])
    highs = data.get("high", [])
    lows = data.get("low", [])
    closes = data.get("close", [])
    volumes = data.get("volume", [])

    if len(closes) < 5:
        return []

    # Convert timestamps to IST and find opening range bars (09:15 - 09:35)
    orb_high = 0
    orb_low = float("inf")
    orb_vol = 0
    post_orb_start_idx = -1

    for i, ts in enumerate(timestamps):
        dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST)
        if dt.hour == 9 and dt.minute < orb_end_minute:
            if highs[i] and highs[i] > orb_high:
                orb_high = highs[i]
            if lows[i] and lows[i] < orb_low:
                orb_low = lows[i]
            if volumes[i]:
                orb_vol += volumes[i]
        elif post_orb_start_idx == -1:
            post_orb_start_idx = i

    if orb_high == 0 or orb_low == float("inf") or post_orb_start_idx == -1:
        return []

    hits = []
    # Check post-ORB bars for breakout
    for i in range(post_orb_start_idx, len(closes)):
        if closes[i] and closes[i] > orb_high:
            hits.append({
                "setup": "orb_5m",
                "price": closes[i],
                "volume": volumes[i] if i < len(volumes) else 0,
                "orb_high": orb_high,
                "orb_low": orb_low,
                "orb_volume": orb_vol,
                "breakout_bar": i,
            })
            break  # First breakout only
        elif closes[i] and closes[i] < orb_low:
            hits.append({
                "setup": "orb_5m_short",
                "price": closes[i],
                "volume": volumes[i] if i < len(volumes) else 0,
                "orb_high": orb_high,
                "orb_low": orb_low,
                "orb_volume": orb_vol,
                "breakout_bar": i,
            })
            break

    return hits

def find_vwap_reclaim(symbol: str, data: Dict) -> List[Dict]:
    """Find VWAP reclaim setups."""
    timestamps = data.get("timestamps", [])
    highs = data.get("high", [])
    lows = data.get("low", [])
    closes = data.get("close", [])
    volumes = data.get("volume", [])

    if len(closes) < 10:
        return []

    vwap_vals = vwap(highs, lows, closes, volumes)
    hits = []

    for i in range(1, len(closes)):
        if vwap_vals[i] and vwap_vals[i-1] and closes[i] and closes[i-1]:
            if closes[i-1] < vwap_vals[i-1] and closes[i] > vwap_vals[i]:
                hits.append({
                    "setup": "vwap_reclaim",
                    "price": closes[i],
                    "volume": volumes[i] if i < len(volumes) else 0,
                    "vwap": vwap_vals[i],
                })
                break  # First reclaim only

    return hits

def find_gaps(symbol: str, daily_data: Dict, intraday_data: Dict) -> List[Dict]:
    """Find gap up/down at open."""
    daily_closes = daily_data.get("closes", [])
    intraday_opens = intraday_data.get("open", [])

    if len(daily_closes) < 2 or not intraday_opens:
        return []

    prev_close = daily_closes[-2]
    today_open = intraday_opens[0]

    if not prev_close or not today_open:
        return []

    gap_pct = (today_open - prev_close) / prev_close * 100
    hits = []

    if gap_pct > 1.5:
        hits.append({"setup": "gap_up", "price": today_open, "gap_pct": round(gap_pct, 2)})
    elif gap_pct < -1.5:
        hits.append({"setup": "gap_down", "price": today_open, "gap_pct": round(gap_pct, 2)})

    return hits

# ─── Main Commands ───

def cmd_universe(args):
    universe = build_universe()
    save_universe(universe)
    print(f"Saved {len(universe)} symbols to {UNIVERSE_FILE}")
    return 0

def cmd_daily(args):
    if not is_trading_day():
        print("Not a trading day (weekend/holiday)")
        return 1

    universe = load_universe()
    if not universe:
        print("Universe empty. Run 'universe' first.")
        return 1

    print(f"Scanning {len(universe)} symbols for daily setups...")
    all_hits = []

    for i in range(0, len(universe), BATCH_SIZE):
        batch = universe[i:i+BATCH_SIZE]
        symbols = [u["symbol"] for u in batch]
        print(f"  Batch {i//BATCH_SIZE + 1}/{(len(universe)-1)//BATCH_SIZE + 1}: {symbols[:3]}...")

        data = fetch_spark(symbols)
        pause()

        for u in batch:
            sym = u["symbol"]
            if sym in data:
                setups = find_daily_setups(sym, data[sym])
                for s in setups:
                    hit = {**u, **s, "timestamp": ist_now().isoformat()}
                    all_hits.append(hit)

    # Sort by liquidity (price * volume)
    all_hits.sort(key=lambda h: h.get("price", 0) * h.get("volume", 0), reverse=True)
    save_watchlist(all_hits)
    print(f"Found {len(all_hits)} hits. Saved to {WATCHLIST_FILE}")
    return 0 if all_hits else 1

def cmd_orb(args):
    if not is_market_hours():
        print("Market closed or not trading hours")
        return 1

    universe = load_universe()
    if not universe:
        print("Universe empty. Run 'universe' first.")
        return 1

    orb_end = args.at_minute if args.at_minute else 35
    print(f"Scanning ORB (09:15-09:{orb_end:02d}) on {len(universe)} symbols...")
    all_hits = []

    for i in range(0, len(universe), BATCH_SIZE):
        batch = universe[i:i+BATCH_SIZE]
        symbols = [u["symbol"] for u in batch]
        print(f"  Batch {i//BATCH_SIZE + 1}/{(len(universe)-1)//BATCH_SIZE + 1}")

        data = fetch_v8_intraday(symbols, "5m", "1d")
        pause()

        for u in batch:
            sym = u["symbol"]
            if sym in data:
                setups = find_orb_setups(sym, data[sym], orb_end)
                for s in setups:
                    hit = {**u, **s, "timestamp": ist_now().isoformat()}
                    all_hits.append(hit)

    all_hits.sort(key=lambda h: h.get("price", 0) * h.get("volume", 0), reverse=True)
    save_watchlist(all_hits)
    print(f"Found {len(all_hits)} ORB hits. Saved to {WATCHLIST_FILE}")
    return 0 if all_hits else 1

def cmd_vwap(args):
    if not is_market_hours():
        print("Market closed")
        return 1

    universe = load_universe()
    if not universe:
        print("Universe empty. Run 'universe' first.")
        return 1

    print(f"Scanning VWAP reclaim on {len(universe)} symbols...")
    all_hits = []

    for i in range(0, len(universe), BATCH_SIZE):
        batch = universe[i:i+BATCH_SIZE]
        symbols = [u["symbol"] for u in batch]
        data = fetch_v8_intraday(symbols, "5m", "1d")
        pause()

        for u in batch:
            sym = u["symbol"]
            if sym in data:
                setups = find_vwap_reclaim(sym, data[sym])
                for s in setups:
                    hit = {**u, **s, "timestamp": ist_now().isoformat()}
                    all_hits.append(hit)

    all_hits.sort(key=lambda h: h.get("price", 0) * h.get("volume", 0), reverse=True)
    save_watchlist(all_hits)
    print(f"Found {len(all_hits)} VWAP reclaim hits. Saved to {WATCHLIST_FILE}")
    return 0 if all_hits else 1

def cmd_gap(args):
    if not is_market_hours():
        print("Market closed")
        return 1

    universe = load_universe()
    if not universe:
        print("Universe empty. Run 'universe' first.")
        return 1

    print(f"Scanning gaps on {len(universe)} symbols...")
    all_hits = []

    for i in range(0, len(universe), BATCH_SIZE):
        batch = universe[i:i+BATCH_SIZE]
        symbols = [u["symbol"] for u in batch]

        daily_data = fetch_spark(symbols)
        intraday_data = fetch_v8_intraday(symbols, "5m", "1d")
        pause()

        for u in batch:
            sym = u["symbol"]
            if sym in daily_data and sym in intraday_data:
                setups = find_gaps(sym, daily_data[sym], intraday_data[sym])
                for s in setups:
                    hit = {**u, **s, "timestamp": ist_now().isoformat()}
                    all_hits.append(hit)

    all_hits.sort(key=lambda h: h.get("price", 0) * h.get("volume", 0), reverse=True)
    save_watchlist(all_hits)
    print(f"Found {len(all_hits)} gap hits. Saved to {WATCHLIST_FILE}")
    return 0 if all_hits else 1

# ─── CLI ───

def main():
    parser = argparse.ArgumentParser(description="Indian Market Chart Scanner")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("universe", help="Build universe from NSE CSV")
    sub.add_parser("daily", help="Pre-market daily scan")

    orb_p = sub.add_parser("orb", help="Intraday ORB scan")
    orb_p.add_argument("--at-minute", type=int, dest="at_minute", help="ORB end minute (default 35)")

    sub.add_parser("vwap", help="VWAP reclaim scan")
    sub.add_parser("gap", help="Gap up/down scan")

    args = parser.parse_args()

    if args.cmd == "universe":
        return cmd_universe(args)
    elif args.cmd == "daily":
        return cmd_daily(args)
    elif args.cmd == "orb":
        return cmd_orb(args)
    elif args.cmd == "vwap":
        return cmd_vwap(args)
    elif args.cmd == "gap":
        return cmd_gap(args)
    return 1

if __name__ == "__main__":
    sys.exit(main())