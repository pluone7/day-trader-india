---
name: trader-options-in
description: Options trading for Nifty 50, Bank Nifty, MCX Gold — chain fetch, strike selection by delta, Greeks, premium-based sizing
version: "1.0.0"
author: day-trader-india
tags: [india, nifty, banknifty, gold, options, fno, greeks, iv, delta, theta]
capabilities:
  - option-chain: NSE option chain fetch with IV, Greeks, OI
  - strike-selection: ATM/OTM by target delta (0.3, 0.5)
  - greeks: Delta, Gamma, Theta, Vega approximation (BSM)
  - exit-plan: Premium-based stop/target with R:R
  - position-size: Capital-based lot sizing with max risk %
  - scan: Daily ORB/IV setups for index options
---

# trader-options-in

Options skill for Indian index options (Nifty 50, Bank Nifty) and MCX Gold Mini options.

## Commands

### Scan for option setups
```bash
python -m trader-options-in.scan --json
python -m trader-options-in.scan --delta 0.5
```
Fetches live underlying, option chain, selects strikes by delta (~0.5 ATM, ~0.3 OTM), calculates Greeks, outputs premium/target/stop with R:R.

### Option chain display
```bash
python -m trader-options-in.chain --symbol ^NSEI --json
python -m trader-options-in.chain --symbol ^NSEBANK --expiry 02-Jan-2025
```
Shows full chain for given expiry with LTP, IV, Delta, OI.

### Exit calculator
```bash
python -m trader-options-in.exit --entry 185 --direction LONG --method fixed_pct --stop-pct 50 --target-pct 100 --lot-size 75
python -m trader-options-in.exit --entry 220 --direction SHORT --method premium_points --stop-points 80 --target-points 150 --lot-size 15
```
Methods:
- `fixed_pct`: Stop/target as % of entry premium (default 50%/100%)
- `greeks`: Stop at -1σ, target at +2σ (uses IV)
- `premium_points`: Absolute premium points

### Position sizing
```bash
python -m trader-options-in.size --capital 500000 --max-risk-pct 1.0 --entry 185 --stop 92 --lot-size 75
```
Calculates lots based on max risk per trade.

## Integration with Pipeline

```
scanner_in.py (universe) → options_in.py (scan) → entry_in.py (trigger on underlying)
     ↓                        ↓                         ↓
exit_in.py (underlying SL)  →  options_in.exit()      →  budget_in.size()
     ↓                                                               ↓
risk_in.py (9 gates)                                            broker_in.order()
```

**Key difference from futures:** Options use premium-based sizing, delta-neutral concepts, theta decay awareness, gamma risk near expiry.

## Data Sources

- **NSE Option Chain**: `https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY/BANKNIFTY`
- **Underlying prices**: Yahoo Finance v8 chart (1-min delayed)
- **Greeks**: Approximated via Black-Scholes-Merton (BSM) when NSE doesn't provide

## Nifty 50 / Bank Nifty Specs

| Parameter | Nifty 50 | Bank Nifty |
|-----------|----------|------------|
| Lot Size | 75 | 15 |
| Strike Interval | 50 | 100 |
| Weekly Expiry | Thursday | Wednesday |
| Tick Size | 0.05 | 0.05 |
| STT (sell side) | 0.125% premium | 0.125% premium |

## Gold Options (MCX)

| Parameter | MCX Gold Mini |
|-----------|---------------|
| Lot Size | 100 |
| Strike Interval | 100 |
| Expiry | Monthly (last Thursday) |
| Tick Size | 1.0 |
| CTT | 0.01% notional |

## Example Daily Workflow

```bash
# 09:00 - Scan for setups
python -m trader-options-in.scan --json > /tmp/options_scan.json

# 09:15-09:20 - Watch underlying ORB on Nifty/BankNifty
python -m trader-scanner-in.scan --orb-5min --json

# 09:20 - If ORB break confirmed, get option premium
python -m trader-options-in.chain --symbol ^NSEI --json

# 09:22 - Calculate exit plan
python -m trader-options-in.exit --entry 185 --direction LONG --method fixed_pct --stop-pct 50 --target-pct 100

# 09:23 - Size position
python -m trader-options-in.size --capital 500000 --max-risk-pct 1.0 --entry 185 --stop 92 --lot-size 75

# 09:24 - Risk check
python -m trader-risk-in.risk_in --symbol ^NSEI --entry 24500 --stop 24450 --target 24600 --direction LONG --capital 500000 --margin-required 150000

# 09:25 - Place order (paper)
python -m trader-broker-in.broker_in order --symbol ^NSEI --entry 24500 --stop 24450 --target 24600 --direction LONG --lots 2 --yes --allow --mode paper
```

## Greeks Interpretation for Option Buyers

| Greek | What it means | Action |
|-------|---------------|--------|
| **Delta** (0.3-0.7) | Directional sensitivity | Target 0.5 ATM for balance |
| **Gamma** (high near ATM) | Delta acceleration | Good for trending moves |
| **Theta** (negative) | Daily time decay | Cost to hold; close by 15:15 |
| **Vega** (positive) | IV sensitivity | Buy when IV low (IV rank < 30) |

## Risk Rules for Options

1. **Max risk/trade**: 1% of capital (premium × lots)
2. **Max daily risk**: 3% of capital
3. **Min DTE**: 2 days (avoid expiry week gamma blowout)
4. **Max IV rank**: 80 (avoid IV crush)
5. **Theta budget**: Daily theta cost < 20% of max risk
6. **Liquidity**: OI > 1000, spread < 5% of premium

## Files

- `options_in.py` — Main implementation
- `SKILL.md` — This file