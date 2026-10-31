# trader-gold-in

**Gold-specific skill for Indian markets** — specialized scanner, entry, exit, and risk for Gold (MCX Gold Mini, Gold ETFs, Gold Futures). Integrates with core pipeline but adds gold-specific logic.

## Why Gold-Specific?

Gold in India trades differently:
- **MCX Gold Mini (GOLDM)**: 100g lot, ₹10/tick, 9:00-23:30 IST (extended hours)
- **MCX Gold (GOLD)**: 1kg lot, ₹1/tick, 9:00-23:30 IST
- **Gold ETFs (GOLDBEES, GOLDIETF)**: Stock exchange hours 9:15-15:30 IST
- **International gold (XAUUSD)**: 24/5, drives MCX pricing
- **Currency impact**: USD/INR major driver (gold priced in USD)
- **Import duty**: 15% customs + 3% GST = ~18% premium to international

## Commands

```bash
python3 gold_in.py scan           # Gold-specific scans (MCX + ETF)
python3 gold_in.py entry          # Gold entry triggers
python3 gold_in.py exit --entry 72000 --stop 71500 --target 73000
python3 gold_in.py risk --symbol GOLDM --entry 72000 --stop 71500
python3 gold_in.py usdinr         # Show USD/INR impact
python3 gold_in.py --json
```

## Gold Scans

| Scan | Logic | Source |
|------|-------|--------|
| `orb_mcx` | ORB on MCX 5-min bars (09:00-09:20) | MCX/Yahoo |
| `orb_etf` | ORB on ETF 5-min bars (09:15-09:35) | NSE/Yahoo |
| `usdinr_correlation` | Gold/USDINR inverse correlation break | Yahoo |
| `comex_lead` | COMEX gold move >0.5% → MCX follow | Yahoo (GC=F) |
| `inventory` | MCX warehouse stock change | MCX reports |
| `central_bank` | RBI gold buying/selling news | News feed |

## MCX vs ETF Differences

| Aspect | MCX Gold Mini | Gold ETF (GOLDBEES) |
|--------|---------------|---------------------|
| **Lot size** | 100g | 1 unit (~1g) |
| **Tick size** | ₹10 | ₹0.01 |
| **Hours** | 9:00-23:30 | 9:15-15:30 |
| **Margin** | ~5% (SPAN+Exposure) | 100% (cash) |
| **STT/CTT** | 0.01% (CTT) | 0.025% (STT) |
| **Expiry** | Monthly | None (perpetual) |
| **Rollover** | Monthly (last 3 days) | N/A |

## USD/INR Impact Calculator

```python
# Gold priced in USD/oz internationally
# MCX price ≈ (COMEX $/oz × 31.1035 × USDINR) + premium
# 1% USDINR move ≈ 1% gold move (inverse)
```

## Risk Adjustments for Gold

- **Volatility**: Gold ATR typically 1.5-2% daily (higher than equity)
- **Stop width**: Minimum ₹500-1000 for MCX Mini (5-10 ticks)
- **Position size**: Smaller lots due to higher notional
- **Correlation**: Long gold = short USDINR (hedge consideration)
- **Event risk**: FOMC, CPI, Fed speeches, geopolitical

## Output

```json
{
  "symbol": "GOLDM",
  "segment": "MCX_MINI",
  "setup": "orb_mcx",
  "direction": "LONG",
  "trigger_price": 72150,
  "suggested_stop": 71650,
  "suggested_target": 73150,
  "usdinr": 83.45,
  "comex_gold": 2650.50,
  "premium_pct": 1.2,
  "lot_size": 100,
  "tick_size": 10,
  "margin_per_lot": 36000,
  "ctt_per_lot": 7.22,
  "ticket_id": "gold_20261031_091500_GOLDM"
}
```

## Rules

- MCX extended hours — can trade post-equity close
- CTT (Commodity Transaction Tax) not STT
- Monthly expiry rollover — avoid last 3 days of contract
- "Most people who day trade lose money" — especially in commodities