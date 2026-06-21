# STRATEGY GUIDE — Residual Edge

**What this system is, what each strategy does, and what it tells you.**

> This guide is written for a reader who understands investing but is new to this codebase. It explains every strategy in plain English — what signals it generates, what action (if any) those signals imply, and what realistic outcomes look like. See DISCLAIMER.md before acting on anything here.

---

## What Is Residual Edge?

Residual Edge is a personal quantitative research and live-capital compounding system for NSE/BSE Indian equities. It runs six strategy modules and one research layer, all sharing a single real-time dashboard.

**What it is not:** a robo-advisor, a trade execution service, or a get-rich-quick system. It is a disciplined, model-driven framework for a single informed investor to make better decisions with a small amount of starting capital, compounded over years.

**Capital at risk:** Only Strategy B deploys real money. Every other module is paper trading, backtesting, or read-only research.

---

## System Map

| Strategy | Name | Capital | Purpose |
|---|---|---|---|
| **A** | Idiosyncratic Residual Engine | ₹0 (paper) | Market-neutral signal research |
| **B** | Saturated Capital Compounder | ₹25,000+ (live) | Long-only dividend compounding |
| **C** | JARVIS Intraday Backtester | ₹0 (research) | Intraday pattern research |
| **D** | Brahma-AI | ₹0 (read-only) | AI infrastructure stock tracker |
| **E** | Medallion-X Pairs Trading | ₹0 (paper) | Statistical arbitrage research |
| — | Daily Brief | ₹0 (advisory) | Pre-market AI research layer |

---

## Strategy A — Idiosyncratic Residual Engine

### What it does
Every NSE stock's daily return is made up of three things: how the overall market moved (Nifty 50 effect), how its sector moved, and something unique to that stock alone. Strategy A strips out the first two mathematically and trades the third — the **idiosyncratic residual**.

When a stock's residual is significantly above its historical average (+2σ), Strategy A says it is overperforming its fundamentals and will likely revert down. When it is significantly below (−2σ), it will likely revert up. It goes long the underperformers and short the overperformers, keeping the portfolio neutral to market direction (beta ≈ 0).

### What it tells you
- **Long signals:** stocks whose idiosyncratic return is unusually negative → statistically likely to revert upward
- **Short signals:** stocks whose idiosyncratic return is unusually positive → statistically likely to revert downward
- **Portfolio beta:** displayed live. Must stay within ±0.15. Above 0.15 = too long the market. Below −0.15 = too short.

### What a good result looks like
- Information Ratio (IR) > 0.5 (above 1.0 is strong)
- Beta stays within ±0.15 consistently
- Rolling 30-day Sharpe > 0.8

### Important
Strategy A is **paper trading only**. No real money is ever deployed. It exists to validate the signal before considering live capital. The dashboard shows simulated P&L — this is not real profit.

### What to watch on the dashboard
- **Beta gauge:** if it drifts outside ±0.15, the portfolio is not market-neutral
- **Outlier signals:** number of stocks currently in tradeable territory
- **Residual scatter:** each dot is a stock; outliers on the y-axis are the trading candidates

---

## Strategy B — Saturated Capital Compounder

### What it does
Strategy B is the only strategy that deploys real money. It is a long-only portfolio of 15 NSE stocks, rebalanced monthly, designed to compound capital through dividend-paying quality businesses.

It uses an Elastic-Net machine learning model to score every NSE stock on six factors:
1. Dividend yield (current income)
2. Dividend growth (rising income over time)
3. Market cap (large caps are more stable)
4. Average daily trading volume (liquidity)
5. 1-year price momentum (trend confirmation)
6. 252-day volatility (lower volatility preferred)

The model learns which combination of these factors best predicts **dividend consistency** — companies that have paid dividends in at least 4 of the last 5 years. Those are the businesses that are consistently profitable enough to return cash to shareholders.

The top 15 scoring stocks get capital allocated in proportion to their score, capped at 15% per stock.

### What it tells you
- **Monthly buy list:** the top 15 stocks after each monthly rebalance → these are what to hold
- **What to sell:** any stock that drops out of the top 15 at rebalance → sell at next rebalance
- **Position sizes:** shown as ₹ amounts and share quantities in the holdings table
- **Rebalance date:** the last trading day of each month

### Capital growth scenarios (illustrative, not guaranteed)

Starting with ₹25,000 seed, adding ₹10,000/month, assuming 12% annualised total return (dividends + capital gain, which is slightly above Nifty's historical average):

| Time | Capital Invested | Portfolio Value | Gain |
|---|---|---|---|
| 6 months | ₹85,000 | ~₹89,000 | ~+₹4,000 |
| 1 year | ₹1,45,000 | ~₹1,57,000 | ~+₹12,000 |
| 3 years | ₹3,85,000 | ~₹4,65,000 | ~+₹80,000 |
| 5 years | ₹6,25,000 | ~₹8,40,000 | ~+₹2,15,000 |

> These are **illustrative only**. Actual returns will differ. Markets can go down for extended periods. See DISCLAIMER.md.

### When to buy
- At launch, deploy ₹25,000 across the current top-15 holdings in the proportions shown in the dashboard
- Each month: add your top-up amount (₹10,000–₹20,000) and rebalance to the updated top-15 list
- Mid-month: no action required unless a holding triggers the Panic-X watchlist alert (see below)

### When to sell
- At monthly rebalance: sell any holding that has dropped out of the top-15 ranking
- If the Volatility Ceiling trigger fires (rolling 14-day vol > threshold): reduce all positions per the risk gatekeeper output
- Never sell based on short-term market noise — Strategy B is a monthly-frequency strategy

### What to watch on the dashboard
- **Holdings table:** current top-15, scores, weights, ₹ invested, current ₹ value, P&L per holding
- **Capital ledger:** total invested, current NAV, unrealised P&L, dividend income, total return %
- **Risk gatekeeper:** vol ceiling status — if red, check before placing any order
- **Daily Brief alerts:** if a holding shows `thesis_status = broken`, review before next rebalance

---

## Strategy C — JARVIS Intraday Backtester

### What it does
JARVIS (Just Another Refined Intraday System) is a research tool, not a trading tool. It runs thousands of parameter combinations of intraday entry signals (VWAP pullback, EMA crossover, Opening Range Breakout, range fade) on NSE 1-minute candle data and ranks them by out-of-sample performance.

The goal is to find intraday patterns that have a genuine, repeatable edge — not just patterns that look good in hindsight (overfitting). Walk-forward validation and a robustness gate separate real edges from lucky patterns.

### What it tells you
- **Leaderboard:** top-20 parameter configurations ranked by out-of-sample win rate
- **Best Config:** the single configuration that survived both walk-forward validation AND the robustness gate
- **"What would this have earned?"** card: translates the best config's test-window results into ₹ terms for a given hypothetical capital amount

### What it does NOT tell you
JARVIS does not tell you what to trade today. It is a research tool to understand whether a class of intraday strategy has edge in the NSE universe at all. If it finds edge, that is a starting point for human discretionary use — not an automated signal to follow.

### Key output to read
- `test_win_days_pct`: what % of trading days produced net-positive P&L in the out-of-sample test period. Above 55% is interesting; above 60% with a narrow train-test gap is meaningful.
- `train−test gap`: if train win rate is 70% but test is 48%, the model overfitted — ignore it
- `cost_drag_pct`: if costs consume >40% of gross profit, the edge is not robust to real execution
- `Robustness label`: only trust "Best Config" (green). Ignore "Unstable" (red)

### What JARVIS never does
JARVIS never places a live order. There is no "go live" button. If at some future point you want to trade a strategy JARVIS surfaced, that requires a completely separate implementation with full safety review.

---

## Strategy D — Brahma-AI (AI Infrastructure Tracker)

### What it does
Brahma-AI runs a daily automated pipeline that reads NSE/BSE corporate filings, earnings transcripts, and investor presentations using a Claude LLM extraction pipeline. It looks specifically for companies building the **physical layer** of the AI boom:
- Power generation and transmission (substations, grid transformers)
- High-density cooling (data centre thermal management)
- Industrial real estate (land, buildings for data centres)
- Electrical equipment (switchgear, cable, transformers)

It scores each company on:

`Infrastructure Score = (Order Book Growth YoY × Capex Allocation) ÷ Trailing P/E`

### What it tells you
- **The Leaderboard:** NSE/BSE stocks ranked by Infrastructure Score — the higher the score, the more verified physical AI infrastructure exposure
- **The Anti-Hype Wall:** companies that mention "AI" frequently but have zero physical capex or order book — avoid these
- **Filing evidence:** the exact sentences from corporate filings that drove each company's score
- **Alerts:** when a company's order book grows >30% in a single quarter, or a company that previously had no datacenter exposure now does

### How to act on it
Brahma-AI is **research and discovery only**. When it surfaces a stock with a high, rising Infrastructure Score and concrete evidence in filings, that is a candidate for your own due diligence — not an automatic buy. Cross-check with Strategy B's Elastic-Net score before deciding to add it to Strategy B's universe.

### What Brahma-AI never does
It never places orders. It has no access to any execution table. It is a read-only analytics pipeline.

---

## Strategy E — Medallion-X Statistical Arbitrage

### What it does
Certain pairs of NSE stocks have prices that move together over the long run because they are in the same industry and respond to the same economic forces (e.g. TATASTEEL and JINDALSTEL are both Indian steel makers). When the price spread between them diverges unusually far from its historical average, it tends to snap back.

Medallion-X identifies these **cointegrated pairs** statistically and monitors their daily spread. When the spread z-score exceeds +2, it signals: sell the overpriced stock, buy the underpriced one. When the spread reverts below 0.5, exit both sides.

### The 7 validated pairs (from QuantCru backtesting — OOS positive Sharpe)

| Pair | OOS CAGR | OOS Sharpe | Min Capital (F&O) |
|---|---|---|---|
| JINDALSTEL / TATASTEEL | +16.9% | 0.85 | ~₹15–20L |
| BANKBARODA / CANBK | +13.6% | 0.96 | ~₹10–15L |
| JINDALSTEL / SAIL | +11.1% | 0.48 | ~₹12–18L |
| IRCON / IRFC | +10.4% | 0.68 | ~₹7–10L |
| BANKINDIA / SBIN | +9.5% | 0.40 | ~₹10–15L |
| IRCON / RVNL | +8.9% | 0.31 | ~₹8–12L |
| NMDC / TATASTEEL | +7.5% | 0.19 | ~₹10–15L |

> CAGR figures are out-of-sample backtests, not live performance. See DISCLAIMER.md.

### What it tells you
- **Pair z-scores:** current spread distance from historical mean for each active pair
- **Signal:** LONG A / SHORT B (buy the cheap leg, sell the expensive leg), EXIT, or STOP
- **Paper P&L:** simulated profit/loss on the paper positions after realistic costs

### What a good result looks like
- Paper Sharpe > 0.5 on a rolling 3-month basis
- Stop-loss rate < 15% of signals (if stops are triggering frequently, cointegration may have broken)
- Half-life stable within 5–60 days (if it stretches beyond, the mean-reversion is too slow to trade)

### When to consider going live
Strategy E is **paper trading only** for a mandatory minimum of 3–6 months. Only after consistent paper performance across multiple pairs, with no safety concerns, would live capital be considered — and that decision requires an explicit review session.

### What Strategy E never does
It never calls a broker API. Live order routing is blocked at the code level, not just by convention.

---

## Daily Brief — AI Research Layer

### What it does
Every weekday at 07:00 IST (before NSE market open at 09:15), the Daily Brief pipeline runs for every stock in your active universe (Strategy B holdings + Strategy E pairs + watchlist additions). It:
1. Pulls recent price/volume context
2. Fetches latest corporate announcements
3. Searches for relevant news (last 48h)
4. Checks whether earnings are due in the next 7 days
5. Feeds all of this to Claude with your previous brief for that stock

The output is a structured research note with:
- `summary`: plain-English "what changed"
- `bull_case`: the strongest argument for owning this stock right now
- `bear_case`: the strongest argument against
- `risk_flags`: specific concerns to watch
- `thesis_status`: `intact` / `weakening` / `broken` / `new`
- `confidence`: 1–5 (how complete the data was)

### How to use it
Read the Daily Brief before market open. Focus on:
- Any holding with `thesis_status = weakening` or `broken` → review before next rebalance; do not panic-sell, but put it on watch
- Any stock with `new` status and high confidence → potential candidate to add to your watchlist for Strategy B consideration
- Earnings flagged in the next 7 days → expect higher volatility; adjust expectations

### What the Daily Brief is not
It is not a buy/sell signal. It is a morning reading to stay informed about the names you own or are watching. The final decision is always yours.

---

## L4 Intelligence Layer — Macro Scoring & Conviction Engine

### Macro Policy-X
Scores each NSE sector 0–10 based on:
- **RBI rate stance** (4 pts): Accommodative = tailwind, Hawkish = headwind
- **Union Budget capex allocation** (3 pts): sectors receiving heavy government capex benefit
- **PLI scheme activity** (2 pts): Production-Linked Incentive active for this sector
- **Trailing macro momentum** (1 pt): recent sector index performance

A sector scoring **POSITIVE (7–10)** is a tailwind for Strategy B holdings in that sector. A sector scoring **NEGATIVE (0–4)** is a headwind — Strategy B reduces its weight cap for stocks in that sector.

### Unified Conviction Engine
When multiple independent strategies agree on the same stock, confidence is higher. The Conviction Engine aggregates votes from Strategy A (residual signal), Strategy B (Elastic-Net rank), Strategy E (pairs signal), and Macro (sector label).

- **HIGH conviction (3–4 votes):** strong agreement across models → worth paying attention to
- **MEDIUM (2 votes):** cautious interest
- **LOW / NONE:** insufficient agreement → no action

The Conviction Engine **never places orders**. It is advisory only. Its output is visible on the dashboard conviction panel.

---

## Reading the Dashboard: Key Numbers Explained

| Metric | What it means | Good benchmark |
|---|---|---|
| **P&L %** | Total return on invested capital | Positive; above Nifty 10–12% p.a. is outperformance |
| **Beta** | Sensitivity to Nifty 50 moves | ±0.15 for Strategy A (market-neutral target) |
| **IR (Information Ratio)** | Risk-adjusted return vs benchmark | > 0.5 decent; > 1.0 strong |
| **Max Drawdown** | Worst peak-to-trough loss in backtest | Lower is better; > −25% is concerning |
| **Sharpe (30d rolling)** | Return per unit of recent volatility | > 0.8 is healthy |
| **Alpha vs Nifty** | Annualised excess return over passive Nifty hold | Positive = you beat the index |
| **Win Days %** | % of trading days with positive net P&L | > 55% for intraday is a reasonable bar |
| **Cost Drag %** | % of gross profit consumed by brokerage, STT, exchange charges, slippage | < 30% is acceptable; > 40% = edge is thin |
| **Z-score (Strategy E)** | How far a pair's spread is from its mean | Entry at ±2; exit at ±0.5; stop at ±3.5 |
| **Infrastructure Score (Strategy D)** | Brahma-AI's bottleneck exposure rating | Higher = more verified physical AI capex |
| **Conviction Tier** | How many strategies agree on a stock | HIGH = 3–4 votes; worth attention |

---

*See DISCLAIMER.md for the full legal disclaimer. This guide is for educational and operational reference only.*
