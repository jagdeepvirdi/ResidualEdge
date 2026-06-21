# ResidualEdge Dashboard — Expert Trader Review
**Reviewed by:** Expert Trader Perspective (NSE/BSE Equities, Multi-Strategy)
**Review Date:** 2026-06-22
**Codebase commit reviewed:** effc6a4

---

## Executive Summary

The ResidualEdge dashboard is a technically sophisticated, multi-strategy monitoring system. The architecture, safety discipline, and pipeline visibility are genuinely impressive for a personal system. It correctly separates paper strategies from live capital, enforces safety at code level, and provides real-time SSE-driven updates.

However, viewed through the lens of a working trader who needs to make buy/sell decisions daily, several critical data points are missing. The system is strong on infrastructure and weak on the in-the-moment market intelligence a trader actually uses to act. Most gaps are additive (things to add) rather than breakages, which is a good sign.

The automation backbone is well-conceived but has one critical production bug: the risk gatekeeper runs against a hardcoded dummy list instead of the live Strategy B holdings. That is the single most urgent fix in the entire codebase.

---

## Section 1 — What Is Working Well

| Area | What's Good |
|------|-------------|
| Safety architecture | Strategy A/C/D are code-enforced paper/research-only with zero live order paths |
| Kill switch | Exists and is wired to halt routing |
| Volatility ceiling | Per-asset 14-day annualised vol check before any allocation |
| Half-Kelly sizing | Correctly halves Kelly for live capital (Strategy B) |
| Pipeline monitor | CI/CD-style stage chips with real-time SSE updates — operators can see what the system is doing |
| OVB Scanner | Genuine alpha edge: detects omitted-variable bias in Nifty beta estimates |
| Conviction Panel | Aggregating votes across A/B/E/Macro is smart signal synthesis |
| Research calibration | Bull/bear thesis + human rating + directional accuracy tracking is rare and valuable |
| Brahma anti-hype filter | Correctly flags companies with high AI keyword density and zero physical capex |
| Trade journal | Entry/exit reasons in the backtest is professional-grade audit trail |
| Growth projections | CAGR window sensitivity analysis is excellent for understanding return reliability |
| Macro scoring | Breaking down RBI/Budget/PLI/Momentum into a 10-point sector score is a clean framework |
| PSU concentration warning | Strategy E correctly flags correlated policy risk on 5/7 PSU pairs |
| Cointegration health | Weekly Engle-Granger re-check with automated degradation detection |

---

## Section 2 — Overview Tab / StatStrip

### What's Displayed
Total P&L, Strategy A beta gauge, Strategy B live capital, signals generated count, MOCK DATA / LIVE badge.

### Issues Found

**ISSUE-001 [HIGH]** — Realised and unrealised P&L are merged into one "Total P&L" number. A trader lives on daily P&L and locked-in (realised) P&L separately. Unrealised can vanish by 3:30 PM; realised cannot. The StatStrip must show three lines: Today's P&L | Realised P&L | Unrealised MTM.

**ISSUE-002 [HIGH]** — No benchmark comparison in the StatStrip. Every institutional trading desk shows "vs Nifty today." Without knowing that Nifty is up +1.2% while the portfolio is up +0.4%, you cannot assess whether the system is outperforming or underperforming.

**ISSUE-003 [MEDIUM]** — "Signals Generated: 42" has no context. Is 42 signals in a session a lot? Are they being acted on? Missing: action rate (signals acted on / signals generated), giving a conversion percentage.

**ISSUE-004 [MEDIUM]** — Capital deployment % is missing. Total capital vs capital currently deployed as a percentage tells the operator how much dry powder exists at a glance.

**ISSUE-005 [LOW]** — No real-time Nifty 50 level and day change%. Every screen on a trading floor shows the index level. Without it, the dashboard is context-blind to market direction.

### Action Items for IT Team
- Split StatStrip into four cards: Today's P&L (₹ and %) | Realised P&L cumulative | Unrealised MTM | Nifty 50 live level + day change%
- Add deployment ratio: `total_invested / (total_invested + idle_cash)` as a percentage bar
- Add signal conversion rate: `signals_acted / signals_generated`

---

## Section 3 — Strategy A Panel (Market-Neutral Residual Engine)

### What's Displayed
Scatter z-score distribution, pairs table (Long/Short, z, beta, P&L), beta gauge, OVB flags table.

### Issues Found

**ISSUE-006 [HIGH]** — No spread chart per pair. The pairs table shows a current z-score but not the z-score history. If HDFCBANK/ICICIBANK has z=+2.41 today, was it +3.2 last week (mean reverting, good) or +1.8 last week (diverging, dangerous)? Strategy E has beautiful spread charts — Strategy A needs the same.

**ISSUE-007 [HIGH]** — No stop-loss z threshold displayed. If a pair was entered at z=2.0 but is now z=3.1 and still open, it needs a stop flag. What is the maximum z allowed before forced exit? Not shown anywhere on the panel.

**ISSUE-008 [HIGH]** — Correlation matrix missing. HDFCBANK/ICICIBANK and AXISBANK/KOTAKBANK share the banking sector. When bank sentiments shift on RBI news, both pairs move together — the portfolio is not as diversified as the beta gauge suggests. A 6×6 pair correlation heatmap is needed.

**ISSUE-009 [MEDIUM]** — Beta contribution per pair is missing. The portfolio beta gauge shows -0.07 but does not break down which pair is contributing how much to net beta. A trader managing to a ±0.15 target needs to know which pair is drifting the book most.

**ISSUE-010 [MEDIUM]** — No holding period display. Pairs that have been open for 45+ days with z still not reverting are "stuck trades." No timestamp or holding period is shown in the pairs table.

**ISSUE-011 [MEDIUM]** — No ADTV (Average Daily Traded Volume) liquidity check. If a pair has z=2.8 but one leg trades only ₹2 Cr/day, the position cannot be exited without moving the market. ADTV vs position notional ratio is missing.

**ISSUE-012 [LOW]** — Gross leverage shown only in the Kill Switch (hardcoded 1.92x), not on the Strategy A panel itself. It should be dynamic and visible on the strategy's own panel.

### Action Items for IT Team
- Add z-score sparkline (30-day history) to each row in the pairs table — pull from database
- Add stop z-level column showing the forced-exit z threshold for each pair
- Add 6×6 pair-leg correlation matrix below the pairs table (computed from last 63 days of adjusted returns)
- Add per-pair beta contribution column: `pair_beta = long_leg_beta - short_leg_beta`
- Add holding period column in the pairs table (days since entry)
- Add ADTV liquidity check flag when position notional exceeds 10% of ADTV

---

## Section 4 — Strategy B Panel (Long-Only Compounder, Live Capital)

### What's Displayed
Holdings table with EN score, weight, P&L, invested, current value, Kelly fraction; capital ledger; dividend tracker; hypothetical allocation; Panic-X alerts; CSV import/export.

### Issues Found

**ISSUE-013 [HIGH]** — No sector allocation breakdown. The portfolio holds HDFCBANK (banking), ICICIBANK (banking), AXISBANK (banking), KOTAKBANK — potentially >30% banking concentration. There is no pie chart or sector breakdown showing what percentage of capital is in each sector. This is a fundamental portfolio risk view.

**ISSUE-014 [HIGH]** — Dividend yield per holding is completely absent. This is a dividend safety and cash-flow strategy. The table shows P&L and EN score but NOT the dividend yield (%), dividend growth rate (3-year CAGR), or payout ratio. The main investment thesis metric is invisible.

**ISSUE-015 [HIGH]** — No next rebalance date or expected changes. The strategy rebalances monthly. When is the next rebalance? Which stocks are expected to enter or exit based on current scores? Without this, the user cannot prepare capital or plan tax implications.

**ISSUE-016 [HIGH]** — Kelly fraction is identical for all 15 holdings (0.1250). This is because Kelly is computed globally from config-level win_rate/avg_win/avg_loss. In reality, RELIANCE and NESTLEIND have very different win rates, volatility profiles, and average gains. Per-stock Kelly should be derived from each stock's actual backtest results.

**ISSUE-017 [MEDIUM]** — No LTCG / STCG tax indicator. For Indian investors, stocks held under 12 months face Short Term Capital Gains tax at 15%; over 12 months is LTCG at 10% above ₹1L. Knowing this before selling is critical for tax efficiency. A simple "STCG" / "LTCG" tag next to each holding based on purchase date would add real value.

**ISSUE-018 [MEDIUM]** — No 52-week high/low context. INFY is showing -₹34,200 unrealised loss. Is it near a 52-week low (potential mean reversion opportunity) or has it structurally broken down? Without 52W high/low, the loss has no frame of reference.

**ISSUE-019 [MEDIUM]** — Panic-X threshold is hardcoded at 8% drop + 3× volume. NESTLEIND (a defensive FMCG stock) and BAJFINANCE (a high-beta NBFC) should not have the same panic threshold. Configurable per-stock thresholds or at least a category-based threshold (defensive/cyclical/financial) is needed.

**ISSUE-020 [MEDIUM]** — No exit signal visibility. The Elastic-Net score falls for a stock, but at what score does the strategy generate a SELL signal? What is the exit threshold? Is INFY (score 0.82, down heavily) approaching sell territory or not? The panel is silent on this.

**ISSUE-021 [LOW]** — Purchase date not shown in the main holdings table. It's stored in the database (avg_buy_price is shown, buy_date is in the CSV import) but not displayed. Entry date matters for tax purposes and for understanding how long a losing position has been held.

### Action Items for IT Team
- Add sector allocation donut/bar chart above the holdings table — group holdings by GICS sector, show % of capital per sector
- Add three columns to holdings table: `div_yield_ttm`, `div_growth_3y`, `payout_ratio` (fetch from fundamentals table already in DB)
- Add "Next Rebalance" chip with date + "Expected Changes: IN [list] / OUT [list]" computed from latest EN scores
- Fix Kelly calculation to be per-stock using per-stock backtest win rate and avg trade size from `backtest/analytics.py`
- Add LTCG/STCG badge per holding: compare `buy_date` to today, label accordingly
- Add 52W High / 52W Low columns (or at minimum show where current price sits within the 52W range as a small progress bar)
- Make Panic-X threshold configurable in the UI (slider or input per stock category)
- Add EN score sell threshold indicator — show the floor score below which a stock exits the portfolio

---

## Section 5 — Strategy C Panel (JARVIS — Intraday Backtest)

### What's Displayed
Pipeline stage chips, "Trigger Backtest Sweep" button, top-20 leaderboard (train/test win rate, gap, net P&L), best config detail card (params, MC band, null benchmark, parameter correlations), download links.

### Issues Found

**ISSUE-022 [HIGH]** — No time-of-day analysis. Intraday strategies perform radically differently: 9:15–10:00 (opening auction volatility), 10:00–11:30 (trend continuation), 11:30–14:00 (lunch-hour drift), 14:30–15:30 (closing momentum). The dashboard aggregates all trades but never shows WHEN the winning trades occurred. An ORB breakout at 9:22 vs 10:45 is a completely different trade.

**ISSUE-023 [HIGH]** — No monthly win rate breakdown. If the best config (say ORB breakout) only worked in February and March 2025 when Nifty was in a strong uptrend, the strategy is regime-dependent, not robust. A monthly win rate heatmap would immediately reveal this.

**ISSUE-024 [HIGH]** — Net P&L denominator undefined. The leaderboard shows ₹ P&L but there's no stated position size. Is this per ₹1L deployed, per ₹10L deployed, per lot size? Without the capital assumed, the P&L number is unactionable.

**ISSUE-025 [MEDIUM]** — No per-stock breakdown in results. The leaderboard aggregates win rates across all stocks in the watchlist. But one stock (say RELIANCE) might be winning 70% of the time while all others lose. Aggregation hides this concentration. A stock-level win rate heatmap is needed.

**ISSUE-026 [MEDIUM]** — No slippage sensitivity analysis. If slippage doubles from the modelled assumption (illiquid day, news event), does the strategy still show a positive edge? Show a table: "If slippage = 2×, best config win rate drops from 58% to ___".

**ISSUE-027 [MEDIUM]** — Daily net P&L heatmap is missing. This is explicitly listed as a required feature in CLAUDE.md (`daily net PnL heatmap`) but is not implemented in the panel.

**ISSUE-028 [MEDIUM]** — Entry signal labels are inconsistent between backend and frontend. The `buildStory()` function in `StrategyCPanel.tsx` maps both `'VWAP'` and `'VWAP_PULLBACK'` to "VWAP pullback", and `'EMA'` and `'EMA_CROSSOVER'` to "EMA crossover". This means the backend is emitting two different strings for the same concept. Standardise the entry signal enum in the backend.

**ISSUE-029 [LOW]** — Download links (`/strategy_c/download/report` and `/strategy_c/download/raw`) are present but depend on backend routes that may not exist. Should validate that these endpoints are implemented and return valid files.

### Action Items for IT Team
- Add time-of-day analysis tab: hourly win rate bar chart (9-10, 10-11, 11-12, 12-13, 13-14, 14-15, 15-16) for the best config
- Add monthly win rate heatmap (months on X axis, win rate colour coded green/red) — detect regime dependency
- Add capital assumption field to the sweep: user inputs "₹ deployed per trade" and P&L is shown normalised to that
- Add per-stock win rate breakdown in a collapsible section below the leaderboard
- Add slippage sensitivity table: show how win rate changes at 0.5×, 1×, 1.5×, 2× the modelled slippage
- Implement daily P&L heatmap (calendar view, coloured green/red) from trade-level backtest output
- Standardise entry signal enum in `backend/strategy_c/backtest_engine.py` — pick one canonical label per signal type

---

## Section 6 — Strategy D Panel (Brahma-AI Infrastructure Tracker)

### What's Displayed
Pipeline stages, 4-KPI strip, Brahma leaderboard with sortable columns, score methodology accordion, Anti-Hype Wall, Bottleneck Map (capacity by category), company details card, hypothetical allocation.

### Issues Found

**ISSUE-030 [HIGH]** — Only 5 stocks are in the leaderboard, all hardcoded mock data. The backend scraper (`strategy_d/scraper.py`, `strategy_d/extractor.py`) exists and a `brahma_extractions` database table exists, but the pipeline is either not producing data or not flowing to the UI. The backend `MOCK_BRAHMA_STOCKS` fallback needs to be the exception, not the normal state. The real Brahma AI pipeline should cover 50-100 NSE/BSE companies.

**ISSUE-031 [HIGH]** — No price performance vs Infrastructure Score validation. The score is a calculation, but does a rising score predict price appreciation? Without a chart showing "stocks that scored >70 three months ago vs those that scored <40 — what was the subsequent 3-month price return?" the leaderboard is unvalidated. Any ranking system must show it's been predictive of something.

**ISSUE-032 [HIGH]** — Announced vs commissioned capacity not tracked. TATAPOWER "1200 MW announced" sounds impressive. But how many MW have been delivered and are operational today? Announced capacity is marketing; commissioned capacity is what generates revenue. The data model has `capacity_mw_announced` but no `capacity_mw_commissioned`. For a power infrastructure investor, this distinction is fundamental.

**ISSUE-033 [MEDIUM]** — No QoQ score sparkline. The `score_delta_qoq` field exists in the frontend type but the UI shows only a single score number. BHEL is -1.2 (declining) and SUZLON is -5.4 (sharply declining). A 4-quarter score trend sparkline next to each row would show trajectory — a rising score is more interesting than a high but declining one.

**ISSUE-034 [MEDIUM]** — Sector P/E context missing. ABB at P/E 75.2x is shown as a number, but without knowing the Engineering sector P/E average (~40x), the user cannot assess whether ABB is 90% overvalued or if 75x is normal for its peer group. Add sector average P/E alongside each stock's P/E.

**ISSUE-035 [MEDIUM]** — Telegram/webhook alert status is not implemented. CLAUDE.md specifies "Telegram/webhook alert status" as a required Strategy D feature. No alert channel is configured or shown in the UI.

**ISSUE-036 [LOW]** — Revenue seasonality context missing. Government infrastructure contracts cluster in Q4 (Jan-Mar, end of fiscal year). BHEL's ₹9,500 Cr order book — is it Q4-heavy or distributed? Without quarterly breakdown, order book comparisons across periods are misleading.

### Action Items for IT Team
- Fix the Brahma pipeline to actually produce and store extraction results to the database, expanding coverage to 50-100 stocks — the backend code exists but isn't producing output
- Add `capacity_mw_commissioned` field to the data model and extraction prompt; display Announced vs Commissioned side by side in the detail card
- Add 4-quarter score trend sparkline per row using historical score data (requires storing score history, not just latest)
- Add sector average P/E as a reference column in the leaderboard table
- Implement Telegram bot integration: when Infrastructure Score crosses a threshold or hype flag triggers, send a Telegram message
- Add price-vs-score validation chart: for each stock, plot 3-month forward return vs Infrastructure Score at the time of scoring

---

## Section 7 — Strategy E Panel (Medallion-X Cointegration)

### What's Displayed
PSU concentration warning, FM Gate badge, spread z-score charts with FM overlays, active pairs table (z-score, signal, half-life, OOS Sharpe, cointegration health), open paper positions.

### Issues Found

**ISSUE-037 [HIGH]** — Hardcoded `PAIR_METADATA` in the frontend. `StrategyEPanel.tsx:7-15` contains static half-life and OOS Sharpe values for each pair (e.g., `IRCON_IRFC: { halfLife: 22, oosSharpe: 0.61 }`). If the backend recalibrates pair parameters after new data, the frontend never updates. These values MUST come from the backend signal engine, not be baked into the React component.

**ISSUE-038 [HIGH]** — No entry/exit z-score bands on spread charts. The spread charts show the z-score history but have no horizontal reference lines showing where LONG_A/SHORT_A triggers (e.g., |z| > 2.0) and where EXIT triggers (e.g., |z| < 0.5). A spread chart without entry/exit bands is like a price chart without a moving average — you can see the line but cannot read the signals.

**ISSUE-039 [HIGH]** — No closed position history. The panel shows "Open Paper Positions" but zero information about completed trades. Did the BANKBARODA/CANBK pair close profitably? What was the win rate across all completed pairs? Average holding period? Without this, the strategy has no track record visible.

**ISSUE-040 [MEDIUM]** — No position sizing shown. The paper P&L column shows a ₹ amount but there is no notional position size stated. Is this ₹10,000 or ₹1,00,000 per pair leg? The capital allocation methodology for paper trading is invisible.

**ISSUE-041 [MEDIUM]** — No Maximum Adverse Excursion (MAE). For each open paper position, the worst unrealised loss seen since entry is more important than the current P&L. An open position at -₹5,000 today that was -₹50,000 three days ago has a very different risk profile than one that has steadily declined to -₹5,000.

**ISSUE-042 [MEDIUM]** — FM Gate is a manual step. When the FM gate has not been run, the UI says "Run backend/strategy_e/fm_backtest_gate.py." This is a command-line step, not triggered from the dashboard. The FM gate check should run automatically via the scheduler (e.g., on Sunday night alongside cointegration health check).

**ISSUE-043 [LOW]** — "no active signals loaded" and "no active paper positions" with active PSU warning and hardcoded metadata is confusing. When the backend is offline, it looks like the strategy is partially running. Add a single clear "Backend Offline" state banner instead of showing half-populated UI.

### Action Items for IT Team
- Move `PAIR_METADATA` (half-life, OOS Sharpe) from `StrategyEPanel.tsx:7-15` to the backend signal engine; serve it via the `/api/strategy_e/latest` endpoint
- Add horizontal entry/exit threshold lines to SpreadChart component (pass `entry_z_threshold` and `exit_z_threshold` as props)
- Add closed position history table: pull from `strategy_e_paper_positions` where `status = 'CLOSED'`; show P&L, holding period, entry/exit z
- Add notional position size to paper positions table and to the strategy description (what capital assumption per pair leg?)
- Add MAE column to open positions table (track worst unrealised P&L since entry in the backend)
- Add `job_fm_gate_check` to the scheduler (weekly, same time as cointegration health check)
- Add unified "Backend Offline" banner state when SSE is disconnected rather than showing partial data

---

## Section 8 — Backtest Panel

### What's Displayed
NAV chart (A vs B vs Nifty), stats grid (IR, Max DD, DD Duration, Sharpe 30d, Alpha vs Nifty), Growth Projection Card with CAGR windows, trade journal with sortable filters.

### Issues Found

**ISSUE-044 [HIGH]** — Static-allocation backtest only. The disclaimer acknowledges it: "today's Nifty 500 weights applied backward." This is not how the strategy would have actually performed. A stock like RELIANCE with today's 9.8% weight might have had only a 3% weight in 2019. The backtest overstates the historical performance of the current winners (look-ahead bias). A proper walk-forward backtest is needed for reliable performance claims before allocating real capital.

**ISSUE-045 [HIGH]** — Forward projections risk being mistaken for forecasts. The Growth Projection card shows "₹25,000 → ₹7 lakh in 10 years." This assumes CAGR continues unchanged. The disclaimer ("Not a forecast") is in 10px italic font at the bottom. Given that Strategy B is live capital, a prominently sized warning box (not italic footnote) should surround the forward projection section.

**ISSUE-046 [MEDIUM]** — No rolling Sharpe chart over the backtest period. The `sharpe_30d` stat is a single number representing the most recent 30 days. A chart showing rolling 30-day Sharpe over the full backtest period would reveal: Was the strategy consistent, or did it have long dead spells? A strategy with Sharpe 0.91 now but -0.3 during 2022 market downturn is very different from one that maintained 0.6+ throughout.

**ISSUE-047 [MEDIUM]** — No drawdown chart (underwater equity curve). The NAV chart shows absolute level, but a separate chart showing drawdown from peak (always ≤ 0) is the most important risk chart for a long-only strategy. The max drawdown stat of -18.7% for Strategy B is shown as a number; seeing it visually as a sustained trough makes it visceral.

**ISSUE-048 [MEDIUM]** — Trade journal "one record per holding" issue. The footnote says "One record per holding — backtest uses today's weights applied backward through history." This means the trade journal doesn't represent actual historical trades at all. If a stock was only held from 2023, the journal shows it "bought in 2019" at a price that reflects applying today's weight backward. This is misleading. Either fix the backtest to be walk-forward, or remove the trade journal and replace it with a disclaimer.

**ISSUE-049 [LOW]** — No alpha attribution: which sectors drove alpha over which periods? Breaking down performance by sector would show when and where the strategy had genuine edge vs index returns.

### Action Items for IT Team
- Add a persistent, prominent warning box (not italic footnote) around the Growth Projection Card: "Projections use historical CAGR from a static-allocation simulation. Past backtested performance is not indicative of future results."
- Add rolling 30-day Sharpe line chart over the backtest period (compute at each NAV point: rolling 30-day Sharpe from NAV returns)
- Add underwater equity curve chart (drawdown from peak) as a separate panel below the NAV chart
- Mark the trade journal clearly as "Simulated Records (Not Real Historical Trades)" or replace with a proper walk-forward trade log
- Plan walk-forward backtest infrastructure: for each monthly rebalance, compute what the EN-score ranking was using only data available at that point in time

---

## Section 9 — Risk Gatekeeper

### What's Displayed
Volatility ceiling table (14d vol vs threshold, Kelly sizing, breach status), Kill Switch (gross exposure, open orders count, arm/disarm button).

### CRITICAL PRODUCTION BUG

**ISSUE-050 [CRITICAL]** — Risk Gatekeeper runs against a dummy list, NOT actual holdings. `backend/scheduler.py:263`:
```python
symbols = config.NIFTY_500_UNIVERSE[:30]
```
The comment reads: "Phase 4 will query actual B holdings; for now use top of Nifty 500 universe." This means the gatekeeper is checking random top-30 Nifty 500 companies, NOT the actual Strategy B live holdings. Live capital in NESTLEIND, MARUTI, TITAN etc. is NOT being gatekeeper-checked before orders are routed. This is the most critical bug in the system.

### Other Issues

**ISSUE-051 [HIGH]** — Kill Switch has no confirmation step. Clicking "Arm kill switch" immediately changes system status to "Halted." A single-click production halt is dangerous — a misclick during a fast market day could flatten both strategies. Implement a two-step confirmation (modal dialog with "Type HALT to confirm" or 3-second countdown).

**ISSUE-052 [HIGH]** — No Value at Risk (VaR) display. No institutional risk page is complete without 1-day 95% VaR. Use historical simulation: take the last 252 days of portfolio returns and read the 5th percentile. Even a simple parametric VaR (portfolio vol × 1.645 × portfolio value) is better than nothing.

**ISSUE-053 [HIGH]** — Per-stock Kelly is identical across all assets (all showing 0.1250). As discussed in Section 4, global Kelly parameters produce identical fractions. A stock like BAJFINANCE (high beta, higher expected swing) warrants different sizing than NESTLEIND (defensive, lower expected swing).

**ISSUE-054 [MEDIUM]** — No auto-halt trigger on intraday loss. The kill switch is manual-only. A trader's first protection against runaway losses is an automatic circuit breaker: if intraday portfolio P&L drops by -3% (or any user-configured threshold), the system should auto-arm the kill switch and alert via Telegram. Currently there is no such circuit breaker.

**ISSUE-055 [MEDIUM]** — No concentration risk check. The gatekeeper checks individual stock volatility but not portfolio-level sector concentration. Having 30% in banking and all banking stocks simultaneously high-vol (banking crisis scenario) is a correlated risk not caught by per-asset checks.

**ISSUE-056 [MEDIUM]** — Vol trend missing: only shows today's vol. Was ADANIENT always at 4.8%? Or did it just spike after a news event? A 30-day vol trend sparkline per asset in the table would distinguish structural high-vol (should stay blocked) from a one-day spike (may unblock soon).

**ISSUE-057 [LOW]** — Gross exposure hardcoded at "1.92x" in the Kill Switch component (`RiskGatekeeper.tsx:72`). This is a static value that does not update. It should be derived from actual Strategy A long/short notional divided by portfolio net asset value.

### Action Items for IT Team
- **IMMEDIATE**: Fix `backend/scheduler.py:263` — replace `config.NIFTY_500_UNIVERSE[:30]` with a query to the `strategy_b_holdings` table to get actual live holdings for gatekeeper check
- Add confirmation dialog to Kill Switch: require the user to type "HALT" in a text input before the kill is armed
- Compute and display 1-day 95% VaR: use last 252 days of daily portfolio return to find the 5th percentile; display as "₹X worst day loss at 95% confidence"
- Add auto-halt trigger: configurable intraday P&L threshold (e.g., -3%) that auto-arms the kill switch and pushes a Telegram alert
- Add sector concentration check to gatekeeper: flag if any sector exceeds 30% of portfolio capital
- Add 30-day vol trend sparkline per row in the volatility table (mini SVG, 30 data points, stored in gatekeeper history)
- Fix gross exposure display to be computed dynamically from actual Strategy A notional / portfolio value

---

## Section 10 — Macro Panel

### What's Displayed
Sector scorecard table with RBI, Budget, PLI, Momentum component scores and overall regime label (POSITIVE/NEUTRAL/NEGATIVE). Staleness warning when config is old.

### Issues Found

**ISSUE-058 [HIGH]** — No FII/DII flow data. Foreign and Domestic Institutional Investor flows are among the most critical macro inputs for NSE. Sustained FII selling (₹5,000+ Cr/day over multiple sessions) overrides all sector scores. The macro panel looks at policy fundamentals but ignores the actual capital flow that drives short-to-medium term prices.

**ISSUE-059 [HIGH]** — Macro scores are manually configured from `macro_policy.json`. The staleness warning helps, but the data update process requires a human to read RBI press releases, understand the stance change, and update a JSON file. True macro signal automation would parse RBI MPC minutes (available as PDFs) or at minimum monitor `rbidocs.rbi.org.in` for new publications.

**ISSUE-060 [MEDIUM]** — No USD/INR rate display. USD/INR is critical for IT sector stocks (TCS and INFY earn in USD, report in INR). A 5% INR depreciation materially boosts IT earnings and vice versa. Missing from macro context.

**ISSUE-061 [MEDIUM]** — No commodity price context. Crude oil prices affect RELIANCE (refining margins), BPCL, Asian Paints (crude derivatives). Steel prices affect TATASTEEL, JSW Steel. LME copper affects ABB, Siemens. These commodity macro signals are absent.

**ISSUE-062 [MEDIUM]** — Mechanism linking macro scores to strategy execution is invisible. The description says "Sector regime tilts Strategy B weight caps." But the UI never shows: "Banking is POSITIVE → max weight cap is 20%" vs "IT is NEUTRAL → max weight cap is 12%." The cause-effect connection is hidden in backend code and never surfaced to the dashboard.

**ISSUE-063 [LOW]** — RBI repo rate (the actual level) is not shown. The panel scores "RBI Stance" as 4 points or 2 points but never states what the current repo rate is. A trader needs to know the actual rate, not just the policy direction score.

### Action Items for IT Team
- Add FII/DII net flow data: NSDL publishes daily FII/DII activity. Fetch via NSE India's data endpoints and display rolling 5-day net flow
- Add USD/INR rate display (can be fetched via free APIs or Yahoo Finance)
- Add crude oil (Brent) and LME metals spot prices as a commodity strip in the Macro Panel
- Show the current RBI repo rate as a displayed number alongside the 4-point stance score
- Add a visual table showing "how macro score maps to weight cap per strategy" — expose the configuration from `macro_policy.json` into the UI

---

## Section 11 — Research Panel (AI Daily Briefs)

### What's Displayed
Advisory banner, universe table with thesis status/confidence/date, detail card (summary, bull/bear cases, risk flags, sources, human rating), thesis evolution history, calibration scorecard.

### Issues Found

**ISSUE-064 [HIGH]** — No connection between breaking brief and live holding. If the research brief for INFY changes from "thesis: intact" to "thesis: broken" and INFY is held in Strategy B with -₹34,200 unrealised loss, there should be an immediate alert banner in Strategy B showing: "⚠ Research Brief: INFY thesis BROKEN (generated today) — current P&L: -₹34,200." This cross-panel link is absent.

**ISSUE-065 [HIGH]** — Calibration checks 5-day price change only. The system evaluates if "weakening/broken" warnings preceded a 5-day price decline. But investment thesis deterioration typically takes 30–90 days to reflect in price. A thesis can "weaken" for 3 months before the stock reacts. Add 30-day and 90-day lookback periods to the calibration accuracy check.

**ISSUE-066 [MEDIUM]** — No price chart alongside research brief. When reviewing a brief for RELIANCE, the context is the price action. What has the stock done in the last 3 months? Is it in a downtrend (brief concerns are amplified) or has it held up well (thesis may be more resilient)? Add a 90-day mini price chart to the detail card.

**ISSUE-067 [MEDIUM]** — Sources are shown as labels but not as clickable links. "NSE disclosure", "BSE announcement" are shown as tags. A researcher should be able to click these and open the source document (PDF or webpage) to verify the AI's claims. Linking to the actual source documents makes the brief auditable.

**ISSUE-068 [MEDIUM]** — Briefs generated for all universe symbols, not prioritised by portfolio relevance. If there are 100 stocks in the research universe and only 15 are in Strategy B, generating equal-priority briefs for all 100 dilutes the signal. Add a "HELD" or "WATCHED" tag to briefs for stocks in the live portfolio.

**ISSUE-069 [MEDIUM]** — Brief category missing. An "EARNINGS UPDATE" brief needs different urgency than a "SECTOR TREND" brief. Add a category field to each brief: `EARNINGS | REGULATORY | MANAGEMENT_CHANGE | TECHNICAL | MACRO_IMPACT | SECTOR_UPDATE`.

**ISSUE-070 [LOW]** — Human rating buttons are not accessible to keyboard-only navigation. Minor UX issue but worth fixing for accessibility.

### Action Items for IT Team
- Add cross-panel alert: when any Strategy B holding has a thesis status change to "weakening" or "broken," display a persistent alert chip in the Strategy B panel header with current P&L context
- Extend calibration accuracy check to 30-day and 90-day price change alongside 5-day (add two new columns to calibration result table)
- Add 90-day price sparkline to the research detail card (fetch from `adjusted_prices` table already in DB)
- Store source document URLs in the `sources_used` array; render as clickable links in the UI
- Add "HELD" / "WATCHED" visual badge to symbols table rows for stocks currently in Strategy B holdings
- Add `brief_category` enum field to the research brief schema and display it as a colour-coded chip

---

## Section 12 — Portfolio Tab

### What's Displayed
Combined view with StatStrip, PnL Attribution, Holdings (from Strategy B), log stream, and per-strategy context.

### Issues Found

**ISSUE-071 [HIGH]** — No XIRR calculation. Strategy B makes monthly top-ups (₹10,000–₹20,000 per the CLAUDE.md). CAGR treats all capital as invested from day one, which understates return quality when capital is added gradually over time. XIRR (Extended Internal Rate of Return) is the correct metric for SIP-style investing. This is the single most important performance metric missing for Strategy B.

**ISSUE-072 [HIGH]** — No historical portfolio value chart (real, not simulated). The Backtest Panel shows a simulated NAV curve. What is completely missing is a chart showing the ACTUAL portfolio value from the day Strategy B was started (with real invested capital and real market prices). This real-equity curve, even if just 3–6 months old, is far more valuable than a backtest.

**ISSUE-073 [MEDIUM]** — No tax P&L summary. At any given time, Strategy B's unrealised P&L has embedded LTCG/STCG liability that crystallises on sale. A "Tax Efficiency" card showing estimated tax due if all positions were liquidated today (STCG at 15%, LTCG at 10% above ₹1L exemption) helps with tax-aware portfolio management.

**ISSUE-074 [MEDIUM]** — PnL Attribution shows A vs B breakdown but not attribution to dividends, capital gains, costs. A waterfall chart showing: Starting Capital → Dividends Received → Capital Gains (realised) → Unrealised MTM → Costs (STT, brokerage) → Current Value would give the complete P&L story.

### Action Items for IT Team
- Implement XIRR calculation using actual investment dates and amounts from `capital_ledger` table; display in Portfolio Tab as primary return metric
- Build real equity curve: store daily portfolio value snapshot after each trading day; chart it on the Portfolio Tab
- Add Tax Efficiency card: compute estimated LTCG/STCG liability at current market prices using individual purchase dates
- Build P&L waterfall chart: Seed Capital → + Top-ups → + Dividends → + Realised gains → ± MTM → = Current value

---

## Section 13 — Automation Review

### Scheduled Jobs Audit

| Job | Time (IST) | Status | Notes |
|-----|------------|--------|-------|
| `renew_access_token` | 06:00 | ✅ Implemented | No retry logic on failure |
| `daily_brief` | 07:00 Mon-Fri | ✅ Implemented | Good |
| `morning_pipeline` | 09:15 | ✅ Implemented | Triggers gatekeeper with WRONG symbols |
| `eod_pipeline` | 16:00 | ✅ Implemented | Same gatekeeper bug |
| `macro_pipeline` | 16:02 | ✅ Implemented | Good |
| `strategy_e_pipeline` | 16:05 | ✅ Implemented | Good |
| `conviction_pipeline` | 16:10 | ✅ Implemented | Good |
| `brahma_pipeline` | 18:00 | ✅ Implemented | Output not flowing to UI |
| `coint_health_check` | Sun 20:00 | ✅ Implemented | Good |

### Missing Automation Jobs

**MISSING-001 [CRITICAL]** — No Strategy B rebalance automation. The EN scorer produces a ranking monthly, but there is no scheduler job that:
1. Computes the delta (what to buy vs sell)
2. Checks gatekeeper for each new position
3. Routes orders through `execution/router.py` or generates a rebalance report for manual review

The live strategy's most important automated function does not exist as a scheduled job.

**MISSING-002 [HIGH]** — No TOTP failure retry. If `job_renew_access_token` fails at 06:00, the 09:15 morning pipeline will run against an expired token. All orders fail silently. Need: retry 3× at 5-minute intervals after failure, then Telegram alert.

**MISSING-003 [HIGH]** — No corporate action automation. Dividends, splits, rights offerings, and bonuses happen daily. The `normalizer/corporate_actions.py` module exists but there is no cron job to run it. Corporate actions that are not normalised in the price series corrupt all downstream calculations.

**MISSING-004 [MEDIUM]** — No after-market data refresh. Companies often release earnings after market close (17:00–20:00 IST). The 18:00 Brahma pipeline covers some of this, but there is no general 20:00 data refresh for OHLCV + fundamentals to catch after-hours announcements.

**MISSING-005 [MEDIUM]** — Strategy C sweep is manual. The backtest sweep requires a user to visit the dashboard and click "Trigger Backtest Sweep." This should be a weekly automated job (e.g., every Saturday evening) so the leaderboard is always current without manual intervention.

**MISSING-006 [MEDIUM]** — No consecutive failure circuit breaker. If `job_daily_brief` fails 5 days consecutively (API key exhausted, network outage, model error), the system logs errors but continues retrying indefinitely. A consecutive failure detector should pause the job and send a human alert after 3 failures.

**MISSING-007 [LOW]** — Strategy A paper trade routing is unclear. There is no scheduled job for generating Strategy A paper trade signals and recording them as paper positions. The backend has `strategy_a/pipeline.py` and `execution/paper_matcher.py` but no cron invokes them. Strategy A's paper portfolio may not be updating daily.

### Can the Dashboard Handle Live Trading Automatically?

**Current answer: Monitoring yes; execution partially; fully automated trading: No.**

The system can autonomously:
- Monitor risk (gatekeeper checks at 09:15 and 16:00)
- Generate signals (EN scoring, cointegration, OVB, conviction)
- Send research analysis (AI briefs)
- Track paper positions (Strategy E)
- Renew authentication tokens

The system cannot autonomously:
- Execute Strategy B rebalance orders (no cron job connects signals to orders)
- React intraday to adverse price movements (no auto-halt trigger)
- Update Strategy A paper positions daily

The gap between "signal generation" and "order execution" is one scheduler job and one API call. `execution/router.py` and `execution/kite_client.py` already exist. The missing piece is a cron job that calls: EN scores → gatekeeper check → delta computation → order routing → confirmation logging.

### Action Items for IT Team (Automation)
- Add `job_strategy_b_rebalance()` to scheduler, triggered last Friday of each month at 16:30 IST: compute EN scores, compare to current holdings, generate buy/sell list, log to dashboard
- Add retry + Telegram alert to `job_renew_access_token`: 3 retries at 5-min intervals, alert on final failure
- Add `job_corporate_action_normalizer()` to scheduler, triggered daily at 07:30 IST (before morning pipeline)
- Add `job_evening_data_refresh()` at 20:00 IST Mon-Fri for after-market OHLCV + fundamentals
- Add `job_strategy_c_weekly_sweep()` every Saturday at 19:00 IST
- Add consecutive failure detector: if a job fails N times consecutively, pause it and push a Telegram alert
- Add `job_strategy_a_paper_update()` at 16:10 IST daily to run OVB scan and update paper positions

---

## Section 14 — Complete Action Items for IT Team

### Priority 1 — CRITICAL (Fix Before Next Trading Day)

| ID | Action | File / Location |
|----|--------|-----------------|
| ACTION-001 | **Fix gatekeeper to query actual Strategy B holdings** | `backend/scheduler.py:263` — replace `NIFTY_500_UNIVERSE[:30]` with live holdings DB query |
| ACTION-002 | **Add Kill Switch confirmation dialog** | `frontend/src/components/RiskGatekeeper.tsx:82` — add modal with typed confirmation |
| ACTION-003 | **Add TOTP retry + failure alert** | `backend/scheduler.py:38-53` — add 3× retry at 5-min intervals + Telegram notification |

### Priority 2 — HIGH (This Sprint)

| ID | Action | File / Location |
|----|--------|-----------------|
| ACTION-004 | Separate Today's P&L from cumulative P&L in StatStrip | `frontend/src/components/StatStrip.tsx` + backend SSE event |
| ACTION-005 | Add sector allocation chart to Strategy B | `frontend/src/components/StrategyBPanel.tsx` |
| ACTION-006 | Add dividend yield, payout ratio per holding in Strategy B table | `frontend/src/components/StrategyBPanel.tsx` + `backend/strategy_b/features.py` |
| ACTION-007 | Fix per-stock Kelly fraction derivation | `backend/risk/gatekeeper.py` + `backend/strategy_b/scorer.py` |
| ACTION-008 | Add z-score sparkline charts to Strategy A pairs table | `frontend/src/components/StrategyAPanel.tsx` |
| ACTION-009 | Add entry/exit band lines to SpreadChart (Strategy E) | `frontend/src/components/SpreadChart.tsx` |
| ACTION-010 | Move `PAIR_METADATA` hardcoded in frontend to backend endpoint | `frontend/src/components/StrategyEPanel.tsx:7-15` → backend |
| ACTION-011 | Cross-link "thesis broken" research alert to Strategy B holding | `frontend/src/components/ResearchPanel.tsx` + `StrategyBPanel.tsx` |
| ACTION-012 | Add Strategy B monthly rebalance job to scheduler | `backend/scheduler.py` — new `job_strategy_b_rebalance()` |
| ACTION-013 | Add corporate action normalizer daily cron job | `backend/scheduler.py` — new `job_corporate_action_normalizer()` |
| ACTION-014 | Add auto-halt trigger on intraday P&L breach | `backend/risk/gatekeeper.py` + `backend/publisher.py` + frontend |
| ACTION-015 | Add portfolio-level VaR display to Risk tab | `frontend/src/components/RiskGatekeeper.tsx` |

### Priority 3 — MEDIUM (Next 2 Sprints)

| ID | Action | File / Location |
|----|--------|-----------------|
| ACTION-016 | Add rolling 30-day Sharpe chart to Backtest Panel | `frontend/src/components/BacktestPanel.tsx` |
| ACTION-017 | Add drawdown underwater equity curve chart to Backtest Panel | `frontend/src/components/BacktestPanel.tsx` |
| ACTION-018 | Add XIRR calculation to Portfolio Tab | New backend endpoint `/api/portfolio/xirr` + `frontend/src/components/PortfolioPanel.tsx` |
| ACTION-019 | Add real equity curve chart to Portfolio Tab | Backend daily snapshot job + `PortfolioPanel.tsx` chart |
| ACTION-020 | Populate Brahma-AI leaderboard from real pipeline data (not mock) | `backend/strategy_d/pipeline.py` + `StrategyDPanel.tsx:102` |
| ACTION-021 | Add commissioned MW vs announced MW to Strategy D | `backend/strategy_d/extractor.py` — add to extraction prompt |
| ACTION-022 | Add QoQ score sparkline to Strategy D leaderboard | Backend: store score history; frontend: mini sparkline |
| ACTION-023 | Add Strategy A correlation matrix for active pairs | `frontend/src/components/StrategyAPanel.tsx` |
| ACTION-024 | Add Strategy E closed position history | Backend: `/api/strategy_e/history` endpoint; frontend: new table |
| ACTION-025 | Add next rebalance date + expected changes to Strategy B | `backend/strategy_b/rebalancer.py` + `StrategyBPanel.tsx` |
| ACTION-026 | Add FII/DII daily flow data to Macro Panel | `backend/ingestion/macro_fetcher.py` (new NSDL source) + `MacroPanel.tsx` |
| ACTION-027 | Add USD/INR + crude oil to Macro Panel | `backend/ingestion/macro_fetcher.py` + `MacroPanel.tsx` |
| ACTION-028 | Add Telegram webhook integration for Strategy D alerts | `backend/notifier.py` (extend) + `backend/strategy_d/pipeline.py` |
| ACTION-029 | Add 30-day and 90-day calibration lookback for Research briefs | `backend/research/db.py:calibration_check()` |
| ACTION-030 | Add time-of-day analysis to Strategy C results | `backend/strategy_c/backtest_engine.py` + `StrategyCPanel.tsx` |
| ACTION-031 | Add monthly win rate heatmap to Strategy C | `frontend/src/components/StrategyCPanel.tsx` |
| ACTION-032 | Add daily P&L heatmap to Strategy C (required per spec) | `frontend/src/components/StrategyCPanel.tsx` |
| ACTION-033 | Standardise entry signal enum in Strategy C backend | `backend/strategy_c/backtest_engine.py` |
| ACTION-034 | Add LTCG/STCG badge per holding in Strategy B | `frontend/src/components/StrategyBPanel.tsx` |
| ACTION-035 | Add 52-week high/low context per holding in Strategy B | Backend: fetch from `adjusted_prices` table; frontend: holding row |
| ACTION-036 | Add Nifty 50 live level to StatStrip | Backend: real-time index level endpoint; `StatStrip.tsx` |
| ACTION-037 | Add vol trend sparkline to Risk Gatekeeper per-asset rows | Backend: store daily vol history; `RiskGatekeeper.tsx` |
| ACTION-038 | Add concentration risk check to gatekeeper | `backend/risk/gatekeeper.py` — sector grouping + limit check |
| ACTION-039 | Fix gross exposure display in Kill Switch to be dynamic | `frontend/src/components/RiskGatekeeper.tsx:72` |
| ACTION-040 | Add FM Gate to scheduler (weekly automatic) | `backend/scheduler.py` — new `job_fm_gate_check()` |

### Priority 4 — LOW (Backlog)

| ID | Action |
|----|--------|
| ACTION-041 | Add 90-day price sparkline to Research brief detail card |
| ACTION-042 | Make research brief sources clickable links to source documents |
| ACTION-043 | Add brief category field (EARNINGS / REGULATORY / MACRO etc.) |
| ACTION-044 | Add P&L waterfall attribution chart to Portfolio Tab |
| ACTION-045 | Add "HELD" badge in Research Panel for stocks in Strategy B |
| ACTION-046 | Add per-stock slippage sensitivity table to Strategy C |
| ACTION-047 | Add weekly Strategy C sweep to scheduler (Saturday 19:00) |
| ACTION-048 | Add evening data refresh job at 20:00 IST (after-market announcements) |
| ACTION-049 | Add consecutive failure circuit breaker to all scheduler jobs |
| ACTION-050 | Add Strategy A daily paper trade update job to scheduler |
| ACTION-051 | Add price performance vs Infrastructure Score chart to Strategy D |
| ACTION-052 | Add sector average P/E reference column to Strategy D leaderboard |
| ACTION-053 | Add Maximum Adverse Excursion column to Strategy E open positions |
| ACTION-054 | Add tax efficiency card (LTCG/STCG liability estimate) to Portfolio Tab |
| ACTION-055 | Add Panic-X threshold configuration per stock category in Strategy B |
| ACTION-056 | Add RBI current repo rate display to Macro Panel |
| ACTION-057 | Add commodity price strip (Brent crude, LME metals) to Macro Panel |
| ACTION-058 | Show how macro sector scores map to Strategy B weight caps in the UI |
| ACTION-059 | Add "Backend Offline" unified state banner when SSE disconnected |
| ACTION-060 | Add export-to-PDF daily portfolio snapshot feature |

---

## Section 15 — Summary Score by Page

| Page / Panel | Completeness | Trader Usefulness | Key Missing Feature |
|---|---|---|---|
| StatStrip | 60% | Medium | Today's P&L separated; Nifty benchmark |
| Strategy A | 55% | Medium | Spread charts per pair; correlation matrix; stop levels |
| Strategy B | 65% | High | Sector breakdown; dividend yield; next rebalance |
| Strategy C | 60% | Medium | Time-of-day analysis; monthly regime; P&L denominator |
| Strategy D | 40% | Low (mock data) | Real pipeline data; validation chart; commissioned MW |
| Strategy E | 65% | Medium | Backend metadata; entry/exit bands; closed position history |
| Backtest | 70% | Medium | Walk-forward backtest; drawdown chart; rolling Sharpe |
| Risk Gatekeeper | 55% | Low (critical bug) | **Fix gatekeeper symbols**; VaR; auto-halt; confirmation |
| Macro Panel | 50% | Medium | FII/DII flows; USD/INR; commodities |
| Research | 75% | High | Price chart; holding cross-link; 30/90d calibration |
| Portfolio | 55% | Medium | XIRR; real equity curve; tax summary |
| Automation | 70% | High | Rebalance job; TOTP retry; corporate actions |

---

*This document was produced after a complete review of the dashboard frontend (27 components), backend (60+ Python modules), data types, SSE event flow, scheduler jobs, and risk infrastructure. Findings are prioritised from a practitioner standpoint where the question asked is always: "What does a working trader actually need to see to make a buy, sell, or hold decision, and what does the system need to do automatically so the trader is never caught off-guard?"*
