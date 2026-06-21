import type React from 'react'
import { useMemo, memo } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import { ContextStrip } from './ContextStrip'
import { MetricTooltip } from './MetricTooltip'
import type { BacktestState, BacktestNavPoint } from '../types'

interface Props {
  data: BacktestState | null
}

// ---------------------------------------------------------------------------
// SVG NAV Chart
// ---------------------------------------------------------------------------

const VW = 700
const VH = 190
const PAD = { top: 16, right: 18, bottom: 36, left: 52 }
const innerW = VW - PAD.left - PAD.right
const innerH = VH - PAD.top - PAD.bottom

const NavChart = memo(function NavChart({ nav }: { nav: BacktestNavPoint[] }) {
  const computed = useMemo(() => {
    if (!nav.length) return null

    const allVals = nav.flatMap(p => [p.strat_a, p.strat_b, p.nifty])
    const minV = Math.min(...allVals)
    const maxV = Math.max(...allVals)
    const range = maxV - minV || 0.01
    const padV = range * 0.06

    const xOf = (i: number) => PAD.left + (i / Math.max(nav.length - 1, 1)) * innerW
    const yOf = (v: number) => PAD.top + innerH - ((v - minV + padV) / (range + padV * 2)) * innerH

    const buildPath = (key: keyof Pick<BacktestNavPoint, 'strat_a' | 'strat_b' | 'nifty'>) =>
      nav.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(p[key]).toFixed(1)}`).join(' ')

    const yTicks: number[] = []
    const step = range / 3
    for (let t = 0; t < 4; t++) yTicks.push(+(minV + step * t).toFixed(3))

    const xLabels = [
      { i: 0,                          label: nav[0].date.slice(0, 7) },
      { i: Math.floor(nav.length / 2), label: nav[Math.floor(nav.length / 2)].date.slice(0, 7) },
      { i: nav.length - 1,             label: nav[nav.length - 1].date.slice(0, 7) },
    ]

    return {
      pathA: buildPath('strat_a'),
      pathB: buildPath('strat_b'),
      pathNifty: buildPath('nifty'),
      yTicks,
      xLabels,
      xOf,
      yOf,
    }
  }, [nav])

  if (!computed) return null

  const { pathA, pathB, pathNifty, yTicks, xLabels, xOf, yOf } = computed

  return (
    <svg
      viewBox={`0 0 ${VW} ${VH}`}
      width="100%"
      style={{ display: 'block', overflow: 'visible' }}
    >
      {/* horizontal grid lines */}
      {yTicks.map((v) => (
        <g key={v}>
          <line
            x1={PAD.left} x2={PAD.left + innerW}
            y1={yOf(v)} y2={yOf(v)}
            stroke="rgba(255,255,255,0.07)" strokeWidth="1"
          />
          <text
            x={PAD.left - 7} y={yOf(v)}
            fill={C.textDim} fontSize="11"
            textAnchor="end" dominantBaseline="middle"
            fontFamily={FONT.mono}
          >
            {v.toFixed(2)}
          </text>
        </g>
      ))}

      {/* Nifty reference line (dimmed) */}
      <path d={pathNifty} fill="none" stroke={C.textLog} strokeWidth="1.4" strokeDasharray="4 3" opacity="0.8" />

      {/* Strategy B — green */}
      <path d={pathB} fill="none" stroke={C.green} strokeWidth="1.8" />

      {/* Strategy A — gold */}
      <path d={pathA} fill="none" stroke={C.gold} strokeWidth="2" />

      {/* X-axis labels */}
      {xLabels.map(({ i, label }) => (
        <text
          key={i}
          x={xOf(i)} y={PAD.top + innerH + 20}
          fill={C.textDim} fontSize="11"
          textAnchor="middle"
          fontFamily={FONT.mono}
        >
          {label}
        </text>
      ))}

      {/* Legend */}
      <g transform={`translate(${PAD.left + innerW - 180}, ${PAD.top + 2})`}>
        <line x1="0" y1="7" x2="18" y2="7" stroke={C.gold} strokeWidth="2" />
        <text x="22" y="11" fill={C.textMid} fontSize="11" fontFamily={FONT.sans}>Strat A</text>
        <line x1="70" y1="7" x2="88" y2="7" stroke={C.green} strokeWidth="1.8" />
        <text x="92" y="11" fill={C.textMid} fontSize="11" fontFamily={FONT.sans}>Strat B</text>
        <line x1="140" y1="7" x2="158" y2="7" stroke={C.textLog} strokeWidth="1.4" strokeDasharray="4 3" />
        <text x="162" y="11" fill={C.textDim} fontSize="11" fontFamily={FONT.sans}>Nifty</text>
      </g>
    </svg>
  )
})

// ---------------------------------------------------------------------------
// Stats comparison grid
// ---------------------------------------------------------------------------

interface MetricRow {
  label: string
  tooltip: { term: string; definition: string; benchmark: string }
  a: string
  b: string
  higherIsBetter: boolean
}

const METRIC_TOOLTIPS = {
  ir: {
    term: 'Information Ratio (IR)',
    definition: 'Strategy return above the market benchmark divided by the volatility of that excess return. Measures how consistently alpha is generated.',
    benchmark: '> 0.5 acceptable · > 1.0 strong · > 2.0 exceptional',
  },
  dd: {
    term: 'Max Drawdown',
    definition: 'Largest peak-to-trough decline in portfolio value over the period. Higher magnitude = larger loss before recovery.',
    benchmark: '< 15% conservative · < 25% acceptable · > 35% high risk',
  },
  ddDur: {
    term: 'Drawdown Duration',
    definition: 'Trading days from the drawdown peak until the portfolio recovered to its previous high.',
    benchmark: '< 60d fast · 60–180d typical · > 180d prolonged',
  },
  sharpe: {
    term: 'Sharpe Ratio (30d)',
    definition: 'Rolling 30-day return divided by its volatility, annualized. Measures return per unit of risk over the recent window.',
    benchmark: '> 1.0 good · > 1.5 strong · < 0.5 insufficient',
  },
  alpha: {
    term: 'Alpha vs Nifty',
    definition: 'Annualized return that cannot be explained by Nifty 50 movements. Pure strategy edge beyond buying the index.',
    benchmark: '> 2% meaningful · > 5% strong · negative = underperforms index on risk-adjusted basis',
  },
}

function statsRows(data: BacktestState): MetricRow[] {
  const dd  = (v: number) => `${(v * 100).toFixed(1)}%`
  return [
    {
      label: 'Info Ratio (IR)',
      tooltip: METRIC_TOOLTIPS.ir,
      a: data.strat_a.information_ratio.toFixed(2),
      b: data.strat_b.information_ratio.toFixed(2),
      higherIsBetter: true,
    },
    {
      label: 'Max Drawdown',
      tooltip: METRIC_TOOLTIPS.dd,
      a: dd(data.strat_a.max_drawdown_pct),
      b: dd(data.strat_b.max_drawdown_pct),
      higherIsBetter: false,
    },
    {
      label: 'DD Duration',
      tooltip: METRIC_TOOLTIPS.ddDur,
      a: `${data.strat_a.max_drawdown_days}d`,
      b: `${data.strat_b.max_drawdown_days}d`,
      higherIsBetter: false,
    },
    {
      label: 'Sharpe 30d',
      tooltip: METRIC_TOOLTIPS.sharpe,
      a: data.strat_a.sharpe_30d.toFixed(2),
      b: data.strat_b.sharpe_30d.toFixed(2),
      higherIsBetter: true,
    },
    {
      label: 'Alpha vs Nifty',
      tooltip: METRIC_TOOLTIPS.alpha,
      a: `${data.strat_a.alpha_vs_nifty_pct.toFixed(2)}%`,
      b: `${data.strat_b.alpha_vs_nifty_pct.toFixed(2)}%`,
      higherIsBetter: true,
    },
  ]
}

function winnerColor(a: string, b: string, higherIsBetter: boolean): { a: string; b: string } {
  const aNum = parseFloat(a)
  const bNum = parseFloat(b)
  if (isNaN(aNum) || isNaN(bNum) || aNum === bNum) return { a: C.textHigh, b: C.textHigh }
  const aWins = higherIsBetter ? aNum > bNum : aNum < bNum
  return {
    a: aWins ? C.gold : C.textSub,
    b: aWins ? C.textSub : C.green,
  }
}

function StatsGrid({ data }: { data: BacktestState }) {
  const rows = statsRows(data)
  const tdStyle = (color: string): React.CSSProperties => ({
    fontFamily: FONT.mono,
    fontSize: 13,
    color,
    textAlign: 'right',
    padding: '5px 10px 5px 4px',
    fontVariantNumeric: 'tabular-nums',
  })

  return (
    <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'center', minWidth: 0 }}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            <th style={{ textAlign: 'left', padding: '4px 8px 8px', fontSize: 11, color: C.textDim, fontWeight: 500 }}>Metric</th>
            <th style={{ textAlign: 'right', padding: '4px 10px 8px 4px', fontSize: 11, color: C.gold,    fontWeight: 500 }}>Strat A</th>
            <th style={{ textAlign: 'right', padding: '4px 10px 8px 4px', fontSize: 11, color: C.green,   fontWeight: 500 }}>Strat B</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const colors = winnerColor(row.a, row.b, row.higherIsBetter)
            return (
              <tr key={row.label} style={{ borderTop: `1px solid ${C.border}` }}>
                <td style={{ padding: '5px 8px', fontSize: 12, color: C.textSub }}>
                  <span style={{ display: 'inline-flex', alignItems: 'center' }}>
                    {row.label}
                    <MetricTooltip term={row.tooltip.term} definition={row.tooltip.definition} benchmark={row.tooltip.benchmark} />
                  </span>
                </td>
                <td style={tdStyle(colors.a)}>{row.a}</td>
                <td style={tdStyle(colors.b)}>{row.b}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <div style={{ marginTop: 10, fontSize: 10, color: C.textFaint, fontFamily: FONT.mono }}>
        {data.start_date} → {data.end_date} · {data.n_days.toLocaleString()} days
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main panel
// ---------------------------------------------------------------------------

export function BacktestPanel({ data }: Props) {
  if (!data) return null

  const finalNavA = data.nav[data.nav.length - 1]?.strat_a ?? 1
  const finalNavB = data.nav[data.nav.length - 1]?.strat_b ?? 1

  return (
    <div style={{
      background: C.bgCard,
      borderRadius: RADIUS.lg,
      border: `1px solid ${C.border}`,
      overflow: 'hidden',
    }}>
      <PanelHeader
        title="Backtest — 5Y NAV Simulation"
        right={
          <span style={{ fontSize: 11, fontFamily: FONT.mono, display: 'flex', gap: 14 }}>
            <span style={{ color: C.gold }}>A: {((finalNavA - 1) * 100).toFixed(1)}%</span>
            <span style={{ color: C.green }}>B: {((finalNavB - 1) * 100).toFixed(1)}%</span>
            <span style={{ color: C.textDim }}>total return</span>
          </span>
        }
      />

      <ContextStrip
        storageKey="backtest"
        variant="research"
        badge="STATIC-ALLOCATION SIMULATION"
        description="Applies today's Nifty 500 portfolio weights backward through historical price data. This is NOT walk-forward validated — it does not reflect how the strategy would have actually rebalanced month by month. Survivorship bias present."
      />

      <div style={{ display: 'flex', gap: 0, padding: '16px 18px 18px' }}>
        {/* Chart — takes ~65% */}
        <div style={{ flex: '0 0 65%', minWidth: 0 }}>
          <NavChart nav={data.nav} />
        </div>

        {/* Divider */}
        <div style={{ width: 1, background: C.border, margin: '4px 20px' }} />

        {/* Stats table — takes ~35% */}
        <div style={{ flex: 1, minWidth: 0 }}>
          <StatsGrid data={data} />
        </div>
      </div>

      {/* Survivorship-bias warning — persistent, non-dismissible */}
      <div style={{
        padding: '7px 18px',
        borderTop: `1px solid ${C.border}`,
        background: 'rgba(247,199,90,0.05)',
        fontSize: 11,
        color: C.textDim,
        fontFamily: FONT.sans,
      }}>
        Backtest applies today's Nifty 500 universe. Survivorship bias present — equities delisted during the test window are excluded. Results are not forward-looking forecasts.
      </div>
    </div>
  )
}
