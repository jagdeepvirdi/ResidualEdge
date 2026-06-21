# TASKS.md — Residual Edge Build Plan

**Source of truth for all work.** Update checkboxes in the same commit as the code. One priority block per session where possible.

**Key reference documents:**
- `STRATEGY_GUIDE.md` — plain-English explanation of every strategy, buy/sell signals, expected returns
- `DISCLAIMER.md` — legal disclaimer; must be displayed in the dashboard
- `TASKS_ARCHIVE.md` — completed work history
- `TASKS_BRAHMAAI.md` — detailed Strategy D spec
- `TASKS_JARVIS_BACKTESTER.md` — detailed Strategy C spec
- `SESSION.md` — write a summary at the end of each session; read it at the start of the next

**Completed phases moved to `TASKS_ARCHIVE.md`:** Phase 0, Phase 1, Phase 2, Phase 3, Strategy C Phase 1.

---

## Priority 0 — Critical Bugs (Fix Before Anything Else)

These are correctness and security failures. No new feature work until all six are resolved.

- [x] **Remove hardcoded capital figures from `StrategyBPanel`.** It shows ₹1 Cr base, ₹15L top-ups, ₹28.45L realised P&L as if real. Replace with `[awaiting data]` placeholders wired to props. The dashboard must never display fabricated numbers as if they are live.
- [x] **Write Strategy A zero-broker-call integration test.** File: `backend/tests/test_strategy_a_safety.py`. Assert zero network calls to any Kite order endpoint under any input to `run_strategy_a()`. This is the only code-enforced guarantee — a comment is not enough.
- [x] **Fix divide-by-zero in `publisher.py` `publish_strategy_b_state()`.** `h.notional / h.current_price` crashes on stale/delisted prices. Guard with `if h.current_price` before division; default to 0 qty.
- [x] **Add shared-secret validation to SSE POST endpoints.** `/publish`, `/publish/strategy_a`, `/publish/strategy_b`, `/publish/backtest` are open to the network. Add `X-Internal-Token` header check against an env var.
- [x] **Create `.env.example`.** Every variable in `config.py` needs a placeholder value and a one-line comment. `SESSION.md` references this file but it does not exist.
- [x] **Add `[MOCK]` / `[LIVE]` data-source badge to the dashboard.** The 1-second mock animation is indistinguishable from live data. Show a persistent `MOCK DATA` badge (top-right of StatStrip) until the first real SSE event arrives, then switch to `LIVE`.

---

## Priority 1 — Infrastructure Foundation

Must be in place before new strategies and signal layers can be built.

### 1-A: Data Spine — NSE Bulk OHLCV Downloader

*Why this first:* Strategy E (Medallion-X), the Dharma enhancements, and the Macro layer all need clean daily EOD data for the full NSE universe. Upstox stays reserved for 1-minute intraday data (Strategy C only).

- [x] **Extend `ohlcv_fetcher.py`** with `fetch_nse_universe()`: download 2-year daily OHLCV for all symbols in the `equities` table; chunked fetch with retry/backoff; store into `adjusted_prices` via `db/upsert.py`.
- [x] **Add SSL/TLS session workaround for Windows** (port `curl_cffi` session approach — Windows yfinance requests fail without it).
- [x] **Add `fetch_fundamentals()` function**: ROE, D/E, P/E, FCF yield, Promoter %, EPS growth (5yr) per symbol via yfinance. Store in a new `fundamentals` table (symbol, trade_date, roe, de_ratio, pe_ratio, fcf_yield, promoter_pct, eps_growth_5y).
- [x] **Emit pipeline status events** on start / per-symbol progress / complete / error.
- [x] **Add `NIFTY_500_UNIVERSE` constant to `config.py`** — canonical ticker list; update quarterly.
- [x] **Smoke test:** assert after a full fetch that `adjusted_prices` contains ≥ 480 symbols with ≥ 200 rows each.

### 1-B: Backend Stability (Architecture Audit — High Priority)

- [x] **Add Alembic for database migrations.** `init_db()` calling `metadata.create_all()` is a one-way door; any schema change risks data loss in production.
- [x] **Cap SSE queue to `asyncio.Queue(maxsize=500)`** to prevent slow-client memory leak; drop oldest item on overflow.
- [x] **Make `publisher.py` non-blocking.** Switch `httpx.Client` (sync) to `httpx.AsyncClient` with `await`, or dispatch to `ThreadPoolExecutor`.
- [x] **Fix SSE multi-worker failure mode.** Module-level `_queues` list breaks with `uvicorn --workers 2`. Use Redis pub/sub fan-out, or enforce `--workers 1` and document the constraint.
- [x] **Add `n_outliers` and `n_symbols` to `AppState` in `types.ts`** and wire from the `strategy_a` SSE event handler. Currently silently discarded.
- [x] **Wrap the React app in an `ErrorBoundary`.** A crash in `BacktestPanel` unmounts the entire dashboard. Show a per-panel fallback.
- [x] **Memoize `NavChart` path computations** with `useMemo` — 252 SVG path strings recomputed every 1s even when only P&L changed.
- [x] **Split `AppState` into high-frequency and low-frequency slices.** `tickState` (pnl, beta, uptimeSec) on 1s; `strategyState` (scatter, holdings) on SSE events; `logState` on 2.3s interval.
- [x] **Add `optuna`, `openpyxl` to `requirements.txt`** before Strategy C Phase 4 lands.
- [x] **Rename `useWebSocket.ts` → `useSSE.ts`** and update all references. The hook uses `EventSource`, not a WebSocket.
- [x] **Add `DataProvider` protocol/interface over yfinance.** yfinance is a screen-scraper that has already broken once. Define an interface so it can be swapped for a licensed API without rewriting ingestion logic.
- [x] **Add visible survivorship-bias warning to `BacktestPanel`.** Current backtest applies today's weights backward — flag this clearly so numbers are not misread as walk-forward validated.

---

## Priority 2 — Explainer & Context Layer

*Why this early:* The dashboard currently shows numbers with no narrative. Before deploying real capital (Priority 3), every panel must explain what it is doing, why, and what the numbers mean. This is also where the legal disclaimer goes.

### 2-A: Global Disclaimer & About Tab

- [x] **Add `DISCLAIMER.md` content to the dashboard.** Show a persistent, non-dismissible one-line disclaimer in the page footer: *"For personal research and educational use only. Not financial advice. See full disclaimer."* Link opens `DISCLAIMER.md` content in a modal.
- [x] **Add `'About'` tab to `NAV_TABS`** (insert after `'Logs'`). New component `frontend/src/components/AboutPage.tsx`:
  - System header: one paragraph — what Residual Edge is, who it's for, what it is not.
  - Strategy cards for A, B, C, D, E, and Daily Brief — each shows: name, type badge (`PAPER ONLY` / `LIVE — CNC DELIVERY` / `RESEARCH ONLY`), capital at risk, plain-English method (3–4 sentences), what a good result looks like, safety enforcement note.
  - Link to STRATEGY_GUIDE.md content (rendered inline or linked).
  - Full disclaimer text (from DISCLAIMER.md).
  - Metrics glossary: P&L, Beta, IR, Max Drawdown, DD Duration, Sharpe (30d), Alpha vs Nifty, Win Days %, Cost Drag % — one plain-English definition and benchmark per metric.

### 2-B: Per-Panel Context Strips

Each strategy panel gets a slim context row below its header bar. Collapsed by default after first view (localStorage toggle).

- [x] **Strategy A context strip:** Badge `PAPER — NO REAL CAPITAL AT RISK`. One sentence describing residual orthogonalization. Live stats: `Target beta ±0.15 · Current beta {beta} · {n_outliers} outlier signals · {n_symbols} universe`. Link to About tab.
- [x] **Strategy B context strip:** Badge `LIVE — CNC DELIVERY ONLY · NO MARGIN · NO DERIVATIVES`. One sentence describing Elastic-Net dividend scoring. Live stats: `Seed ₹25,000 · Top-up ₹10,000–₹20,000/mo · {n} holdings · Max weight 15%`.
- [x] **Strategy C (JARVIS) context strip:** Badge `RESEARCH ONLY — NO ORDERS EVER`. One sentence on Optuna walk-forward search. Live stats. Persistent non-dismissible disclaimer: "Backtest results are historical simulations only." (Wired into `StrategyCPanel.tsx`.)
- [x] **Strategy D (Brahma-AI) context strip:** Badge `READ-ONLY ANALYTICS — NO ORDERS`. One sentence on LLM filing extraction. Live stats. Disclaimer: "Brahma-AI surfaces research signals only." (Implemented in `StrategyDPanel.tsx`.)
- [x] **Strategy E context strip:** Badge `PAPER — NO REAL CAPITAL AT RISK`. One sentence on cointegration pairs trading. Live stats: active pairs, current z-scores, paper P&L. (Implemented in `StrategyEPanel.tsx`.)
- [x] **Backtest panel context strip:** Note that this is a static-allocation simulation, not walk-forward validated.

### 2-C: P&L Attribution Card

- [x] New component `frontend/src/components/PnlAttribution.tsx`: two-column layout (Strategy A paper | Strategy B live) showing type, capital deployed, unrealised P&L, method, active positions, safety note. Small print: "Strategy A P&L is simulated — no real trades were placed."
- [x] Wire into `App.tsx` on Overview and Strategy A/B tabs between StatStrip and strategy section.
- [x] Add `pnl_a`, `pnl_b` fields to `AppState` (default 0).

### 2-D: Strategy B Capital Ledger Expansion

*This is the "how much is my money doing" panel — the most important thing for a real-money strategy.*

- [x] Add capital summary fields to `StrategyBSnapshot` and `StrategyBState`: `seed_capital`, `topups_total`, `total_invested`, `current_nav`, `idle_cash`, `unrealised_pnl`, `realised_pnl`, `dividend_income`, `total_return_pct`.
- [x] Render as two-column stat grid: label left, value right (monospace, gold/green/red by sign). Show: Seed capital → Top-ups → Total invested → Currently deployed → Idle cash → Unrealised P&L → Realised P&L → Dividend income → Total return.
- [x] Add per-holding fields: `invested_rs`, `current_value_rs`, `qty`, `avg_buy_price`, `last_price`. Expand holdings table with `₹ Invested`, `Qty`, `₹ Value`, `P&L` columns. Footer totals row.
- [x] Add explainer above table: "How the model allocated ₹{total_invested} across {n} holdings on {date}. Weights are Elastic-Net scores normalised to 100%, capped at 15% per stock."
- [x] Surface OVB flags from Phase 1 scanner onto the dashboard (currently logged only).

### 2-E: Metric Tooltips

- [x] New `MetricTooltip.tsx` component: `ⓘ` icon that shows a CSS-only hover card with term name, plain-English definition, and good/bad benchmark. No JS library dependency.
- [x] Apply to: IR, Max Drawdown, DD Duration, Sharpe 30d, Alpha vs Nifty (BacktestPanel); Beta (StatStrip + Strategy A panel); Score column (Strategy B holdings table).

### 2-F: Strategy C Research Storytelling

- [x] "What Would This Have Earned?" card in Best Config: user-configurable capital input, derived ₹ avg daily net P&L, cost drag, worst day, max drawdown, projected monthly/annual. Footnote: "* Linear projection only. No compounding, no regime change, no execution risk." (Component pre-built in `WhatWouldThisEarnCard.tsx` — wires into Strategy C panel in Priority 7.)
- [x] `story` column in JARVIS leaderboard: auto-generated one-liner from config + results (e.g. "VWAP pullback long, EMA-X short · 3% stop · 61% win days (test) · cost drag 18%"). Train-test gap warning if gap > 10pp. Cost drag warning if > 40%. (`buildStory()` in `StrategyCPanel.tsx`; red ⚠ chips for gap > 10pp and cost drag > 40%.)

### 2-G: Strategy D Investment Thesis Cards

- [x] Per-stock detail page: score decomposition table, filing evidence panel (exact PDF sentences), management quote highlight, "what changed this quarter" delta. (Component pre-built in `BrahmaStockCard.tsx` — wires into Strategy D panel in Priority 7B.)
- [x] "Hypothetical Allocation" sub-panel: user-configurable capital, equal-weight or score-proportional mode, output table (Stock / Score / Category / Weight / ₹ Allocated / Approx Qty / CMP). Disclaimer below: "Hypothetical research scenario. Not a buy recommendation." (`HypotheticalAllocationPanel` in `BrahmaStockCard.tsx`.)
- [x] Collapsible "How is the Infrastructure Score calculated?" section above leaderboard. (Toggle button + formula card + 4-component breakdown grid in `StrategyDPanel.tsx`.)

---

## Priority 3 — Live Execution (Strategy B Goes Live)

*Strategy B deploys real capital. Do not start this until Priority 0, 1, and 2 are complete.*

- [x] **Async Zerodha Kite Connect Client**
  - [x] Session instantiation via `kiteconnect`. (`backend/execution/kite_client.py`)
  - [x] Headless Playwright TOTP automation → fetch `request_token`. (in `kite_client.py`)
  - [x] Daily morning cron: renew production `access_token` automatically. (`backend/scheduler.py` — `job_renew_access_token` @ 06:00 IST)
- [x] **Dual Execution Router** (`backend/execution/router.py` + `paper_matcher.py`)
  - [x] Route 1 (Strategy B, live): `kite.place_order()`, `PRODUCT_CNC` only.
  - [x] Route 2 (Strategy A, paper): bypass live backend entirely; in-memory virtual order matcher. (`PaperMatcher`)
- [x] **Capital Accumulation Ledger** (`backend/execution/capital_ledger.py`)
  - [x] `record_event()` logs seed/topup/withdrawal to `capital_ledger_entries` DB table.
  - [x] `get_summary()` derives all dashboard capital fields. `/capital/topup` SSE endpoint wired.
- [x] **Defensive Risk Gatekeeper** (`backend/risk/gatekeeper.py`)
  - [x] Volatility Ceiling Trigger: rolling 14-day annualised vol > threshold → BLOCK.
  - [x] Volatility-adjusted Kelly Criterion sizing (Half-Kelly for live capital).
  - [x] Dashboard: risk gatekeeper SSE panel live-wired — `lastGatekeeperState` → `miscState.volRows` → `RiskGatekeeper.tsx`.
- [x] **NAV Backfill on Startup** (`backend/strategy_b/nav.py`): detects gaps in `data/portfolios/nav_history.json`; reconstructs missing NAV from holdings × adjusted_prices. Skips weekends/holidays automatically.
- [x] **Strategy B Live Trade Notifications**: Telegram message on each CNC order placed (symbol, qty, price, order type) and on each exit/sell. `backend/notifier.py` created; `notify_strategy_b_order()` called from `execution/router.py` after every `_route_live()` result (success and rejection). Reuses `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`; fallback to log-only if unconfigured.

---

## Priority 4 — Strategy B Signal Enhancements

*Strengthen the live-capital strategy with three new signal layers before starting new strategies.*

### 4-A: Dharma Legend Convergence Layer

*What it adds:* legendary investor conviction (Rakesh Jhunjhunwala, Vijay Kedia, Dolly Khanna, Ashish Kacholia, Radhakishan Damani) + Buffett quality score as new Elastic-Net features. See STRATEGY_GUIDE.md § Strategy B.

- [x] Create `backend/strategy_b/dharma.py`: `compute_dharma_score(symbol) -> float` (0–1). Buffett sub-score (6 pts: ROE, D/E, P/E, FCF, Promoter %, EPS growth, normalised to [0,1]). Legend holding sub-score (5 pts, one per legendary investor with a current holding). Final = 0.6 × buffett + 0.4 × legend.
- [x] Create `data/config/legend_holdings.json`: manually populated quarterly from SEBI disclosures. Schema: `{ "RJ": ["TITAN", ...], "VK": [...], "DK": [...], "AK": [...], "RD": [...] }`.
- [x] Add `dharma_score` to `StockFeatures` dataclass and `_FEATURE_NAMES` in scorer. Log its coefficient after each Elastic-Net fit.

### 4-B: Smart Money / FII Signal

*What it adds:* FII net buy/sell flow as an institutional confirmation signal for Strategy B holdings.

- [x] Create `backend/strategy_b/smart_money.py`: `fetch_fii_signals() -> dict[str, float]` — scrape NSE bulk deal CSV (daily post-market); compute rolling 20-day net FII buy volume per symbol as a z-score.
- [x] Add `fii_z_score` to `StockFeatures` and `_FEATURE_NAMES`. Cache the bulk deal CSV with 24h TTL.

### 4-C: Kelly Criterion Position Sizer

*What it adds:* position sizes scaled by edge (win rate × payoff ratio) instead of equal weight within the top 15. See STRATEGY_GUIDE.md for the formula.

- [x] Add `compute_kelly_weights(scored_stocks, backtest_stats) -> dict[str, float]` to `backend/strategy_b/rebalancer.py`. Half-Kelly (`f*/2`) for live use. Normalise to sum to 1.0; cap any stock at 15%.
- [x] Fall back to equal weight if backtest stats are unavailable; log the fallback.
- [x] Expose `kelly_fraction` per holding in `StrategyBSnapshot` and the dashboard holdings table.

---

## Priority 5 — Strategy E: Medallion-X (Statistical Arbitrage, Paper Only)

*New fully isolated strategy. Paper only. See STRATEGY_GUIDE.md § Strategy E for what this does and which pairs are validated.*

**Safety rule:** Strategy E must never place a live order. Enforce in code, not convention. Integration test mandatory.

### E-Phase 1: Cointegration Scanner

- [x] Create `backend/strategy_e/cointegration.py`: `scan_pairs(min_sharpe=0.2) -> list[PairConfig]`. Engle-Granger two-step test across NSE universe. Filter: p-value ≤ 0.05, OOS Sharpe ≥ min_sharpe, half-life 5–60 days. Returns `PairConfig(symbol_a, symbol_b, hedge_ratio, half_life, oos_sharpe, entry_z, exit_z, stop_z)`.
- [x] Seed `data/config/strategy_e_pairs.json` with the 7 validated pairs from QuantCru (JINDALSTEL/TATASTEEL, BANKBARODA/CANBK, JINDALSTEL/SAIL, IRCON/IRFC, BANKINDIA/SBIN, IRCON/RVNL, NMDC/TATASTEEL).
- [x] Run scanner weekly (cointegration is slow-moving; daily is wasteful).
- [x] **Weekly cointegration health re-check:** re-run Engle-Granger on each deployed pair in `strategy_e_pairs.json` using last 126 trading days; emit a `coint_health` SSE warning event and write `data/signals/coint_health_latest.json` if p-value > 0.10 for any pair. Schedule Sunday 20:00 IST in `scheduler.py`. Without this, Strategy E silently continues trading a pair that has stopped mean-reverting.

### E-Phase 2: Daily Z-Score Signal Engine

- [x] Create `backend/strategy_e/signals.py`: `compute_signals(pairs) -> list[PairSignal]`. For each pair: load last `4 × half_life` days; compute spread = close_a − hedge_ratio × close_b; z-score = (spread − rolling_mean) / rolling_std. Signal: `LONG_A_SHORT_B` if z < −entry_z, `SHORT_A_LONG_B` if z > +entry_z, `EXIT` if |z| < exit_z, `STOP` if |z| > stop_z.
- [x] Run daily at 16:00 IST after L1 data refresh.
- [x] **Lock hedge ratio to pre-computed value:** always read `hedge_ratio` from `data/config/strategy_e_pairs.json` (frozen at training time) — never recompute from live price history. Add `params_computed_through` date field to each pair entry; log a warning if > 180 days old. Recomputing live introduces look-ahead bias and can silently flip pair direction.

### E-Phase 3: Paper Position Tracker

- [x] Create `backend/strategy_e/paper_tracker.py`: maintain open paper positions in `strategy_e_positions` DB table (pair_id, side, entry_date, entry_spread, entry_z, current_z, unrealised_pnl, status).
- [x] Apply F&O cost model: brokerage, STT, exchange charges, GST per leg. Create `backend/strategy_e/fo_mechanics.py` (ported from QuantCru `task6_fo_mechanics.py`).
- [x] Module-level guard: `STRATEGY_E_LIVE_ORDERS_ENABLED = False`; any broker endpoint call raises `RuntimeError`.
- [x] **Outcome recording on paper close:** on every auto-close (exit_z / stop_z / time_stop), append `{pair_id, entry_date, exit_date, entry_z, exit_z, pnl_pct, exit_reason}` to `data/signals/strategy_e_outcomes.json`. Builds an out-of-sample performance record automatically — without it, closed trades are lost and there is no way to validate that the strategy is working over time.

### E-Phase 4: Pipeline & Safety Test

- [x] Create `backend/strategy_e/pipeline.py`: scanner → signals → paper tracker; emit SSE stage events.
- [x] Write `backend/tests/test_strategy_e_safety.py`: assert zero network calls to any broker order endpoint under any input to `run_strategy_e()`.
- [x] **Paper trade notifications**: Telegram message on auto-enter ("PAPER ENTER: {pair} z=…") and auto-exit ("PAPER EXIT: {pair} | Reason: {reason} | P&L: …"). `notify_strategy_e_enter()` and `notify_strategy_e_exit()` in `backend/notifier.py`; wired into `strategy_e/paper_tracker.py` `open_position()` and `close_position()`. Fallback to log-only if unconfigured.

---

## Priority 6 — Cross-Strategy Intelligence Layer

*Requires Strategies A, B, and E to be generating signals before this layer is meaningful.*

### 6-A: Macro Policy-X Sector Scoring

*What it adds:* a shared sector regime filter that all strategies can read. See STRATEGY_GUIDE.md § Macro.*

- [x] Create `backend/macro/sector_scores.py`: `compute_sector_scores() -> dict[str, SectorScore]`. Scoring: RBI repo stance (4 pts), Union Budget capex to sector (3 pts), PLI scheme active (2 pts), trailing 3-month sector index momentum z-score (1 pt).
- [x] Seed `data/config/macro_policy.json` with current values (repo 6.25%, neutral stance). Include `last_updated` date — show staleness warning on dashboard if > 90 days old.
- [x] Output `data/signals/sector_regime.json` daily: `{ sector: { score, label, rbi_pts, budget_pts, pli_pts, momentum_pts } }`.
- [x] Wire into Strategy A: flag NEGATIVE-sector stocks in OVB scanner dashboard output.
- [x] Wire into Strategy B rebalancer: ±5% weight cap tilt by sector label.
- [x] Wire into Strategy E: 0.5× position-size multiplier on new entries for pairs where both legs are in a NEGATIVE sector.
- [x] Quarterly update reminder: add `last_updated` check; warn if stale after RBI MPC meeting or Union Budget.

### 6-B: Unified Conviction Engine

*What it adds:* cross-strategy agreement scoring. See STRATEGY_GUIDE.md § Conviction Engine.*

- [x] Create `backend/conviction/engine.py`: `compute_conviction(symbol) -> ConvictionResult`. Collect votes from Strategy A (residual signal), Strategy B (top-15 rank), Strategy E (any pair containing this symbol), Macro (sector label). Tier: 3–4 votes = HIGH, 2 = MEDIUM, 1 = LOW.
- [x] Read-only — never places orders. Advisory output only.
- [x] Run daily after all strategy pipelines complete (A → B → E → Macro → Conviction).
- [x] Emit `conviction` SSE event with top-10 HIGH-conviction symbols after each run.

### 6-C: Daily Brief — AI Research Layer

*What it adds:* weekday pre-market AI-synthesized research brief for every name in the active universe. See STRATEGY_GUIDE.md § Daily Brief.*

**Hard boundaries:** no broker API calls; DB role is SELECT-only on execution tables; no execution engine reads from `research_*` tables.

**Input universe:** Strategy B top-15 + Strategy E active pairs (both legs) + manually added watchlist.
**Estimated cost:** ~30 symbols × 20 weekdays/month = ~600 API calls/month on `claude-sonnet-4-6`.

- [x] **DB-Phase 0 — Guardrails:** confirm canonical universe table; create `research_layer` Postgres role (SELECT on universe/prices, INSERT/SELECT on `research_*`, no access to execution tables); add Anthropic API key to `.env.example`; document hard boundaries in `CLAUDE.md`.
- [x] **DB-Phase 1 — Schema:** create `research_briefs` table (id, symbol, brief_date, generated_at, summary, bull_case, bear_case, risk_flags jsonb, thesis_status enum, confidence int 1–5, sources_used jsonb, raw_model_output jsonb). Create `research_brief_runs` table (run-level audit log: date, start/end time, symbols processed/failed, estimated tokens, errors).
- [x] **DB-Phase 1 — Data layer:** write `backend/research/db.py`: `get_universe_symbols()`, `save_brief()`, `get_latest_brief()`, `get_brief_history(symbol, n_days)`.
- [x] **DB-Phase 2 — Ingest:** price/volume context from L1 `adjusted_prices` table (not Kite Connect). NSE corporate announcements feed. Optional news via Tavily/Brave Search API (`.env`-gated; skip gracefully if no key). Earnings flag from `fundamentals` table. Build `backend/research/ingest.py` returning a single context bundle per symbol.
- [x] **DB-Phase 3 — Agent:** system prompt requiring: both bull and bear case, stated assumptions, "not a trade recommendation" in summary, strict JSON output only. Implement `backend/research/agent.py`: call `claude-sonnet-4-6`, validate JSON, retry once on malformed output. Thesis-comparison step: feed prior brief back into prompt and ask "what changed."
- [x] **DB-Phase 4 — Scheduler:** `backend/research/run_daily_brief.py` — loop universe symbols, ingest → agent → save → write audit row. Schedule weekday-only at 07:00 IST in `scheduler.py`. Per-symbol try/except; 1s rate-limit between calls. Manual trigger: `--symbol TICKER` CLI flag.
- [x] **DB-Phase 5 — Dashboard:** "Research" tab in `NAV_TABS`. Persistent `ADVISORY · NOT WIRED TO EXECUTION` badge. Universe-level view: sortable table with thesis_status color-coded badge; highlight rows where status changed from prior day. Per-symbol card with expandable bull/bear case, risk flags, sources, timestamp. History view: thesis evolution over time. Manual regenerate button per symbol.
- [x] **DB-Phase 6 — Quality Tracking (mandatory, 2 weeks after Phase 5):** add `human_rating` column (`useful` / `noise` / `wrong` / `unrated`). Add directional accuracy query (did `weakening`/`broken` precede a 5-day price decline?). Surface as "Research Layer Calibration" sub-panel updated weekly. Review accuracy after 2 weeks; revisit prompt if < 55% directional accuracy. (`get_directional_accuracy()` in `research/db.py`; `GET /research/calibration` in `sse_server.py`; live calibration state in `ResearchPanel.tsx` — shows AWAITING DATA / OPERATIONAL / BELOW THRESHOLD.)

---

## Priority 7 — Complete Remaining Strategies

### 7-A: Strategy C — JARVIS Intraday Backtester (Phases 2–7 + Frontend)

*See TASKS_JARVIS_BACKTESTER.md for full spec. See STRATEGY_GUIDE.md § Strategy C for what this does.*

**Phase 2: Data Fetchers**
- [x] `fetch_stock_candles_5m.py` — V3 historical + intraday endpoints; chunked fetch with 401/429/400 handling; recursive date-range bisection; per-symbol CSV + combined `all_candles.csv`.
- [x] `fetch_midcap150_candles.py` — V2 pattern for `NSE_INDEX|NIFTY MIDCAP 150`.
- [x] Both: emit pipeline status events; mask `ACCESS_TOKEN` in all logs.
- [x] Fetch ≥ 5 months history for walk-forward folds.

**Phase 3: Backtest Engine**
- [x] `backtest_engine.py` exposing `run_backtest(params, date_subset=None) -> dict`: `SymHistory`, `RegimeTracker`, entry signal functions (VWAP pullback, EMA crossover, ORB, range fade), `PositionManager`, `_load_data` with module-level cache, `_compute_metrics`.
- [x] `date_subset` parameter — walk-forward hook.
- [x] Signal-ranked entry selection (distance past trigger / ATR, strongest-first).
- [x] Per-day status callback for frontend progress bar.

**Phase 3a: Cost & Fill Realism (mandatory)**
- [x] `compute_costs()` — brokerage, STT, exchange charges, SEBI fee, GST, stamp duty. Rates in `COSTS` config block with source comments.
- [x] Store `gross_pnl` and `net_pnl`; all downstream metrics use `net_pnl`.
- [x] `slippage()` — `max(min_ticks, k × recent_ATR) × liquidity_multiplier`.
- [x] Conservative fills: stops/targets at adverse slippage. `costs_enabled` / `slippage_enabled` flags (default True).

**Phase 4: Optuna Sweep + Excel Report**
- [x] `optuna_sweep.py` — full parameter search, TPE sampler seed=42, pre-loaded cached data.
- [x] Objective = average OOS `win_days_pct` on after-cost daily PnL.
- [x] 6-sheet Excel workbook (All Trials, Daily PnL Heatmap, Raw Data, Top-N Condensed, Param Correlations, Best Config). All PnL columns net.
- [x] Raw CSV companion.

**Phase 5: Walk-Forward Validation**
- [x] Rolling folds: contiguous train → test windows (6-week train / 3-week test). Fold count as named constants.
- [x] Per trial: `train_win_days_pct`, `test_win_days_pct` (avg across folds), train−test gap. Leaderboard ranks by test metric.

**Phase 5a: Robustness Gate + Null Benchmark**
- [x] Parameter perturbation ±10%; Monte Carlo bootstrap 1,000 resamples → 5th–95th percentile band.
- [x] Label: "Best Config" (green) or "Unstable — do not trust" (red).
- [x] Null benchmark: random-entry variant under identical regime gating.

**Phase 6: Disclaimers**
- [x] Excel Best Config footer disclaimer.
- [x] Frontend panel persistent non-dismissible disclaimer.
- [x] Script docstrings: never commit `ACCESS_TOKEN`.

**Phase 7: Pipeline Wiring**
- [x] Add Strategy C stage sequence to Pipeline Monitor: Watchlist Load → Stock Fetch → Index Fetch → Walk-Forward Sweep → Robustness Check → Report Ready.
- [x] Manual CLI trigger only; not on A/B auto-cron.

**Frontend Panel**
- [x] Pipeline stage chips, live fetch progress, live sweep progress, leaderboard (top 20, sortable), Best Config detail card (params, train/test, robustness label, Monte Carlo band), null-benchmark callout, daily PnL heatmap, param correlation table, download links (.xlsx + raw .csv).
- [x] Persistent disclaimer, token-status indicator.
- [x] No live order entry, no "deploy this config" button.

### 7-B: Strategy D — Brahma-AI (Phases 1–5)

*See TASKS_BRAHMAAI.md for full spec. See STRATEGY_GUIDE.md § Strategy D for what this does.*

**Phase 1: Data Ingestion**
- [x] Corporate Announcement Scraper (BSE/NSE): daily at 16:30 IST; filter Capital Goods / Power / Electrical Equipment / Industrial Construction / Real Estate; download PDFs.
- [x] Regulatory & Industry Intelligence Feed: CEA reports, Ministry of Power circulars, JLL/CBRE India data centre market reports.
- [x] Fundamental Financial Data Sync: P/E, D/E, TTM Revenue Growth, Market Cap via yfinance; daily cron.

**Phase 2: LLM Extraction**
- [x] Document parsing: `pypdf` / `pdfplumber` / `Marker`; semantic chunking via LangChain or LlamaIndex.
- [x] Structured LLM extraction agent (Claude API, JSON mode): schema — `datacenter_exposure` (bool), `capacity_mw_announced` (int), `order_book_cr` (float), `bottleneck_category` (enum), `confidence_score` (float).
- [x] Data validation + PostgreSQL/SQLite persistence; strict validation for corrupt LLM outputs.

**Phase 3: Scoring & Anti-Hype Engine**
- [x] Infrastructure Score = (Order Book Growth YoY × Capex Allocation) ÷ Trailing P/E. Recalculates daily.
- [x] Anti-Hype filter: flag "High Hype Risk" if AI mentions > 5 AND zero physical capex AND P/E > 80.

**Phase 4: Frontend Dashboard**
- [x] FastAPI endpoints: `/api/v1/stocks`, `/api/v1/stocks/{ticker}/filings`.
- [x] Core dashboard: The Leaderboard (sortable by Infrastructure Score), The Bottleneck Map (sector concentration), The Anti-Hype Wall.
- [x] AI-generated briefings: per-stock filing evidence and management quote highlights.

**Phase 5: Automation & Alerts**
- [x] Workflow orchestration: daily at 18:00 IST. (`job_brahma_pipeline` added to `scheduler.py`.)
- [x] Telegram/webhook alerts: order_book_cr grows > 30%, or datacenter_exposure flips True. (`notify_brahma_alert()` in `backend/notifier.py`; `_fire_brahma_alerts()` wired into `strategy_d/scoring.py`.)

---

## Priority 8 — New Dashboard Panels (QuantCru Integration Frontend)

*Wire all new strategy and intelligence signals into the dashboard. No new backend logic here.*

- [x] **Strategy E Panel** (`frontend/src/components/StrategyEPanel.tsx`): context strip with `PAPER ONLY` badge; active pairs table (Pair / Z-Score / Signal color-coded / Half-Life / OOS Sharpe / Paper P&L); paper position log; **PSU concentration warning chip** ("⚠ 5/7 pairs are PSU-linked — correlated policy risk on election/disinvestment/merger events — not modelled in backtest"); **cointegration health indicator** per pair — amber chip if `coint_health_latest.json` shows p-value > 0.10 for that pair.
- [x] **Macro Sector Scorecard Panel** (`frontend/src/components/MacroPanel.tsx`): sector table (Sector / Score / Label color-coded / RBI pts / Budget pts / PLI pts / Momentum pts); staleness warning if macro_policy.json last_updated > 90 days.
- [x] **Conviction Summary Panel** (`frontend/src/components/ConvictionPanel.tsx`): top-10 HIGH-conviction symbols with tier badge, agreeing/conflicting strategy list, disclaimer: "Advisory only — conviction scores do not trigger orders."
- [x] **Stock Intelligence Feed** (`frontend/src/components/StockIntelPanel.tsx`): searchable by symbol; next earnings countdown, ex-div countdown, last 5 news headlines. Accessible from Strategy B holdings table row click.
- [x] **Panic-X Alert Strip** (embedded in `StrategyBPanel`): amber banner listing Strategy B holdings that dropped ≥8% on ≥3× volume today. Empty state: "No Strategy B holdings in panic territory." No trade signal — informational only.
- [x] **Scheduler Status Card** (`frontend/src/components/SchedulerStatusCard.tsx`): last run time + next scheduled run for each job (EOD data refresh, EOD cycle, weekly coint health check, daily brief); recent auto-actions log (last 10 lines from `data/logs/scheduler.log`). API: `GET /api/scheduler/status`. Placed on Overview tab or as a collapsible panel in the sidebar.
- [x] **Strategy B CSV Import** (`backend/routes/portfolio.py` + Strategy B panel): `POST /api/strategy_b/holdings/import` — upload CSV (columns: symbol, quantity, avg_buy_price, buy_date); show preview before commit. Useful for seeding holdings from a broker statement export without manual entry.
- [x] **Strategy B CSV Export** (`backend/routes/portfolio.py`): `GET /api/strategy_b/holdings/export` — download current holdings as CSV (symbol, quantity, avg_buy_price, buy_date, current_price, unrealised_pnl). Export button in the Strategy B holdings table footer.

---

## Priority 9 — Production Hardening & Polish

### 9-A: Architecture Audit — Nice-to-Have

- [x] **Add `mypy.ini` with `strict = true`** and run in pre-commit hook. (`backend/mypy.ini`; `backend/requirements-dev.txt`; `.pre-commit-config.yaml` with ruff + mypy + pre-commit-hooks.)
- [x] **Add Sentry for frontend error capture.** (`@sentry/react` in `package.json`; `Sentry.init()` in `main.tsx` gated on `VITE_SENTRY_DSN`; documented in `.env.example`.)
- [x] **Restrict `/demo` endpoint to localhost-only.** (HTTP 403 for any caller outside `127.0.0.1` / `::1`.)
- [x] **Add DB connection health-check on SSE server startup.** (`SELECT 1` in `lifespan()`; raises `RuntimeError` with clear message if DB unavailable.)
- [x] **Structured logging throughout Strategy C CLI.** (Already consistent: all modules use `logging.getLogger(__name__)` with `%(asctime)s  %(levelname)-8s  %(message)s` format in `__main__` blocks.)
- [x] **Add `CHANGELOG.md` linked to git commits.** (`CHANGELOG.md` at project root.)
- [x] **Add `Dockerfile` and `docker-compose.yml`** for local dev. (Multi-stage Dockerfile; `docker-compose.yml` with postgres + backend + frontend dev profile.)

### 9-B: Containerization & Testing (Phase 5)

- [x] **Docker:** multi-stage Dockerfile, Debian-slim, Python 3.11, pre-compiled `numpy`/`scipy`/`scikit-learn`.
- [x] **Isolated routing unit tests:**
  - [x] Assert Strategy A never emits a network payload to a live broker endpoint.
  - [x] Assert Strategy B only transacts valid CNC delivery orders.
  - [x] Assert Strategy E never emits a network payload to any broker endpoint.
- [x] **Resilient stream validation:** auto-reconnect on `KiteTicker` WebSocket without corrupting portfolio state. Dashboard connection-status indicator reflects reconnects.

### 9-C: Polish & Wiring (Phase 6)

- [x] Wire every backend stage to emit pub/sub status events (Phase 0 infra pattern).
- [x] End-to-end smoke test: cold start → data sync → backtest → paper trade → dashboard reflects all live.
- [x] Write `SESSION.md` template and first full entry.

---

## Priority 10 — Portfolio View

*Cross-strategy portfolio summary. This project is market analysis and strategy research only — no personal wealth, liabilities, or cashflow tracking. The Portfolio tab shows which strategy is holding which stock, how much each strategy is making, and a unified activity log.*

- [x] **Portfolio tab** in `NAV_TABS` (replaces any personal finance scope). Component: `frontend/src/components/PortfolioPanel.tsx`.
- [x] **Strategy allocation grid**: one card per strategy (A/B/C/D/E) — type badge, capital deployed / notional, P&L, key stats.
- [x] **Strategy B holdings detail table**: stock, EN score, weight, qty, avg buy, last price, ₹ invested, ₹ current value, P&L, Half-Kelly — with footer totals.
- [x] **Strategy E active paper positions table**: pair, side, entry/current z-score, paper P&L, status. Only shown when positions exist.
- [x] **Unified strategy activity log**: scrollable log feed (newest first) across all strategy pipelines.

---

## Priority 11 — Foundation Model Forecast Overlays (Gate-Dependent)

*Research-gated — do NOT build any overlay until the gate test below proves FM signals improve OOS Sharpe over the baseline for Strategy E. If the gate fails, stop — this entire block is skipped.*

- [x] **Gate test** (`backend/strategy_e/fm_backtest_gate.py`): walk-forward comparison across five variants — V0 baseline (Strategy E as-is), V1 (+TimesFM spread direction vote), V2 (+Kronos volatility-regime vote), V3 (Chronos-2 modulates position size only, no new vote), V4 (all combined). Gate: V4 OOS Sharpe must exceed V0. Write results to `research/fm_gate_results.csv`. **Stop here if V4 ≤ V0.**
- [x] **TimesFM spread forecaster** *(only if V1 > V0)*: feed last 512 days of spread → 5-day directional forecast + confidence. `backend/strategy_e/forecast_timesfm.py`. Install: `pip install timesfm[torch]`. Falls back to AR(5) proxy when package not installed.
- [x] **Chronos-2 uncertainty quantifier** *(only if V3 > V0)*: 10th/50th/90th percentile spread forecast; wide band → reduce position size to half, narrow band → full size. `backend/strategy_e/forecast_chronos2.py`. Install: `pip install chronos-forecasting`. Falls back to bootstrap quantile proxy.
- [x] **Kronos K-line forecaster** *(only if V2 > V0)*: OHLCV K-lines for both pair legs → next-day close + volatility range. `backend/strategy_e/forecast_kronos.py`. Install: `git clone https://github.com/shiyu-coder/Kronos`. Falls back to EWMA vol-regime proxy.
- [x] **Frontend forecast overlays** *(only if gate passed)*: SpreadChart SVG component with TimesFM dashed forecast line, Chronos-2 grey uncertainty cone, Kronos high-vol tint on Strategy E panel. Gate badge shows PASS/FAIL. Daily FM forecast generated by `fm_daily_forecasts.py` → `research/fm_forecasts.json` → `/api/strategy_e/fm_overlays`.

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
