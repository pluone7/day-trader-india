# trader-news-in

**News monitor for Indian markets** — tracks breaking headlines, corporate announcements, and macro events for Nifty 50, Bank Nifty, and Gold. Sources: NSE announcements, BSE filings, Moneycontrol, Economic Times, Yahoo Finance RSS, and RBI/government releases.

## Commands

```bash
python3 news_in.py                    # Check watchlist + portfolio + plan tickers
python3 news_in.py --tickers RELIANCE.NS,ICICIBANK.NS  # Specific tickers
python3 news_in.py --hours 4          # Look back 4 hours (default 24)
python3 news_in.py --json             # JSON output for piping
python3 news_in.py --no-nse           # Skip NSE announcements
python3 news_in.py --no-moneycontrol  # Skip Moneycontrol
```

## Sources

| Source | Coverage | Method |
|--------|----------|--------|
| NSE Announcements | Corporate actions, board meetings, results | NSE API (public) |
| BSE Filings | Regulatory filings, shareholding patterns | BSE India RSS |
| Moneycontrol | Breaking news, earnings, analyst views | RSS + HTML scrape |
| Economic Times | Macro, policy, sector news | RSS |
| Yahoo Finance RSS | Global cues, ADR moves | RSS |
| RBI / Govt | Monetary policy, fiscal, regulatory | Press releases |

## Tagging

Each item is auto-tagged:
- `earnings` — Quarterly results, profit/loss
- `analyst` — Upgrades/downgrades, target changes
- `deal` — M&A, acquisitions, JVs, stake sales
- `halt` — Trading halt, circuit breaker, F&O ban
- `regulatory` — SEBI, RBI, exchange circulars
- `macro` — GDP, inflation, IIP, policy rates
- `dividend` — Dividend declaration, record date
- `split_bonus` — Stock split, bonus issue
- `insider` — Promoter/insider trading
- `fno_ban` — F&O ban entry/exit
- `index_rebal` — Index inclusion/exclusion

## MOVING Flag

Flags tickers ≥2% from prior close (Nifty/Bank Nifty components) or ≥1% for Gold.

## Output

Human-readable (default) or JSON (`--json`). Shows newest first, IST time.

```
[09:28] RELIANCE.NS  +2.3%  earnings
  Q2 PAT ₹19,878 Cr vs est ₹18,500 Cr; refining margin $12.5/bbl
  https://www.nseindia.com/api/corporate-announcements?index=equities

[09:15] ICICIBANK.NS  -1.8%  analyst
  Morgan Stanley downgrades to Equal-weight, TP ₹1,150 → ₹1,080
  https://economictimes.indiatimes.com/markets/stocks/news/...

[09:05] GOLDBEES.NS  +0.9%  macro
  US CPI cooler than expected; Fed rate cut bets rise; gold at 3-week high
```

## State

Persisted in `trader/state/news_in.json` — 30-day dedupe by URL hash.

## Rules

- Headlines are leads — open and quote the source
- Filings beat headlines; official exchange filings > media reports
- Never predict price action from news
- Read-only — no orders, no position changes
- Respects rate limits (polite pauses between sources)

## Safety

- No API keys required (all public sources)
- Data unofficial; verify on exchange website before acting
- "Most people who day trade lose money"