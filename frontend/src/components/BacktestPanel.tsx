import type React from 'react'
import { useMemo, memo, useState } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import { ContextStrip } from './ContextStrip'
import { MetricTooltip } from './MetricTooltip'
import type { BacktestState, BacktestNavPoint, TradeRecord } from '../types'

interface Props {
  data: BacktestState | null
}

// ---------------------------------------------------------------------------
// Projection helpers
// ---------------------------------------------------------------------------

const TODAY = new Date('2026-06-21')

const WINDOWS: { label: string; years: number | null }[] = [
  { label: '1Y',  years: 1  },
  { label: '2Y',  years: 2  },
  { label: '3Y',  years: 3  },
  { label: '5Y',  years: 5  },
  { label: '10Y', years: 10 },
  { label: 'All', years: null },
]

const MILESTONES = [
  { label: 'End of 2026', date: new Date('2026-12-31') },
  { label: '5 Years · Jun 2031', date: new Date('2031-06-21') },
  { label: '10 Years · Jun 2036', date: new Date('2036-06-21') },
]

function filterNavWindow(nav: BacktestNavPoint[], years: number): BacktestNavPoint[] {
  if (nav.length < 2) return nav
  const cutoff = new Date(new Date(nav[nav.length - 1].date).getTime() - years * 365.25 * 86400000)
  const slice = nav.filter(p => new Date(p.date) >= cutoff)
  if (slice.length < 2) return nav
  const [ba, bb, bn] = [slice[0].strat_a, slice[0].strat_b, slice[0].nifty]
  return slice.map(p => ({ date: p.date, strat_a: p.strat_a / ba, strat_b: p.strat_b / bb, nifty: p.nifty / bn }))
}

function calcCAGR(nav: BacktestNavPoint[]): { a: number; b: number; n: number; yrs: number } {
  if (nav.length < 2) return { a: 0, b: 0, n: 0, yrs: 0 }
  const f = nav[0], l = nav[nav.length - 1]
  const yrs = (new Date(l.date).getTime() - new Date(f.date).getTime()) / (365.25 * 86400000)
  if (yrs < 0.08) return { a: 0, b: 0, n: 0, yrs }
  const pw = (r: number) => Math.pow(Math.max(r, 0.001), 1 / yrs) - 1
  return { a: pw(l.strat_a / f.strat_a), b: pw(l.strat_b / f.strat_b), n: pw(l.nifty / f.nifty), yrs }
}

function fmtInr(n: number)  { return '₹' + Math.round(n).toLocaleString('en-IN') }
function fmtCagr(n: number) { return (n >= 0 ? '+' : '') + (n * 100).toFixed(1) + '% p.a.' }
function yrsFromToday(d: Date) { return Math.max(0, (d.getTime() - TODAY.getTime()) / (365.25 * 86400000)) }

// ---------------------------------------------------------------------------
// Growth Projection Card
// ---------------------------------------------------------------------------

function GrowthProjectionCard({
  allNav,
  seedCapital,
  windowYears,
  onSeedChange,
  onWindowChange,
}: {
  allNav: BacktestNavPoint[]
  seedCapital: number
  windowYears: number | null
  onSeedChange: (v: number) => void
  onWindowChange: (y: number | null) => void
}) {
  const activeNav = windowYears ? filterNavWindow(allNav, windowYears) : allNav
  const cagr = calcCAGR(activeNav)

  // Historical: what seed capital grows to by backtest end
  const lastNav  = activeNav[activeNav.length - 1]
  const histA = seedCapital * (lastNav?.strat_a ?? 1)
  const histB = seedCapital * (lastNav?.strat_b ?? 1)
  const histN = seedCapital * (lastNav?.nifty   ?? 1)

  // CAGR comparison across all windows
  const windowRows = WINDOWS.map(w => {
    const wNav = w.years ? filterNavWindow(allNav, w.years) : allNav
    const c = calcCAGR(wNav)
    const available = c.yrs >= (w.years ? w.years * 0.6 : 0.5)
    return { ...w, cagr: c, available }
  })
  const maxCagrB = Math.max(...windowRows.filter(w => w.available).map(w => Math.abs(w.cagr.b)), 0.01)

  const proj = (cagr: number, milestone: { date: Date }) =>
    seedCapital * Math.pow(1 + cagr, yrsFromToday(milestone.date))

  const cagrColor = (v: number) => v >= 0.1 ? '#34d27b' : v >= 0 ? C.textMuted : '#ff6b6b'

  return (
    <div style={{ padding: '18px 18px 16px', borderTop: `1px solid ${C.border}` }}>

      {/* Controls row */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 20, flexWrap: 'wrap', marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 11, color: C.textSub, fontWeight: 600 }}>Starting Capital</span>
          <div style={{ position: 'relative' }}>
            <span style={{ position: 'absolute', left: 9, top: '50%', transform: 'translateY(-50%)', fontSize: 11, color: C.gold, fontFamily: FONT.mono, pointerEvents: 'none' }}>₹</span>
            <input
              type="number" min={1000} step={5000} value={seedCapital}
              onChange={e => onSeedChange(Math.max(1000, Number(e.target.value)))}
              style={{
                background: C.bgInset, border: `1px solid ${C.borderGold}`,
                borderRadius: RADIUS.sm, padding: '5px 9px 5px 20px',
                fontFamily: FONT.mono, fontSize: 12, color: C.textHigh, width: 140, outline: 'none',
              }}
            />
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 11, color: C.textSub, fontWeight: 600 }}>Backtest window</span>
          <div style={{ display: 'flex', gap: 4 }}>
            {WINDOWS.map(w => (
              <button key={w.label} onClick={() => onWindowChange(w.years)} style={{
                background: windowYears === w.years ? 'rgba(240,180,41,0.14)' : 'transparent',
                border: `1px solid ${windowYears === w.years ? 'rgba(240,180,41,0.4)' : C.border}`,
                borderRadius: RADIUS.sm, padding: '4px 9px',
                fontSize: 10.5, fontWeight: windowYears === w.years ? 700 : 400,
                color: windowYears === w.years ? C.gold : C.textSub,
                cursor: 'pointer', fontFamily: FONT.sans,
              }}>{w.label}</button>
            ))}
          </div>
        </div>
        <div style={{ marginLeft: 'auto', fontSize: 11, color: C.textVeryFaint, fontFamily: FONT.mono }}>
          {cagr.yrs > 0 && `${cagr.yrs.toFixed(1)}Y window · A: `}
          {cagr.yrs > 0 && <span style={{ color: cagrColor(cagr.a) }}>{fmtCagr(cagr.a)}</span>}
          {cagr.yrs > 0 && ' · B: '}
          {cagr.yrs > 0 && <span style={{ color: cagrColor(cagr.b) }}>{fmtCagr(cagr.b)}</span>}
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 18 }}>

        {/* Left: Historical outcome + Forward projections */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>

          {/* Historical outcome */}
          <div style={{ background: C.bgInset, borderRadius: RADIUS.md, border: `1px solid rgba(255,255,255,0.06)`, padding: '13px 14px' }}>
            <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textSub, fontWeight: 600, marginBottom: 10 }}>
              Historical Outcome — {fmtInr(seedCapital)} invested at start
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
              {[
                { label: 'Strat A', val: histA, color: C.gold },
                { label: 'Strat B', val: histB, color: C.green },
                { label: 'Nifty',   val: histN, color: C.textSub },
              ].map(({ label, val, color }) => (
                <div key={label} style={{ background: C.bgCard, borderRadius: RADIUS.sm, padding: '9px 10px', border: `1px solid ${C.border}` }}>
                  <div style={{ fontSize: 9.5, color: C.textVeryFaint, textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 4 }}>{label}</div>
                  <div style={{ fontFamily: FONT.mono, fontSize: 14, fontWeight: 700, color, fontVariantNumeric: 'tabular-nums' }}>{fmtInr(val)}</div>
                  <div style={{ fontSize: 10, color: val >= seedCapital ? '#34d27b' : '#ff6b6b', fontFamily: FONT.mono, marginTop: 3 }}>
                    {val >= seedCapital ? '+' : ''}{fmtInr(val - seedCapital)}
                    {' '}({((val / seedCapital - 1) * 100).toFixed(1)}%)
                  </div>
                </div>
              ))}
            </div>
            <div style={{ fontSize: 10, color: C.textVeryFaint, marginTop: 8, fontStyle: 'italic' }}>
              Over the selected {cagr.yrs.toFixed(1)}-year backtest window · Static allocation · Survivorship bias present
            </div>
          </div>

          {/* Forward projections */}
          <div style={{ background: C.bgInset, borderRadius: RADIUS.md, border: `1px solid rgba(255,255,255,0.06)`, padding: '13px 14px' }}>
            <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textSub, fontWeight: 600, marginBottom: 10 }}>
              Forward Projection — Starting {fmtInr(seedCapital)} today
            </div>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontFamily: FONT.mono, fontSize: 12 }}>
              <thead>
                <tr style={{ fontSize: 9.5, textTransform: 'uppercase', letterSpacing: '0.06em', color: C.textVeryFaint }}>
                  <th style={{ textAlign: 'left', padding: '3px 0 7px', fontWeight: 600 }}>Milestone</th>
                  <th style={{ textAlign: 'right', padding: '3px 0 7px', color: C.gold, fontWeight: 600 }}>Strat A</th>
                  <th style={{ textAlign: 'right', padding: '3px 0 7px', color: C.green, fontWeight: 600 }}>Strat B</th>
                  <th style={{ textAlign: 'right', padding: '3px 0 7px', fontWeight: 600 }}>Nifty</th>
                </tr>
              </thead>
              <tbody>
                {MILESTONES.map(m => {
                  const pA = proj(cagr.a, m), pB = proj(cagr.b, m), pN = proj(cagr.n, m)
                  return (
                    <tr key={m.label} style={{ borderTop: `1px solid rgba(255,255,255,0.05)` }}>
                      <td style={{ padding: '6px 0', fontSize: 11, color: C.textMuted }}>{m.label}</td>
                      <td style={{ padding: '6px 0', textAlign: 'right', color: C.gold, fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>{fmtInr(pA)}</td>
                      <td style={{ padding: '6px 0', textAlign: 'right', color: C.green, fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>{fmtInr(pB)}</td>
                      <td style={{ padding: '6px 0', textAlign: 'right', color: C.textSub, fontVariantNumeric: 'tabular-nums' }}>{fmtInr(pN)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <div style={{
              marginTop: 10, padding: '9px 12px',
              background: 'rgba(255,107,107,0.06)',
              border: '1px solid rgba(255,107,107,0.22)',
              borderRadius: RADIUS.sm,
            }}>
              <div style={{ fontSize: 10, fontWeight: 700, color: '#ff6b6b', marginBottom: 3, letterSpacing: '0.05em' }}>
                ⚠ NOT A FORECAST — DO NOT USE FOR LIVE CAPITAL DECISIONS
              </div>
              <div style={{ fontSize: 10, color: C.textSub, lineHeight: 1.55 }}>
                Projections apply the historical backtest CAGR forward unchanged. This simulation does not model monthly rebalancing, transaction costs, capital top-ups, or future market conditions. Survivorship bias inflates all CAGR estimates. Adjust the window selector to see how sensitive projections are to lookback period.
              </div>
            </div>
          </div>
        </div>

        {/* Right: Window CAGR comparison */}
        <div style={{ background: C.bgInset, borderRadius: RADIUS.md, border: `1px solid rgba(255,255,255,0.06)`, padding: '13px 14px' }}>
          <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textSub, fontWeight: 600, marginBottom: 12 }}>
            Window Comparison — How does lookback period affect CAGR?
          </div>
          <div style={{ fontSize: 11, color: C.textVeryFaint, lineHeight: 1.5, marginBottom: 14 }}>
            Each row shows the CAGR you would calculate using only that many years of price history. Shorter windows are more volatile; longer windows smooth out cycles.
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {windowRows.map(w => {
              const isActive = windowYears === w.years
              const cagrBPct = w.cagr.b * 100
              const cagrAPct = w.cagr.a * 100
              const barWidthB = Math.min(100, (Math.abs(cagrBPct) / (maxCagrB * 100)) * 100)
              const barWidthA = Math.min(100, (Math.abs(cagrAPct) / (maxCagrB * 100)) * 100)
              return (
                <div
                  key={w.label}
                  onClick={() => onWindowChange(w.years)}
                  style={{
                    background: isActive ? 'rgba(240,180,41,0.07)' : 'transparent',
                    border: `1px solid ${isActive ? 'rgba(240,180,41,0.3)' : 'transparent'}`,
                    borderRadius: RADIUS.sm, padding: '8px 10px',
                    cursor: w.available ? 'pointer' : 'not-allowed',
                    opacity: w.available ? 1 : 0.35,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6 }}>
                    <span style={{ fontFamily: FONT.mono, fontSize: 11, fontWeight: 700, color: isActive ? C.gold : C.textMuted, minWidth: 30 }}>{w.label}</span>
                    {!w.available && <span style={{ fontSize: 9.5, color: C.textVeryFaint }}>not enough data</span>}
                    {w.available && (
                      <div style={{ display: 'flex', gap: 12, marginLeft: 'auto' }}>
                        <span style={{ fontSize: 10.5, fontFamily: FONT.mono, color: C.gold }}>A: {fmtCagr(w.cagr.a)}</span>
                        <span style={{ fontSize: 10.5, fontFamily: FONT.mono, color: C.green }}>B: {fmtCagr(w.cagr.b)}</span>
                        <span style={{ fontSize: 10.5, fontFamily: FONT.mono, color: C.textVeryFaint }}>N: {fmtCagr(w.cagr.n)}</span>
                      </div>
                    )}
                  </div>
                  {w.available && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                      {/* Strat A bar */}
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <span style={{ fontSize: 8.5, color: C.gold, minWidth: 8, fontFamily: FONT.mono }}>A</span>
                        <div style={{ flex: 1, height: 4, background: 'rgba(255,255,255,0.06)', borderRadius: 2, overflow: 'hidden' }}>
                          <div style={{ height: '100%', width: `${barWidthA}%`, background: cagrAPct >= 0 ? C.gold : '#ff6b6b', borderRadius: 2, transition: 'width 0.4s' }} />
                        </div>
                      </div>
                      {/* Strat B bar */}
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <span style={{ fontSize: 8.5, color: C.green, minWidth: 8, fontFamily: FONT.mono }}>B</span>
                        <div style={{ flex: 1, height: 4, background: 'rgba(255,255,255,0.06)', borderRadius: 2, overflow: 'hidden' }}>
                          <div style={{ height: '100%', width: `${barWidthB}%`, background: cagrBPct >= 0 ? C.green : '#ff6b6b', borderRadius: 2, transition: 'width 0.4s' }} />
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
          <div style={{ fontSize: 10, color: C.textVeryFaint, marginTop: 10, lineHeight: 1.5, fontStyle: 'italic' }}>
            Click any window to use its CAGR for the projections on the left and to update the NAV chart above.
          </div>
        </div>

      </div>
    </div>
  )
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
// Rolling Sharpe + Drawdown helpers and charts
// ---------------------------------------------------------------------------

const AUX_VW = 700
const AUX_VH = 125
const AUX_PAD = { top: 14, right: 18, bottom: 26, left: 52 }
const auxInnerW = AUX_VW - AUX_PAD.left - AUX_PAD.right
const auxInnerH = AUX_VH - AUX_PAD.top - AUX_PAD.bottom

function computeRollingSharpe(
  nav: BacktestNavPoint[],
  window = 30,
): { date: string; a: number | null; b: number | null }[] {
  if (nav.length < window + 1) return []
  const rA: number[] = [], rB: number[] = []
  for (let i = 1; i < nav.length; i++) {
    rA.push(nav[i].strat_a / nav[i - 1].strat_a - 1)
    rB.push(nav[i].strat_b / nav[i - 1].strat_b - 1)
  }
  const out: { date: string; a: number | null; b: number | null }[] = []
  for (let i = window - 1; i < rA.length; i++) {
    const slA = rA.slice(i - window + 1, i + 1)
    const slB = rB.slice(i - window + 1, i + 1)
    const mA = slA.reduce((s, r) => s + r, 0) / window
    const mB = slB.reduce((s, r) => s + r, 0) / window
    const sA = Math.sqrt(slA.reduce((s, r) => s + (r - mA) ** 2, 0) / window)
    const sB = Math.sqrt(slB.reduce((s, r) => s + (r - mB) ** 2, 0) / window)
    out.push({
      date: nav[i + 1].date,
      a: sA > 1e-10 ? (mA / sA) * Math.sqrt(252) : null,
      b: sB > 1e-10 ? (mB / sB) * Math.sqrt(252) : null,
    })
  }
  return out
}

function computeDrawdown(
  nav: BacktestNavPoint[],
): { date: string; a: number; b: number }[] {
  let pkA = nav[0]?.strat_a ?? 1, pkB = nav[0]?.strat_b ?? 1
  return nav.map(p => {
    pkA = Math.max(pkA, p.strat_a)
    pkB = Math.max(pkB, p.strat_b)
    return { date: p.date, a: p.strat_a / pkA - 1, b: p.strat_b / pkB - 1 }
  })
}

const RollingSharpechart = memo(function RollingSharpechart({
  data,
}: {
  data: { date: string; a: number | null; b: number | null }[]
}) {
  const comp = useMemo(() => {
    if (!data.length) return null
    const validA = data.map(d => d.a).filter((v): v is number => v !== null)
    const validB = data.map(d => d.b).filter((v): v is number => v !== null)
    const all = [...validA, ...validB]
    if (!all.length) return null
    const minV = Math.max(-2.5, Math.min(...all) - 0.1)
    const maxV = Math.min(4.0, Math.max(...all) + 0.1)
    const range = maxV - minV || 0.01

    const xOf = (i: number) => AUX_PAD.left + (i / Math.max(data.length - 1, 1)) * auxInnerW
    const yOf = (v: number) => AUX_PAD.top + auxInnerH - ((v - minV) / range) * auxInnerH

    let pA = '', pB = ''
    data.forEach((d, i) => {
      if (d.a !== null) pA += `${pA ? 'L' : 'M'}${xOf(i).toFixed(1)},${yOf(d.a).toFixed(1)} `
      if (d.b !== null) pB += `${pB ? 'L' : 'M'}${xOf(i).toFixed(1)},${yOf(d.b).toFixed(1)} `
    })

    const yTicks = [-1, 0, 0.5, 1, 1.5, 2, 3].filter(v => v >= minV && v <= maxV)
    const xLabels = [
      { i: 0, label: data[0].date.slice(0, 7) },
      { i: Math.floor(data.length / 2), label: data[Math.floor(data.length / 2)].date.slice(0, 7) },
      { i: data.length - 1, label: data[data.length - 1].date.slice(0, 7) },
    ]
    return { pA, pB, yTicks, xLabels, xOf, yOf }
  }, [data])

  if (!comp) return null
  const { pA, pB, yTicks, xLabels, xOf, yOf } = comp

  return (
    <svg viewBox={`0 0 ${AUX_VW} ${AUX_VH}`} width="100%" style={{ display: 'block', overflow: 'visible' }}>
      {yTicks.map(v => (
        <g key={v}>
          <line x1={AUX_PAD.left} x2={AUX_PAD.left + auxInnerW} y1={yOf(v)} y2={yOf(v)}
            stroke={v === 0 ? 'rgba(255,255,255,0.18)' : v === 1 || v === 1.5 ? 'rgba(255,255,255,0.05)' : 'rgba(255,255,255,0.05)'}
            strokeWidth={v === 0 ? '1' : '0.7'}
            strokeDasharray={v === 1 ? '3 2' : v === 1.5 ? '3 2' : undefined} />
          <text x={AUX_PAD.left - 7} y={yOf(v)} fill={C.textDim} fontSize="10"
            textAnchor="end" dominantBaseline="middle" fontFamily={FONT.mono}>{v.toFixed(1)}</text>
        </g>
      ))}
      {/* 1.0 good / 1.5 strong reference lines */}
      <line x1={AUX_PAD.left} x2={AUX_PAD.left + auxInnerW} y1={yOf(1.0)} y2={yOf(1.0)}
        stroke="rgba(52,210,123,0.30)" strokeWidth="0.9" strokeDasharray="4 2" />
      <line x1={AUX_PAD.left} x2={AUX_PAD.left + auxInnerW} y1={yOf(1.5)} y2={yOf(1.5)}
        stroke="rgba(247,199,90,0.30)" strokeWidth="0.9" strokeDasharray="4 2" />
      <text x={AUX_PAD.left + auxInnerW + 3} y={yOf(1.0)} fill="rgba(52,210,123,0.55)" fontSize="9" dominantBaseline="middle" fontFamily={FONT.mono}>good</text>
      <text x={AUX_PAD.left + auxInnerW + 3} y={yOf(1.5)} fill="rgba(247,199,90,0.55)" fontSize="9" dominantBaseline="middle" fontFamily={FONT.mono}>strong</text>
      {pB && <path d={pB} fill="none" stroke={C.green} strokeWidth="1.4" opacity="0.8" />}
      {pA && <path d={pA} fill="none" stroke={C.gold} strokeWidth="1.8" />}
      {xLabels.map(({ i, label }) => (
        <text key={i} x={xOf(i)} y={AUX_PAD.top + auxInnerH + 16}
          fill={C.textDim} fontSize="10" textAnchor="middle" fontFamily={FONT.mono}>{label}</text>
      ))}
      <g transform={`translate(${AUX_PAD.left + auxInnerW - 240}, ${AUX_PAD.top})`}>
        <line x1="0" y1="6" x2="14" y2="6" stroke={C.gold} strokeWidth="1.8" />
        <text x="18" y="10" fill={C.textMid} fontSize="10" fontFamily={FONT.sans}>Strat A</text>
        <line x1="62" y1="6" x2="76" y2="6" stroke={C.green} strokeWidth="1.4" />
        <text x="80" y="10" fill={C.textMid} fontSize="10" fontFamily={FONT.sans}>Strat B</text>
        <line x1="122" y1="6" x2="136" y2="6" stroke="rgba(52,210,123,0.5)" strokeWidth="0.9" strokeDasharray="4 2" />
        <text x="140" y="10" fill={C.textDim} fontSize="10" fontFamily={FONT.sans}>1.0 good</text>
        <line x1="192" y1="6" x2="206" y2="6" stroke="rgba(247,199,90,0.5)" strokeWidth="0.9" strokeDasharray="4 2" />
        <text x="210" y="10" fill={C.textDim} fontSize="10" fontFamily={FONT.sans}>1.5 strong</text>
      </g>
    </svg>
  )
})

const DrawdownChart = memo(function DrawdownChart({
  data,
}: {
  data: { date: string; a: number; b: number }[]
}) {
  const comp = useMemo(() => {
    if (!data.length) return null
    const minV = Math.min(...data.flatMap(d => [d.a, d.b]))
    if (minV >= -1e-6) return null
    const range = Math.abs(minV)

    const xOf = (i: number) => AUX_PAD.left + (i / Math.max(data.length - 1, 1)) * auxInnerW
    const yOf = (v: number) => AUX_PAD.top + (Math.abs(v) / range) * auxInnerH
    const y0 = AUX_PAD.top  // zero drawdown at the top

    const pA = data.map((d, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(d.a).toFixed(1)}`).join(' ')
    const pB = data.map((d, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(d.b).toFixed(1)}`).join(' ')
    const lastX = xOf(data.length - 1).toFixed(1)
    const firstX = xOf(0).toFixed(1)
    const fillA = `${pA} L${lastX},${y0} L${firstX},${y0} Z`
    const fillB = `${pB} L${lastX},${y0} L${firstX},${y0} Z`

    const maxDDA = Math.min(...data.map(d => d.a))
    const maxDDB = Math.min(...data.map(d => d.b))
    const pcts = [-0.05, -0.10, -0.20, -0.30, -0.40, -0.50].filter(v => v > minV)

    const xLabels = [
      { i: 0, label: data[0].date.slice(0, 7) },
      { i: Math.floor(data.length / 2), label: data[Math.floor(data.length / 2)].date.slice(0, 7) },
      { i: data.length - 1, label: data[data.length - 1].date.slice(0, 7) },
    ]
    return { pA, pB, fillA, fillB, pcts, maxDDA, maxDDB, y0, xLabels, xOf, yOf }
  }, [data])

  if (!comp) return null
  const { pA, pB, fillA, fillB, pcts, maxDDA, maxDDB, y0, xLabels, xOf, yOf } = comp

  return (
    <svg viewBox={`0 0 ${AUX_VW} ${AUX_VH}`} width="100%" style={{ display: 'block', overflow: 'visible' }}>
      <path d={fillA} fill={`${C.gold}18`} />
      <path d={fillB} fill="rgba(52,210,123,0.09)" />
      <line x1={AUX_PAD.left} x2={AUX_PAD.left + auxInnerW} y1={y0} y2={y0}
        stroke="rgba(255,255,255,0.22)" strokeWidth="1" />
      {pcts.map(v => (
        <g key={v}>
          <line x1={AUX_PAD.left} x2={AUX_PAD.left + auxInnerW} y1={yOf(v)} y2={yOf(v)}
            stroke="rgba(255,255,255,0.06)" strokeWidth="0.7" strokeDasharray="2 2" />
          <text x={AUX_PAD.left - 7} y={yOf(v)} fill={C.textDim} fontSize="10"
            textAnchor="end" dominantBaseline="middle" fontFamily={FONT.mono}>
            {(v * 100).toFixed(0)}%
          </text>
        </g>
      ))}
      <path d={pB} fill="none" stroke={C.green} strokeWidth="1.4" opacity="0.85" />
      <path d={pA} fill="none" stroke={C.gold} strokeWidth="1.6" />
      {xLabels.map(({ i, label }) => (
        <text key={i} x={xOf(i)} y={AUX_PAD.top + auxInnerH + 16}
          fill={C.textDim} fontSize="10" textAnchor="middle" fontFamily={FONT.mono}>{label}</text>
      ))}
      <text x={AUX_PAD.left + auxInnerW} y={AUX_PAD.top + 11}
        fill={C.textDim} fontSize="9.5" textAnchor="end" fontFamily={FONT.mono}>
        Max DD — A: {(maxDDA * 100).toFixed(1)}% · B: {(maxDDB * 100).toFixed(1)}%
      </text>
    </svg>
  )
})

function ChartLabel({ label, desc }: { label: string; desc: string }) {
  return (
    <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, marginBottom: 4 }}>
      <span style={{ fontSize: 11, fontWeight: 600, color: C.textSub, textTransform: 'uppercase', letterSpacing: '0.06em' }}>{label}</span>
      <span style={{ fontSize: 10, color: C.textVeryFaint }}>{desc}</span>
    </div>
  )
}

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
// Trade Journal
// ---------------------------------------------------------------------------

type SortKey = 'symbol' | 'entry_date' | 'exit_date' | 'days_held' | 'pnl_pct' | 'pnl_rs' | 'weight_pct'
type FilterMode = 'all' | 'winners' | 'losers'

function TradeJournal({ trades }: { trades: TradeRecord[] }) {
  const [filter, setFilter] = useState<FilterMode>('all')
  const [sortKey, setSortKey] = useState<SortKey>('pnl_pct')
  const [sortAsc, setSortAsc] = useState(false)
  const [expandedRow, setExpandedRow] = useState<string | null>(null)

  const filtered = useMemo(() => {
    let rows = trades
    if (filter === 'winners') rows = rows.filter(t => t.pnl_pct >= 0)
    if (filter === 'losers')  rows = rows.filter(t => t.pnl_pct < 0)
    return [...rows].sort((a, b) => {
      const va = a[sortKey], vb = b[sortKey]
      if (typeof va === 'string' && typeof vb === 'string')
        return sortAsc ? va.localeCompare(vb) : vb.localeCompare(va)
      return sortAsc ? (va as number) - (vb as number) : (vb as number) - (va as number)
    })
  }, [trades, filter, sortKey, sortAsc])

  function toggleSort(key: SortKey) {
    if (sortKey === key) setSortAsc(p => !p)
    else { setSortKey(key); setSortAsc(false) }
  }

  const winners = trades.filter(t => t.pnl_pct >= 0).length
  const losers  = trades.length - winners
  const totalPnl = trades.reduce((s, t) => s + t.pnl_rs, 0)

  const thStyle = (key: SortKey): React.CSSProperties => ({
    padding: '7px 10px',
    fontSize: 9.5,
    fontWeight: 700,
    textTransform: 'uppercase',
    letterSpacing: '0.07em',
    color: sortKey === key ? C.gold : C.textVeryFaint,
    textAlign: 'right' as const,
    cursor: 'pointer',
    userSelect: 'none' as const,
    whiteSpace: 'nowrap' as const,
  })

  return (
    <div style={{ marginTop: 2 }}>
      {/* Summary bar */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 20, marginBottom: 12, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', gap: 6 }}>
          {(['all', 'winners', 'losers'] as FilterMode[]).map(f => (
            <button key={f} onClick={() => setFilter(f)} style={{
              background: filter === f ? 'rgba(240,180,41,0.12)' : 'transparent',
              border: `1px solid ${filter === f ? 'rgba(240,180,41,0.3)' : C.border}`,
              borderRadius: RADIUS.sm, padding: '4px 12px',
              fontSize: 11, color: filter === f ? C.gold : C.textSub,
              cursor: 'pointer', fontFamily: FONT.sans, textTransform: 'capitalize',
            }}>
              {f === 'all' ? `All (${trades.length})` : f === 'winners' ? `Winners (${winners})` : `Losers (${losers})`}
            </button>
          ))}
        </div>
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 20 }}>
          <span style={{ fontSize: 11, color: C.textVeryFaint }}>
            Net P&L: <span style={{ fontFamily: FONT.mono, color: totalPnl >= 0 ? '#34d27b' : '#ff6b6b', fontWeight: 700 }}>
              {totalPnl >= 0 ? '+' : ''}₹{Math.abs(Math.round(totalPnl)).toLocaleString('en-IN')}
            </span>
          </span>
          <span style={{ fontSize: 11, color: C.textVeryFaint }}>
            Win rate: <span style={{ fontFamily: FONT.mono, color: C.textMuted, fontWeight: 600 }}>
              {trades.length > 0 ? ((winners / trades.length) * 100).toFixed(0) : 0}%
            </span>
          </span>
        </div>
      </div>

      {/* Table */}
      <div style={{ overflowX: 'auto', border: `1px solid ${C.border}`, borderRadius: RADIUS.md, overflow: 'hidden' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontFamily: FONT.mono, fontSize: 12 }}>
          <thead>
            <tr style={{ background: C.bgHeader, borderBottom: `1px solid ${C.border}` }}>
              <th style={{ ...thStyle('symbol'), textAlign: 'left', paddingLeft: 14 }} onClick={() => toggleSort('symbol')}>
                Stock {sortKey === 'symbol' && (sortAsc ? '▲' : '▼')}
              </th>
              <th style={thStyle('entry_date')} onClick={() => toggleSort('entry_date')}>
                Bought {sortKey === 'entry_date' && (sortAsc ? '▲' : '▼')}
              </th>
              <th style={{ ...thStyle('entry_date'), cursor: 'default', color: C.textVeryFaint }}>
                Buy Price
              </th>
              <th style={thStyle('exit_date')} onClick={() => toggleSort('exit_date')}>
                Sold {sortKey === 'exit_date' && (sortAsc ? '▲' : '▼')}
              </th>
              <th style={{ ...thStyle('exit_date'), cursor: 'default', color: C.textVeryFaint }}>
                Sell Price
              </th>
              <th style={thStyle('days_held')} onClick={() => toggleSort('days_held')}>
                Days {sortKey === 'days_held' && (sortAsc ? '▲' : '▼')}
              </th>
              <th style={thStyle('pnl_pct')} onClick={() => toggleSort('pnl_pct')}>
                P&L % {sortKey === 'pnl_pct' && (sortAsc ? '▲' : '▼')}
              </th>
              <th style={thStyle('pnl_rs')} onClick={() => toggleSort('pnl_rs')}>
                P&L ₹ {sortKey === 'pnl_rs' && (sortAsc ? '▲' : '▼')}
              </th>
              <th style={thStyle('weight_pct')} onClick={() => toggleSort('weight_pct')}>
                Wt% {sortKey === 'weight_pct' && (sortAsc ? '▲' : '▼')}
              </th>
              <th style={{ ...thStyle('symbol'), cursor: 'default', color: C.textVeryFaint, paddingRight: 14 }}>
                Reasons
              </th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((t) => {
              const isExp = expandedRow === t.symbol
              const pnlColor = t.pnl_pct >= 0 ? '#34d27b' : '#ff6b6b'
              return (
                <>
                  <tr
                    key={t.symbol}
                    onClick={() => setExpandedRow(isExp ? null : t.symbol)}
                    style={{
                      borderTop: `1px solid rgba(255,255,255,0.04)`,
                      cursor: 'pointer',
                      background: isExp ? 'rgba(240,180,41,0.04)' : 'transparent',
                      transition: 'background 0.15s',
                    }}
                    onMouseEnter={e => { if (!isExp) e.currentTarget.style.background = 'rgba(255,255,255,0.02)' }}
                    onMouseLeave={e => { if (!isExp) e.currentTarget.style.background = 'transparent' }}
                  >
                    <td style={{ padding: '8px 10px 8px 14px', color: C.textHigh, fontWeight: 700 }}>{t.symbol}</td>
                    <td style={{ padding: '8px 10px', color: C.textSub, textAlign: 'right' }}>{t.entry_date}</td>
                    <td style={{ padding: '8px 10px', color: C.textMuted, textAlign: 'right' }}>₹{t.entry_price.toLocaleString('en-IN')}</td>
                    <td style={{ padding: '8px 10px', color: C.textSub, textAlign: 'right' }}>{t.exit_date}</td>
                    <td style={{ padding: '8px 10px', color: C.textMuted, textAlign: 'right' }}>₹{t.exit_price.toLocaleString('en-IN')}</td>
                    <td style={{ padding: '8px 10px', color: C.textVeryFaint, textAlign: 'right' }}>{t.days_held}d</td>
                    <td style={{ padding: '8px 10px', color: pnlColor, fontWeight: 700, textAlign: 'right' }}>
                      {t.pnl_pct >= 0 ? '+' : ''}{t.pnl_pct.toFixed(1)}%
                    </td>
                    <td style={{ padding: '8px 10px', color: pnlColor, textAlign: 'right' }}>
                      {t.pnl_rs >= 0 ? '+' : ''}₹{Math.abs(Math.round(t.pnl_rs)).toLocaleString('en-IN')}
                    </td>
                    <td style={{ padding: '8px 10px', color: C.textVeryFaint, textAlign: 'right' }}>{t.weight_pct.toFixed(1)}%</td>
                    <td style={{ padding: '8px 14px 8px 10px', textAlign: 'right' }}>
                      <span style={{ fontSize: 10, color: isExp ? C.gold : C.textVeryFaint }}>
                        {isExp ? '▲ hide' : '▸ show'}
                      </span>
                    </td>
                  </tr>
                  {isExp && (
                    <tr key={t.symbol + '-exp'} style={{ background: 'rgba(240,180,41,0.03)' }}>
                      <td colSpan={10} style={{ padding: '10px 14px 14px' }}>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                          <div style={{ background: 'rgba(52,210,123,0.06)', border: '1px solid rgba(52,210,123,0.18)', borderRadius: RADIUS.sm, padding: '10px 12px' }}>
                            <div style={{ fontSize: 9, fontWeight: 700, color: '#34d27b', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 6 }}>
                              Entry Reason
                            </div>
                            <div style={{ fontSize: 11, color: C.textSub, lineHeight: 1.6 }}>{t.entry_reason}</div>
                          </div>
                          <div style={{ background: 'rgba(255,107,107,0.06)', border: '1px solid rgba(255,107,107,0.18)', borderRadius: RADIUS.sm, padding: '10px 12px' }}>
                            <div style={{ fontSize: 9, fontWeight: 700, color: '#ff6b6b', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 6 }}>
                              Exit Reason
                            </div>
                            <div style={{ fontSize: 11, color: C.textSub, lineHeight: 1.6 }}>{t.exit_reason}</div>
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </>
              )
            })}
          </tbody>
        </table>

        {filtered.length === 0 && (
          <div style={{ padding: '32px 0', textAlign: 'center', color: C.textVeryFaint, fontSize: 12 }}>
            No trades to display for this filter.
          </div>
        )}
      </div>

      <div style={{ marginTop: 8, fontSize: 10, color: C.textVeryFaint, fontStyle: 'italic' }}>
        Trade log reflects static-allocation backtest. Click any row to expand entry and exit reasons. One record per holding — backtest uses today's weights applied backward through history.
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main panel
// ---------------------------------------------------------------------------

export function BacktestPanel({ data }: Props) {
  const [seedCapital,  setSeedCapital]  = useState(25000)
  const [windowYears,  setWindowYears]  = useState<number | null>(null)

  const activeNav = useMemo(() => {
    if (!data?.nav.length) return []
    return windowYears ? filterNavWindow(data.nav, windowYears) : data.nav
  }, [data?.nav, windowYears])

  const rollingData = useMemo(() => computeRollingSharpe(activeNav), [activeNav])
  const ddData      = useMemo(() => computeDrawdown(activeNav), [activeNav])

  if (!data) return null

  const lastActive = activeNav[activeNav.length - 1]
  const finalNavA = lastActive?.strat_a ?? 1
  const finalNavB = lastActive?.strat_b ?? 1
  const windowLabel = windowYears ? `${windowYears}Y` : 'All'

  return (
    <div style={{
      background: C.bgCard,
      borderRadius: RADIUS.lg,
      border: `1px solid ${C.border}`,
      overflow: 'hidden',
    }}>
      <PanelHeader
        title={`Backtest — NAV Simulation (${windowLabel} window)`}
        right={
          <span style={{ fontSize: 11, fontFamily: FONT.mono, display: 'flex', gap: 14 }}>
            <span style={{ color: C.gold }}>A: {((finalNavA - 1) * 100).toFixed(1)}%</span>
            <span style={{ color: C.green }}>B: {((finalNavB - 1) * 100).toFixed(1)}%</span>
            <span style={{ color: C.textDim }}>total return · {windowLabel}</span>
          </span>
        }
      />

      <ContextStrip
        storageKey="backtest"
        variant="research"
        badge="STATIC-ALLOCATION SIMULATION"
        description="Applies today's Nifty 500 portfolio weights backward through historical price data. This is NOT walk-forward validated — it does not reflect how the strategy would have actually rebalanced month by month. Survivorship bias present."
      />

      <div style={{ padding: '16px 18px 18px', display: 'flex', flexDirection: 'column', gap: 18 }}>
        {/* Top row: NAV chart + stats grid */}
        <div style={{ display: 'flex', gap: 0 }}>
          <div style={{ flex: '0 0 65%', minWidth: 0 }}>
            <NavChart nav={activeNav} />
          </div>
          <div style={{ width: 1, background: C.border, margin: '4px 20px' }} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <StatsGrid data={data} />
          </div>
        </div>

        {/* Rolling 30-day Sharpe */}
        {rollingData.length > 0 && (
          <div>
            <ChartLabel label="Rolling 30-Day Sharpe" desc="annualised · no risk-free rate deducted" />
            <RollingSharpechart data={rollingData} />
          </div>
        )}

        {/* Underwater equity curve (drawdown from peak) */}
        {ddData.length > 0 && (
          <div>
            <ChartLabel label="Underwater Equity Curve" desc="drawdown from running peak · always ≤ 0" />
            <DrawdownChart data={ddData} />
          </div>
        )}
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

      {/* Growth Projections */}
      <GrowthProjectionCard
        allNav={data.nav}
        seedCapital={seedCapital}
        windowYears={windowYears}
        onSeedChange={setSeedCapital}
        onWindowChange={setWindowYears}
      />

      {/* Trade Journal */}
      {data.trades && data.trades.length > 0 && (
        <div style={{ borderTop: `1px solid ${C.border}` }}>
          <div style={{ padding: '14px 18px 4px', display: 'flex', alignItems: 'baseline', gap: 10 }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: C.textHigh, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
              Trade Journal
            </span>
            <span style={{ fontSize: 11, color: C.textVeryFaint }}>
              — when each stock was bought, sold, at what price, and why
            </span>
          </div>
          <div style={{ padding: '0 18px 18px' }}>
            <TradeJournal trades={data.trades} />
          </div>
        </div>
      )}
    </div>
  )
}
