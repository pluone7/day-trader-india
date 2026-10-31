# trader-entry-in

**Entry timer for Indian markets** — watches scanner hits bar-by-bar on 1-min/5-min charts, signals the exact trigger moment for Nifty 50, Bank Nifty, and Gold futures/ETFs.

## Commands

```bash
python3 entry_in.py                      # Watch all watchlist symbols
python3 entry_in.py --symbol RELIANCE.NS # Watch specific symbol
python3 entry_in.py --setup orb_5m       # Filter by setup type
python3 entry_in.py --tf 1m              # Timeframe: 1m or 5m (default 5m)
python3 entry_in.py --json               # JSON output for piping
```

## Triggers

| Setup | Long Trigger | Short Trigger |
|-------|--------------|---------------|
| `orb_5m` | 1-min bar closes > ORB high | 1-min bar closes < ORB low |
| `orb_5m_short` | — | 1-min bar closes < ORB low |
| `vwap_reclaim` | 1-min bar closes > VWAP (after being below) | 1-min bar closes < VWAP (after being above) |
| `breakout_20d` | Price > 20-day high on volume > 1.5x avg | — |
| `bull_flag` | Break of flag upper trendline on volume | — |
| `gap_up` | Pullback to VWAP/ORB low holds, then breaks prior bar high | — |
| `gap_down` | — | Pullback to VWAP/ORB high holds, then breaks prior bar low |

## Indian Market Specifics

- **Trading hours**: 09:15 - 15:30 IST (pre-open 09:00-09:15)
- **ORB window**: 09:15 - 09:35 (first 20 minutes)
- **Liquidity**: Filters for Nifty 50 / Bank Nifty components (high liquidity)
- **Lot sizes**: Nifty 50 stocks (varies), Bank Nifty stocks, Gold Mini (100g), Gold ETF (1 unit = ~1g)
- **Tick sizes**: ₹0.05 for stocks <₹15, ₹0.05/₹0.10/₹0.25 based on price

## Workflow

1. Load `trader/watchlist_in.json` from scanner
2. Stream 1-min bars from Yahoo Finance v8 (or cached)
3. For each symbol, evaluate trigger condition bar-by-bar
4. On trigger: emit **ENTRY TICKET** with symbol, setup, trigger price, suggested stop/target
5. Exit ticket format compatible with `trader-exit-in` and `trader-broker-in`

## Entry Ticket Format

```json
{
  "symbol": "RELIANCE.NS",
  "name": "Reliance Industries",
  "segment": "NIFTY50",
  "setup": "orb_5m",
  "direction": "LONG",
  "trigger_price": 2848.25,
  "trigger_time": "2026-10-31T09:37:00+05:30",
  "orb_high": 2852.00,
  "orb_low": 2835.00,
  "suggested_stop": 2835.00,
  "suggested_target": 2870.50,
  "risk_reward": "1:1.5",
  "lot_size": 250,
  "ticket_id": "entry_20261031_093700_RELIANCE"
}
```

## Rules

- Reports trigger — never "buy now"
- Trigger is stale once next bar forms; re-evaluate
- No orders placed — entry ticket feeds exit/risk/broker
- Respects market hours; stops watching at 15:15 (no new entries)
- Paper trading default

## Safety

- Read-only skill — no broker calls
- "Most people who day trade lose money"
- Stops not guaranteed (gap risk, circuit limits)