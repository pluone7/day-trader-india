#!/usr/bin/env python3
"""
trader-news-in: News monitor for Indian markets (Nifty 50, Bank Nifty, Gold)

Sources: NSE announcements, BSE filings, Moneycontrol, Economic Times, Yahoo Finance RSS
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

# ─── Configuration ───
ROOT = Path(__file__).parent.parent
TRADER_DIR = ROOT / "trader"
STATE_DIR = TRADER_DIR / "state"
STATE_DIR.mkdir(exist_ok=True)

NEWS_STATE_FILE = STATE_DIR / "news_in.json"
WATCHLIST_FILE = TRADER_DIR / "watchlist_in.json"

IST = timezone(timedelta(hours=5, minutes=30))

# Rate limiting
REQUEST_PAUSE = 1.0  # seconds between requests

# ─── Source URLs ───
NSE_ANNOUNCEMENTS_URL = "https://www.nseindia.com/api/corporate-announcements?index=equities"
BSE_FILINGS_URL = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGet/w?strCat=-1&strPrevDate=&strScrip=&strSearch=P"
MONEYCONTROL_RSS = "https://www.moneycontrol.com/rss/latestnews.xml"
ECONOMIC_TIMES_RSS = "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"
YAHOO_INDIA_RSS = "https://finance.yahoo.com/rss/topstories"

# ─── Utilities ───

def ist_now() -> datetime:
    return datetime.now(IST)

def fetch_url(url: str, headers: Optional[Dict] = None, retries: int = 2) -> Optional[str]:
    hdr = {"User-Agent": "Mozilla/5.0 (compatible; trader-news-in/1.0)"}
    if headers:
        hdr.update(headers)
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    return None

def fetch_json(url: str, headers: Optional[Dict] = None) -> Optional[Dict]:
    text = fetch_url(url, headers)
    if text:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    return None

def pause():
    time.sleep(REQUEST_PAUSE)

def load_state() -> Dict:
    if NEWS_STATE_FILE.exists():
        try:
            return json.loads(NEWS_STATE_FILE.read_text())
        except:
            pass
    return {"seen_hashes": [], "last_check": None}

def save_state(state: Dict):
    NEWS_STATE_FILE.write_text(json.dumps(state, indent=2))

def url_hash(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()[:16]

def load_watchlist() -> List[Dict]:
    if WATCHLIST_FILE.exists():
        try:
            return json.loads(WATCHLIST_FILE.read_text())
        except:
            pass
    return []

def get_tracked_tickers() -> Set[str]:
    """Get tickers from watchlist + portfolio + plan (simplified)."""
    tickers = set()
    watchlist = load_watchlist()
    for item in watchlist:
        tickers.add(item.get("symbol", ""))
    # Add major indices always
    tickers.update(["^NSEI", "^NSEBANK", "GOLDBEES.NS", "GOLDM.NS"])
    return tickers

def parse_rss(text: str) -> List[Dict]:
    """Simple RSS parser - returns list of {title, link, pub_date, description}."""
    items = []
    # Very basic XML parsing for RSS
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
                "description": desc.strip()[:200],
            })
    return items

def tag_item(title: str, description: str) -> List[str]:
    """Auto-tag news item based on keywords."""
    text = (title + " " + description).lower()
    tags = []

    tag_keywords = {
        "earnings": ["earnings", "quarterly result", "pat ", "net profit", "q1fy", "q2fy", "q3fy", "q4fy", "fy24", "fy25"],
        "analyst": ["upgrade", "downgrade", "target price", "recommendation", "initiate coverage", "buy rating", "sell rating"],
        "deal": ["acquisition", "merger", "stake sale", "joint venture", "jv ", "buyback", "open offer"],
        "halt": ["trading halt", "circuit breaker", "f&o ban", "fo ban", "suspended"],
        "regulatory": ["sebi", "rbi ", "exchange circular", "compliance", "show cause"],
        "macro": ["gdp", "inflation", "iip", "cpi", "wpi", "repo rate", "policy rate", "fiscal", "budget", "monetary policy"],
        "dividend": ["dividend", "interim dividend", "final dividend", "record date"],
        "split_bonus": ["stock split", "bonus issue", "bonus share", "split ratio"],
        "insider": ["insider trading", "promoter holding", "promoter stake", "shareholding pattern"],
        "fno_ban": ["f&o ban", "fo ban", "derivative ban", "mwid"],
        "index_rebal": ["index inclusion", "index exclusion", "rebalancing", "nifty 50", "bank nifty"],
    }

    for tag, keywords in tag_keywords.items():
        if any(kw in text for kw in keywords):
            tags.append(tag)

    return tags

def extract_tickers(text: str, known_tickers: Set[str]) -> List[str]:
    """Extract known tickers from text."""
    found = []
    text_upper = text.upper()
    for ticker in known_tickers:
        # Match ticker with word boundaries
        sym = ticker.replace(".NS", "")
        if re.search(rf"\b{re.escape(sym)}\b", text_upper):
            found.append(ticker)
    return found

def fetch_nse_announcements(tickers: Set[str], hours: int) -> List[Dict]:
    print("Fetching NSE announcements...")
    data = fetch_json(NSE_ANNOUNCEMENTS_URL, headers={"Accept": "application/json"})
    if not data:
        return []

    items = []
    cutoff = ist_now() - timedelta(hours=hours)
    for ann in data.get("data", []):
        try:
            # NSE announcement format varies; try common fields
            symbol = ann.get("symbol", "").upper() + ".NS"
            if symbol not in tickers:
                continue

            title = ann.get("subject", ann.get("headline", ""))
            link = ann.get("attachment", ann.get("pdfUrl", ann.get("url", "")))
            if not link:
                link = f"https://www.nseindia.com/companies-listing/corporate-filings-announcements"

            # Parse date
            date_str = ann.get("dissemDT", ann.get("dt", ""))
            try:
                pub_dt = datetime.strptime(date_str[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
            except:
                pub_dt = ist_now()

            if pub_dt < cutoff:
                continue

            tags = tag_item(title, "")
            items.append({
                "source": "NSE",
                "ticker": symbol,
                "title": title,
                "link": link,
                "timestamp": pub_dt.isoformat(),
                "tags": tags,
            })
        except Exception:
            continue

    pause()
    return items

def fetch_bse_filings(tickers: Set[str], hours: int) -> List[Dict]:
    print("Fetching BSE filings...")
    data = fetch_json(BSE_FILINGS_URL)
    if not data:
        return []

    items = []
    cutoff = ist_now() - timedelta(hours=hours)
    # BSE API format varies - simplified parsing
    for filing in data.get("Table", []) if isinstance(data, dict) else []:
        try:
            scrip = filing.get("Scrip_Cd", "")
            # Would need scrip->symbol mapping; simplified
            title = filing.get("News_Sub", filing.get("Headline", ""))
            link = filing.get("AttachmntFile", "")
            date_str = filing.get("News_Dt", "")
            try:
                pub_dt = datetime.strptime(date_str, "%d-%m-%Y %H:%M:%S").replace(tzinfo=IST)
            except:
                pub_dt = ist_now()

            if pub_dt < cutoff:
                continue

            tags = tag_item(title, "")
            items.append({
                "source": "BSE",
                "ticker": scrip,  # Would need mapping
                "title": title,
                "link": link,
                "timestamp": pub_dt.isoformat(),
                "tags": tags,
            })
        except Exception:
            continue

    pause()
    return items

def fetch_rss_feed(url: str, source_name: str, tickers: Set[str], hours: int) -> List[Dict]:
    print(f"Fetching {source_name} RSS...")
    text = fetch_url(url)
    if not text:
        return []

    items = parse_rss(text)
    cutoff = ist_now() - timedelta(hours=hours)
    results = []

    for item in items:
        # Parse pub date (RFC 822 format)
        pub_dt = None
        for fmt in ["%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%dT%H:%M:%S%z"]:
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

        full_text = item["title"] + " " + item["description"]
        found_tickers = extract_tickers(full_text, tickers)
        if not found_tickers:
            # Check if it's macro/index news
            text_lower = full_text.lower()
            if any(kw in text_lower for kw in ["nifty", "bank nifty", "sensex", "market", "rbi", "federal reserve", "gold", "crude", "rupee"]):
                found_tickers = ["^NSEI", "^NSEBANK"]  # Macro affects indices

        tags = tag_item(item["title"], item["description"])

        for ticker in found_tickers:
            results.append({
                "source": source_name,
                "ticker": ticker,
                "title": item["title"],
                "link": item["link"],
                "timestamp": pub_dt.isoformat(),
                "tags": tags,
            })

    pause()
    return results

def fetch_all_news(tickers: Set[str], hours: int, skip_nse: bool, skip_moneycontrol: bool) -> List[Dict]:
    all_items = []

    if not skip_nse:
        all_items.extend(fetch_nse_announcements(tickers, hours))

    all_items.extend(fetch_rss_feed(MONEYCONTROL_RSS, "Moneycontrol", tickers, hours))
    if not skip_moneycontrol:
        pass  # Already fetched above

    all_items.extend(fetch_rss_feed(ECONOMIC_TIMES_RSS, "EconomicTimes", tickers, hours))
    all_items.extend(fetch_rss_feed(YAHOO_INDIA_RSS, "YahooFinance", tickers, hours))

    # Sort by timestamp newest first
    all_items.sort(key=lambda x: x["timestamp"], reverse=True)
    return all_items

def format_human(items: List[Dict], tickers: Set[str], prior_closes: Dict[str, float]) -> str:
    if not items:
        return "No new news items."

    lines = []
    for item in items:
        ticker = item["ticker"]
        tags = " ".join(item["tags"]) if item["tags"] else ""
        ts = item["timestamp"][:19].replace("T", " ")

        # Calculate move vs prior close
        move_str = ""
        if ticker in prior_closes and prior_closes[ticker]:
            # Would need current price; placeholder
            move_str = "  —"

        tag_str = f"  {tags}" if tags else ""
        lines.append(f"[{ts}] {ticker}{move_str}{tag_str}")
        lines.append(f"  {item['title']}")
        lines.append(f"  {item['link']}")
        lines.append("")

    return "\n".join(lines)

def get_prior_closes(tickers: Set[str]) -> Dict[str, float]:
    """Fetch prior close prices for MOVING calculation."""
    # Simplified - would use Yahoo spark in real implementation
    return {}

def main():
    parser = argparse.ArgumentParser(description="Indian Market News Monitor")
    parser.add_argument("--tickers", help="Comma-separated tickers (e.g., RELIANCE.NS,ICICIBANK.NS)")
    parser.add_argument("--hours", type=int, default=24, help="Lookback hours (default 24)")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--no-nse", action="store_true", help="Skip NSE announcements")
    parser.add_argument("--no-moneycontrol", action="store_true", help="Skip Moneycontrol")
    args = parser.parse_args()

    # Determine tickers to track
    if args.tickers:
        tickers = set(t.strip().upper() for t in args.tickers.split(","))
    else:
        tickers = get_tracked_tickers()

    # Load state for dedupe
    state = load_state()
    seen_hashes = set(state.get("seen_hashes", []))

    # Fetch news
    items = fetch_all_news(tickers, args.hours, args.no_nse, args.no_moneycontrol)

    # Filter new items
    new_items = []
    new_hashes = []
    for item in items:
        h = url_hash(item["link"])
        if h not in seen_hashes:
            new_items.append(item)
            new_hashes.append(h)

    # Update state
    state["seen_hashes"] = (list(seen_hashes) + new_hashes)[-1000:]  # Keep last 1000
    state["last_check"] = ist_now().isoformat()
    save_state(state)

    # Get prior closes for MOVING flag
    prior_closes = get_prior_closes(tickers)

    # Output
    if args.json:
        print(json.dumps(new_items, indent=2))
    else:
        print(format_human(new_items, tickers, prior_closes))

    print(f"\nChecked {len(items)} items, {len(new_items)} new.", file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())