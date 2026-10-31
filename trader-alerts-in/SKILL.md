# trader-alerts-in

**Position monitor for Indian markets** — rings alerts on stop hit, target hit, 15:15 flatten warning, circuit breaker, F&O ban, and news events for Nifty 50, Bank Nifty, and Gold.

## Commands

```bash
python3 alerts_in.py                    # Check all open positions
python3 alerts_in.py --symbol RELIANCE.NS  # Check specific symbol
python3 alerts_in.py --daemon           # Run continuously (poll every 30s)
python3 alerts_in.py --json
```

## Alert Types

| Alert | Trigger | Action |
|-------|---------|--------|
| `STOP_HIT` | Price ≤ stop (LONG) or ≥ stop (SHORT) | 🔴 Immediate — flatten or defend |
| `TARGET_HIT` | Price ≥ target (LONG) or ≤ target (SHORT) | 🟢 Take profit or trail |
| `FLATTEN_WARN` | 15:10 IST (5 min before auto-square-off) | ⚠️ Prepare to close MIS/CO/BO |
| `FLATTEN_NOW` | 15:15 IST (MIS auto-square-off) | 🔴 Close all intraday positions |
| `CIRCUIT_WARN` | Price within 2% of circuit limit | ⚠️ Stop may not execute |
| `FNO_BAN` | Symbol enters F&O ban (MWPL > 95%) | 🔴 Cannot add positions |
| `NEWS_ALERT` | Adverse news on position (halt, regulatory) | 🔴 Review immediately |
| `MARGIN_CALL` | Margin > 90% of capital | 🔴 Add funds or reduce |
| `VOLATILITY_SPIKE` | ATR > 2× normal | ⚠️ Wider stops needed |

## Indian Market Specifics

- **MIS auto-square-off**: 15:15 IST (broker-dependent, some 15:20)
- **CO/BO auto-square-off**: Same as MIS
- **Market close**: 15:30 IST
- **Post-market**: 15:40-16:00 (limited liquidity)
- **Circuit limits**: 10%/15%/20% stocks, 10% index futures
- **F&O ban**: MWPL > 95%, checked daily

## Output

```
🔴 ALERT: RELIANCE.NS (LONG x1 lot)
   Type: STOP_HIT
   Current: ₹2832.50 | Stop: ₹2835.00
   Unrealized P&L: -₹3,312.50
   Time: 10:45:23 IST
   Action: FLATTEN NOW or defend with new stop

🟢 ALERT: ^NSEI (LONG x2 lots)
   Type: TARGET_HIT
   Current: ₹24,550 | Target: ₹24,550
   Unrealized P&L: +₹10,000
   Time: 11:30:15 IST
   Action: Book profit or trail stop to ₹24,450

⚠️  ALERT: All MIS positions
   Type: FLATTEN_WARN
   Time: 15:10 IST
   Action: Close intraday positions before 15:15 auto-square-off
```

## State

Reads `trader/state/broker_in.json` for open positions.
Persists alert history in `trader/state/alerts_in.json`.

## Rules

- Runs on schedule (cron) or daemon mode
- Alerts are notifications — NO auto-execution
- Paper trading default
- "Most people who day trade lose money"

## Safety

- Read-only — no orders
- Respects broker rate limits