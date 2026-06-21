# TASKS.md — Residual Edge Build Plan

**Source of truth for all work.** Update checkboxes in the same commit as the code. One priority block per session where possible.

**Key reference documents:**
- `STRATEGY_GUIDE.md` — plain-English explanation of every strategy, buy/sell signals, expected returns
- `DISCLAIMER.md` — legal disclaimer; must be displayed in the dashboard
- `TASKS_ARCHIVE.md` — completed work history
- `TASKS_BRAHMAAI.md` — detailed Strategy D spec
- `TASKS_JARVIS_BACKTESTER.md` — detailed Strategy C spec
- `SESSION.md` — write a summary at the end of each session; read it at the start of the next

**Completed phases moved to `TASKS_ARCHIVE.md`:** Phase 0, Phase 1, Phase 2, Phase 3, Strategy C Phase 1, Priority 0 (Critical Bugs), Priority 1 (Infrastructure Foundation), Priority 2 (Explainer & Context Layer), Priority 3 (Live Execution), Priority 4 (Strategy B Signal Enhancements), Priority 5 (Strategy E — Medallion-X), Priority 6 (Cross-Strategy Intelligence Layer), Priority 7 (Complete Remaining Strategies), Priority 8 (New Dashboard Panels), Priority 9 (Production Hardening & Polish), Priority 10 (Portfolio View), Priority 11 (Foundation Model Forecast Overlays).

---

## Priority 12 — Dashboard Improvement (Expert Trader Review 2026-06-22)

*Source: `DASHBOARD_EXPERT_REVIEW.md`. Full issue descriptions, file locations, and rationale live there. This section is the actionable task list. Work through tiers in order — do not start a lower tier until all items in the tier above are resolved.*

---

### 12-A: CRITICAL — Fix Before Next Trading Day

These are correctness and safety failures affecting live capital. No new feature work until all three are resolved.

- [ ] **Fix Risk Gatekeeper to query actual Strategy B holdings.** `backend/scheduler.py:263` — replace `config.NIFTY_500_UNIVERSE[:30]` with a live query to the `strategy_b_holdings` table. Currently the gatekeeper checks 30 random Nifty 500 stocks, NOT the actual live holdings. Live capital is unprotected. (ISSUE-050, ACTION-001)
- [ ] **Add Kill Switch confirmation dialog.** `frontend/src/components/RiskGatekeeper.tsx:82` — a single click currently halts both strategies immediately. Add a modal requiring the user to type "HALT" before the kill is armed. (ISSUE-051, ACTION-002)
- [ ] **Add TOTP renewal retry + Telegram failure alert.** `backend/scheduler.py:38-53` — if `job_renew_access_token` fails at 06:00, the 09:15 morning pipeline runs against an expired token and all order routing silently fails. Add 3× retry at 5-minute intervals; push a Telegram alert on final failure. (MISSING-002, ACTION-003)

---

### 12-B: HIGH — This Sprint (Risk & Automation)

- [ ] **Add Strategy B monthly rebalance cron job.** `backend/scheduler.py` — new `job_strategy_b_rebalance()` triggered last Friday of each month at 16:30 IST. Compute EN scores, diff against current holdings, generate buy/sell list, log to dashboard. The live strategy's most important automated function does not currently exist as a scheduled job. (MISSING-001, ACTION-012)
- [ ] **Add corporate action normalizer daily cron job.** `backend/scheduler.py` — new `job_corporate_action_normalizer()` at 07:30 IST. `normalizer/corporate_actions.py` exists but is never invoked. Un-normalised splits/bonuses corrupt all downstream price series. (MISSING-003, ACTION-013)
- [ ] **Add auto-halt intraday P&L circuit breaker.** `backend/risk/gatekeeper.py` + `backend/publisher.py` + frontend — configurable intraday P&L loss threshold (default -3%) that auto-arms the kill switch and fires a Telegram alert. Kill switch is currently manual-only. (ISSUE-054, ACTION-014)
- [ ] **Add portfolio-level Value at Risk (VaR) to Risk tab.** `frontend/src/components/RiskGatekeeper.tsx` — historical-simulation 1-day 95% VaR using last 252 days of daily portfolio returns. Display as "₹X worst-day loss at 95% confidence." (ISSUE-052, ACTION-015)
- [ ] **Fix per-stock Kelly fraction derivation.** `backend/risk/gatekeeper.py` + `backend/strategy_b/scorer.py` — all 15 holdings show identical Kelly fraction (0.1250) because Kelly is computed from global config parameters. Derive per-stock Kelly from each stock's actual backtest win rate and avg trade size. (ISSUE-016, ISSUE-053, ACTION-007)

---

### 12-C: HIGH — This Sprint (Dashboard Panels)

- [ ] **Separate Today's P&L from cumulative P&L in StatStrip.** `frontend/src/components/StatStrip.tsx` + backend SSE event — split the single "Total P&L" card into three: Today's P&L (₹ and %) | Realised P&L cumulative | Unrealised MTM. (ISSUE-001, ACTION-004)
- [ ] **Add sector allocation chart to Strategy B panel.** `frontend/src/components/StrategyBPanel.tsx` — donut or bar chart grouping holdings by GICS sector with % of capital per sector. Currently a portfolio can be >30% in one sector with no visibility. (ISSUE-013, ACTION-005)
- [ ] **Add dividend yield, dividend growth, and payout ratio columns to Strategy B holdings table.** `frontend/src/components/StrategyBPanel.tsx` + `backend/strategy_b/features.py` — the core investment thesis metric is invisible. Fetch `div_yield_ttm`, `div_growth_3y`, `payout_ratio` from `fundamentals` table already in DB. (ISSUE-014, ACTION-006)
- [ ] **Add z-score sparkline (30-day history) to Strategy A pairs table.** `frontend/src/components/StrategyAPanel.tsx` — a single current z-score is unreadable without trend context. Pull from database. Also add stop z-level column and holding period (days since entry). (ISSUE-006, ISSUE-007, ISSUE-010, ACTION-008)
- [ ] **Add entry/exit z-score band lines to SpreadChart (Strategy E).** `frontend/src/components/SpreadChart.tsx` — pass `entry_z_threshold` and `exit_z_threshold` as props and render as horizontal reference lines. A spread chart without signal bands is unreadable. (ISSUE-038, ACTION-009)
- [ ] **Move hardcoded `PAIR_METADATA` from frontend to backend.** `frontend/src/components/StrategyEPanel.tsx:7-15` → `/api/strategy_e/latest` endpoint. Half-life and OOS Sharpe for each pair are hardcoded as static values. Backend recalibrations never reach the UI. (ISSUE-037, ACTION-010)
- [ ] **Cross-link "thesis broken/weakening" research brief to Strategy B holding.** `frontend/src/components/ResearchPanel.tsx` + `StrategyBPanel.tsx` — when a held stock's thesis status changes to `weakening` or `broken`, display a persistent alert chip in the Strategy B panel header with the current P&L context. (ISSUE-064, ACTION-011)

---

### 12-D: MEDIUM — Next 2 Sprints (Backtest & Portfolio)

- [ ] **Add rolling 30-day Sharpe line chart to Backtest Panel.** `frontend/src/components/BacktestPanel.tsx` — compute rolling 30-day Sharpe at each NAV point; reveals dead spells and regime changes invisible from a single Sharpe number. (ISSUE-046, ACTION-016)
- [ ] **Add underwater equity curve (drawdown from peak) chart to Backtest Panel.** `frontend/src/components/BacktestPanel.tsx` — separate chart below the NAV chart, always ≤ 0; makes the -18.7% max drawdown visceral rather than abstract. (ISSUE-047, ACTION-017)
- [ ] **Add XIRR calculation to Portfolio Tab.** New backend endpoint `/api/portfolio/xirr` + `frontend/src/components/PortfolioPanel.tsx` — CAGR is wrong for SIP-style monthly top-ups. XIRR is the correct return metric for Strategy B. (ISSUE-071, ACTION-018)
- [ ] **Add real equity curve chart to Portfolio Tab.** Backend daily NAV snapshot job + `PortfolioPanel.tsx` — store actual daily portfolio value after each trading day and chart it. A real-money strategy with no real P&L history chart is missing its most important display. (ISSUE-072, ACTION-019)
- [ ] **Add prominent warning box to Growth Projection Card in Backtest Panel.** `frontend/src/components/BacktestPanel.tsx` — replace the 10px italic footnote with a visible warning box: "Projections use historical CAGR from a static-allocation simulation. Not a forecast." Live capital decisions should not rest on a simulated curve. (ISSUE-045)

---

### 12-E: MEDIUM — Next 2 Sprints (Strategy Panels)

- [ ] **Populate Brahma-AI leaderboard from real pipeline data.** `backend/strategy_d/pipeline.py` + `StrategyDPanel.tsx:102` — the backend scraper and `brahma_extractions` DB table exist but pipeline output is not flowing to the UI. The leaderboard shows 5 hardcoded mock stocks. Target coverage: 50–100 NSE/BSE companies. (ISSUE-030, ACTION-020)
- [ ] **Add commissioned MW vs announced MW to Strategy D.** `backend/strategy_d/extractor.py` — add `capacity_mw_commissioned` to the extraction prompt and data model; display Announced vs Commissioned side-by-side in the detail card. Announced capacity is marketing; commissioned is revenue. (ISSUE-032, ACTION-021)
- [ ] **Add QoQ Infrastructure Score sparkline to Strategy D leaderboard.** Backend: store score history per stock per quarter; frontend: 4-quarter mini sparkline per row. A rising score matters more than a high-but-declining score. (ISSUE-033, ACTION-022)
- [ ] **Add Strategy A 6×6 pair-leg correlation matrix.** `frontend/src/components/StrategyAPanel.tsx` — computed from last 63 days of adjusted returns; shows which pairs share common legs and move together under sector events. (ISSUE-008, ACTION-023)
- [ ] **Add Strategy E closed position history table.** Backend: `/api/strategy_e/history` endpoint querying `strategy_e_paper_positions WHERE status = 'CLOSED'`; frontend: new table showing P&L, holding period, entry/exit z. Without this, Strategy E has no visible track record. (ISSUE-039, ACTION-024)
- [ ] **Add next rebalance date + expected changes to Strategy B panel.** `backend/strategy_b/rebalancer.py` + `StrategyBPanel.tsx` — "Next Rebalance" chip with date and "Expected IN / OUT" list based on current EN scores. (ISSUE-015, ACTION-025)
- [ ] **Add FII/DII daily net flow data to Macro Panel.** `backend/ingestion/macro_fetcher.py` (new NSDL source) + `MacroPanel.tsx` — rolling 5-day FII/DII net flow. Sustained FII outflows override all sector scores; ignoring institutional capital flow is a significant macro blind spot. (ISSUE-058, ACTION-026)
- [ ] **Add USD/INR rate and crude oil (Brent) price to Macro Panel.** `backend/ingestion/macro_fetcher.py` + `MacroPanel.tsx` — USD/INR affects IT sector earnings; Brent affects RELIANCE/BPCL/Asian Paints. (ISSUE-060, ISSUE-061, ACTION-027)
- [ ] **Add Telegram webhook alert integration for Strategy D.** `backend/notifier.py` (extend) + `backend/strategy_d/pipeline.py` — trigger when Infrastructure Score crosses threshold or hype flag fires. Per CLAUDE.md spec this is required but not yet wired in the UI. (ISSUE-035, ACTION-028)
- [ ] **Extend Research brief calibration to 30-day and 90-day lookback.** `backend/research/db.py:calibration_check()` — the current check uses 5-day price change only. Investment thesis changes take 30–90 days to show in price. Add two new columns to calibration result table. (ISSUE-065, ACTION-029)
- [ ] **Add time-of-day analysis tab to Strategy C results.** `backend/strategy_c/backtest_engine.py` + `StrategyCPanel.tsx` — hourly win rate bar chart (9–16). An ORB at 9:22 and an ORB at 10:45 are different trades; aggregating them hides the regime of the edge. (ISSUE-022, ACTION-030)
- [ ] **Add monthly win rate heatmap to Strategy C.** `frontend/src/components/StrategyCPanel.tsx` — months on X-axis, win rate colour-coded green/red; reveals if results are regime-dependent (only worked in a bull trending market). (ISSUE-023, ACTION-031)
- [ ] **Implement daily net P&L heatmap for Strategy C.** `frontend/src/components/StrategyCPanel.tsx` — calendar view coloured green/red from trade-level backtest output. Required per CLAUDE.md spec but not yet built. (ISSUE-027, ACTION-032)
- [ ] **Standardise entry signal enum in Strategy C backend.** `backend/strategy_c/backtest_engine.py` — `buildStory()` maps both `'VWAP'` and `'VWAP_PULLBACK'` to the same label, indicating the backend emits two strings for the same concept. Pick one canonical enum per signal type. (ISSUE-028, ACTION-033)
- [ ] **Add LTCG/STCG tax badge per holding in Strategy B.** `frontend/src/components/StrategyBPanel.tsx` — compare `buy_date` to today; label STCG (< 12 months, 15% tax) or LTCG (≥ 12 months, 10% above ₹1L). Critical for tax-aware selling decisions. (ISSUE-017, ACTION-034)
- [ ] **Add 52-week high/low context per holding in Strategy B.** Backend: fetch from `adjusted_prices` table; frontend: holding row progress bar showing where current price sits within the 52W range. A -₹34,200 P&L needs frame of reference. (ISSUE-018, ACTION-035)
- [ ] **Add Nifty 50 live level + day change% to StatStrip.** Backend: real-time index level endpoint; `StatStrip.tsx` — every trading desk shows the index. Without it the dashboard is context-blind to market direction. (ISSUE-002, ISSUE-005, ACTION-036)
- [ ] **Add 30-day vol trend sparkline per asset in Risk Gatekeeper table.** Backend: store daily vol history; `RiskGatekeeper.tsx` — distinguishes structural high-vol (stay blocked) from a one-day news spike (may unblock soon). (ISSUE-056, ACTION-037)
- [ ] **Add sector concentration check to Risk Gatekeeper.** `backend/risk/gatekeeper.py` — flag if any sector exceeds 30% of portfolio capital. Per-asset vol checks do not catch correlated sector-level risk. (ISSUE-055, ACTION-038)
- [ ] **Fix gross exposure display in Kill Switch to be dynamic.** `frontend/src/components/RiskGatekeeper.tsx:72` — hardcoded "1.92x" must be computed from actual Strategy A long/short notional divided by portfolio NAV. (ISSUE-057, ACTION-039)
- [ ] **Add FM Gate check to weekly scheduler.** `backend/scheduler.py` — new `job_fm_gate_check()` every Sunday at 20:00 IST alongside cointegration health check. Currently requires manual CLI invocation, which means overlays go stale silently. (ISSUE-042, ACTION-040)

---

### 12-F: LOW — Backlog

- [ ] **Add 90-day price sparkline to Research brief detail card.** Fetch from `adjusted_prices` table already in DB; show alongside each brief. Price context makes thesis assessment actionable. (ISSUE-066, ACTION-041)
- [ ] **Make research brief source tags clickable links to source documents.** Store document URLs in `sources_used` array; render as `<a>` links in the UI. Makes AI output auditable. (ISSUE-067, ACTION-042)
- [ ] **Add brief category field to Research Panel.** `EARNINGS | REGULATORY | MANAGEMENT_CHANGE | TECHNICAL | MACRO_IMPACT | SECTOR_UPDATE` — display as colour-coded chip. All briefs look equally urgent today. (ISSUE-069, ACTION-043)
- [ ] **Add P&L waterfall attribution chart to Portfolio Tab.** Seed Capital → + Top-ups → + Dividends → + Realised gains → ± MTM → = Current value. Makes the P&L story auditable at a glance. (ISSUE-074, ACTION-044)
- [ ] **Add "HELD" badge in Research Panel for stocks currently in Strategy B.** Flag the 15 live holdings so research briefs for them are visually prioritised over the rest of the universe. (ISSUE-068, ACTION-045)
- [ ] **Add per-stock slippage sensitivity table to Strategy C.** Show how win rate changes at 0.5×, 1×, 1.5×, 2× the modelled slippage assumption. Required before trusting the leaderboard for real deployment. (ISSUE-026, ACTION-046)
- [ ] **Add weekly Strategy C backtest sweep to scheduler.** `backend/scheduler.py` — new `job_strategy_c_weekly_sweep()` every Saturday at 19:00 IST so the leaderboard is always current without manual trigger. (MISSING-005, ACTION-047)
- [ ] **Add evening data refresh job at 20:00 IST.** `backend/scheduler.py` — new `job_evening_data_refresh()` Mon–Fri for after-market OHLCV + fundamentals. Earnings announcements after market close are currently missed. (MISSING-004, ACTION-048)
- [ ] **Add consecutive failure circuit breaker to all scheduler jobs.** If any job fails N times consecutively, pause it and push a Telegram alert. Currently failed jobs retry indefinitely until someone notices in logs. (MISSING-006, ACTION-049)
- [ ] **Add Strategy A daily paper trade update job to scheduler.** `backend/scheduler.py` — new `job_strategy_a_paper_update()` at 16:10 IST daily; call `strategy_a/pipeline.py` to run OVB scan and update paper positions. Strategy A's paper portfolio may not be updating daily. (MISSING-007, ACTION-050)
- [ ] **Add price-vs-score validation chart to Strategy D.** For each stock, plot 3-month forward return vs Infrastructure Score at time of scoring. Any ranking system must demonstrate it has been predictive of something. (ISSUE-031, ACTION-051)
- [ ] **Add sector average P/E reference column to Strategy D leaderboard.** ABB at 75.2x means nothing without knowing the Engineering sector average is ~40x. (ISSUE-034, ACTION-052)
- [ ] **Add Maximum Adverse Excursion (MAE) column to Strategy E open positions.** Track worst unrealised P&L since entry in the backend and display it. A position at -₹5k today that was -₹50k yesterday has a very different risk profile. (ISSUE-041, ACTION-053)
- [ ] **Add tax efficiency card (LTCG/STCG liability estimate) to Portfolio Tab.** Compute estimated tax due if all Strategy B positions were liquidated today at current market prices. (ISSUE-073, ACTION-054)
- [ ] **Make Panic-X drop threshold configurable per stock category.** `frontend/src/components/StrategyBPanel.tsx` — NESTLEIND (defensive) and BAJFINANCE (high-beta NBFC) should not share an 8% threshold. Add category-level configuration (Defensive / Cyclical / Financial). (ISSUE-019, ACTION-055)
- [ ] **Add RBI current repo rate display to Macro Panel.** Show the actual repo rate number alongside the 4-point stance score. Scoring "hawkish" without stating the current rate leaves context on the table. (ISSUE-063, ACTION-056)
- [ ] **Add commodity price strip to Macro Panel.** Brent crude and LME metals spot prices. Crude affects RELIANCE/BPCL; metals affect TATASTEEL/JSPL/ABB/Siemens. (ISSUE-061, ACTION-057)
- [ ] **Show how macro sector scores map to Strategy B weight caps in the UI.** Expose the configuration from `macro_policy.json` so users can see "Banking POSITIVE → max weight 20%" rather than having the mechanism buried in backend code. (ISSUE-062, ACTION-058)
- [ ] **Add unified "Backend Offline" banner when SSE is disconnected.** `frontend/src/App.tsx` — replace partially-populated strategy panels with a single clear offline state rather than mixed real/mock data. (ISSUE-043, ACTION-059)
- [ ] **Add export-to-PDF daily portfolio snapshot feature.** End-of-day PDF summary covering capital deployed, holdings, P&L, risk status, and key signals. (ACTION-060)
