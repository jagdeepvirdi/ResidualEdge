# TASKS.md — JARVIS Intraday Backtester Module v2 (merge into Residual Edge)

Source spec: AI_Backtester_Master_Prompt.pdf (@levelupsam pipeline), with
material improvements layered on top (see "What changed from the source spec"
below). This module slots into Residual Edge as a third track:

**Strategy C — Intraday Tactical (Research Only).** NSE 1-minute backtesting +
Optuna parameter search across VWAP/EMA/ORB/range-fade entries with a regime
filter, **walk-forward validated and cost-aware**. Backtest/research-only —
no live order routing in scope. Output is a ranked, robustness-tested
leaderboard of candidate configs for human review.

Read `CLAUDE.md` first. Update checkboxes in the same commit as the work.
One phase per session.

---

## What changed from the source spec (and why)

The original pipeline is buildable but produces in-sample, cost-free,
optimistically-filled numbers — i.e. results that look good on history and
disappear live. The changes below address that. They are not optional polish;
they are what makes the output worth reading.

1. **Walk-forward validation (Phase 5).** Replaces the source's single-window
   optimize-and-report. Optuna tunes on rolling train windows; the headline
   metric is *average out-of-sample* `win_days_pct` across test folds. Kills
   the biggest overfitting source.
2. **Cost + slippage model (Phase 3a).** Brokerage, STT, exchange txn, GST,
   stamp duty, plus per-trade slippage scaled by a liquidity proxy. Applied
   inside the engine so the optimizer optimizes *net* outcomes. Without this,
   the optimizer favors high-frequency tight-stop configs that are net losers.
3. **Conservative fills (Phase 3a).** Stops/targets fill at a slippage offset
   *beyond* the level, not exactly at it. Candle gapping through both →
   assume the worse (stop) outcome.
4. **Net objective (Phase 4).** `win_days_pct` and all PnL metrics computed on
   after-cost daily PnL. Optimization target is net.
5. **Robustness gate (Phase 5a).** The #1 config must survive parameter
   perturbation (±10% nudge) and Monte Carlo bootstrap of its daily PnL
   series before being labeled "Best Config." Otherwise labeled "Unstable —
   do not trust."
6. **Signal-ranked entry selection (Phase 3).** Entries ranked by signal
   strength, not watchlist order, before applying MAX_SIM cap. Removes the
   silent alphabetical-priority bias in the source.
7. **Null/benchmark comparison (Phase 5a).** Report a random-entry strategy
   under identical risk controls, so you can see whether the entry *signals*
   add anything over the position-management rules alone.

Everything else follows the source spec faithfully.

---

## Phase 1: Watchlist
- [ ] Generate `v4_symbols_hybrid.json` — ~200 NSE equities (Nifty 50 +
      Next 50 + Midcap 150 subset + high-volume F&O momentum names), each with
      `name`, `token`, `isin`.
- [ ] Source token/ISIN from the Upstox instrument master
      (`https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz`)
      — never hand-guess a token or ISIN.
- [ ] Flag stale-looking ISINs (recent demerger/rename/delisting) for manual
      review before first run.
- [ ] **New:** record a per-symbol liquidity tier (e.g. from median daily
      turnover or median 1-min volume) into the JSON or a sidecar file. The
      slippage model (Phase 3a) uses this — small-caps get larger assumed
      slippage than Nifty 50 names.
- [ ] Emit a watchlist-load status event (row count, validation pass/fail)
      for the frontend Pipeline Monitor.

## Phase 2: Data Fetchers
- [ ] `fetch_stock_candles_5m.py` — per source spec section 2 in full: V3
      historical + intraday endpoints, config block (`ACCESS_TOKEN`,
      `BASE_DIR`, `MONTHS_BACK=5`, `CHUNK_DAYS=29`, `SLEEP_SEC=0.4`), chunked
      fetch with 401/429/400 handling, recursive date-range bisection on
      "Invalid date range" (max depth 6), invalid-ISIN tracking, per-symbol
      CSV + combined `all_candles.csv`. Python 3.8.
- [ ] `fetch_midcap150_candles.py` — V2 pattern for
      `NSE_INDEX|NIFTY MIDCAP 150`, merged into the same `all_candles.csv`
      with dedup-on-rerun. Runs *after* the stock fetcher.
- [ ] Both: emit pipeline status events (start/progress/done/error;
      succeeded/failed/invalid counts) for the frontend.
- [ ] Both: never print the full `ACCESS_TOKEN` — mask it (first/last 4
      chars only).
- [ ] **New:** fetch enough history to support walk-forward folds (Phase 5).
      5 months gives ~3 folds at 70/30; if more folds are wanted, bump
      `MONTHS_BACK` and note the longer fetch time.

## Phase 3: Backtest Engine — core
- [ ] `backtest_engine.py` exposing `run_backtest(params, date_subset=None)
      -> dict`, per source spec section 4:
  - [ ] `SymHistory` (rolling deque, VWAP, ATR — ATR is now also used by the
        slippage model, so make sure it's populated).
  - [ ] `RegimeTracker` (streak-based regime detector).
  - [ ] Entry signal functions: VWAP pullback (L/S), EMA crossover (L/S), ORB
        (L/S), ORB retest (L), range/triangle fade (L/S).
  - [ ] `PositionManager` (target/stop, daily profit-lock, daily loss-cap,
        max-trades/day, one-entry-per-symbol/day, MAX_SIM, MAX_BUDGET).
  - [ ] `_load_data` with module-level caching across trials.
  - [ ] `_compute_metrics` (PnL, Sharpe, win rate, profit factor, max
        drawdown, **net** `win_days_pct`, daily PnL map).
  - [ ] Main day-by-day, minute-by-minute replay loop.
- [ ] **New — `date_subset` parameter:** `run_backtest` accepts an optional
      list of dates to restrict the simulation to. This is the hook that makes
      walk-forward (Phase 5) possible without duplicating the engine. Default
      `None` = all dates (preserves source behavior).
- [ ] **New — signal-ranked entry selection:** when more candidate entries
      exist than MAX_SIM/budget allows on a given minute, rank candidates by a
      signal-strength score (e.g. distance past the trigger level normalized
      by ATR) and fill strongest-first, instead of watchlist order. Make the
      ranking function a single clearly-named helper so it's easy to audit.
- [ ] Per-day status callback hook (trial N of M, day X of Y) for the frontend
      progress bar — keep it lightweight, no full event bus needed.

## Phase 3a: Backtest Engine — cost & fill realism (NEW, do not skip)
- [ ] **Cost model.** Add a `compute_costs(entry_price, exit_price, qty, side)`
      function modeling NSE intraday equity costs: brokerage (configurable flat
      or per-trade), STT (sell-side intraday rate), exchange transaction
      charges, SEBI fee, GST on (brokerage + txn charges), and stamp duty
      (buy-side). Put all rates in a clearly-marked, editable `COSTS` config
      block at the top of the file with a comment citing them as
      user-verifiable assumptions (rates change; user should confirm against
      their broker).
- [ ] **Apply costs at close.** In `PositionManager._close`, subtract round-trip
      costs from gross PnL; store both `gross_pnl` and `net_pnl` on the trade
      record. All downstream metrics use `net_pnl`.
- [ ] **Slippage model.** Add `slippage(price, symbol, side)` returning a price
      offset = `max(min_ticks, k * recent_ATR) * liquidity_multiplier`, where
      `liquidity_multiplier` comes from the Phase 1 liquidity tier (e.g. 1.0
      for Nifty 50, up to ~3.0 for illiquid small-caps). Expose `k` and the
      tier multipliers in the `COSTS` block.
- [ ] **Conservative fills in `check_exits`:**
  - [ ] Stop fills at `stop ± slippage` in the adverse direction (worse for the
        trader), not exactly at `stop`.
  - [ ] Target fills at `target ∓ slippage` (slightly worse than the level) —
        no free positive slippage.
  - [ ] If a single candle's range engulfs *both* stop and target, assume the
        **stop** outcome (already partly present in the source's
        "stop before target" rule; make it explicit and gap-aware).
  - [ ] Entry fills at `entry ± slippage` in the adverse direction too.
- [ ] Add a `costs_enabled` / `slippage_enabled` flag (default True) so a
      cost-free run can be produced for comparison/debugging only — clearly
      labeled as unrealistic wherever it surfaces.

## Phase 4: Optuna Sweep + Excel Report
- [ ] `optuna_sweep.py` per source spec section 5: full parameter search space,
      TPE sampler seed=42, pre-loaded cached data before the sweep.
- [ ] **Objective is net + out-of-sample.** Optimize average test-fold
      `win_days_pct` from Phase 5, computed on after-cost daily PnL — not the
      single-window in-sample number.
- [ ] 6-sheet Excel workbook (All Trials, Daily PnL Heatmap, Raw Data, Top-N
      Condensed, Param Correlations, Best Config) — heatmap and PnL columns now
      reflect **net** PnL.
- [ ] **New columns everywhere relevant:** `gross_pnl`, `net_pnl`,
      `total_costs`, `cost_drag_pct` (costs as % of gross), so the human can
      see how much the edge depends on cost assumptions.
- [ ] Raw CSV companion (`jarvis_100perday_raw.csv`).

## Phase 5: Walk-forward validation (NEW — replaces single-window reporting)
- [ ] Split `common_dates` into rolling folds: each fold = a contiguous train
      window followed by a contiguous test window (e.g. 6-week train → 3-week
      test, rolled forward). Number of folds and window lengths are constants
      at the top of `optuna_sweep.py`, not hardcoded inline.
- [ ] For each Optuna trial, the objective:
  - [ ] runs `run_backtest(params, date_subset=train_dates)` per fold (Optuna
        only *sees* train performance during search), and
  - [ ] runs `run_backtest(params, date_subset=test_dates)` per fold to record
        out-of-sample metrics.
- [ ] Report per trial: `train_win_days_pct`, `test_win_days_pct` (averaged
      across folds), and the **train−test gap**. The leaderboard ranks by
      *test* `win_days_pct`, tie-broken by smaller gap.
- [ ] "Best Config" sheet shows train vs. test side by side with the gap called
      out — a large positive gap is the overfitting alarm.

## Phase 5a: Robustness gate + null benchmark (NEW)
- [ ] **Parameter perturbation.** Take the #1 config; for each tunable param,
      re-run with the param nudged ±10% (others held), on the test windows.
      Record how much `test_win_days_pct` moves. A config that collapses under
      small nudges sits on a spike, not a plateau.
- [ ] **Monte Carlo bootstrap.** Resample the #1 config's daily net-PnL series
      with replacement (e.g. 1,000 draws) to get a confidence band on
      `win_days_pct` and on total net PnL. Report the 5th–95th percentile.
- [ ] **Label the result.** If the config survives both (perturbation swing
      within a set threshold AND the MC lower band still clears the target),
      label it "Best Config." Otherwise label it "Unstable — do not trust"
      on both the Excel sheet and the frontend.
- [ ] **Null benchmark.** Run a random-entry variant (entries fired at random
      under identical regime gating + risk controls) and report its net
      `win_days_pct`. If the tuned config isn't clearly above the random
      baseline, the *signals* aren't adding value — surface this prominently.

## Phase 6: Disclaimers (ship with every output)
- [ ] Excel "Best Config" footer: historical backtest; net of *assumed* costs
      (rates user-verifiable); train/test gap and robustness label must be
      reviewed; no latency/queue-position modeling.
- [ ] Frontend Strategy C panel: same disclaimer, always visible.
- [ ] Script docstrings: never commit `ACCESS_TOKEN`; treat as a password.

## Phase 7: Pipeline wiring into Residual Edge
- [ ] Add "Strategy C — Intraday Tactical (Research)" stage sequence to the
      existing Pipeline Monitor: Watchlist Load → Stock Fetch → Index Fetch →
      Sweep (Walk-Forward) → Robustness Check → Report Ready.
- [ ] Triggered manually via CLI (daily token refresh is manual), not on the
      Strategy A/B auto-cron.
- [ ] Confirm with the user before any future live-execution hook — out of
      scope, backtest only.

---

## Frontend — what to add (functionality, not styling)

Match existing Residual Edge conventions: status chips, hairline cards,
monospace numerics, gold accent for highlights/best-result only.

### New panel: "Strategy C — Intraday Tactical"
- [ ] Pipeline stage chips (Watchlist Load / Stock Fetch / Index Fetch /
      Walk-Forward Sweep / Robustness Check / Report Ready) — idle/running/
      done/error, reusing the existing Pipeline Monitor component.
- [ ] Live fetch progress: symbols processed / total, success / invalid /
      failed, current symbol.
- [ ] Live sweep progress: trial N of N_TRIALS, best **test** `win_days_pct`
      so far, best strategy so far.
- [ ] Leaderboard table (top 20) ranked by **test** `win_days_pct`: strategy,
      train vs. test `win_days_pct` **side by side**, train−test gap (red if
      large), net total_pnl, cost_drag_pct, sharpe, n_trades. Sortable.
- [ ] "Best Config" detail card for the #1 trial: full param set (entry params
      + risk controls), train metrics, test metrics, the gap called out, plus
      the **robustness label** ("Best Config" green / "Unstable" red) and the
      Monte Carlo confidence band on `win_days_pct`.
- [ ] Null-benchmark callout: tuned config's test `win_days_pct` vs. the
      random-entry baseline, so signal value is visible at a glance.
- [ ] Daily **net** PnL heatmap (green ≥₹100, red <₹0, neutral otherwise) for
      the selected trial — reuse an existing chart component.
- [ ] Param correlation mini-table (param vs. key metric, color-coded).
- [ ] Download links: generated `.xlsx` and `_raw.csv`.
- [ ] Persistent, non-dismissible disclaimer strip: backtest only; net of
      assumed costs; review train/test gap and robustness label; no live
      trading.
- [ ] Token-status indicator (today's Upstox token set / likely expired),
      reusing the existing footer cron/token convention.

### Explicitly NOT needed on the frontend
- No live order entry, no broker-connection UI, no "deploy this config"
  button — backtest/research only.
