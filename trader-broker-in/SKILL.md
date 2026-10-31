# trader-broker-in

**Order executor for Indian markets** — sends orders to broker ONLY after: (1) risk PASS, (2) user types "yes", (3) user clicks Allow on approval card. Paper trading default. Supports Zerodha, Upstox, Angel One, ICICI Direct, and paper mode.

## Commands

```bash
python3 broker_in.py --ticket risk_20261031_093715_RELIANCE
python3 broker_in.py --symbol RELIANCE.NS --entry 2848 --stop 2835 --target 2870 --direction LONG --lots 1
python3 broker_in.py --flatten  # Close all positions
python3 broker_in.py --status   # Show open positions
python3 broker_in.py --json
```

## Three Gates (Every Order)

1. **trader-risk-in PASS** — fingerprint must match exact order params
2. **User types "yes"** — explicit confirmation in chat for THIS order
3. **Claude approval card** — user clicks "Allow once" on tool permission

> "Two yeses from user, one PASS from rules. No yes, no order."

## Supported Brokers

| Broker | Integration | Order Types | Notes |
|--------|-------------|-------------|-------|
| **Paper** | Built-in | All | Default, no setup |
| **Zerodha** | Kite Connect API | MIS, NRML, CO, BO | Requires API key/secret |
| **Upstox** | Upstox API v2 | Intraday, Delivery | OAuth2 |
| **Angel One** | SmartAPI | Intraday, Delivery | TOTP + API key |
| **ICICI Direct** | Breeze API | Intraday, Delivery | API key + secret |

## Order Flow

```
Entry Ticket → Exit Plan → Budget → Risk PASS
                                      ↓
                              User types "yes"
                                      ↓
                              Claude approval card → Allow once
                                      ↓
                              Broker API → Order ID
                                      ↓
                              Record fill → Update state
```

## Indian Order Types

| Type | Code | Description |
|------|------|-------------|
| `MIS` | Intraday | Auto-square off 15:15, leverage ~5-10x |
| `NRML` | Normal | Overnight, full margin |
| `CO` | Cover Order | Market order with mandatory stop |
| `BO` | Bracket Order | Entry + stop + target (auto) |
| `AMO` | After Market | Next day pre-market |

## Paper Trading

Simulates fills at trigger price with:
- Slippage: 0.1% (configurable)
- Latency: 100ms (configurable)
- Partial fills: Modeled for illiquid strikes
- Rejection: Circuit limits, margin shortfall, F&O ban

## State

Persisted in `trader/state/broker_in.json`:
- Open positions with entry, stop, target, unrealized P&L
- Order history with fills, rejections, modifications
- Daily P&L, max drawdown

## Safety

- **Keys never in chat** — env vars only
- Order tools = "Needs approval" (never "Always allow")
- No options/margin/short unless explicitly configured
- Paper trading default
- "Most people who day trade lose money"