# TASKS.md — Residual Edge

**Source of truth for all work.** Update checkboxes in the same commit as the code.
Last reorganised: 2026-12-28.

**Reference:** `STRATEGY_GUIDE.md` · `DISCLAIMER.md` · `SESSION.md` · `TASKS_ARCHIVE.md` (completed work) · `TASKS_BRAHMAAI.md` and `TASKS_JARVIS_BACKTESTER.md` (Strategy D and C specs; both strategies are parked, and their checkboxes are not maintained).

---

## Goal

Use this product to invest and make money, trustworthy first. Claude does research and analysis. **Every buy and sell decision is mine, and I place the order.** Nothing here guarantees a profit. The benchmark to beat is the Nifty 50 (total return).

Public position: **the most honest backtesting toolkit for Indian stocks** (no look-ahead, correct splits and bonuses, real costs, reproducible results). Lead with Strategy B and the backtester. Do not compete on order execution.

| Stage | Claude does | I do |
|---|---|---|
| Build | Fixes code and writes tests | Review each diff |
| Data | Compares our data with NSE | Decide which source wins |
| Testing | Audits backtests for bias and missing costs | Set pass marks before seeing results |
| Research | Company review with sources and the case against | Judge it |
| Monthly | Explains the rebalance list and risks | Decide and place orders in Kite |
| Afterwards | Reviews journal and results against the benchmark | Continue, change or stop |

## Rules for every session

- One block (13-A, 13-B, ...) per session, on a new branch. Show the diff before commit; never push without asking.
- Every fix gets a test that fails before the change and passes after it.
- Keep `EXECUTION_LIVE_ORDERS_ENABLED=false`. No automatic order placement.
- Never read, print or commit `.env`, API keys, TOTP secrets or holdings files.
- Report what was not verified. Do not tick a box on code reading alone.

---

## 13-A: Safety and truth (next)

Safety and security items are tracked in a private local file.

- [x] **Remove simulated numbers.** The 1s and 2.3s ticks in `App.tsx` move P&L (including "Today's P&L") and log lines at random, and `mockData.ts` seeds holdings. Show real data, "no data", or a large DEMO banner. Includes: a real Today's P&L from the backend (ACTION-004) and a single "Backend Offline" banner (ACTION-059). *Done when:* with an empty database no rupee figure appears unlabelled. *(2026-12-28: checked in the browser with no holdings. Strategy D sample figures remain, under a Demo banner. Not checked with a completely empty database.)*
- [x] **Label every mock panel.** Strategy C panels and the Brahma leaderboard show mock data: use real data or mark them DEMO. *(2026-12-28: checked in the browser.)*
- [ ] **Import real Strategy B holdings.** Until `backend/data/portfolios/holdings_b.json` exists, the risk gatekeeper alerts and checks nothing.

**Gate:** every number on screen traces to real data or says demo.

## 13-B: Correct data and honest backtests

**Gate:** adjusted prices match a second source around every split.

### Fix what is wrong

- [x] **Fix double split adjustment (confirmed on real data, 2026-12-28).** TATASTEEL adjusted close goes 8.72 (2022-07-27) to 91.21 (2022-07-28). Yahoo closes are already split-adjusted and `normalizer/corporate_actions.py` divides again. Check bonuses the same way. *(2026-12-29: fixed. Checked on a database copy: none of the 57 splits and bonuses inside the price history leaves a jump over 25%. The real `adjusted_prices` is still to be rebuilt, next item.)*
- [x] **Rebuild `adjusted_prices`** after the split fix. It covers 53 of 594 symbols and ends 2026-06-16 (raw prices end 2026-06-26). Then refresh raw prices to date. *(2026-12-29: rebuilt, now 594 symbols to 2026-06-26.)* *(2026-12-29: refreshed from Yahoo to 2026-12-29, 577 of 594 symbols. Deleted the 8 stale zero-volume holiday rows in BOSCHLTD, CHOICEIN, CONCORDBIO, JSWDULUX and TECHM and rebuilt.)* *(2026-12-29: 575 of 582 active stocks reach 2026-12-29; 7 are a few days behind.)*
- [x] **Fix the 2 failing tests** in `tests/test_smoke_universe.py` (expected to pass after the rebuild). *(2026-12-29: both pass after the rebuild; 95 passed, 1 skipped.)*
- [x] **Update dead symbols.** ZOMATO, TATAMOTORS and LTIM no longer quote on NSE; ETERNAL, TMPV, TMCV and LTM do. Confirm each mapping and handle the demerger. *(2026-12-29: ZOMATO is ETERNAL, LTIM is LTM, TATAMOTORS is TMPV, TMCV added. TMPV's demerger of 2025-10-14 is adjusted. Local database updated with the changes in migration 006; its Alembic version is still 004.)*
- [x] **One universe.** Reconcile `data/equity_universe.csv` with `config.NIFTY_500_UNIVERSE` and remove dead symbols. *(2026-12-29: `config` now reads the CSV, 499 stocks. Migration 007 replaces 7 wrong tickers, deactivates 3 dead ones and restores SUZLON and JPPOWER; its changes are applied to the local database.)*
- [ ] **Refresh `data/config/legend_holdings.json`** (dated 2025-03-31) or drop it from scoring. *(2026-12-29: now loads from any folder, so it counts in live scoring again. The holdings are still the 2025-03-31 ones.)*
- [x] **Repair `strategy_e_latest.json`** (both copies are invalid JSON) and mark placeholder signal and announcement files as samples. *(2026-12-29: a safety test was truncating it on every run. Test and writer fixed, file reset to `[]`, README added to the sample folders.)*

- [x] **Fix Yahoo's unadjusted history before 1 January.** *(2026-12-29: `CGCL`, `CONCOR`, `GPIL`, `MOTILALOFS`, `PARAS`, `TRENT` showed false falls of 21% to 80%; NSE shows none. Corrected in `normalizer/corporate_actions.py`; raw rows unchanged.)*
- [x] **Remove 13 duplicate tickers** (same company twice, near-identical prices): BIRLASOFT/BSOFT, EIH/EIHOTEL, IHCL/INDHOTEL, INFOEDGE/NAUKRI, IPCA/IPCALAB, JUBILANT/JUBLPHARMA, KPIT/KPITTECH, MAZAGON/MAZDOCK, NAVINFLUO/NAVINFLUOR, SONATA/SONATSOFTW, UBL/UNITEDBRWR, VARUNBEV/VBL, ZENSAR/ZENSARTECH. *(2026-12-29: migration 008 keeps the Nifty 500 symbol of each pair.)*
- [ ] **Finish the split cross-check** for the 13-B gate. *(2026-12-29: spot check only. NSE prices or events were compared for about a dozen stocks; the rest were checked for continuity in our own data. Demergers in ABFRL, HEG, VEDL, SKF, SANOFI, STRIDES and NIIT look unadjusted and are not yet confirmed.)*

### NSE as a selectable data source (new)

NSE's MCP server, checked 2026-12-28: 7,218 symbols, 2021-12-28 to today, **unadjusted** prices, 3 months per call. Yahoo stays the default because configured history starts in 2015. Server: `https://mcp.nseindia.in/bhavcopy/cm/mcp`.

- [ ] **Read NSE's terms first** and confirm a program may fetch and store this data for personal use. Blocks the items below. NSE bars redistribution, commercial use and AI training, and says the data is not for real-time trading or advice: check that the monthly rebalance use is allowed. No NSE data goes into the repo; each user fetches their own.
- [ ] **Route ingestion through `ingestion/data_provider.py`** (it calls yfinance directly today).
- [ ] **Add an NSE MCP provider** for daily OHLCV and corporate actions. It gives no fundamentals, so those stay on Yahoo.
- [ ] **Source setting** (`PRICE_SOURCE=yfinance|nse`, default `yfinance`). Record the source on each row so the two are never mixed silently.
- [ ] **Adjust NSE prices ourselves** from NSE split, bonus and dividend events (dividend amounts arrive as text and need parsing).
- [ ] **Throttle, cache and resume.** About 594 symbols x 20 calls each for full history; no published rate limit.
- [ ] **Cross-check report:** closes and corporate actions, Yahoo against NSE, mismatches listed. For dates before NSE's history, EOD2 is a possible third source (GPL-3.0: use its data to compare, do not copy its code).

### Honest backtests

- [x] **Apply `strategy-b-walk-forward.patch`** and run it on the real database. *(2026-12-29: patch not found, so written from scratch: `python -m backtest.walk_forward`. Result, 2017 to 2026-12-29: **failed the pass marks** (2 of 5). 9.28% a year against 13.13% for NIFTYBEES; beat it in 3 of 10 years; behind without its best year; largest fall 29% against 36%; top 3 stocks 30% of profit.)* *(2026-12-29: rerun after the 1 January price fix: 9.33% a year, still failed. Without the duplicate tickers: 8.86% against 13.13%, ahead in 4 of 10 years; still failed.)*
**Walk-forward pass marks** (agreed 2026-12-29, before any result was seen; all after costs and tax; 2017 to date, ₹25,000, no top-ups; all must pass):

1. Yearly return at least 3 points above Nifty.
2. Beats Nifty in at least 6 of the 10 years.
3. Still ahead of Nifty without its best year.
4. Largest fall no more than 5 points worse than Nifty's.
5. Top 3 stocks give under 40% of profit.

**Strategy A and E pass marks** (agreed 2026-12-29, before any result was seen; each strategy on a notional ₹10 lakh with futures for short legs; settings chosen from past data only; tested 2019 to date; all after costs and tax; all must pass):

1. At least 10% a year on the capital tied up, including margin.
2. Positive in at least 6 of the 8 years.
3. Still above 6.5% a year without its best year.
4. Largest fall no worse than 15%.
5. Beta to Nifty within ±0.15.
6. Top 3 stocks or pairs give under 40% of profit.
7. At least 100 trades.

- [ ] **Point-in-time universe,** including delisted names.
- [ ] **Make live scoring match the backtest.** Legend holdings, FII z-scores and macro tilts are today-only: remove them or start storing their history.
- [x] **Realistic small-account backtest:** whole shares, actual capital and top-ups, brokerage, statutory and demat charges, slippage and tax. *(2026-12-29: run with top-ups, outside the pass marks. ₹10,000 a month: ₹27.8 lakh against ₹21.2 lakh for NIFTYBEES on ₹12.15 lakh put in; 13.5% a year against 13.1%. ₹20,000 a month: ₹55.2 lakh against ₹41.4 lakh. Ahead in only 4 of 10 years, and behind without the best year.)*
- [ ] **Benchmark against Nifty 50 Total Return.** *(2026-12-29: the walk-forward uses NIFTYBEES as a stand-in and accepts `--benchmark-csv`. Not yet run against the index itself.)*
- [ ] **Park C, D and E** under a labelled experiments area in the UI until B is proven.
- [x] **Strategy A and E out of sample:** choose pairs and hedge ratios from past data only, include costs. *(2026-12-29: `python -m backtest.long_short`. **Both failed**, 2 of 7 marks each, 2019 to date. A: -2.0% a year; 4.7 lakh profit before 5.8 lakh costs. E: -2.7% a year; 0.3 lakh before 2.3 lakh costs.)*
- [ ] **Fix Strategy E's stop-loss.** `compute_signals` checks entry before stop, so `STOP` is never produced.
- [ ] **Strategy A has no sectors to work with:** `equities.sector` is filled for 2 of 582 stocks, so live pairing is close to empty.

## 13-C: Claude in the research loop

- [ ] **NSE connector for checking.** Already connected in Claude and working; still to do: read NSE terms. For Claude Code: `claude mcp add --transport http nse-bhavcopy https://mcp.nseindia.in/bhavcopy/cm/mcp`.
- [ ] **Skill `data-check`:** compare prices, splits and dividends with NSE for the top 15 plus a random sample.
- [ ] **Skill `backtest-audit`:** look-ahead, survivorship, missing costs, overfitting; pass or fail with file and line.
- [ ] **Skill `stock-review`:** business, results, debt, cash flow, dividend safety, valuation, pledges, filings and the case against. Sources and dates; no verdict.
- [ ] **Skill `monthly-rebalance`:** run data-check, review each proposed trade, list whole-share orders and charges. Never places orders.
- [ ] **Decision journal:** date, price, reason, what would prove me wrong, whether I overrode the model.
- [ ] *(Optional)* Try Anthropic's finance plugins (`anthropics/financial-services`: `financial-analysis`, `equity-research`) and community skills (`Shubhamkumartrichy/claude-trading-skills-india`, `ajeeshworkspace/indian-trading-skills`). Read every script; give none broker keys.

## 13-D: Before real money

- [ ] Confirm the account and order rules that apply to me.
- [ ] Order placement: by hand in Kite unless decided otherwise. API orders need a registered static IP; confirm hosting rules with Zerodha before any automation.
- [ ] Weigh fixed costs against capital.
- [ ] Ask a tax adviser about capital gains and any withholding.
- [ ] Write down the most I am prepared to lose and the drawdown at which I stop.

### Gates for real money (all must be true)

- [ ] 13-A and 13-B complete.
- [ ] Walk-forward result on corrected data beats the benchmark after costs and tax, not carried by one year or a few stocks.
- [ ] At least 3 months of paper trading through the monthly routine.
- [ ] Start small; add only after 6 months of live results reviewed against the benchmark.

If Strategy B fails these gates, do not fund it. Buy an index fund and keep the tool for research.

## 13-E: Open-source standing (after the money gates)

- [ ] README with one screenshot, one honest result and setup steps.
- [ ] MIT licence; run tests automatically on every push.
- [ ] One-command demo with no broker keys and no bundled NSE data.
- [ ] Package the backtest core as a library.
- [ ] Publish methods and backtests, including losers. Get SEBI advice before publishing buy lists, and check NSE terms before publishing results built on its data.
- [ ] Public strategy scoreboard. Every result states period, costs, universe and known biases; losing strategies stay listed.

**Gates:** a fresh clone produces a backtest report with no broker keys; then people I do not know open issues and pull requests.

---

## Later: Strategy B operations

- [ ] Evening data refresh job, 20:00 IST (ACTION-048).
- [ ] Alert after repeated scheduler job failures (ACTION-049).
- [ ] Expected IN / OUT list beside the next rebalance date (ACTION-025).
- [ ] Vol trend sparkline: the screen exists, the backend sends no history (ACTION-037).
- [ ] FII/DII flows: the screen exists, nothing writes the data (ACTION-026). Needed only if 13-B keeps FII in scoring.

## Parked (strategies C and D; do not start)

- Strategy C time-of-day, monthly and daily charts: nothing writes `trade_analytics.json` (ACTION-030, 031, 032).
- Strategy D leaderboard starts from mock stocks; real data flow not verified (ACTION-020).

## Removed on 2026-12-28

Dropped as not needed for the goal (full text in git history): ACTION-041 to 047, 050 to 053, 055 to 058 and 060 (research panel polish, P&L waterfall, extra Strategy A/C/D/E features, macro extras, PDF export).
