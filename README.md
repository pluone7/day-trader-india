# Day Trader India — 11+1 Claude Skills for Indian Markets

**Nifty 50 • Bank Nifty • Gold (MCX/ETF)** — Scan, news, entry, exit, simulation, risk, budget, broker, alerts, analyst, gold-specific. All free data, no API keys, MIT licensed.

```
Scanner → News/Analyst → Entry → Exit → TimeMachine → Budget → Risk → Broker → Alerts
                    ↑                                                        │
                    └────────────────────────────────────────────────────────┘
                                         (Gold-specific skill)
```

## Skills Overview

| Skill | Purpose | Key Commands |
|-------|---------|--------------|
| **trader-scanner-in** | Chart scanner (ORB, VWAP, flags, gaps) | `universe`, `daily`, `orb`, `vwap`, `gap` |
| **trader-news-in** | Breaking news, NSE/BSE filings, macro | `--tickers`, `--hours`, `--json` |
| **trader-analyst-in** | Brokerage upgrades/downgrades, targets | `--symbol`, `--hours` |
| **trader-entry-in** | Bar-by-bar entry triggers | `--symbol`, `--setup`, `--tf 1m/5m` |
| **trader-exit-in** | Stop/target before entry | `--symbol`, `--entry`, `--stop`, `--direction` |
| **trader-timemachine-in** | 10k Monte Carlo + historical backtest | `--symbol`, `--entry`, `--stop`, `--target` |
| **trader-budget-in** | Position sizing, capital limits | `--capital`, `--max-risk-pct`, `--symbol` |
| **trader-risk-in** | Final PASS/FAIL gate | `--ticket` or full params |
| **trader-broker-in** | Paper/real order execution | `order`, `flatten`, `status` |
| **trader-alerts-in** | Stop/target/flatten/circuit alerts | `--daemon`, `--symbol` |
| **trader-gold-in** | Gold-specific (MCX, ETF, USD/INR) | `scan`, `usdinr`, `exit`, `risk` |

## Quick Start

```bash
# 1. Build universe (Nifty 50 + Bank Nifty + Gold)
python3 trader-scanner-in/scan_in.py universe

# 2. Pre-market daily scan
python3 trader-scanner-in/scan_in.py daily

# 3. Check news for watchlist
python3 trader-news-in/news_in.py

# 4. Check analyst calls
python3 trader-analyst-in/analyst_in.py

# 5. Intraday: Watch for ORB entry triggers (after 09:35)
python3 trader-entry-in/entry_in.py --tf 1m

# 6. On trigger: Plan exit
python3 trader-exit-in/exit_in.py --symbol RELIANCE.NS --entry 2848 --stop 2835 --target 2870 --direction LONG

# 7. Simulate outcome
python3 trader-timemachine-in/timemachine_in.py --symbol RELIANCE.NS --entry 2848 --stop 2835 --target 2870 --direction LONG

# 8. Check budget/sizing
python3 trader-budget-in/budget_in.py --capital 500000 --symbol RELIANCE.NS --entry 2848 --stop 2835 --direction LONG

# 9. Risk gate (MUST PASS)
python3 trader-risk-in/risk_in.py --symbol RELIANCE.NS --entry 2848 --stop 2835 --target 2870 --direction LONG --capital 500000 --margin-required 178015

# 10. Place order (Paper trading - three gates)
python3 trader-broker-in/broker_in.py order --symbol RELIANCE.NS --entry 2848 --stop 2835 --target 2870 --direction LONG --lots 1 --yes --allow

# 11. Monitor alerts (run in background)
python3 trader-alerts-in/alerts_in.py --daemon &
```

## Gold-Specific Workflow

```bash
# Scan gold (MCX + ETF)
python3 trader-gold-in/gold_in.py scan

# Check USD/INR correlation
python3 trader-gold-in/gold_in.py usdinr

# Gold exit with gold-specific params
python3 trader-gold-in/gold_in.py exit --symbol GOLDM.NS --entry 72150 --direction LONG --method atr
```

## Indian Market Specifics

### Trading Hours
- **Equity/ETF**: 09:15 – 15:30 IST (Mon-Fri)
- **MCX Gold**: 09:00 – 23:30 IST (Mon-Fri)
- **Pre-open**: 09:00 – 09:15
- **MIS auto-square-off**: ~15:15 IST

### Key Symbols
| Market | Symbol | Description |
|--------|--------|-------------|
| Nifty 50 | `^NSEI` | Index (Yahoo) |
| Bank Nifty | `^NSEBANK` | Index (Yahoo) |
| Nifty Futures | `NIFTY24NOVFUT` | Monthly expiry |
| Bank Nifty Futures | `BANKNIFTY24NOVFUT` | Monthly expiry |
| MCX Gold Mini | `GOLDM.NS` | 100g lot (Yahoo proxy) |
| Gold ETF | `GOLDBEES.NS` | Nippon India ETF |
| USD/INR | `USDINR=X` | Currency pair |

### Lot Sizes (F&O)
| Symbol | Lot Size |
|--------|----------|
| Nifty 50 | 50 |
| Bank Nifty | 15 |
| RELIANCE | 250 |
| HDFCBANK | 550 |
| ICICIBANK | 700 |
| SBIN | 3000 |
| Gold Mini | 100g |
| Gold ETF | 1 unit (~1g) |

### Costs Modeled
- **STT**: 0.025% sell side (equity), 0.0125% (F&O)
- **CTT**: 0.01% (commodities)
- **Brokerage**: ₹20/order (discount broker)
- **Stamp duty**: 0.003% (delivery), 0.002% (intraday)
- **Exchange fees**: ~0.0019%
- **GST**: 18% on brokerage + fees

## Data Sources (All Free)

| Data | Source | Method |
|------|--------|--------|
| Nifty 50/Bank Nifty constituents | NSE India CSV | HTTPS |
| Daily OHLCV | Yahoo Finance (spark) | HTTPS |
| Intraday 1m/5m | Yahoo Finance (v8 chart) | HTTPS |
| NSE Announcements | NSE API | HTTPS |
| Moneycontrol News | RSS | HTTPS |
| Economic Times | RSS | HTTPS |
| F&O Ban List | NSE API | HTTPS |
| COMEX Gold | Yahoo (GC=F) | HTTPS |
| USD/INR | Yahoo (USDINR=X) | HTTPS |

## Installation

```bash
git clone https://github.com/yourusername/day-trader-india
cd day-trader-india

# No dependencies - pure Python stdlib
# Just run the scripts directly
python3 trader-scanner-in/scan_in.py universe
```

## Configuration

Edit constants at top of each script:
- `LOT_SIZES` — Update per exchange circular
- `NSE_HOLIDAYS` — Add yearly holidays
- `MARGIN_PCT` — Per broker/segment
- `REQUEST_PAUSE` — Rate limit politeness

## Safety & Disclaimers

⚠️ **NOT FINANCIAL ADVICE**

- **Paper trading default** — no real orders without explicit setup
- **Three gates for every order**: Risk PASS + User "yes" + Claude approval
- **Keys never in chat** — env vars only for real brokers
- **Stops not guaranteed** — circuit limits, gaps, illiquidity
- **Data unofficial** — free endpoints, verify on exchange
- **Most people who day trade lose money**
- **Past performance ≠ future results** — simulations are educational

## Architecture

```
.trader/
├── universe_in.txt          # Symbol universe
├── watchlist_in.json        # Scanner hits
└── state/
    ├── news_in.json         # News dedupe
    ├── budget_daily.json    # Daily risk tracking
    ├── risk_passes.json     # Risk gate fingerprints
    ├── broker_in.json       # Positions & orders
    ├── alerts_in.json       # Alert history
    └── analyst_in.json      # Analyst call dedupe
```

## Extending

1. **Add symbols** — Update `LOT_SIZES`, `SECTORS`, `MARGIN_PCT`
2. **New scans** — Add to `find_daily_setups()` or `find_orb_setups()`
3. **New brokers** — Implement in `broker_in.py` (env vars for keys)
4. **New data sources** — Add fetch functions

## License

MIT — see [LICENSE](LICENSE)

---

**Built on the pattern of [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill) by Jake Schincariol, adapted for Indian markets.**