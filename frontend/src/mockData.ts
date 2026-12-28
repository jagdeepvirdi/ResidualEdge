import type { AppState, BacktestNavPoint, BacktestState, OvbFlag, ScatterPoint } from './types'

function nowStr(): string {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function buildMockNav(): BacktestNavPoint[] {
  const pts: BacktestNavPoint[] = []
  let navA = 1.0, navB = 1.0, navN = 1.0
  const start = new Date('2019-01-07').getTime()
  const week = 7 * 24 * 3600 * 1000
  for (let i = 0; i < 252; i++) {
    const date = new Date(start + i * week).toISOString().slice(0, 10)
    navA *= 1 + 0.00028 + (Math.random() - 0.5) * 0.0085
    navB *= 1 + 0.00045 + (Math.random() - 0.5) * 0.011
    navN *= 1 + 0.00038 + (Math.random() - 0.5) * 0.0105
    pts.push({ date, strat_a: +navA.toFixed(4), strat_b: +navB.toFixed(4), nifty: +navN.toFixed(4) })
  }
  return pts
}

const _mockNav = buildMockNav()

export const MOCK_BACKTEST: BacktestState = {
  strat_a: {
    information_ratio: 0.82,
    max_drawdown_pct: -0.124,
    max_drawdown_days: 38,
    sharpe_30d: 0.68,
    alpha_vs_nifty_pct: 4.21,
  },
  strat_b: {
    information_ratio: 1.14,
    max_drawdown_pct: -0.187,
    max_drawdown_days: 62,
    sharpe_30d: 0.91,
    alpha_vs_nifty_pct: 6.33,
  },
  nav: _mockNav,
  start_date: '2019-01-07',
  end_date: '2023-12-25',
  n_days: 1260,
  computed_at: new Date().toISOString(),
}

function buildPairZHistory(targetZ: number): number[] {
  const hist: number[] = []
  let z = (Math.random() * 2 - 1) * 1.2
  for (let i = 0; i < 29; i++) {
    z += (Math.random() - 0.5) * 0.35
    z = Math.max(-3.4, Math.min(3.4, z))
    hist.push(+z.toFixed(3))
  }
  hist.push(+targetZ.toFixed(3))
  return hist
}

function buildScatter(): ScatterPoint[] {
  const pts: ScatterPoint[] = []
  for (let i = 0; i < 72; i++) {
    let z = (Math.random() * 2 - 1) * 1.35
    if (Math.random() < 0.13) z = (Math.random() < 0.5 ? 1 : -1) * (2 + Math.random() * 1.3)
    pts.push({ z })
  }
  return pts
}

export const INITIAL_STATE: AppState = {
  backtest: MOCK_BACKTEST,
  pnl: 2483910,
  pnlPct: 3.42,
  pnl_a: 1142600,
  pnl_b: 1341310,
  beta: -0.07,
  capital: 12845000,
  signals: 42,
  openOrders: 6,
  runId: 1184,
  uptimeSec: 66180,
  clock: nowStr(),
  systemStatus: 'Live',
  killArmed: false,
  scatter: buildScatter(),
  logs: [
    { id: 0, t: '09:15:42', level: 'INFO', msg: 'KiteTicker connected | mode=FULL | tokens=212' },
    { id: 1, t: '09:15:43', level: 'INFO', msg: 'Strategy A rebalanced | beta=-0.07 | gross=1.92x' },
    { id: 2, t: '09:15:44', level: 'INFO', msg: 'OVB scan complete | residual outliers=7 | window=63d' },
    { id: 3, t: '09:15:46', level: 'WARN', msg: 'Slippage above model: HDFCBANK 14bps vs 6bps est' },
    { id: 4, t: '09:15:48', level: 'INFO', msg: 'Order routed: Strategy B BUY 50 RELIANCE CNC @ 2,914.20' },
  ],
  stages: [
    { stage: 'Data Ingestion',              status: 'done',    timestamp: '09:14:02', rows_processed: 2418902, message: '' },
    { stage: 'Survivorship / CA Normalizer', status: 'done',   timestamp: '09:14:48', rows_processed: 1902144, message: '' },
    { stage: 'Log-Transform',               status: 'done',    timestamp: '09:15:03', rows_processed: 1902144, message: '' },
    { stage: 'OVB Scanner',                 status: 'running', timestamp: '09:15:31', rows_processed: 318420,  message: '' },
    { stage: 'Backtest Engine',             status: 'idle',    timestamp: 'queued',   rows_processed: 0,       message: '' },
    { stage: 'Order Router',                status: 'idle',    timestamp: 'queued',   rows_processed: 0,       message: '' },
  ],
  pairs: [
    { long: 'HDFCBANK',  short: 'ICICIBANK', z:  2.41, beta: -0.02, pnl:  128400, z_history: buildPairZHistory( 2.41), stop_z: 3.5, holding_days: 12 },
    { long: 'TCS',       short: 'INFY',      z: -2.18, beta:  0.04, pnl:   96100, z_history: buildPairZHistory(-2.18), stop_z: 3.5, holding_days:  8 },
    { long: 'MARUTI',    short: 'M&M',       z:  2.06, beta: -0.01, pnl:   54300, z_history: buildPairZHistory( 2.06), stop_z: 3.5, holding_days: 21 },
    { long: 'SUNPHARMA', short: 'CIPLA',     z:  1.92, beta:  0.03, pnl:  -21800, z_history: buildPairZHistory( 1.92), stop_z: 3.5, holding_days:  3 },
    { long: 'ULTRACEMCO',short: 'SHREECEM',  z: -1.74, beta: -0.05, pnl:   41200, z_history: buildPairZHistory(-1.74), stop_z: 3.5, holding_days: 16 },
    { long: 'AXISBANK',  short: 'KOTAKBANK', z:  2.63, beta:  0.01, pnl:   73900, z_history: buildPairZHistory( 2.63), stop_z: 3.5, holding_days:  5 },
  ],
  holdings: [
    { tkr: 'RELIANCE',   score: 0.94, wt: 9.8, pnl:  184200, invested_rs:  125800, current_value_rs:  310000, qty: 43,  avg_buy_price: 2926.74, last_price: 2982.50, kelly_f: 0.1250, sector: 'Energy',      div_yield_ttm: 0.3, div_growth_3y:  5.2, payout_ratio:  12 },
    { tkr: 'HDFCBANK',   score: 0.91, wt: 9.1, pnl:  142800, invested_rs:  116700, current_value_rs:  259500, qty: 77,  avg_buy_price: 1515.58, last_price: 1665.00, kelly_f: 0.1250, sector: 'Financials',  div_yield_ttm: 1.2, div_growth_3y:  8.4, payout_ratio:  18 },
    { tkr: 'TCS',        score: 0.88, wt: 8.4, pnl:   98600, invested_rs:  107800, current_value_rs:  206400, qty: 27,  avg_buy_price: 3992.59, last_price: 4220.00, kelly_f: 0.1250, sector: 'IT',          div_yield_ttm: 3.8, div_growth_3y: 12.1, payout_ratio:  40 },
    { tkr: 'ICICIBANK',  score: 0.85, wt: 7.9, pnl:  121400, invested_rs:  101400, current_value_rs:  222800, qty: 87,  avg_buy_price: 1165.52, last_price: 1380.00, kelly_f: 0.1250, sector: 'Financials',  div_yield_ttm: 0.8, div_growth_3y: 15.2, payout_ratio:  15 },
    { tkr: 'INFY',       score: 0.82, wt: 7.2, pnl:  -34200, invested_rs:   92400, current_value_rs:   58200, qty: 54,  avg_buy_price: 1711.11, last_price: 1635.00, kelly_f: 0.1250, sector: 'IT',          div_yield_ttm: 2.9, div_growth_3y:  7.8, payout_ratio:  55 },
    { tkr: 'BHARTIARTL', score: 0.79, wt: 6.8, pnl:   76900, invested_rs:   87200, current_value_rs:  164100, qty: 62,  avg_buy_price: 1406.45, last_price: 1591.00, kelly_f: 0.1250, sector: 'Telecom',     div_yield_ttm: 0.5, div_growth_3y: -2.1, payout_ratio:   8 },
    { tkr: 'ITC',        score: 0.77, wt: 6.3, pnl:   41100, invested_rs:   80800, current_value_rs:  121900, qty: 204, avg_buy_price:  396.08, last_price:  455.00, kelly_f: 0.1250, sector: 'FMCG',        div_yield_ttm: 3.6, div_growth_3y:  9.4, payout_ratio:  82 },
    { tkr: 'LT',         score: 0.74, wt: 5.9, pnl:   58700, invested_rs:   75700, current_value_rs:  134400, qty: 20,  avg_buy_price: 3785.00, last_price: 4385.00, kelly_f: 0.1250, sector: 'Industrials', div_yield_ttm: 1.1, div_growth_3y: 11.3, payout_ratio:  22 },
    { tkr: 'SBIN',       score: 0.72, wt: 5.4, pnl:  -18400, invested_rs:   69300, current_value_rs:   50900, qty: 88,  avg_buy_price:  787.50, last_price:  769.00, kelly_f: 0.1250, sector: 'Financials',  div_yield_ttm: 2.1, div_growth_3y: 18.5, payout_ratio:  20 },
    { tkr: 'BAJFINANCE', score: 0.70, wt: 5.0, pnl:   93200, invested_rs:   64100, current_value_rs:  157300, qty: 9,   avg_buy_price: 7122.22, last_price: 7560.00, kelly_f: 0.1250, sector: 'Financials',  div_yield_ttm: 0.2, div_growth_3y: 22.4, payout_ratio:   3 },
    { tkr: 'ASIANPAINT', score: 0.68, wt: 4.6, pnl:   22800, invested_rs:   59000, current_value_rs:   81800, qty: 17,  avg_buy_price: 3470.59, last_price: 3556.00, kelly_f: 0.1250, sector: 'Materials',   div_yield_ttm: 1.5, div_growth_3y:  6.2, payout_ratio:  48 },
    { tkr: 'MARUTI',     score: 0.66, wt: 4.2, pnl:   37500, invested_rs:   53900, current_value_rs:   91400, qty: 6,   avg_buy_price: 8983.33, last_price: 9245.00, kelly_f: 0.1250, sector: 'Auto',        div_yield_ttm: 0.9, div_growth_3y: 14.8, payout_ratio:  16 },
    { tkr: 'TITAN',      score: 0.64, wt: 3.8, pnl:   49100, invested_rs:   48800, current_value_rs:   97900, qty: 12,  avg_buy_price: 4066.67, last_price: 4340.00, kelly_f: 0.1250, sector: 'Consumer',    div_yield_ttm: 0.4, div_growth_3y: 18.1, payout_ratio:  22 },
    { tkr: 'SUNPHARMA',  score: 0.63, wt: 3.4, pnl:   14600, invested_rs:   43600, current_value_rs:   58200, qty: 29,  avg_buy_price: 1503.45, last_price: 1596.00, kelly_f: 0.1250, sector: 'Healthcare',  div_yield_ttm: 0.8, div_growth_3y:  3.4, payout_ratio:  18 },
    { tkr: 'NESTLEIND',  score: 0.61, wt: 3.0, pnl:   -9200, invested_rs:   38500, current_value_rs:   29300, qty: 13,  avg_buy_price: 2961.54, last_price: 2972.00, kelly_f: 0.1250, sector: 'FMCG',        div_yield_ttm: 2.1, div_growth_3y:  8.2, payout_ratio:  75 },
  ],
  dividends: [
    { tkr: 'TCS',      ex: '12 Jun', amt:  18400, status: 'up' },
    { tkr: 'ITC',      ex: '28 May', amt:  31200, status: 'paid' },
    { tkr: 'RELIANCE', ex: '19 Aug', amt:   9600, status: 'announced' },
  ],
  volRows: [
    { asset: 'RELIANCE',   vol: 2.1, thr: 3.5, kelly: 0.21 },
    { asset: 'ADANIENT',   vol: 4.8, thr: 4.5, kelly: 0.00 },
    { asset: 'TATASTEEL',  vol: 3.9, thr: 4.0, kelly: 0.08 },
    { asset: 'HDFCBANK',   vol: 1.6, thr: 3.0, kelly: 0.25 },
    { asset: 'BAJFINANCE', vol: 3.2, thr: 3.5, kelly: 0.12 },
    { asset: 'INFY',       vol: 2.4, thr: 3.5, kelly: 0.18 },
  ],
  n_outliers: 7,
  n_symbols: 350,
  ovbFlags: [
    { symbol: 'TATASTEEL',  ovb:  0.523, beta_short: 1.432, beta_long: 0.909, regime: 'bull',     window_end: '2026-06-12' },
    { symbol: 'SBIN',       ovb:  0.441, beta_short: 1.287, beta_long: 0.846, regime: 'bull',     window_end: '2026-06-12' },
    { symbol: 'INFY',       ovb:  0.381, beta_short: 0.891, beta_long: 0.510, regime: 'sideways', window_end: '2026-06-12' },
    { symbol: 'HDFCBANK',   ovb:  0.312, beta_short: 1.124, beta_long: 0.812, regime: 'bull',     window_end: '2026-06-12' },
    { symbol: 'AXISBANK',   ovb: -0.295, beta_short: 1.083, beta_long: 1.378, regime: 'bear',     window_end: '2026-06-12' },
    { symbol: 'MARUTI',     ovb: -0.267, beta_short: 0.734, beta_long: 1.001, regime: 'sideways', window_end: '2026-06-12' },
    { symbol: 'BAJFINANCE', ovb:  0.251, beta_short: 1.195, beta_long: 0.944, regime: 'bull',     window_end: '2026-06-12' },
  ] as OvbFlag[],
}

export const LOG_POOL: Array<['INFO' | 'WARN' | 'ERROR', string]> = [
  ['INFO',  'KiteTicker connected | mode=FULL | tokens=212'],
  ['INFO',  'Order routed: Strategy B BUY 50 RELIANCE CNC @ 2,914.20'],
  ['WARN',  'Reconnect backoff: KiteTicker ping timeout, retry in 2s'],
  ['INFO',  'OVB scan complete | residual outliers=7 | window=63d'],
  ['INFO',  'Strategy A rebalanced | beta=-0.07 | gross=1.92x'],
  ['WARN',  'Volatility ceiling breached: ADANIENT 14d=4.8% > 4.5%'],
  ['ERROR', 'Order rejected: INSUFFICIENT_MARGIN tag=B-2291'],
  ['INFO',  'Dividend posted: TCS ex-date settled | +18,400'],
  ['INFO',  'access_token renewed via cron | exp=06:00 IST'],
  ['INFO',  'Backtest queued: StratA 2019-2025 | walk-forward=12'],
  ['WARN',  'Slippage above model: HDFCBANK 14bps vs 6bps est'],
  ['INFO',  'Kelly sizing updated | f*=0.18 capped at 0.25'],
  ['INFO',  'KiteTicker reconnected | seq resync ok | lag=38ms'],
  ['INFO',  'Order routed: Strategy A SELL 40 ICICIBANK MIS @ 1,142.05'],
  ['INFO',  'Survivorship filter applied | delisted=14 removed'],
]

export { nowStr }
