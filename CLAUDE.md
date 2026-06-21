# CLAUDE.md — Residual Edge

## Project Identity
**Name:** Residual Edge
**Type:** Multi-strategy quantitative research + trading system for NSE/BSE (Indian equities) — market-neutral paper strategy, live-capital compounder, intraday research backtester, and an AI infrastructure investment tracker — all sharing a single real-time monitoring frontend.
**Owner:** Jagdeep Singh Virdi (Senior Telecom BSS Consultant, Bangkok; 19+ yrs experience; builds personal tooling via Claude Code).

## Source of Truth
- `TASKS.md` is the canonical task list. Always read it before starting work. Update task checkboxes as you complete them — do not let TASKS.md drift from reality.
- `SESSION.md` — write a short summary at the end of each working session (what changed, what's next, any blockers). Start of next session: read this first.
- One task per session where possible. Don't bundle unrelated phases into a single session.

## Architecture Overview
Four strategies, shared backtest/data spine, one dashboard.

- **Strategy A (Market-Neutral, Tier 2):** Paper trading only. Never touches a live broker endpoint. Residual-return engine via successive orthogonalization against Nifty 50 + sector index. Target portfolio beta ±0.15.
- **Strategy B (Long-Only Compounder, Tier 1):** Live capital (₹25,000–₹50,000 seed + monthly top-ups). Elastic-Net ranking of dividend safety/cash-flow/longevity. Top 15 holdings, CNC delivery orders only.
- **Strategy C (Intraday Tactical, Research Only — JARVIS):** NSE 1-minute backtesting + Optuna parameter search across VWAP/EMA/ORB/range-fade entries with a regime filter. Walk-forward validated, cost-aware (brokerage/STT/GST/slippage model built in). No live order routing — output is a ranked, robustness-tested leaderboard of candidate configs for human review. Triggered manually via CLI; uses Upstox historical API. Full spec: `TASKS_JARVIS_BACKTESTER.md`.
- **Strategy D (Brahma-AI — AI Infrastructure Investment Tracker):** Automated discovery and scoring of NSE/BSE equities capturing the physical bottleneck layer of the AI boom (Power, Grid Transmission, High-Density Cooling, Industrial Real Estate). Scrapes BSE/NSE corporate filings + regulatory PDFs daily; LLM extraction pipeline (Claude API, structured JSON) derives `datacenter_exposure`, `capacity_mw_announced`, `order_book_cr`, `bottleneck_category`, `confidence_score`; Bottleneck Score ranking + Anti-Hype filter surfaces on a dashboard. Full spec: `TASKS_BRAHMAAI.md`.
- **Shared spine:** data ingestion → corporate action/survivorship normalization → log-transform → OVB scanner → backtest engine → risk gatekeeper → execution router.
- **Frontend:** real-time ops dashboard (see "Frontend" section below) — this is the user's primary way of knowing what the system is doing. Every pipeline stage must emit status events the frontend can render.

## Tech Stack
- **Backend:** Python 3.11. `kiteconnect` for broker API (Strategies A/B). `upstox` historical API for Strategy C candle data. `numpy`/`pandas` for state matrix. `scikit-learn` for Elastic-Net. `optuna` for Strategy C parameter search. `playwright` (headless) for TOTP login automation.
- **Data layer:** Postgres (with `pgvector` for Strategy D future vector search, or SQLite for v1) for historical OHLCV + corporate actions + dividend ledger + Brahma-AI extraction results. Treat raw ingested data as immutable; derived/transformed layers are versioned.
- **LLM pipeline (Strategy D):** Claude API (structured JSON mode) for corporate disclosure extraction. `pypdf` / `pdfplumber` / `Marker` for PDF parsing. `LangChain` or `LlamaIndex` for semantic chunking.
- **Realtime:** `KiteTicker` WebSocket for live ticks → fan out to Strategies A/B and to the frontend via a local pub/sub (WebSocket or SSE server) so the dashboard updates live without polling.
- **Frontend:** React (Vite). Dark navy/gold theme per `design/theme.json` (derived from SuperDesign reference). This is an internal ops console, not a marketing site — prioritize density and live status over whitespace.
- **Containerization:** Multi-stage Dockerfile, Debian-slim, Python 3.11, pre-built numerical wheels.

## Non-Negotiable Safety Rules
1. **Strategy A must never place a live order.** This must be enforced in code (not just convention) and covered by an integration test that asserts zero network calls to live order endpoints under any input.
2. **Strategy B only places `PRODUCT_CNC` (cash delivery) orders** — no margin, no derivatives.
3. **Strategy C must never place a live order.** Backtest/research only. No broker order endpoint may be called under any code path. Do not add a "deploy this config" execution path without explicit user instruction and a full safety review.
4. **Strategy D is read-only / analytical.** It scrapes, scores, and alerts — it never places orders. No execution routing code belongs in the Brahma-AI pipeline.
5. **Volatility Ceiling Trigger overrides alpha signals** (Strategies A & B). If rolling 14-day vol breaches threshold, block allocation regardless of what the strategy says.
6. Every order, fill, and rejected signal must be logged to a place the frontend can read, with enough detail to reconstruct "why did the system do this."
7. **Daily Brief AI Research Layer has strict execution barriers.** It must never make broker API calls. The DB role must be SELECT-only on execution/order tables, and the core trading/execution engines must never query or read from `research_*` tables.


## Automation Expectations
- Data ingestion, corporate action sync, and `access_token` renewal (TOTP via headless browser) run on a daily morning cron — no manual steps.
- Every pipeline stage (ingestion, normalization, OVB scan, backtest, routing) emits a status event: `{stage, status: idle|running|done|error, timestamp, rows_processed, message}`. The frontend subscribes to this stream live. This is the user's main visibility into "what is my code doing" — treat it as a first-class requirement, not an afterthought.
- Reconnect logic on `KiteTicker` must be automatic and must not corrupt or drop in-memory portfolio state.

## Frontend Requirements
- Real-time dashboard, not a static report. WebSocket/SSE-driven, auto-refreshing panels.
- Must show: live P&L, Strategy A residual/beta state, Strategy B holdings + capital ledger, a pipeline-stage status monitor (think CI/CD-style stage chips), risk gatekeeper status per asset, and a live scrolling log stream.
- **Strategy C panel:** pipeline stage chips (Watchlist Load / Stock Fetch / Index Fetch / Walk-Forward Sweep / Robustness Check / Report Ready), live sweep progress (trial N/M, best test `win_days_pct`), sortable leaderboard (train vs. test side-by-side, train−test gap, net PnL, cost drag), Best Config detail card with robustness label + Monte Carlo band, null-benchmark callout, daily net PnL heatmap, download links (.xlsx + .csv). Persistent non-dismissible disclaimer: "Backtest only — no live trading."
- **Strategy D panel:** Leaderboard sorted by Infrastructure Score, Bottleneck Map (market concentration by category), Anti-Hype Wall (high narrative / low physical capacity), per-stock detail page with highlighted PDF evidence snippets, Telegram/webhook alert status.
- Theme: deep navy (#0b1f3a / #071630 / #0e2647) with restrained gold accent (#f7c75a / #f0b429 / #d99a16), Inter font, hairline borders, tabular figures for numbers. Full spec in `design/theme.json` once generated.
- See `claude_design_prompt.md` for the prompt used to generate the visual reference design.

## Coding Conventions
- Type-annotate Python (mypy-clean where practical).
- No bare `except:` — every exception path must be specific and logged.
- Config (API keys, capital limits, vol thresholds) in env vars / `.env`, never hardcoded. `.env` is gitignored.
- Tests live alongside the module they test; routing safety tests (Strategy A/B isolation) are mandatory before any execution-layer PR is considered done.

## Working Style for Claude Code
- Read `TASKS.md`, find the next unchecked item, confirm scope before large refactors.
- For anything touching live order placement (Strategy B), pause and confirm with the user before running against production credentials — paper/sandbox mode by default.
- Strategy C: never add execution routing. If the user asks to "go live" with a backtested config, stop and discuss before writing any code.
- Strategy D: never add order-placement code. It is a research/alerting tool only.
- Keep commits scoped to one phase/task. Update `TASKS.md` checkboxes in the same commit as the code.
- Prefer extending the shared spine (Phase 1/3) over duplicating logic per-strategy.
- Detailed task checklists for Strategies C and D live in `TASKS_JARVIS_BACKTESTER.md` and `TASKS_BRAHMAAI.md` respectively; the canonical merged view is in `TASKS.md`.
