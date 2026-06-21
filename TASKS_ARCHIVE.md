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
