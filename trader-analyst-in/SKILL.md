# trader-analyst-in

**Analyst ratings & target tracker for Indian markets** — monitors brokerage upgrades/downgrades, target price changes, and initiation of coverage for Nifty 50, Bank Nifty stocks.

## Commands

```bash
python3 analyst_in.py                    # Check watchlist symbols
python3 analyst_in.py --symbol RELIANCE.NS
python3 analyst_in.py --hours 24
python3 analyst_in.py --json
```

## Sources

| Source | Coverage | Frequency |
|--------|----------|-----------|
| Moneycontrol | Analyst calls, target changes | Real-time |
| Economic Times | Brokerage reports | Real-time |
| BloombergQuint | Institutional calls | Daily |
| CNBC TV18 | TV channel calls | Intraday |
| Brokerage PDFs | Full reports (downloaded) | As published |

## Tracked Data

- **Rating**: Buy/Accumulate/Hold/Reduce/Sell
- **Target price**: New vs old target
- **Upside/downside**: % from current price
- **Brokerage**: Name (Morgan Stanley, JP Morgan, Kotak, ICICI Direct, etc.)
- **Date/time**: IST
- **Key rationale**: One-line summary

## Output

```
[10:15] RELIANCE.NS  🟢 UPGRADE
  Morgan Stanley: Equal-weight → Overweight | Target ₹3,050 → ₹3,200
  "Refining margin recovery + retail growth; 12% upside"
  https://www.moneycontrol.com/news/business/stocks/...

[09:45] ICICIBANK.NS  🔴 DOWNGRADE
  Goldman Sachs: Buy → Neutral | Target ₹1,180 → ₹1,100
  "NIM compression risk; 7% downside from current"
  https://economictimes.indiatimes.com/...

[11:30] TCS.NS  📄 INITIATION
  CLSA: Initiates at Outperform | Target ₹4,100
  "GenAI tailwinds + margin expansion; 15% upside"
```

## Tagging

- `upgrade` — Rating improved
- `downgrade` — Rating worsened
- `target_raise` — Target increased (same rating)
- `target_cut` — Target decreased (same rating)
- `initiation` — New coverage
- `resumption` — Coverage resumed

## Rules

- Analyst calls are opinions — not predictions
- Target prices often wrong; use for sentiment only
- Cluster of upgrades/downgrades > single call
- Read-only — no orders
- "Most people who day trade lose money"