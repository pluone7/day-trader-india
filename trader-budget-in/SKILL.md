# trader-budget-in

**Position sizing & budget manager for Indian markets** — enforces capital allocation limits per trade, per day, per sector for Nifty 50, Bank Nifty, and Gold.

## Commands

```bash
python3 budget_in.py --capital 500000 --max-risk-pct 1.0 --symbol RELIANCE.NS --entry 2848 --stop 2835
python3 budget_in.py --ticket exit_20261031_093705_RELIANCE --capital 500000
python3 budget_in.py --json
```

## Budget Rules (Indian Context)

| Rule | Default | Description |
|------|---------|-------------|
| `max_risk_per_trade` | 1% of capital | Max loss on single trade |
| `max_risk_per_day` | 3% of capital | Daily loss limit (stop trading if hit) |
| `max_risk_per_week` | 5% of capital | Weekly loss limit |
| `max_positions` | 3 | Max concurrent positions |
| `max_sector_exposure` | 30% | Max in one sector (banking, IT, etc.) |
| `max_index_correlation` | 70% | Max correlated positions (e.g., multiple banking stocks) |
| `min_lot_size` | 1 lot | Minimum F&O lot |
| `margin_buffer` | 20% | Extra margin over SPAN+Exposure |

## Indian Market Specifics

- **Capital**: Trading capital in INR
- **Lot sizes**: Nifty=50, Bank Nifty=15, stocks vary (see LOT_SIZES)
- **Margin**: SPAN + Exposure (typically 10-25% of contract value for futures)
- **Intraday margin**: ~40-50% of normal margin (MIS/BO/CO orders)
- **STT**: 0.025% on sell side (equity), 0.0125% (F&O)
- **Stamp duty**: 0.003% (delivery), 0.002% (intraday)
- **Exchange fees**: NSE ~0.0019%, BSE ~0.001%
- **GST**: 18% on brokerage + exchange fees

## Sizing Formula

```
risk_per_share = |entry - stop|
max_loss_per_trade = capital × max_risk_per_trade_pct
max_shares = floor(max_loss_per_trade / risk_per_share)
lots = floor(max_shares / lot_size)
position_value = lots × lot_size × entry
margin_required = position_value × margin_pct × (1 + margin_buffer)
```

## Output

```json
{
  "symbol": "RELIANCE.NS",
  "capital": 500000,
  "max_risk_per_trade_pct": 1.0,
  "entry": 2848.25,
  "stop": 2835.00,
  "risk_per_share": 13.25,
  "max_loss_per_trade": 5000,
  "max_shares": 377,
  "lot_size": 250,
  "recommended_lots": 1,
  "position_value": 712062.50,
  "margin_required": 178015.63,
  "margin_pct": 25.0,
  "remaining_capital": 321984.37,
  "daily_risk_used_pct": 1.0,
  "sector": "OIL_GAS",
  "sector_exposure_pct": 14.2,
  "approved": true,
  "ticket_id": "budget_20261031_093710_RELIANCE"
}
```

## Rules

- Hard limits — no overrides without explicit user confirmation
- Tracks daily/weekly P&L across all positions
- Rejects if margin > available capital
- Output feeds `trader-risk-in` and `trader-broker-in`
- Paper trading default

## Safety

- Read-only — no orders
- "Most people who day trade lose money"
- Margin calls possible if position moves against you