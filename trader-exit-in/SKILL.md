# trader-exit-in

**Exit planner for Indian markets** — sets stop-loss and target *before* entry, compatible with Nifty 50, Bank Nifty, and Gold lot sizes and tick sizes.

## Commands

```bash
python3 exit_in.py --symbol RELIANCE.NS --entry 2848 --direction LONG --setup orb_5m
python3 exit_in.py --symbol ^NSEI --entry 24500 --direction LONG --setup breakout_20d --lot-size 50
python3 exit_in.py --ticket entry_20261031_093700_RELIANCE  # From entry_in ticket
python3 exit_in.py --json
```

## Stop/Target Methods

| Method | Logic | Best For |
|--------|-------|----------|
| `orb_mid` | Stop at ORB midpoint, target at 1.5R/2R | ORB setups |
| `vwap` | Stop at VWAP, target at 2R | VWAP reclaim |
| `atr` | Stop at 1.5×ATR(14), target at 2R | Swing/day trades |
| `fixed_pct` | Stop at 1%, target at 2% (configurable) | Quick scalps |
| `support_resistance` | Stop below prior swing low, target at prior high | Price action |
| `index_points` | Nifty: stop 30 pts, target 50 pts; Bank Nifty: stop 50 pts, target 100 pts | Index futures |

## Indian Market Specifics

- **Tick sizes**: ₹0.05 (stocks <₹15), ₹0.10 (₹15-₹50), ₹0.25 (₹50-₹100), ₹0.50 (>₹100)
- **Lot sizes**: Per F&O contract (Nifty=50, Bank Nifty=15, stocks vary)
- **Circuit limits**: 10%/15%/20% for stocks; index futures have dynamic limits
- **STT/CTT**: Securities Transaction Tax on sell side (equity 0.025%, F&O 0.0125%)
- **Margin**: SPAN + Exposure for futures; premium + margin for options

## Exit Ticket Format

```json
{
  "symbol": "RELIANCE.NS",
  "name": "Reliance Industries",
  "segment": "NIFTY50",
  "direction": "LONG",
  "entry_price": 2848.25,
  "stop_price": 2835.00,
  "target_price": 2870.50,
  "stop_method": "orb_mid",
  "target_method": "1.5R",
  "risk_per_share": 13.25,
  "reward_per_share": 22.25,
  "risk_reward": "1:1.68",
  "lot_size": 250,
  "max_loss_per_lot": 3312.50,
  "est_stt": 7.12,
  "est_brokerage": 20.00,
  "ticket_id": "exit_20261031_093705_RELIANCE",
  "linked_entry_ticket": "entry_20261031_093700_RELIANCE"
}
```

## Rules

- Stop and target MUST be set before entry
- Never move stop against position (only trail in favor)
- Targets are guidelines — price action rules
- Output feeds `trader-risk-in` and `trader-broker-in`
- Paper trading default

## Safety

- Read-only — no orders
- "Most people who day trade lose money"
- Circuit limits can prevent stop execution