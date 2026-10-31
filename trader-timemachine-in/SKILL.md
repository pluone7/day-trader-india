# trader-timemachine-in

**Backtest & simulation engine for Indian markets** — replays 10,000+ simulated sessions + historical backtest on the exact same setup for Nifty 50, Bank Nifty, and Gold.

## Commands

```bash
python3 timemachine_in.py --symbol RELIANCE.NS --entry 2848 --stop 2835 --target 2870 --direction LONG
python3 timemachine_in.py --ticket exit_20261031_093705_RELIANCE  # From exit_in ticket
python3 timemachine_in.py --setup orb_5m --segment NIFTY50 --days 252
python3 timemachine_in.py --json
```

## Simulation Modes

| Mode | Description | Use Case |
|------|-------------|----------|
| `monte_carlo` | 10,000 random walks from entry using historical volatility | Probability distribution |
| `historical` | Walk-forward backtest on same setup over N days | Real-world performance |
| `bootstrap` | Resample historical bars with replacement | Robustness check |

## Indian Market Specifics

- **Data**: NSE historical bhavcopy (daily), Yahoo Finance (intraday)
- **Session times**: 09:15-15:30 IST
- **Costs modeled**: STT (0.025% sell side), brokerage (₹20/order), stamp duty (0.003%), exchange fees
- **Lot sizes**: Per F&O contract specifications
- **Margin**: SPAN + Exposure for futures positions
- **Corporate actions**: Adjusted for splits, bonuses, dividends
- **Index expiry**: Weekly (Nifty) / Monthly (Bank Nifty) — rollover logic

## Output

```json
{
  "symbol": "RELIANCE.NS",
  "setup": "orb_5m",
  "direction": "LONG",
  "entry": 2848.25,
  "stop": 2835.00,
  "target": 2870.50,
  "monte_carlo": {
    "sessions": 10000,
    "target_first_pct": 28.5,
    "stop_first_pct": 25.2,
    "open_at_close_pct": 46.3,
    "avg_pnl_per_lot": 1245.50,
    "win_rate": 53.1,
    "expectancy": 661.20,
    "max_drawdown_pct": 12.4,
    "percentiles": {"p10": -3312, "p50": 1125, "p90": 5500}
  },
  "historical": {
    "trades": 47,
    "wins": 26,
    "losses": 18,
    "open": 3,
    "win_rate": 59.1,
    "avg_win": 4450,
    "avg_loss": -3312,
    "total_pnl": 54200,
    "max_consecutive_losses": 4,
    "sharpe": 1.34
  },
  "bootstrap": {
    "median_pnl": 1180,
    "p5_pnl": -3312,
    "p95_pnl": 5200
  }
}
```

## Rules

- Simulation ≠ prediction — past behavior ≠ future results
- Costs included but slippage not modeled (add 0.1-0.2% manually)
- "Most people who day trade lose money"
- Paper trading default

## Safety

- Read-only — no orders
- Uses free data (Yahoo Finance, NSE bhavcopy)
- No API keys required