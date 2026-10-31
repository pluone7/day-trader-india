# trader-risk-in

**Risk gate for Indian markets** — final PASS/FAIL before any order. Checks budget, news, correlation, time-of-day, and user-defined rules for Nifty 50, Bank Nifty, and Gold.

## Commands

```bash
python3 risk_in.py --ticket exit_20261031_093705_RELIANCE
python3 risk_in.py --symbol RELIANCE.NS --entry 2848 --stop 2835 --target 2870 --direction LONG
python3 risk_in.py --json
```

## Risk Gates (All Must PASS)

| Gate | Check | FAIL Condition |
|------|-------|----------------|
| `budget` | `trader-budget-in` PASS for this order today | Budget REJECTED or missing |
| `news` | No material adverse news since entry plan | `halt`, `regulatory`, `earnings` (negative) tag on symbol |
| `correlation` | Not over-exposed to correlated positions | >2 positions in same sector OR >70% index correlation |
| `time_of_day` | Within allowed entry window | After 14:30 IST (no new entries) or before 09:20 |
| `volatility` | ATR within normal range | ATR > 2× 20-day avg (extreme vol) |
| `fno_ban` | Symbol not in F&O ban | Symbol in NSE F&O ban list |
| `circuit` | Not near circuit limits | Price within 2% of upper/lower circuit |
| `margin` | Sufficient margin available | Margin > 80% of capital |
| `user_rules` | Custom rules pass | Any user rule FAIL |

## F&O Ban Check

Fetches NSE F&O ban list (MWPL > 95%) — cannot initiate new positions in banned symbols.

## Circuit Limit Check

- Stocks: 10%/15%/20% based on category
- Index futures: Dynamic, typically 10%
- Checks if entry/stop/target near circuit

## Output

```json
{
  "symbol": "RELIANCE.NS",
  "direction": "LONG",
  "entry": 2848.25,
  "stop": 2835.00,
  "target": 2870.50,
  "gates": {
    "budget": {"status": "PASS", "details": "Budget approved, 1 lot"},
    "news": {"status": "PASS", "details": "No adverse news"},
    "correlation": {"status": "PASS", "details": "0 banking positions"},
    "time_of_day": {"status": "PASS", "details": "09:37 IST - within window"},
    "volatility": {"status": "PASS", "details": "ATR 1.2x normal"},
    "fno_ban": {"status": "PASS", "details": "Not in ban list"},
    "circuit": {"status": "PASS", "details": "10% circuit at 3133, 5% away"},
    "margin": {"status": "PASS", "details": "Margin 35% of capital"},
    "user_rules": {"status": "PASS", "details": "All custom rules pass"}
  },
  "overall": "PASS",
  "fingerprint": "sha256:abc123...",
  "ticket_id": "risk_20261031_093715_RELIANCE"
}
```

## Rules

- **PASS required for every order** — broker will not execute without it
- Fingerprint matches exact order params — changing price/size requires re-check
- Expires at end of trading day
- Paper trading default

## Safety

- Read-only — no orders
- "Most people who day trade lose money"
- Risk gates reduce but don't eliminate losses