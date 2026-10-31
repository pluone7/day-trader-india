# trader-scanner-in

**Chart scanner for Indian markets (Nifty 50, Bank Nifty, Gold/MCX)** — finds opening-range breakouts, flags, oversold bounces, and VWAP reclaims across the Nifty 50 universe, Bank Nifty components, and Gold futures.

## Commands

```bash
python3 scan_in.py universe          # builds trader/universe_in.txt (Nifty 50 + Bank Nifty components + Gold)
python3 scan_in.py daily             # pre-market scan of daily closes → trader/watchlist_in.json
python3 scan_in.py orb               # intraday ORB scan on 5-min bars after 09:35 IST
python3 scan_in.py orb --at 09:45    # cut clock at specific IST time
python3 scan_in.py vwap              # VWAP reclaim scan (popular in India)
python3 scan_in.py gap               # gap-up/gap-down scan at open
```

## Universe

| Segment | Source | Symbols |
|---------|--------|---------|
| Nifty 50 | NSE India CSV | 50 large-cap stocks |
| Bank Nifty | NSE India CSV | 12 banking stocks |
| Gold | MCX / Yahoo | GOLDM (MCX Gold Mini), GOLDBEES (ETF) |
| Indices | Yahoo Finance | ^NSEI (Nifty 50), ^NSEBANK (Bank Nifty) |

Data fetched from NSE India's public CSV (no API key) and Yahoo Finance (`query1`/`query2` endpoints).

## Scans

| Scan | Logic | Typical Use |
|------|-------|-------------|
| `breakout_20d` | Last close > max of prior 20 closes | Momentum continuation |
| `bull_flag` | >10% run over 10 sessions, then 5-session range <5% | Flag breakout |
| `reclaim_vwap` | Closed under VWAP, then closed above | Intraday mean reversion |
| `oversold_rsi` | RSI(14) < 30 on daily | Mean reversion bounce |
| `oversold_bounce` | Prior RSI < 30 and today closed up | Confirmed bounce |
| `orb_5m` | 5-min bar breaks opening range (09:15-09:35) high/low | Intraday breakout |
| `gap_up` | Open > prior close × 1.015 | Gap-and-go / gap-fill |
| `gap_down` | Open < prior close × 0.985 | Gap-fill / panic bounce |

## Output

`trader/watchlist_in.json` — hits sorted by `price × volume` (liquidity weight). Each hit includes:

```json
{
  "symbol": "RELIANCE.NS",
  "name": "Reliance Industries",
  "segment": "NIFTY50",
  "setup": "orb_5m",
  "price": 2847.50,
  "volume": 12500000,
  "orb_high": 2852.00,
  "orb_low": 2835.00,
  "timestamp": "2026-10-31T09:35:00+05:30"
}
```

Exit code `0` if hits found, `1` otherwise.

## Rules

- Reports "matched a rule" — never "buy/winner"
- Hits are stale once price moves; re-run before acting
- Paper trading default; no orders placed
- Respects NSE rate limits (polite 0.5s pause, batches of 20)
- IST timezone with NSE holiday calendar
- Offline mode reads cached `.json`/`.json.gz` fixtures

## Safety

- Read-only skill — no broker calls
- Data is unofficial (free endpoints); verify before trading
- "Most people who day trade lose money"