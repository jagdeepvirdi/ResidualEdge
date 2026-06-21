# Changelog — Residual Edge

All notable changes are documented here. Entries are reverse-chronological.

---

## [Unreleased]

---

## [0.9.0] — 2026-06-21

### Added
- Backtest trade journal: `TradeRecord` dataclass (backend) → `TradeRecordModel` (SSE) → `TradeRecord` TS interface → `TradeJournal` UI component with All/Winners/Losers tabs, expandable per-row entry/exit reason cards
- Backtest growth projections: `GrowthProjectionCard` with seed capital input, historical outcome tiles, forward projection table (EOY 2026 / +5Y / +10Y), CAGR window comparison bars (1Y/2Y/3Y/5Y/10Y/All)
- Strategy B hypothetical allocation panel: capital input + EN-score vs equal-weight mode toggle, mirroring Strategy D UX
- StatStrip scoped to trading-relevant tabs only (Overview, Strategy A, Strategy B, Portfolio, Risk, Strategy E); hidden on Universe, Strategy C, Strategy D, Backtests, Logs, Research, About

### Changed
- `BacktestPanel` converted from stateless memo component to stateful; NAV chart now shows window-filtered, re-normalised series
- `_simulate_strategy_b()` returns 4-tuple including trade records; `BacktestResult.trades` field added

### Previous (9-A / 2-B / 2-F / 2-G polish)
- Priority 9-A: `mypy.ini` (strict), `requirements-dev.txt`, `.pre-commit-config.yaml`
- Priority 9-A: Sentry frontend error capture (`@sentry/react`, `VITE_SENTRY_DSN`-gated)
- Priority 9-A: `/demo` endpoint restricted to localhost (HTTP 403 for remote callers)
- Priority 9-A: DB connection health-check in SSE server lifespan — fails fast on bad `DATABASE_URL`
- Priority 9-A: `Dockerfile` (multi-stage, Debian-slim, Python 3.11) + `docker-compose.yml`
- Priority 2-F: `story` column in JARVIS leaderboard with gap/drag warning chips
- Priority 2-G: Collapsible "How is the Infrastructure Score calculated?" above Brahma leaderboard
- Priority 2-B: Strategy C context strip (`RESEARCH ONLY — NO ORDERS EVER`) in `StrategyCPanel.tsx`

---

## [0.8.0] — 2026-06-21

### Added
- Priority 8: Strategy E panel, Macro scorecard, Conviction panel, Stock Intel feed,
  Panic-X alert strip, Scheduler status card, Strategy B CSV import/export

---

## [0.7.0] — 2026-06-20

### Added
- Priority 7-A: Strategy C JARVIS complete (phases 2–7 + frontend panel)
- Priority 7-B: Strategy D Brahma-AI complete (phases 1–5 + frontend panel)

---

## [0.6.0] — 2026-06-20

### Added
- Priority 6-A: Macro Policy-X sector scoring (`macro/sector_scores.py`, `macro_policy.json`)
- Priority 6-B: Unified Conviction Engine (`conviction/engine.py`)
- Priority 6-C: Daily Brief AI research layer (phases 0–6); research quality calibration
  with live `get_directional_accuracy()` replacing hardcoded placeholder

---

## [0.5.0] — 2026-06-20

### Added
- Priority 5: Strategy E Medallion-X statistical arbitrage (paper-only)
  — Engle-Granger cointegration scanner, daily z-score signals, paper position tracker,
  F&O cost model, weekly health re-check cron, 5 safety tests
- `backend/notifier.py`: fire-and-forget Telegram alerts for Strategy B orders,
  Strategy E paper trades, Brahma-AI score events
- Strategy D Brahma-AI: 18:00 IST scheduler job added

---

## [0.4.0] — 2026-06-20

### Added
- Priority 4-A: Dharma Legend Convergence Layer (Buffett + legendary investor score)
- Priority 4-B: Smart Money / FII z-score signal (NSE bulk deal API)
- Priority 4-C: Half-Kelly position sizing in Strategy B rebalancer

---

## [0.3.0] — 2026-06-19

### Added
- Priority 3: Live execution layer — Kite Connect client, Playwright TOTP automation,
  dual execution router (Strategy A → paper, Strategy B → live CNC), capital ledger,
  risk gatekeeper (14-day vol ceiling + Half-Kelly), NAV backfill
- Alembic migrations 002 (execution schema), strategy B safety test suite (9 tests)

---

## [0.2.0] — 2026-06-19

### Added
- Priority 2: Explainer & context layer — About tab, per-panel context strips (A/B/C/D/E),
  P&L attribution card, Strategy B capital ledger expansion, MetricTooltip, OVB flags surface

---

## [0.1.0] — 2026-06-19

### Added
- Priority 0: Critical bug fixes (6 items)
- Priority 1: Infrastructure foundation — Alembic, SSE queue cap, async publisher,
  ErrorBoundary, NavChart memoization, AppState split, DataProvider protocol

---

## [0.0.1] — 2026-06-17

### Added
- Phase 0: React 18 + Vite dashboard scaffold; FastAPI SSE pub-sub server (port 8765)
- Phase 1: Data ingestion pipeline — yfinance OHLCV, corporate actions, macro data,
  corporate action normalizer, log-transform, OVB scanner; 11-table SQLAlchemy schema
- Phase 2/3: Strategy A residual orthogonalization engine (paper-only, safety-tested);
  Strategy B Elastic-Net dividend compounder; shared backtest engine
- Strategy C Phase 1: JARVIS watchlist builder (Upstox instrument master)
