#!/usr/bin/env python3
"""
trader-analyst-in: Analyst ratings & target tracker for Indian markets

Monitors brokerage upgrades/downgrades, target changes for Nifty 50/Bank Nifty.
"""

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))

WATCHLIST_FILE = TRADER_DIR / "watchlist_in.json"
ANALYST_STATE_FILE = STATE_DIR / "analyst_in.json"

REQUEST_PAUSE = 1.0

# RSS feeds for analyst calls
MONEYCONTROL_ANALYST_RSS = "https://www.moneycontrol.com/rss/analyst-ratings.xml"
ECONOMIC_TIMES_ANALYST_RSS = "https://economictimes.indiatimes.com/markets/stocks/analyst-ratings/rssfeeds/2146842.cms"

BROKERAGES = [
    "Morgan Stanley", "Goldman Sachs", "JP Morgan", "CLSA", "Macquarie",
    "Kotak Securities", "ICICI Direct", "HDFC Securities", "Axis Capital",
    "Motilal Oswal", "Emkay", "Prabhudas Lilladher", "Nuvama", "JM Financial",
    "Sharekhan", "Geojit", "YES Securities", "Anand Rathi", "Choice Broking",
    "Citi", "UBS", "Credit Suisse", "Nomura", "HSBC", "BOFA", "Barclays",
]

def ist_now() -> datetime:
    return datetime.now(IST)

def fetch_url(url: str) -> Optional[str]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except:
        return None

def parse_rss(text: str) -> List[Dict]:
    items = []
    for match in re.finditer(r"<item>(.*?)</item>", text, re.DOTALL):
        item_text = match.group(1)
        title = re.search(r"<title><!\[CDATA\[(.*?)\]\]></title>", item_text)
        title = title.group(1) if title else re.search(r"<title>(.*?)</title>", item_text)
        title = title.group(1) if title else ""

        link = re.search(r"<link>(.*?)</link>", item_text)
        link = link.group(1) if link else ""

        pub_date = re.search(r"<pubDate>(.*?)</pubDate>", item_text)
        pub_date = pub_date.group(1) if pub_date else ""

        desc = re.search(r"<description><!\[CDATA\[(.*?)\]\]></description>", item_text)
        desc = desc.group(1) if desc else re.search(r"<description>(.*?)</description>", item_text)
        desc = desc.group(1) if desc else ""

        if title and link:
            items.append({
                "title": title.strip(),
                "link": link.strip(),
                "pub_date": pub_date.strip(),
                "description": desc.strip()[:300],
            })
    return items

def extract_analyst_info(title: str, description: str) -> Optional[Dict]:
    """Parse analyst call from title/description."""
    full_text = f"{title} {description}"

    # Find brokerage
    brokerage = None
    for b in BROKERAGES:
        if b.lower() in full_text.lower():
            brokerage = b
            break

    # Find rating action
    action = None
    action_patterns = {
        "upgrade": [r"upgrade", r"upgraded", r"raises rating", r"double upgrade"],
        "downgrade": [r"downgrade", r"downgraded", r"cuts rating", r"double downgrade"],
        "target_raise": [r"raises target", r"target raised", r"hikes target", r"target hiked"],
        "target_cut": [r"cuts target", r"target cut", r"lowers target", r"target lowered"],
        "initiation": [r"initiates", r"initiation", r"starts coverage", r"begins coverage"],
        "resumption": [r"resumes", r"resumption"],
    }

    for act, patterns in action_patterns.items():
        if any(re.search(p, full_text, re.I) for p in patterns):
            action = act
            break

    if not action:
        return None

    # Extract symbol (simplified - would need better NER)
    # Look for known tickers in text
    # For now, return what we have
    return {
        "brokerage": brokerage,
        "action": action,
        "title": title,
        "description": description[:200],
    }

def load_watchlist() -> List[Dict]:
    if WATCHLIST_FILE.exists():
        try:
            return json.loads(WATCHLIST_FILE.read_text())
        except:
            pass
    return []

def get_tracked_symbols() -> Set[str]:
    symbols = set()
    for item in load_watchlist():
        symbols.add(item.get("symbol", ""))
    symbols.update(["^NSEI", "^NSEBANK", "GOLDBEES.NS", "GOLDM.NS"])
    return symbols

def load_state() -> Dict:
    if ANALYST_STATE_FILE.exists():
        try:
            return json.loads(ANALYST_STATE_FILE.read_text())
        except:
            pass
    return {"seen_hashes": [], "last_check": None}

def save_state(state: Dict):
    ANALYST_STATE_FILE.write_text(json.dumps(state, indent=2))

def url_hash(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()[:16]

def fetch_analyst_feed(url: str, source: str, hours: int) -> List[Dict]:
    text = fetch_url(url)
    if not text:
        return []

    items = parse_rss(text)
    cutoff = ist_now() - timedelta(hours=hours)
    results = []

    for item in items:
        # Parse date
        pub_dt = None
        for fmt in ["%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z"]:
            try:
                pub_dt = datetime.strptime(item["pub_date"], fmt)
                break
            except:
                continue

        if not pub_dt:
            pub_dt = ist_now()

        if pub_dt.tzinfo is None:
            pub_dt = pub_dt.replace(tzinfo=IST)

        if pub_dt < cutoff:
            continue

        analyst_info = extract_analyst_info(item["title"], item["description"])
        if not analyst_info:
            continue

        results.append({
            "source": source,
            "brokerage": analyst_info["brokerage"],
            "action": analyst_info["action"],
            "title": analyst_info["title"],
            "description": analyst_info["description"],
            "link": item["link"],
            "timestamp": pub_dt.isoformat(),
        })

    return results

def main():
    parser = argparse.ArgumentParser(description="Indian Market Analyst Tracker")
    parser.add_argument("--symbol", help="Specific symbol")
    parser.add_argument("--hours", type=int, default=24, help="Lookback hours")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    symbols = {args.symbol.upper()} if args.symbol else get_tracked_symbols()

    state = load_state()
    seen = set(state.get("seen_hashes", []))

    all_items = []
    all_items.extend(fetch_analyst_feed(MONEYCONTROL_ANALYST_RSS, "Moneycontrol", args.hours))
    time.sleep(REQUEST_PAUSE)
    all_items.extend(fetch_analyst_feed(ECONOMIC_TIMES_ANALYST_RSS, "EconomicTimes", args.hours))

    # Filter for tracked symbols (simplified - would match symbol in title)
    filtered = []
    for item in all_items:
        title_upper = item["title"].upper()
        for sym in symbols:
            sym_short = sym.replace(".NS", "").replace("^", "")
            if sym_short in title_upper:
                item["matched_symbol"] = sym
                filtered.append(item)
                break

    # Dedupe
    new_items = []
    new_hashes = []
    for item in filtered:
        h = url_hash(item["link"])
        if h not in seen:
            new_items.append(item)
            new_hashes.append(h)

    state["seen_hashes"] = (list(seen) + new_hashes)[-500:]
    state["last_check"] = ist_now().isoformat()
    save_state(state)

    if args.json:
        print(json.dumps(new_items, indent=2))
    else:
        if not new_items:
            print("No new analyst calls")
        else:
            for item in new_items:
                action_icon = {"upgrade": "🟢", "downgrade": "🔴", "target_raise": "🟢",
                               "target_cut": "🔴", "initiation": "📄", "resumption": "📄"}.get(item["action"], "ℹ️")
                broker = item["brokerage"] or "Unknown"
                ts = item["timestamp"][11:19].replace("T", " ")
                sym = item.get("matched_symbol", "")
                print(f"\n[{ts}] {sym}  {action_icon} {item['action'].upper()}")
                print(f"  {broker}: {item['title']}")
                print(f"  {item['link']}")

    print(f"\nChecked {len(all_items)} items, {len(new_items)} new for tracked symbols.", file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())