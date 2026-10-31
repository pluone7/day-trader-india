# Changelog

All notable changes to this project will be documented in this format.

## [1.0.0] - 2026-10-31

### Added
- **trader-scanner-in**: Chart scanner for Nifty 50, Bank Nifty, Gold
  - Universe builder from NSE CSV
  - Daily scans: breakout_20d, bull_flag, reclaim_ma20, oversold, oversold_bounce
  - Intraday ORB scans on 5-min bars (09:15-09:35)
  - VWAP reclaim scan
  - Gap up/down scan
- **trader-news-in**: News monitor for Indian markets
  - NSE announcements, BSE filings
  - Moneycontrol, Economic Times RSS
  - Auto-tagging: earnings, analyst, deal, halt, regulatory, macro, dividend, etc.
  - 30-day dedupe
- **trader-analyst-in**: Analyst ratings tracker
  - Brokerage upgrades/downgrades, target changes
  - Moneycontrol, Economic Times analyst feeds
- **trader-entry-in**: Entry trigger timer
  - 1-min/5-m bar-by-bar monitoring
  - ORB, VWAP reclaim, breakout triggers
  - Entry ticket output
- **trader-exit-in**: Stop/target planner
  - Multiple methods: ORB mid, VWAP, ATR, fixed %, support/resistance, index points
  - Indian tick sizes, lot sizes, STT/CTT estimation
- **trader-timemachine-in**: Backtest & simulation
  - 10,000 session Monte Carlo
  - Historical walk-forward backtest
  - Bootstrap resampling
  - Costs modeled (STT, brokerage, stamp duty)
- **trader-budget-in**: Position sizing & capital management
  - Per-trade, per-day, per-week limits
  - Sector exposure limits
  - Margin calculation with buffer
  - F&O lot sizes
- **trader-risk-in**: Final risk gate
  - 9 gates: budget, news, correlation, time, volatility, F&O ban, circuit, margin, user rules
  - Fingerprint matching for order params
  - PASS/FAIL output
- **trader-broker-in**: Order executor
  - Paper trading default (slippage, latency modeled)
  - Three gates: Risk PASS + User "yes" + Claude approval
  - Zerodha/Upstox/Angel One placeholders
  - Position tracking, flatten, status
- **trader-alerts-in**: Position monitor
  - Stop hit, target hit, flatten warnings (15:10/15:15)
  - Circuit warnings, F&O ban alerts
  - Daemon mode for continuous monitoring
- **trader-gold-in**: Gold-specific skill
  - MCX Gold Mini, Gold ETFs, COMEX, USD/INR
  - Gold-specific scans (ORB MCX, ORB ETF, USD/INR correlation)
  - Gold exit calculator with CTT, margin
  - Extended hours support (09:00-23:30)

### Data Sources
- NSE India CSV (constituents)
- NSE API (announcements, F&O ban)
- Yahoo Finance (spark, v8 chart)
- Moneycontrol RSS (news, analyst)
- Economic Times RSS (news, analyst)
- All free, no API keys required

### Indian Market Adaptations
- IST timezone with NSE holidays
- F&O lot sizes for 50+ symbols
- Tick sizes by price band
- Margin percentages by segment
- STT/CTT/stamp duty/GST modeling
- MIS/CO/BO/NRML order types
- Circuit limits (10%/15%/20%)
- MCX extended hours for gold

## [Unreleased]

### Planned
- Options Greeks calculator
- Options strategy builder (straddle, strangle, iron condor)
- Pair trading scanner (correlated Nifty/Bank Nifty stocks)
- Intraday VWAP bands for Nifty/Bank Nifty futures
- Open Interest analyzer
- Max Pain calculator for weekly expiry
- Sector rotation tracker
- DII/FII flow tracker
- IPO tracker for listing day trades