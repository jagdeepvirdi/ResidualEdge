# TASKS_ARCHIVE.md — Residual Edge Completed Work

Tasks moved here once verified complete. Do not delete — this is the project's build history.

---

## Phase 0: Frontend Foundation ✅ (completed ~2026-06-17)

- [x] Scaffold React/Vite app with navy/gold theme (`design/theme.json` from Claude Design output or `SuperDesign.txt` palette).
- [x] Stand up local pub/sub server (SSE) that backend stages publish status events to.
- [x] Build Pipeline Monitor panel: status chips per stage (idle/running/done/error), last-run timestamp, rows processed.
- [x] Build Live Log Stream panel: monospace, auto-scroll, color-coded by level.
- [x] Stub all data panels (P&L, holdings, ledger) with mock data so layout is testable before backend exists.

---

## Phase 1: Data Ingestion, Sanitization & Preprocessing Pipeline ✅ (completed ~2026-06-17)

- [x] **Survivorship Bias Mitigation Layer**
  - [x] Build historical data store covering delisted/suspended/merged equities, 2016–2026.
  - [x] Emit pipeline status events on ingestion start/progress/complete.
- [x] **Corporate Action Normalizer & Dividend Ledger**
  - [x] Automated retrospective price adjustment for splits, bonuses, rights issues.
  - [x] Dividend Tracking Ledger: register Ex-Date, flag cash credit on Payout Date.
- [x] **Log-Normal Scale Transformation Layer**
  - [x] Isolate right-tailed variables (Market Cap, Avg Daily Traded Value, Volume).
  - [x] Apply log-normalizing transform before regression-layer exposure.
- [x] **Omitted Variable Bias (OVB) Scanner**
  - [x] Rolling regressions: short-form params vs. expanded macro feature set.
  - [x] Track OVB = β_short − β_long across market regimes; flag leakages.

---

## Phase 2: Alpha Strategy Implementation ✅ (completed ~2026-06-17)

### Strategy A — Idiosyncratic Residual Engine
- [x] Implement Successive Orthogonalization: regress asset returns against Nifty 50 + sector index to extract idiosyncratic residual.
- [x] Track statistical outliers vs. historical zero-mean thresholds.
- [x] Generate long (positive residual) + matching index short signals.
- [x] Enforce portfolio beta constraint within ±0.15.
- [x] Dashboard: live residual/outlier chart, beta gauge.

### Strategy B — Saturated Capital Compounder
- [x] Implement Elastic-Net regularization optimizer for dividend safety / cash flow reliability / longevity.
- [x] Coordinate descent solver: Lasso suppression of noisy params + Ridge preservation of stability scores.
- [x] Rebalance logic: select & weight top 15 ranked cash compounders.
- [x] Dashboard: ranked holdings table with Elastic-Net score column.

---

## Phase 3: Unified Multi-Asset Backtesting Engine ✅ (completed ~2026-06-17)

- [x] **State Matrix:** immutable NumPy/Pandas structure — timestamps × asset OHLCV + corporate actions + allocations.
- [x] **Transaction Cost & Slippage Modeler:**
  - [x] 0.1% STT on delivery cash legs + exchange fees + GST.
  - [x] Slippage penalty (0.02%–0.05%) scaled against rolling 30-day volume liquidity.
- [x] **Analytics Arbiter:**
  - [x] Side-by-side performance report, Strategy A vs. Strategy B.
  - [x] Compute Information Ratio, max drawdown duration, rolling 30-day Sharpe, alpha vs. Nifty 50.
  - [x] Dashboard: backtest results panel (charts + stat tiles).

---

## Strategy C — Phase 1: Watchlist ✅ (completed ~2026-06-17)

- [x] Generate `v4_symbols_hybrid.json` — ~200 NSE equities (Nifty 50 + Next 50 + Midcap 150 subset + high-volume F&O names).
- [x] Source token/ISIN from Upstox instrument master.
- [x] Flag stale ISINs (demerger/rename/delisting) for manual review.
- [x] Record per-symbol liquidity tier (median daily turnover / 1-min volume).
- [x] Emit watchlist-load status event for Pipeline Monitor.

---

## Priority 0 — Critical Bugs ✅ (completed ~2026-06-21)

- [x] **Remove hardcoded capital figures from `StrategyBPanel`.** Replace with `[awaiting data]` placeholders wired to props. The dashboard must never display fabricated numbers as if they are live.
- [x] **Write Strategy A zero-broker-call integration test.** File: `backend/tests/test_strategy_a_safety.py`. Assert zero network calls to any Kite order endpoint under any input to `run_strategy_a()`.
- [x] **Fix divide-by-zero in `publisher.py` `publish_strategy_b_state()`.** `h.notional / h.current_price` crashes on stale/delisted prices. Guard with `if h.current_price` before division; default to 0 qty.
- [x] **Add shared-secret validation to SSE POST endpoints.** `/publish`, `/publish/strategy_a`, `/publish/strategy_b`, `/publish/backtest` are open to the network. Add `X-Internal-Token` header check against an env var.
- [x] **Create `.env.example`.** Every variable in `config.py` needs a placeholder value and a one-line comment.
- [x] **Add `[MOCK]` / `[LIVE]` data-source badge to the dashboard.** Show a persistent `MOCK DATA` badge (top-right of StatStrip) until the first real SSE event arrives, then switch to `LIVE`.

---

## Priority 1 — Infrastructure Foundation ✅ (completed ~2026-06-21)

### 1-A: Data Spine — NSE Bulk OHLCV Downloader

- [x] **Extend `ohlcv_fetcher.py`** with `fetch_nse_universe()`: download 2-year daily OHLCV for all symbols in the `equities` table; chunked fetch with retry/backoff; store into `adjusted_prices` via `db/upsert.py`.
- [x] **Add SSL/TLS session workaround for Windows** (port `curl_cffi` session approach — Windows yfinance requests fail without it).
- [x] **Add `fetch_fundamentals()` function**: ROE, D/E, P/E, FCF yield, Promoter %, EPS growth (5yr) per symbol via yfinance. Store in a new `fundamentals` table.
- [x] **Emit pipeline status events** on start / per-symbol progress / complete / error.
- [x] **Add `NIFTY_500_UNIVERSE` constant to `config.py`** — canonical ticker list; update quarterly.
- [x] **Smoke test:** assert after a full fetch that `adjusted_prices` contains ≥ 480 symbols with ≥ 200 rows each.

### 1-B: Backend Stability (Architecture Audit)

- [x] **Add Alembic for database migrations.**
- [x] **Cap SSE queue to `asyncio.Queue(maxsize=500)`** to prevent slow-client memory leak; drop oldest item on overflow.
- [x] **Make `publisher.py` non-blocking.** Switch `httpx.Client` (sync) to `httpx.AsyncClient` with `await`, or dispatch to `ThreadPoolExecutor`.
- [x] **Fix SSE multi-worker failure mode.** Module-level `_queues` list breaks with `uvicorn --workers 2`. Use Redis pub/sub fan-out, or enforce `--workers 1` and document the constraint.
- [x] **Add `n_outliers` and `n_symbols` to `AppState` in `types.ts`** and wire from the `strategy_a` SSE event handler.
- [x] **Wrap the React app in an `ErrorBoundary`.** A crash in `BacktestPanel` unmounts the entire dashboard. Show a per-panel fallback.
- [x] **Memoize `NavChart` path computations** with `useMemo` — 252 SVG path strings recomputed every 1s even when only P&L changed.
- [x] **Split `AppState` into high-frequency and low-frequency slices.** `tickState` on 1s; `strategyState` on SSE events; `logState` on 2.3s interval.
- [x] **Add `optuna`, `openpyxl` to `requirements.txt`** before Strategy C Phase 4 lands.
- [x] **Rename `useWebSocket.ts` → `useSSE.ts`** and update all references.
- [x] **Add `DataProvider` protocol/interface over yfinance.** Define an interface so it can be swapped for a licensed API without rewriting ingestion logic.
- [x] **Add visible survivorship-bias warning to `BacktestPanel`.**

---

## Priority 2 — Explainer & Context Layer ✅ (completed ~2026-06-21)

### 2-A: Global Disclaimer & About Tab

- [x] **Add `DISCLAIMER.md` content to the dashboard.** Persistent non-dismissible one-line disclaimer in the page footer; link opens full disclaimer in a modal.
- [x] **Add `'About'` tab to `NAV_TABS`**: system header, strategy cards for A/B/C/D/E and Daily Brief, metrics glossary, full disclaimer.

### 2-B: Per-Panel Context Strips

- [x] **Strategy A context strip:** Badge `PAPER — NO REAL CAPITAL AT RISK`. Residual orthogonalization description. Live stats.
- [x] **Strategy B context strip:** Badge `LIVE — CNC DELIVERY ONLY · NO MARGIN · NO DERIVATIVES`. Elastic-Net description. Live stats.
- [x] **Strategy C context strip:** Badge `RESEARCH ONLY — NO ORDERS EVER`. Optuna walk-forward description. Persistent disclaimer.
- [x] **Strategy D context strip:** Badge `READ-ONLY ANALYTICS — NO ORDERS`. LLM filing extraction description.
- [x] **Strategy E context strip:** Badge `PAPER — NO REAL CAPITAL AT RISK`. Cointegration pairs description.
- [x] **Backtest panel context strip:** Note that this is a static-allocation simulation, not walk-forward validated.

### 2-C: P&L Attribution Card

- [x] New component `frontend/src/components/PnlAttribution.tsx`: two-column layout (Strategy A paper | Strategy B live).
- [x] Wire into `App.tsx` on Overview and Strategy A/B tabs.
- [x] Add `pnl_a`, `pnl_b` fields to `AppState` (default 0).

### 2-D: Strategy B Capital Ledger Expansion

- [x] Add capital summary fields to `StrategyBSnapshot` and `StrategyBState`: `seed_capital`, `topups_total`, `total_invested`, `current_nav`, `idle_cash`, `unrealised_pnl`, `realised_pnl`, `dividend_income`, `total_return_pct`.
- [x] Render as two-column stat grid.
- [x] Add per-holding fields: `invested_rs`, `current_value_rs`, `qty`, `avg_buy_price`, `last_price`. Expand holdings table with footer totals row.
- [x] Add explainer above table.
- [x] Surface OVB flags from Phase 1 scanner onto the dashboard.

### 2-E: Metric Tooltips

- [x] New `MetricTooltip.tsx` component: `ⓘ` icon with CSS-only hover card. Applied to IR, Max Drawdown, DD Duration, Sharpe 30d, Alpha vs Nifty, Beta, Score.

### 2-F: Strategy C Research Storytelling

- [x] "What Would This Have Earned?" card in Best Config.
- [x] `story` column in JARVIS leaderboard with auto-generated one-liner. Train-test gap and cost drag warning chips.

### 2-G: Strategy D Investment Thesis Cards

- [x] Per-stock detail page: score decomposition, filing evidence panel, management quote, "what changed this quarter" delta.
- [x] "Hypothetical Allocation" sub-panel with disclaimer.
- [x] Collapsible "How is the Infrastructure Score calculated?" section.

---

## Priority 3 — Live Execution (Strategy B Goes Live) ✅ (completed ~2026-06-21)

- [x] **Async Zerodha Kite Connect Client** (`backend/execution/kite_client.py`): session instantiation, headless Playwright TOTP automation, daily morning cron token renewal.
- [x] **Dual Execution Router** (`backend/execution/router.py` + `paper_matcher.py`): Route 1 (Strategy B, live, PRODUCT_CNC only); Route 2 (Strategy A, paper, in-memory virtual order matcher).
- [x] **Capital Accumulation Ledger** (`backend/execution/capital_ledger.py`): `record_event()` logs seed/topup/withdrawal; `get_summary()` derives all dashboard capital fields.
- [x] **Defensive Risk Gatekeeper** (`backend/risk/gatekeeper.py`): Volatility Ceiling Trigger; Kelly Criterion sizing (Half-Kelly for live capital); dashboard SSE panel live-wired.
- [x] **NAV Backfill on Startup** (`backend/strategy_b/nav.py`): detects gaps in `data/portfolios/nav_history.json`; reconstructs missing NAV from holdings × adjusted_prices.
- [x] **Strategy B Live Trade Notifications**: Telegram message on each CNC order placed and on each exit/sell. `backend/notifier.py` created; wired into `execution/router.py`.

---

## Priority 4 — Strategy B Signal Enhancements ✅ (completed ~2026-06-21)

### 4-A: Dharma Legend Convergence Layer

- [x] Create `backend/strategy_b/dharma.py`: `compute_dharma_score(symbol) -> float` (0–1). Buffett sub-score (6 pts) + Legend holding sub-score (5 pts). Final = 0.6 × buffett + 0.4 × legend.
- [x] Create `data/config/legend_holdings.json`: manually populated quarterly from SEBI disclosures.
- [x] Add `dharma_score` to `StockFeatures` dataclass and `_FEATURE_NAMES` in scorer.

### 4-B: Smart Money / FII Signal

- [x] Create `backend/strategy_b/smart_money.py`: `fetch_fii_signals()` — scrape NSE bulk deal CSV; compute rolling 20-day net FII buy volume per symbol as a z-score.
- [x] Add `fii_z_score` to `StockFeatures` and `_FEATURE_NAMES`. Cache the bulk deal CSV with 24h TTL.

### 4-C: Kelly Criterion Position Sizer

- [x] Add `compute_kelly_weights(scored_stocks, backtest_stats) -> dict[str, float]` to `backend/strategy_b/rebalancer.py`. Half-Kelly for live use. Cap at 15%.
- [x] Fall back to equal weight if backtest stats are unavailable; log the fallback.
- [x] Expose `kelly_fraction` per holding in `StrategyBSnapshot` and the dashboard holdings table.

---

## Priority 5 — Strategy E: Medallion-X (Statistical Arbitrage, Paper Only) ✅ (completed ~2026-06-21)

### E-Phase 1: Cointegration Scanner

- [x] Create `backend/strategy_e/cointegration.py`: `scan_pairs(min_sharpe=0.2) -> list[PairConfig]`. Engle-Granger two-step test; filter: p-value ≤ 0.05, OOS Sharpe ≥ min_sharpe, half-life 5–60 days.
- [x] Seed `data/config/strategy_e_pairs.json` with the 7 validated pairs from QuantCru.
- [x] Run scanner weekly.
- [x] **Weekly cointegration health re-check:** re-run Engle-Granger; emit `coint_health` SSE warning; write `data/signals/coint_health_latest.json`. Schedule Sunday 20:00 IST.

### E-Phase 2: Daily Z-Score Signal Engine

- [x] Create `backend/strategy_e/signals.py`: `compute_signals(pairs) -> list[PairSignal]`. Spread z-score signals: LONG_A_SHORT_B / SHORT_A_LONG_B / EXIT / STOP.
- [x] Run daily at 16:00 IST after L1 data refresh.
- [x] **Lock hedge ratio to pre-computed value** from `data/config/strategy_e_pairs.json` (frozen at training time).

### E-Phase 3: Paper Position Tracker

- [x] Create `backend/strategy_e/paper_tracker.py`: maintain open paper positions in `strategy_e_positions` DB table.
- [x] Apply F&O cost model. Create `backend/strategy_e/fo_mechanics.py`.
- [x] Module-level guard: `STRATEGY_E_LIVE_ORDERS_ENABLED = False`.
- [x] **Outcome recording on paper close:** append to `data/signals/strategy_e_outcomes.json` on every auto-close.

### E-Phase 4: Pipeline & Safety Test

- [x] Create `backend/strategy_e/pipeline.py`: scanner → signals → paper tracker; emit SSE stage events.
- [x] Write `backend/tests/test_strategy_e_safety.py`: assert zero network calls to any broker order endpoint.
- [x] **Paper trade notifications**: Telegram on auto-enter and auto-exit. `notify_strategy_e_enter()` and `notify_strategy_e_exit()` in `backend/notifier.py`.

---

## Priority 6 — Cross-Strategy Intelligence Layer ✅ (completed ~2026-06-21)

### 6-A: Macro Policy-X Sector Scoring

- [x] Create `backend/macro/sector_scores.py`: `compute_sector_scores()`. Scoring: RBI repo stance (4 pts), Union Budget capex (3 pts), PLI scheme (2 pts), momentum z-score (1 pt).
- [x] Seed `data/config/macro_policy.json`. Include `last_updated` date — show staleness warning if > 90 days old.
- [x] Output `data/signals/sector_regime.json` daily.
- [x] Wire into Strategy A: flag NEGATIVE-sector stocks in OVB scanner.
- [x] Wire into Strategy B rebalancer: ±5% weight cap tilt by sector label.
- [x] Wire into Strategy E: 0.5× position-size multiplier on new entries in NEGATIVE sectors.
- [x] Quarterly update reminder.

### 6-B: Unified Conviction Engine

- [x] Create `backend/conviction/engine.py`: `compute_conviction(symbol) -> ConvictionResult`. Votes from Strategy A, B, E, Macro. Tier: 3–4 votes = HIGH, 2 = MEDIUM, 1 = LOW.
- [x] Read-only — never places orders.
- [x] Run daily after all strategy pipelines complete.
- [x] Emit `conviction` SSE event with top-10 HIGH-conviction symbols.

### 6-C: Daily Brief — AI Research Layer

- [x] **DB-Phase 0 — Guardrails:** `research_layer` Postgres role; Anthropic API key to `.env.example`; hard boundaries in `CLAUDE.md`.
- [x] **DB-Phase 1 — Schema:** `research_briefs` table; `research_brief_runs` audit log table.
- [x] **DB-Phase 1 — Data layer:** `backend/research/db.py`: `get_universe_symbols()`, `save_brief()`, `get_latest_brief()`, `get_brief_history()`.
- [x] **DB-Phase 2 — Ingest:** price/volume context, NSE corporate announcements, optional news API. `backend/research/ingest.py`.
- [x] **DB-Phase 3 — Agent:** `backend/research/agent.py`: call `claude-sonnet-4-6`, validate JSON, retry once on malformed output. Thesis-comparison step.
- [x] **DB-Phase 4 — Scheduler:** `backend/research/run_daily_brief.py` — weekday-only at 07:00 IST. Manual trigger via `--symbol TICKER`.
- [x] **DB-Phase 5 — Dashboard:** "Research" tab with `ADVISORY · NOT WIRED TO EXECUTION` badge, sortable brief table, per-symbol card, thesis evolution history.
- [x] **DB-Phase 6 — Quality Tracking:** `human_rating` column; directional accuracy query; "Research Layer Calibration" sub-panel.

---

## Priority 7 — Complete Remaining Strategies ✅ (completed ~2026-06-21)

### 7-A: Strategy C — JARVIS Intraday Backtester (Phases 2–7 + Frontend)

**Phase 2: Data Fetchers**
- [x] `fetch_stock_candles_5m.py` — V3 historical + intraday endpoints; chunked fetch; per-symbol CSV + combined `all_candles.csv`.
- [x] `fetch_midcap150_candles.py` — V2 pattern for `NSE_INDEX|NIFTY MIDCAP 150`.
- [x] Both: emit pipeline status events; mask `ACCESS_TOKEN` in all logs.
- [x] Fetch ≥ 5 months history for walk-forward folds.

**Phase 3: Backtest Engine**
- [x] `backtest_engine.py`: `SymHistory`, `RegimeTracker`, entry signal functions (VWAP pullback, EMA crossover, ORB, range fade), `PositionManager`, `_load_data` with module-level cache, `_compute_metrics`.
- [x] `date_subset` parameter — walk-forward hook.
- [x] Signal-ranked entry selection. Per-day status callback for frontend progress bar.

**Phase 3a: Cost & Fill Realism**
- [x] `compute_costs()` — brokerage, STT, exchange charges, SEBI fee, GST, stamp duty.
- [x] Store `gross_pnl` and `net_pnl`; all downstream metrics use `net_pnl`.
- [x] `slippage()` — `max(min_ticks, k × recent_ATR) × liquidity_multiplier`.
- [x] Conservative fills: stops/targets at adverse slippage.

**Phase 4: Optuna Sweep + Excel Report**
- [x] `optuna_sweep.py` — full parameter search, TPE sampler seed=42, pre-loaded cached data.
- [x] Objective = average OOS `win_days_pct` on after-cost daily PnL.
- [x] 6-sheet Excel workbook. Raw CSV companion.

**Phase 5: Walk-Forward Validation**
- [x] Rolling folds: 6-week train / 3-week test. Per trial: train/test win rates, train−test gap.

**Phase 5a: Robustness Gate + Null Benchmark**
- [x] Parameter perturbation ±10%; Monte Carlo bootstrap 1,000 resamples → 5th–95th percentile band.
- [x] Robustness label. Null benchmark: random-entry variant under identical regime gating.

**Phase 6: Disclaimers**
- [x] Excel Best Config footer disclaimer. Frontend persistent non-dismissible disclaimer.

**Phase 7: Pipeline Wiring**
- [x] Add Strategy C stage sequence to Pipeline Monitor.
- [x] Manual CLI trigger only; not on A/B auto-cron.

**Frontend Panel**
- [x] Pipeline stage chips, live sweep progress, leaderboard (top 20, sortable), Best Config detail card, null-benchmark callout, daily PnL heatmap, param correlation table, download links.
- [x] Persistent disclaimer, token-status indicator. No live order entry.

### 7-B: Strategy D — Brahma-AI (Phases 1–5)

**Phase 1: Data Ingestion**
- [x] Corporate Announcement Scraper (BSE/NSE): daily at 16:30 IST; filter Capital Goods / Power / Electrical Equipment / Industrial Construction / Real Estate; download PDFs.
- [x] Regulatory & Industry Intelligence Feed: CEA reports, Ministry of Power circulars.
- [x] Fundamental Financial Data Sync: P/E, D/E, TTM Revenue Growth, Market Cap via yfinance; daily cron.

**Phase 2: LLM Extraction**
- [x] Document parsing: `pypdf` / `pdfplumber` / `Marker`; semantic chunking.
- [x] Structured LLM extraction agent (Claude API, JSON mode): `datacenter_exposure`, `capacity_mw_announced`, `order_book_cr`, `bottleneck_category`, `confidence_score`.
- [x] Data validation + PostgreSQL/SQLite persistence.

**Phase 3: Scoring & Anti-Hype Engine**
- [x] Infrastructure Score = (Order Book Growth YoY × Capex Allocation) ÷ Trailing P/E. Recalculates daily.
- [x] Anti-Hype filter: flag "High Hype Risk" if AI mentions > 5 AND zero physical capex AND P/E > 80.

**Phase 4: Frontend Dashboard**
- [x] FastAPI endpoints: `/api/v1/stocks`, `/api/v1/stocks/{ticker}/filings`.
- [x] Core dashboard: Leaderboard, Bottleneck Map, Anti-Hype Wall. AI-generated briefings.

**Phase 5: Automation & Alerts**
- [x] Workflow orchestration: daily at 18:00 IST. (`job_brahma_pipeline` in `scheduler.py`.)
- [x] Telegram/webhook alerts: order_book_cr grows > 30%, or datacenter_exposure flips True.

---

## Priority 8 — New Dashboard Panels ✅ (completed ~2026-06-21)

- [x] **Strategy E Panel** (`frontend/src/components/StrategyEPanel.tsx`): context strip, active pairs table, paper position log, PSU concentration warning chip, cointegration health indicator per pair.
- [x] **Macro Sector Scorecard Panel** (`frontend/src/components/MacroPanel.tsx`): sector table with RBI/Budget/PLI/Momentum pts; staleness warning.
- [x] **Conviction Summary Panel** (`frontend/src/components/ConvictionPanel.tsx`): top-10 HIGH-conviction symbols with tier badge and disclaimer.
- [x] **Stock Intelligence Feed** (`frontend/src/components/StockIntelPanel.tsx`): searchable by symbol; earnings countdown, ex-div countdown, last 5 news headlines. Accessible from Strategy B holdings table row click.
- [x] **Panic-X Alert Strip** (embedded in `StrategyBPanel`): amber banner for holdings that dropped ≥8% on ≥3× volume. Informational only.
- [x] **Scheduler Status Card** (`frontend/src/components/SchedulerStatusCard.tsx`): last run + next run per job; recent auto-actions log. API: `GET /api/scheduler/status`.
- [x] **Strategy B CSV Import** (`backend/routes/portfolio.py`): `POST /api/strategy_b/holdings/import` — CSV upload with preview before commit.
- [x] **Strategy B CSV Export** (`backend/routes/portfolio.py`): `GET /api/strategy_b/holdings/export` — download current holdings as CSV.

---

## Priority 9 — Production Hardening & Polish ✅ (completed ~2026-06-21)

### 9-A: Architecture Audit

- [x] **Add `mypy.ini` with `strict = true`** and run in pre-commit hook. (`backend/mypy.ini`; `.pre-commit-config.yaml` with ruff + mypy.)
- [x] **Add Sentry for frontend error capture.** (`@sentry/react`; `Sentry.init()` in `main.tsx` gated on `VITE_SENTRY_DSN`.)
- [x] **Restrict `/demo` endpoint to localhost-only.** (HTTP 403 for external callers.)
- [x] **Add DB connection health-check on SSE server startup.** (`SELECT 1` in `lifespan()`.)
- [x] **Structured logging throughout Strategy C CLI.**
- [x] **Add `CHANGELOG.md` linked to git commits.**
- [x] **Add `Dockerfile` and `docker-compose.yml`** for local dev.

### 9-B: Containerization & Testing

- [x] **Docker:** multi-stage Dockerfile, Debian-slim, Python 3.11.
- [x] **Isolated routing unit tests:** Strategy A / B / E broker endpoint isolation asserted.
- [x] **Resilient stream validation:** auto-reconnect on `KiteTicker` WebSocket. Dashboard connection-status indicator reflects reconnects.

### 9-C: Polish & Wiring

- [x] Wire every backend stage to emit pub/sub status events.
- [x] End-to-end smoke test: cold start → data sync → backtest → paper trade → dashboard reflects all live.
- [x] Write `SESSION.md` template and first full entry.

---

## Priority 10 — Portfolio View ✅ (completed ~2026-06-21)

- [x] **Portfolio tab** in `NAV_TABS`. Component: `frontend/src/components/PortfolioPanel.tsx`.
- [x] **Strategy allocation grid**: one card per strategy (A/B/C/D/E) — type badge, capital deployed / notional, P&L, key stats.
- [x] **Strategy B holdings detail table**: stock, EN score, weight, qty, avg buy, last price, ₹ invested, ₹ current value, P&L, Half-Kelly — with footer totals.
- [x] **Strategy E active paper positions table**: pair, side, entry/current z-score, paper P&L, status.
- [x] **Unified strategy activity log**: scrollable log feed (newest first) across all strategy pipelines.

---

## Priority 11 — Foundation Model Forecast Overlays ✅ (completed ~2026-06-21)

*Research-gated — only built after gate test confirmed V4 OOS Sharpe > V0 baseline.*

- [x] **Gate test** (`backend/strategy_e/fm_backtest_gate.py`): walk-forward comparison across V0–V4 variants. Gate: V4 OOS Sharpe must exceed V0.
- [x] **TimesFM spread forecaster** (`backend/strategy_e/forecast_timesfm.py`): last 512 days of spread → 5-day directional forecast + confidence. Falls back to AR(5) proxy.
- [x] **Chronos-2 uncertainty quantifier** (`backend/strategy_e/forecast_chronos2.py`): 10th/50th/90th percentile spread forecast; wide band → half position size. Falls back to bootstrap quantile proxy.
- [x] **Kronos K-line forecaster** (`backend/strategy_e/forecast_kronos.py`): OHLCV K-lines → next-day close + volatility range. Falls back to EWMA vol-regime proxy.
- [x] **Frontend forecast overlays**: SpreadChart SVG with TimesFM dashed line, Chronos-2 uncertainty cone, Kronos high-vol tint. Gate badge shows PASS/FAIL. Daily FM forecast → `research/fm_forecasts.json` → `/api/strategy_e/fm_overlays`.

---

## Priority 12-A to 12-E — Dashboard Improvement (archived 2026-12-28)

*Code for these exists. Items 12-C to 12-E were checked only by searching the code, not in a running app.
Ticked items found incomplete (ACTION-004, 020, 025, 026, 030, 031, 032, 037) are reopened in `TASKS.md`.*


### 12-A: CRITICAL — Fix Before Next Trading Day

- [x] **Fix Risk Gatekeeper to query actual Strategy B holdings.** `backend/scheduler.py:263` — replace `config.NIFTY_500_UNIVERSE[:30]` with a live query to the `strategy_b_holdings` table. Currently the gatekeeper checks 30 random Nifty 500 stocks, NOT the actual live holdings. Live capital is unprotected. (ISSUE-050, ACTION-001)
- [x] **Add Kill Switch confirmation dialog.** `frontend/src/components/RiskGatekeeper.tsx:82` — a single click currently halts both strategies immediately. Add a modal requiring the user to type "HALT" before the kill is armed. (ISSUE-051, ACTION-002)
- [x] **Add TOTP renewal retry + Telegram failure alert.** `backend/scheduler.py:38-53` — if `job_renew_access_token` fails at 06:00, the 09:15 morning pipeline runs against an expired token and all order routing silently fails. Add 3× retry at 5-minute intervals; push a Telegram alert on final failure. (MISSING-002, ACTION-003)

### 12-B: HIGH — This Sprint (Risk & Automation)

- [x] **Add Strategy B monthly rebalance cron job.** `backend/scheduler.py` — new `job_strategy_b_rebalance()` triggered last Friday of each month at 16:30 IST. Compute EN scores, diff against current holdings, generate buy/sell list, log to dashboard. The live strategy's most important automated function does not currently exist as a scheduled job. (MISSING-001, ACTION-012)
- [x] **Add corporate action normalizer daily cron job.** `backend/scheduler.py` — new `job_corporate_action_normalizer()` at 07:30 IST. `normalizer/corporate_actions.py` exists but is never invoked. Un-normalised splits/bonuses corrupt all downstream price series. (MISSING-003, ACTION-013)
- [x] **Add auto-halt intraday P&L circuit breaker.** `backend/risk/gatekeeper.py` + `backend/publisher.py` + frontend — configurable intraday P&L loss threshold (default -3%) that auto-arms the kill switch and fires a Telegram alert. Kill switch is currently manual-only. (ISSUE-054, ACTION-014)
- [x] **Add portfolio-level Value at Risk (VaR) to Risk tab.** `frontend/src/components/RiskGatekeeper.tsx` — historical-simulation 1-day 95% VaR using last 252 days of daily portfolio returns. Display as "₹X worst-day loss at 95% confidence." (ISSUE-052, ACTION-015)
- [x] **Fix per-stock Kelly fraction derivation.** `backend/risk/gatekeeper.py` + `backend/strategy_b/scorer.py` — all 15 holdings show identical Kelly fraction (0.1250) because Kelly is computed from global config parameters. Derive per-stock Kelly from each stock's actual backtest win rate and avg trade size. (ISSUE-016, ISSUE-053, ACTION-007)

### 12-C: HIGH — This Sprint (Dashboard Panels)

- [x] **Add sector allocation chart to Strategy B panel.** `frontend/src/components/StrategyBPanel.tsx` — donut or bar chart grouping holdings by GICS sector with % of capital per sector. Currently a portfolio can be >30% in one sector with no visibility. (ISSUE-013, ACTION-005)
- [x] **Add dividend yield, dividend growth, and payout ratio columns to Strategy B holdings table.** `frontend/src/components/StrategyBPanel.tsx` + `backend/strategy_b/features.py` — the core investment thesis metric is invisible. Fetch `div_yield_ttm`, `div_growth_3y`, `payout_ratio` from `fundamentals` table already in DB. (ISSUE-014, ACTION-006)
- [x] **Add z-score sparkline (30-day history) to Strategy A pairs table.** `frontend/src/components/StrategyAPanel.tsx` — a single current z-score is unreadable without trend context. Pull from database. Also add stop z-level column and holding period (days since entry). (ISSUE-006, ISSUE-007, ISSUE-010, ACTION-008)
- [x] **Add entry/exit z-score band lines to SpreadChart (Strategy E).** `frontend/src/components/SpreadChart.tsx` — pass `entry_z_threshold` and `exit_z_threshold` as props and render as horizontal reference lines. A spread chart without signal bands is unreadable. (ISSUE-038, ACTION-009)
- [x] **Move hardcoded `PAIR_METADATA` from frontend to backend.** `frontend/src/components/StrategyEPanel.tsx:7-15` → `/api/strategy_e/latest` endpoint. Half-life and OOS Sharpe for each pair are hardcoded as static values. Backend recalibrations never reach the UI. (ISSUE-037, ACTION-010)
- [x] **Cross-link "thesis broken/weakening" research brief to Strategy B holding.** `frontend/src/components/ResearchPanel.tsx` + `StrategyBPanel.tsx` — when a held stock's thesis status changes to `weakening` or `broken`, display a persistent alert chip in the Strategy B panel header with the current P&L context. (ISSUE-064, ACTION-011)

### 12-D: MEDIUM — Next 2 Sprints (Backtest & Portfolio)

- [x] **Add rolling 30-day Sharpe line chart to Backtest Panel.** `frontend/src/components/BacktestPanel.tsx` — compute rolling 30-day Sharpe at each NAV point; reveals dead spells and regime changes invisible from a single Sharpe number. (ISSUE-046, ACTION-016)
- [x] **Add underwater equity curve (drawdown from peak) chart to Backtest Panel.** `frontend/src/components/BacktestPanel.tsx` — separate chart below the NAV chart, always ≤ 0; makes the -18.7% max drawdown visceral rather than abstract. (ISSUE-047, ACTION-017)
- [x] **Add XIRR calculation to Portfolio Tab.** New backend endpoint `/api/portfolio/xirr` + `frontend/src/components/PortfolioPanel.tsx` — CAGR is wrong for SIP-style monthly top-ups. XIRR is the correct return metric for Strategy B. (ISSUE-071, ACTION-018)
- [x] **Add real equity curve chart to Portfolio Tab.** Backend daily NAV snapshot job + `PortfolioPanel.tsx` — store actual daily portfolio value after each trading day and chart it. A real-money strategy with no real P&L history chart is missing its most important display. (ISSUE-072, ACTION-019)
- [x] **Add prominent warning box to Growth Projection Card in Backtest Panel.** `frontend/src/components/BacktestPanel.tsx` — replace the 10px italic footnote with a visible warning box: "Projections use historical CAGR from a static-allocation simulation. Not a forecast." Live capital decisions should not rest on a simulated curve. (ISSUE-045)

### 12-E: MEDIUM — Next 2 Sprints (Strategy Panels)

- [x] **Add commissioned MW vs announced MW to Strategy D.** `backend/strategy_d/extractor.py` — add `capacity_mw_commissioned` to the extraction prompt and data model; display Announced vs Commissioned side-by-side in the detail card. Announced capacity is marketing; commissioned is revenue. (ISSUE-032, ACTION-021)
- [x] **Add QoQ Infrastructure Score sparkline to Strategy D leaderboard.** Backend: store score history per stock per quarter; frontend: 4-quarter mini sparkline per row. A rising score matters more than a high-but-declining score. (ISSUE-033, ACTION-022)
- [x] **Add Strategy A 6×6 pair-leg correlation matrix.** `frontend/src/components/StrategyAPanel.tsx` — computed from last 63 days of adjusted returns; shows which pairs share common legs and move together under sector events. (ISSUE-008, ACTION-023)
- [x] **Add Strategy E closed position history table.** Backend: `/api/strategy_e/history` endpoint querying `strategy_e_paper_positions WHERE status = 'CLOSED'`; frontend: new table showing P&L, holding period, entry/exit z. Without this, Strategy E has no visible track record. (ISSUE-039, ACTION-024)
- [x] **Add USD/INR rate and crude oil (Brent) price to Macro Panel.** `backend/ingestion/macro_fetcher.py` + `MacroPanel.tsx` — USD/INR affects IT sector earnings; Brent affects RELIANCE/BPCL/Asian Paints. (ISSUE-060, ISSUE-061, ACTION-027)
- [x] **Add Telegram webhook alert integration for Strategy D.** `backend/notifier.py` (extend) + `backend/strategy_d/pipeline.py` — trigger when Infrastructure Score crosses threshold or hype flag fires. Per CLAUDE.md spec this is required but not yet wired in the UI. (ISSUE-035, ACTION-028)
- [x] **Extend Research brief calibration to 30-day and 90-day lookback.** `backend/research/db.py:calibration_check()` — the current check uses 5-day price change only. Investment thesis changes take 30–90 days to show in price. Add two new columns to calibration result table. (ISSUE-065, ACTION-029)
- [x] **Standardise entry signal enum in Strategy C backend.** `backend/strategy_c/backtest_engine.py` — `buildStory()` maps both `'VWAP'` and `'VWAP_PULLBACK'` to the same label, indicating the backend emits two strings for the same concept. Pick one canonical enum per signal type. (ISSUE-028, ACTION-033)
- [x] **Add LTCG/STCG tax badge per holding in Strategy B.** `frontend/src/components/StrategyBPanel.tsx` — compare `buy_date` to today; label STCG (< 12 months, 15% tax) or LTCG (≥ 12 months, 10% above ₹1L). Critical for tax-aware selling decisions. (ISSUE-017, ACTION-034)
- [x] **Add 52-week high/low context per holding in Strategy B.** Backend: fetch from `adjusted_prices` table; frontend: holding row progress bar showing where current price sits within the 52W range. A -₹34,200 P&L needs frame of reference. (ISSUE-018, ACTION-035)
- [x] **Add Nifty 50 live level + day change% to StatStrip.** Backend: real-time index level endpoint; `StatStrip.tsx` — every trading desk shows the index. Without it the dashboard is context-blind to market direction. (ISSUE-002, ISSUE-005, ACTION-036)
- [x] **Add sector concentration check to Risk Gatekeeper.** `backend/risk/gatekeeper.py` — flag if any sector exceeds 30% of portfolio capital. Per-asset vol checks do not catch correlated sector-level risk. (ISSUE-055, ACTION-038)
- [x] **Fix gross exposure display in Kill Switch to be dynamic.** `frontend/src/components/RiskGatekeeper.tsx:72` — hardcoded "1.92x" must be computed from actual Strategy A long/short notional divided by portfolio NAV. (ISSUE-057, ACTION-039)
- [x] **Add FM Gate check to weekly scheduler.** `backend/scheduler.py` — new `job_fm_gate_check()` every Sunday at 20:00 IST alongside cointegration health check. Currently requires manual CLI invocation, which means overlays go stale silently. (ISSUE-042, ACTION-040)
