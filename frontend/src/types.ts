// ---- Pipeline event (matches CLAUDE.md spec) ----
export type PipelineStatus = 'idle' | 'running' | 'done' | 'error'

export interface PipelineEvent {
  stage: string
  status: PipelineStatus
  timestamp: string
  rows_processed: number
  message: string
}

// ---- KiteTicker WebSocket connection status ----
export type TickerConnectionStatus = 'connected' | 'reconnecting' | 'disconnected' | 'error'

export interface TickerStatusEvent {
  status: TickerConnectionStatus
  message: string
  timestamp: string
}

// ---- Log entry ----
export type LogLevel = 'INFO' | 'WARN' | 'ERROR'

export interface LogEntry {
  id: number
  t: string
  level: LogLevel
  msg: string
}

// ---- OVB Scanner ----
export interface OvbFlag {
  symbol: string
  ovb: number          // β-Nifty-only minus β-sector-controlled
  beta_short: number   // β from simple Nifty-only regression
  beta_long: number    // β from sector + macro controlled regression
  regime: string       // 'bull' | 'bear' | 'sideways'
  window_end: string   // ISO date "YYYY-MM-DD"
  sector?: string | null
  is_negative_sector?: boolean
}

// ---- Strategy A ----
export interface ScatterPoint {
  z: number
}

export interface PairRow {
  long: string
  short: string
  z: number
  beta: number
  pnl: number
  // 12-C: z-score sparkline + stop level + holding period
  z_history?: number[]
  stop_z?: number
  holding_days?: number
}

export interface StrategyAState {
  scatter: ScatterPoint[]
  pairs: PairRow[]
  beta: number
  n_outliers: number
  n_symbols: number
}

// ---- Strategy B ----
export interface StrategyBState {
  holdings: Holding[]
  dividends: DividendRow[]
  capital: number
  // 2-D: Capital ledger expansion
  seed_capital?: number | null
  topups_total?: number | null
  total_invested?: number | null
  idle_cash?: number | null
  unrealised_pnl?: number | null
  realised_pnl?: number | null
  dividend_income?: number | null
  total_return_pct?: number | null
}

// ---- Backtest ----
export interface BacktestStats {
  information_ratio: number
  max_drawdown_pct: number   // fraction, e.g. -0.124 = -12.4%
  max_drawdown_days: number
  sharpe_30d: number
  alpha_vs_nifty_pct: number // annualized percent, e.g. 4.21 = +4.21 pp/yr
}

export interface BacktestNavPoint {
  date: string
  strat_a: number
  strat_b: number
  nifty: number
}

export interface TradeRecord {
  symbol: string
  strategy: string      // 'A' | 'B'
  entry_date: string
  exit_date: string
  entry_price: number
  exit_price: number
  days_held: number
  pnl_pct: number       // percent, e.g. +12.3 or -4.5
  pnl_rs: number        // ₹ P&L on notional
  notional: number      // ₹ deployed
  weight_pct: number    // portfolio weight %
  entry_reason: string
  exit_reason: string
}

export interface BacktestState {
  strat_a: BacktestStats
  strat_b: BacktestStats
  nav: BacktestNavPoint[]
  trades?: TradeRecord[]
  start_date: string
  end_date: string
  n_days: number
  computed_at: string
}

// ---- Strategy B ----
export interface Holding {
  tkr: string
  score: number
  wt: number
  pnl: number
  // 2-D: Expanded per-holding fields
  invested_rs?: number
  current_value_rs?: number
  qty?: number
  avg_buy_price?: number
  last_price?: number
  // Priority 4-C: Half-Kelly advisory fraction
  kelly_f?: number
  // GICS sector for allocation chart
  sector?: string
  // 12-C: Dividend thesis metrics
  div_yield_ttm?: number   // TTM yield %
  div_growth_3y?: number   // 3-year annualised growth %
  payout_ratio?: number    // earnings payout %
  // 12-E: Tax status + price range context
  buy_date?: string        // ISO date of purchase for LTCG/STCG classification
  week52_high?: number     // 52-week adjusted price high
  week52_low?: number      // 52-week adjusted price low
}

export type DividendStatus = 'up' | 'paid' | 'announced'

export interface DividendRow {
  tkr: string
  ex: string
  amt: number
  status: DividendStatus
}

export interface LedgerRow {
  label: string
  val: string
  color: string
  weight: number
}

// ---- Risk gatekeeper ----
export interface VolRow {
  asset: string
  vol: number
  thr: number
  kelly: number        // full Kelly fraction (informational)
  half_kelly?: number  // Half-Kelly (recommended sizing, from SSE)
  blocked?: boolean    // true when vol exceeds ceiling
  vol_history?: number[] // 30-day rolling vol history for sparkline (ACTION-037)
}

export interface GatekeeperRow {
  symbol: string
  vol_14d: number
  threshold: number
  kelly_f: number
  half_kelly: number
  is_blocked: boolean
  reason: string
}

export interface SectorConcentrationRow {
  sector: string
  pct: number
  breached: boolean
}

export interface GatekeeperState {
  rows: GatekeeperRow[]
  checked_at: string
  var_95_1d?: number       // 1-day 95% portfolio VaR in ₹
  auto_halt?: boolean      // true when intraday circuit breaker has fired
  auto_halt_reason?: string
  holdings_error?: string  // set when risk checks could not run
  sector_concentration?: SectorConcentrationRow[]  // ACTION-038
}

// ---- Top-level app state ----
export interface AppState {
  backtest: BacktestState | null
  pnl: number
  pnlPct: number
  pnl_a: number
  pnl_b: number
  beta: number
  capital: number
  signals: number
  openOrders: number
  runId: number
  uptimeSec: number
  clock: string
  systemStatus: 'Live' | 'Paper' | 'Halted'
  killArmed: boolean
  scatter: ScatterPoint[]
  logs: LogEntry[]
  stages: PipelineEvent[]
  pairs: PairRow[]
  holdings: Holding[]
  dividends: DividendRow[]
  volRows: VolRow[]
  n_outliers: number
  n_symbols: number
  ovbFlags: OvbFlag[]
  // 2-D: Strategy B capital ledger fields
  seed_capital?: number | null
  topups_total?: number | null
  idle_cash?: number | null
  unrealised_pnl?: number | null
  realised_pnl?: number | null
  dividend_income?: number | null
  total_return_pct?: number | null
  // 12-E: Nifty 50 index level (ACTION-036)
  nifty_level?: number | null
  nifty_change_pct?: number | null
}

// ---- Strategy E (Medallion-X) ----
export interface PairSignal {
  pair_id: string
  symbol_a: string
  symbol_b: string
  z_score: number
  signal: 'LONG_A_SHORT_B' | 'SHORT_A_LONG_B' | 'EXIT' | 'STOP' | 'HOLD'
  spread: number
  spread_mean: number
  spread_std: number
  z_history?: number[]  // last 30 rolling z-scores for spread chart
  // Pair metadata from backend config (replaces frontend static PAIR_METADATA map)
  half_life?: number
  oos_sharpe?: number
  is_psu?: boolean
  entry_z_threshold?: number
  exit_z_threshold?: number
  stop_z_threshold?: number
}

// ---- Priority 11 — Foundation Model Overlays ----
export interface FMGateResult {
  gate_passed: boolean
  gate_result?: string    // "PASS" | "FAIL"
  run_date?: string
  v0_agg_sharpe?: string
  v4_agg_sharpe?: string
  gate_margin?: string
  v1_backend?: string
  v2_backend?: string
  v3_backend?: string
  message?: string
}

export interface FMPairOverlay {
  current_z: number
  z_forecast_5d: number[]      // TimesFM 5-day z-score forecast (mean)
  z_p10_5d: number[]           // Chronos-2 P10 cone edge
  z_p90_5d: number[]           // Chronos-2 P90 cone edge
  vol_regime: 'normal' | 'high'
  fm_direction: number         // +1 confirm / 0 neutral / -1 oppose
  fm_uncertainty_mult: number  // 0.5 | 0.75 | 1.0
}

export interface FMOverlayData {
  generated_at: string
  gate_passed: boolean
  pairs: Record<string, FMPairOverlay>
}

export interface PaperPosition {
  id: number
  pair_id: string
  side: string
  entry_date: string
  entry_z: number
  current_z: number
  unrealised_pnl: number
  status: string
}

export interface StrategyEState {
  signals: PairSignal[]
  positions: PaperPosition[]
  n_pairs: number
  n_active: number
  n_entered: number
  n_closed: number
}

export interface CoIntHealthResult {
  pair_id: string
  symbol_a: string
  symbol_b: string
  p_value: number
  is_healthy: boolean
  checked_at: string
}

export interface CoIntHealthState {
  results: CoIntHealthResult[]
  any_unhealthy: boolean
}

export interface ConvictionItem {
  symbol: string
  votes: number
  tier: string
  voters: string[]
  details: Record<string, any>
}

export interface ConvictionState {
  conviction: ConvictionItem[]
  total_scored: number
}
