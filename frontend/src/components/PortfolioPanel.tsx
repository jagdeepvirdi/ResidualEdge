/**
 * Portfolio Tab — Cross-strategy investment summary.
 *
 * Shows:
 * 1. Strategy allocation cards — one per strategy, showing type, capital/notional, P&L
 * 2. Strategy B holdings detail — the only real-capital strategy
 * 3. Strategy E active paper positions
 * 4. Unified strategy activity log
 */
import { useState, useEffect, useMemo } from 'react'
import { C, FONT, RADIUS } from '../theme'
import type { Holding, LogEntry, StrategyEState } from '../types'

interface NavPoint { date: string; portfolio_value: number; invested_capital: number }

// ---------------------------------------------------------------------------
// Equity curve chart — Strategy B real NAV vs. invested capital
// ---------------------------------------------------------------------------
const EC_VW = 700, EC_VH = 140
const EC_PAD = { top: 14, right: 20, bottom: 26, left: 58 }
const ecInnerW = EC_VW - EC_PAD.left - EC_PAD.right
const ecInnerH = EC_VH - EC_PAD.top - EC_PAD.bottom

function EquityCurveChart({ history }: { history: NavPoint[] }) {
  const data = useMemo(() => {
    if (history.length < 2) return null
    const vals = history.map(h => h.portfolio_value)
    const caps = history.map(h => h.invested_capital)
    const allVals = [...vals, ...caps].filter(v => v > 0)
    if (allVals.length === 0) return null
    const minV = Math.min(...allVals) * 0.97
    const maxV = Math.max(...allVals) * 1.03
    const n = history.length

    const px = (i: number) => EC_PAD.left + (i / (n - 1)) * ecInnerW
    const py = (v: number) => EC_PAD.top + ecInnerH - ((v - minV) / (maxV - minV)) * ecInnerH

    const navPts = history.map((h, i) => `${px(i)},${py(h.portfolio_value)}`).join(' ')
    const capPts = history.map((h, i) => `${px(i)},${py(h.invested_capital)}`).join(' ')

    // Y-axis ticks (4 levels)
    const step = (maxV - minV) / 3
    const yTicks = Array.from({ length: 4 }, (_, i) => {
      const v = minV + i * step
      return { y: py(v), label: v >= 1e5 ? `₹${(v / 1e5).toFixed(1)}L` : `₹${Math.round(v / 1000)}k` }
    })

    // X-axis ticks (up to 6)
    const xStep = Math.max(1, Math.floor(n / 6))
    const xTicks = history.filter((_, i) => i % xStep === 0 || i === n - 1).map((h) => {
      const origIdx = history.indexOf(h)
      return { x: px(origIdx), label: h.date.slice(5) }
    })

    return { navPts, capPts, yTicks, xTicks, minV, maxV, n }
  }, [history])

  if (!data) {
    return (
      <div style={{ height: EC_VH, display: 'flex', alignItems: 'center', justifyContent: 'center', color: C.textVeryFaint, fontSize: 11, fontStyle: 'italic' }}>
        Equity curve will appear after the first daily NAV snapshot (16:15 IST, Mon-Fri)
      </div>
    )
  }

  return (
    <svg viewBox={`0 0 ${EC_VW} ${EC_VH}`} style={{ width: '100%', maxWidth: EC_VW, height: EC_VH, display: 'block' }}>
      <defs>
        <linearGradient id="navFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={C.gold} stopOpacity={0.22} />
          <stop offset="100%" stopColor={C.gold} stopOpacity={0.01} />
        </linearGradient>
      </defs>
      {/* Y-axis ticks */}
      {data.yTicks.map(t => (
        <g key={t.label}>
          <line x1={EC_PAD.left} x2={EC_PAD.left + ecInnerW} y1={t.y} y2={t.y} stroke="rgba(255,255,255,0.05)" strokeWidth={1} />
          <text x={EC_PAD.left - 4} y={t.y + 3.5} textAnchor="end" fontSize={9} fill={C.textVeryFaint} fontFamily="monospace">{t.label}</text>
        </g>
      ))}
      {/* X-axis ticks */}
      {data.xTicks.map(t => (
        <g key={t.label}>
          <text x={t.x} y={EC_VH - 6} textAnchor="middle" fontSize={9} fill={C.textVeryFaint} fontFamily="monospace">{t.label}</text>
        </g>
      ))}
      {/* Invested capital line (dashed blue) */}
      <polyline points={data.capPts} fill="none" stroke="rgba(123,143,204,0.5)" strokeWidth={1.2} strokeDasharray="4 3" />
      {/* NAV fill area */}
      <polygon
        points={`${EC_PAD.left},${EC_PAD.top + ecInnerH} ${data.navPts} ${EC_PAD.left + ecInnerW},${EC_PAD.top + ecInnerH}`}
        fill="url(#navFill)"
      />
      {/* NAV line */}
      <polyline points={data.navPts} fill="none" stroke={C.gold} strokeWidth={2} strokeLinejoin="round" />
      {/* Legend */}
      <line x1={EC_PAD.left + 4} x2={EC_PAD.left + 18} y1={EC_PAD.top + 4} y2={EC_PAD.top + 4} stroke={C.gold} strokeWidth={2} />
      <text x={EC_PAD.left + 22} y={EC_PAD.top + 7.5} fontSize={9.5} fill={C.textSub} fontFamily="sans-serif">Portfolio Value</text>
      <line x1={EC_PAD.left + 110} x2={EC_PAD.left + 124} y1={EC_PAD.top + 4} y2={EC_PAD.top + 4} stroke="rgba(123,143,204,0.7)" strokeWidth={1.5} strokeDasharray="4 3" />
      <text x={EC_PAD.left + 128} y={EC_PAD.top + 7.5} fontSize={9.5} fill={C.textSub} fontFamily="sans-serif">Invested Capital</text>
    </svg>
  )
}

interface Props {
  holdings: Holding[]
  capital: number | null
  unrealised_pnl?: number | null
  pnl_a: number | null
  pnl_b: number | null
  n_outliers: number
  n_symbols: number
  beta: number | null
  strategyEState: StrategyEState | null
  logs: LogEntry[]
}

function fmtInr(n: number | null): string {
  if (n == null) return '—'
  if (n === 0) return '₹0'
  const abs = Math.abs(n)
  const sign = n < 0 ? '−' : '+'
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function fmtInrAbs(n: number | null): string {
  if (n == null) return '—'
  const abs = Math.abs(n)
  if (abs >= 1e7) return `₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `₹${(abs / 1e5).toFixed(2)} L`
  return `₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

const BADGE: Record<string, { label: string; color: string; bg: string }> = {
  live:     { label: 'LIVE · CNC DELIVERY', color: C.green,   bg: 'rgba(52,210,123,0.12)' },
  paper:    { label: 'PAPER ONLY',           color: C.yellow,  bg: 'rgba(240,180,41,0.10)' },
  research: { label: 'RESEARCH ONLY',        color: '#7b8fcc', bg: 'rgba(123,143,204,0.12)' },
  readonly: { label: 'READ-ONLY ANALYTICS',  color: C.textDim, bg: 'rgba(125,147,178,0.10)' },
}

function TypeBadge({ type }: { type: keyof typeof BADGE }) {
  const b = BADGE[type]
  return (
    <span style={{
      fontSize: 9.5, fontWeight: 700, letterSpacing: '0.07em',
      color: b.color, background: b.bg,
      border: `1px solid ${b.color}33`,
      borderRadius: 4, padding: '2px 7px',
    }}>{b.label}</span>
  )
}

interface StrategyCardProps {
  name: string
  fullName: string
  type: keyof typeof BADGE
  capitalLabel: string
  capitalValue: string
  pnlLabel: string
  pnlValue: string
  pnlColor: string
  meta: string[]
}

function StrategyCard({ name, fullName, type, capitalLabel, capitalValue, pnlLabel, pnlValue, pnlColor, meta }: StrategyCardProps) {
  return (
    <div style={{
      background: C.bgCard, borderRadius: RADIUS.lg,
      border: `1px solid ${C.border}`, padding: '16px 18px',
      display: 'flex', flexDirection: 'column', gap: 10,
    }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 }}>
        <div>
          <div style={{ fontSize: 11, color: C.textFaint, fontWeight: 600, letterSpacing: '0.06em', textTransform: 'uppercase' }}>{name}</div>
          <div style={{ fontSize: 13, fontWeight: 700, color: C.textHigh, marginTop: 1 }}>{fullName}</div>
        </div>
        <TypeBadge type={type} />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, paddingTop: 10, borderTop: `1px solid ${C.border}` }}>
        <div>
          <div style={{ fontSize: 10, color: C.textFaint, textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 3 }}>{capitalLabel}</div>
          <div style={{ fontSize: 17, fontWeight: 700, fontFamily: FONT.mono, color: C.textHigh, fontVariantNumeric: 'tabular-nums' }}>{capitalValue}</div>
        </div>
        <div>
          <div style={{ fontSize: 10, color: C.textFaint, textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 3 }}>{pnlLabel}</div>
          <div style={{ fontSize: 17, fontWeight: 700, fontFamily: FONT.mono, color: pnlColor, fontVariantNumeric: 'tabular-nums' }}>{pnlValue}</div>
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
        {meta.map((m, i) => (
          <div key={i} style={{ fontSize: 11, color: C.textFaint }}>{m}</div>
        ))}
      </div>
    </div>
  )
}

export function PortfolioPanel({
  holdings, capital, unrealised_pnl,
  pnl_a, pnl_b, n_outliers, n_symbols, beta,
  strategyEState, logs,
}: Props) {
  const totalStratBValue = holdings.reduce((s, h) => s + (h.current_value_rs ?? 0), 0)
  const paperEPnl = strategyEState?.positions.reduce((s, p) => s + p.unrealised_pnl, 0) ?? 0

  const LOG_LEVEL_COLOR: Record<string, string> = { INFO: C.textDim, WARN: C.yellow, ERROR: C.red }

  const [xirr, setXirr] = useState<{ xirr_pct: number | null; message?: string } | null>(null)
  const [navHistory, setNavHistory] = useState<NavPoint[]>([])

  useEffect(() => {
    const fetchXirr = () =>
      fetch('http://localhost:8765/api/portfolio/xirr')
        .then(r => r.json())
        .then(setXirr)
        .catch(() => {})
    const fetchNav = () =>
      fetch('http://localhost:8765/api/portfolio/nav_history')
        .then(r => r.json())
        .then((d: { history: NavPoint[] }) => setNavHistory(d.history ?? []))
        .catch(() => {})

    fetchXirr()
    fetchNav()
    const id = setInterval(() => { fetchXirr(); fetchNav() }, 5 * 60 * 1000)
    return () => clearInterval(id)
  }, [])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* Header */}
      <div style={{
        display: 'flex', alignItems: 'center', gap: 12,
        padding: '14px 18px',
        background: C.bgCard, borderRadius: RADIUS.lg, border: `1px solid ${C.border}`,
      }}>
        <div style={{ width: 6, height: 24, borderRadius: 3, background: `linear-gradient(180deg,${C.gold},${C.goldDark})` }} />
        <div>
          <div style={{ fontSize: 15, fontWeight: 700, color: C.textHigh }}>Strategy Portfolio</div>
          <div style={{ fontSize: 11.5, color: C.textFaint, marginTop: 1 }}>
            Cross-strategy summary — capital deployed, P&L, and active positions across all five strategies
          </div>
        </div>
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 24 }}>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: 10, color: C.textFaint, textTransform: 'uppercase', letterSpacing: '0.07em' }}>Live Capital (Strategy B)</div>
            <div style={{ fontSize: 20, fontWeight: 800, fontFamily: FONT.mono, color: C.green }}>{fmtInrAbs(capital)}</div>
          </div>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: 10, color: C.textFaint, textTransform: 'uppercase', letterSpacing: '0.07em' }}>Unrealised P&L (B)</div>
            <div style={{ fontSize: 20, fontWeight: 800, fontFamily: FONT.mono, color: (unrealised_pnl ?? 0) >= 0 ? C.green : C.red }}>
              {fmtInr(unrealised_pnl ?? null)}
            </div>
          </div>
          <div style={{ textAlign: 'right', borderLeft: `1px solid ${C.border}`, paddingLeft: 24 }}>
            <div style={{ fontSize: 10, color: C.textFaint, textTransform: 'uppercase', letterSpacing: '0.07em' }}>XIRR (Strategy B)</div>
            {xirr?.xirr_pct != null ? (
              <div style={{ fontSize: 20, fontWeight: 800, fontFamily: FONT.mono, color: xirr.xirr_pct >= 0 ? C.green : C.red }}>
                {(xirr.xirr_pct >= 0 ? '+' : '') + xirr.xirr_pct.toFixed(1)}%
              </div>
            ) : (
              <div style={{ fontSize: 13, fontWeight: 600, fontFamily: FONT.mono, color: C.textVeryFaint, marginTop: 4 }}>
                {xirr?.message ? 'awaiting data' : '—'}
              </div>
            )}
            <div style={{ fontSize: 9.5, color: C.textVeryFaint, marginTop: 2 }}>annualised · money-weighted</div>
          </div>
        </div>
      </div>

      {/* Strategy allocation cards */}
      <div>
        <div style={{ fontSize: 12, fontWeight: 600, color: C.textSub, marginBottom: 10, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          Strategy Allocation
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 12 }}>
          <StrategyCard
            name="Strategy A"
            fullName="Market-Neutral Residual"
            type="paper"
            capitalLabel="Capital at Risk"
            capitalValue="₹0 (paper)"
            pnlLabel="Paper P&L"
            pnlValue={fmtInr(pnl_a)}
            pnlColor={(pnl_a ?? 0) >= 0 ? C.green : C.red}
            meta={[
              `β = ${beta == null ? '—' : beta.toFixed(3)} (target ±0.15)`,
              `${n_outliers} outlier signals`,
              `${n_symbols} stock universe`,
            ]}
          />
          <StrategyCard
            name="Strategy B"
            fullName="Saturated Compounder"
            type="live"
            capitalLabel="Deployed Capital"
            capitalValue={fmtInrAbs(capital)}
            pnlLabel="Unrealised P&L"
            pnlValue={fmtInr(unrealised_pnl ?? pnl_b)}
            pnlColor={(unrealised_pnl ?? pnl_b ?? 0) >= 0 ? C.green : C.red}
            meta={[
              `${holdings.length} holdings`,
              'Elastic-Net dividend scoring',
              'CNC delivery only · no margin',
            ]}
          />
          <StrategyCard
            name="Strategy C"
            fullName="JARVIS Intraday"
            type="research"
            capitalLabel="Capital at Risk"
            capitalValue="₹0 (backtest)"
            pnlLabel="P&L"
            pnlValue="—"
            pnlColor={C.textDim}
            meta={[
              'Optuna walk-forward sweep',
              'NSE 1-min candles',
              'No live orders ever',
            ]}
          />
          <StrategyCard
            name="Strategy D"
            fullName="Brahma-AI Infra"
            type="readonly"
            capitalLabel="Capital at Risk"
            capitalValue="₹0 (analytics)"
            pnlLabel="P&L"
            pnlValue="—"
            pnlColor={C.textDim}
            meta={[
              'LLM filing extraction',
              'Infrastructure score ranking',
              'No orders ever',
            ]}
          />
          <StrategyCard
            name="Strategy E"
            fullName="Medallion-X StatArb"
            type="paper"
            capitalLabel="Capital at Risk"
            capitalValue="₹0 (paper)"
            pnlLabel="Paper P&L"
            pnlValue={fmtInr(paperEPnl)}
            pnlColor={paperEPnl >= 0 ? C.green : C.red}
            meta={[
              `${strategyEState?.n_pairs ?? 7} pairs, ${strategyEState?.n_active ?? 0} active`,
              'Engle-Granger cointegration',
              'Paper positions only',
            ]}
          />
        </div>
      </div>

      {/* Strategy B equity curve — real NAV history */}
      <div>
        <div style={{ fontSize: 12, fontWeight: 600, color: C.textSub, marginBottom: 10, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          Strategy B — Real Equity Curve
        </div>
        <div style={{ background: C.bgCard, borderRadius: RADIUS.lg, border: `1px solid ${C.border}`, padding: '14px 16px' }}>
          <EquityCurveChart history={navHistory} />
          {navHistory.length === 0 && (
            <div style={{ fontSize: 10, color: C.textVeryFaint, marginTop: 6, textAlign: 'center' }}>
              Daily snapshots recorded at 16:15 IST (Mon-Fri) after market close.
              First datapoint will appear tonight if the scheduler is running.
            </div>
          )}
        </div>
      </div>

      {/* Strategy B holdings — the real investment */}
      <div>
        <div style={{ fontSize: 12, fontWeight: 600, color: C.textSub, marginBottom: 10, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          Strategy B — Where Capital Is Invested
        </div>
        <div style={{ background: C.bgCard, borderRadius: RADIUS.lg, border: `1px solid ${C.border}`, overflow: 'hidden' }}>
          <div style={{
            padding: '12px 18px', borderBottom: `1px solid ${C.border}`,
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          }}>
            <span style={{ fontSize: 13, fontWeight: 600, color: C.textHigh }}>Holdings ({holdings.length})</span>
            <span style={{ fontSize: 11, color: C.textFaint, fontFamily: FONT.mono }}>
              {holdings.length > 0 && `Deployed: ${fmtInrAbs(totalStratBValue)}`}
            </span>
          </div>
          {holdings.length === 0 ? (
            <div style={{ padding: 24, textAlign: 'center', color: C.textFaint, fontSize: 13 }}>
              No holdings — run Strategy B pipeline or import via CSV in the Strategy B tab.
            </div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ borderBottom: `1px solid ${C.border}` }}>
                  {['Stock', 'EN Score', 'Weight', 'Qty', 'Avg Buy', 'Last Price', '₹ Invested', '₹ Current Value', 'P&L', '½ Kelly'].map(h => (
                    <th key={h} style={{
                      padding: '8px 14px', textAlign: 'left',
                      fontSize: 10.5, color: C.textFaint,
                      fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.06em',
                    }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {holdings.map((h, i) => {
                  const pnlColor = h.pnl >= 0 ? C.green : C.red
                  return (
                    <tr key={h.tkr} style={{ borderBottom: i < holdings.length - 1 ? `1px solid ${C.border}` : 'none' }}>
                      <td style={{ padding: '9px 14px', fontWeight: 700, color: C.textHigh, fontFamily: FONT.mono, fontSize: 13 }}>{h.tkr}</td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: C.gold }}>{h.score.toFixed(3)}</td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: C.textMid }}>{h.wt.toFixed(1)}%</td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: C.textSub }}>{h.qty ?? '—'}</td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: C.textSub }}>
                        {h.avg_buy_price != null ? `₹${h.avg_buy_price.toFixed(2)}` : '—'}
                      </td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: C.textMid }}>
                        {h.last_price != null ? `₹${h.last_price.toFixed(2)}` : '—'}
                      </td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: C.textSub }}>
                        {h.invested_rs != null ? fmtInrAbs(h.invested_rs) : '—'}
                      </td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: C.textHigh }}>
                        {h.current_value_rs != null ? fmtInrAbs(h.current_value_rs) : '—'}
                      </td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: pnlColor, fontWeight: 600 }}>
                        {fmtInr(h.pnl)}
                      </td>
                      <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 11, color: C.textFaint }}>
                        {h.kelly_f != null ? h.kelly_f.toFixed(3) : '—'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
              <tfoot>
                <tr style={{ borderTop: `1px solid ${C.border}`, background: C.bgInset }}>
                  <td colSpan={6} style={{ padding: '8px 14px', fontSize: 12, color: C.textDim, fontWeight: 600 }}>Total</td>
                  <td style={{ padding: '8px 14px', fontFamily: FONT.mono, fontSize: 12, fontWeight: 700, color: C.textHigh }}>
                    {fmtInrAbs(holdings.reduce((s, h) => s + (h.invested_rs ?? 0), 0))}
                  </td>
                  <td style={{ padding: '8px 14px', fontFamily: FONT.mono, fontSize: 12, fontWeight: 700, color: C.textHigh }}>
                    {fmtInrAbs(totalStratBValue)}
                  </td>
                  <td style={{ padding: '8px 14px', fontFamily: FONT.mono, fontSize: 12, fontWeight: 700,
                    color: holdings.reduce((s, h) => s + h.pnl, 0) >= 0 ? C.green : C.red }}>
                    {fmtInr(holdings.reduce((s, h) => s + h.pnl, 0))}
                  </td>
                  <td />
                </tr>
              </tfoot>
            </table>
          )}
        </div>
      </div>

      {/* Strategy E active pairs */}
      {strategyEState && strategyEState.positions.length > 0 && (
        <div>
          <div style={{ fontSize: 12, fontWeight: 600, color: C.textSub, marginBottom: 10, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            Strategy E — Active Paper Positions
          </div>
          <div style={{ background: C.bgCard, borderRadius: RADIUS.lg, border: `1px solid ${C.border}`, overflow: 'hidden' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ borderBottom: `1px solid ${C.border}` }}>
                  {['Pair', 'Side', 'Entry Date', 'Entry Z', 'Current Z', 'Paper P&L', 'Status'].map(h => (
                    <th key={h} style={{ padding: '8px 14px', textAlign: 'left', fontSize: 10.5, color: C.textFaint, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.06em' }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {strategyEState.positions.map((p, i) => (
                  <tr key={p.id} style={{ borderBottom: i < strategyEState.positions.length - 1 ? `1px solid ${C.border}` : 'none' }}>
                    <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, fontWeight: 700, color: C.textHigh }}>{p.pair_id}</td>
                    <td style={{ padding: '9px 14px', fontSize: 12 }}>
                      <span style={{
                        fontSize: 10, fontWeight: 700, padding: '2px 6px', borderRadius: 3,
                        background: p.side.includes('LONG_A') ? 'rgba(52,210,123,0.15)' : 'rgba(255,107,107,0.15)',
                        color: p.side.includes('LONG_A') ? C.green : C.red,
                      }}>{p.side}</span>
                    </td>
                    <td style={{ padding: '9px 14px', fontSize: 12, color: C.textFaint, fontFamily: FONT.mono }}>{p.entry_date}</td>
                    <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: C.textSub }}>{p.entry_z.toFixed(2)}</td>
                    <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, color: Math.abs(p.current_z) > 2 ? C.yellow : C.textMid }}>{p.current_z.toFixed(2)}</td>
                    <td style={{ padding: '9px 14px', fontFamily: FONT.mono, fontSize: 12, fontWeight: 600,
                      color: p.unrealised_pnl >= 0 ? C.green : C.red }}>
                      {p.unrealised_pnl >= 0 ? '+' : ''}{p.unrealised_pnl.toFixed(2)}%
                    </td>
                    <td style={{ padding: '9px 14px' }}>
                      <span style={{
                        fontSize: 10, fontWeight: 600, padding: '2px 6px', borderRadius: 3,
                        background: 'rgba(240,180,41,0.12)', color: C.yellow,
                      }}>{p.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div style={{ padding: '8px 14px', borderTop: `1px solid ${C.border}`, fontSize: 11, color: C.textFaint, fontStyle: 'italic' }}>
              Paper positions only — Strategy E never places live orders.
            </div>
          </div>
        </div>
      )}

      {/* Unified strategy log */}
      <div>
        <div style={{ fontSize: 12, fontWeight: 600, color: C.textSub, marginBottom: 10, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          Strategy Activity Log
        </div>
        <div style={{
          background: C.bgInset, borderRadius: RADIUS.lg,
          border: `1px solid ${C.border}`,
          height: 280, overflowY: 'auto',
          padding: '10px 14px',
          display: 'flex', flexDirection: 'column', gap: 3,
        }}>
          {logs.length === 0 ? (
            <div style={{ color: C.textFaint, fontSize: 12, fontStyle: 'italic', textAlign: 'center', marginTop: 60 }}>
              No log entries yet.
            </div>
          ) : (
            [...logs].reverse().map((entry) => (
              <div key={entry.id} style={{ display: 'flex', gap: 12, alignItems: 'baseline' }}>
                <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: C.textLog, flexShrink: 0 }}>{entry.t}</span>
                <span style={{
                  fontSize: 9.5, fontWeight: 700, letterSpacing: '0.05em',
                  color: LOG_LEVEL_COLOR[entry.level] ?? C.textDim,
                  width: 36, flexShrink: 0,
                }}>{entry.level}</span>
                <span style={{ fontSize: 11.5, color: C.textMid, fontFamily: FONT.mono }}>{entry.msg}</span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
