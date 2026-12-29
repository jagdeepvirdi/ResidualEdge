import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import { ContextStrip } from './ContextStrip'
import type { OvbFlag, PairRow, ScatterPoint } from '../types'

interface Props {
  scatter: ScatterPoint[]
  pairs: PairRow[]
  beta: number | null
  n_outliers?: number
  n_symbols?: number
  ovbFlags?: OvbFlag[]
}

function signed(n: number, decimals = 2): string {
  return (n >= 0 ? '+' : '') + n.toFixed(decimals)
}

function inrSigned(n: number): string {
  const s = Math.abs(Math.round(n)).toLocaleString('en-IN')
  return (n >= 0 ? '+' : '-') + s
}

function ScatterChart({ scatter }: { scatter: ScatterPoint[] }) {
  const points = scatter.map((p, i) => {
    const cx = 3 + (i / Math.max(scatter.length - 1, 1)) * 94
    let cy = 28 - p.z * 7
    cy = Math.max(2, Math.min(54, cy))
    const out = Math.abs(p.z) > 2
    return { cx: cx.toFixed(2), cy: cy.toFixed(2), r: out ? 1.6 : 0.95, fill: out ? C.goldLight : '#2f5488', op: out ? 1 : 0.72 }
  })

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 8 }}>
        <span style={{ fontSize: 11, color: C.textSub, fontWeight: 600 }}>Residual z-score distribution · 63d window</span>
        <span style={{ fontSize: 11, color: C.textVeryFaint, fontFamily: FONT.mono }}>n={scatter.length}</span>
      </div>
      <div style={{ position: 'relative', background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: 6, height: 182 }}>
        <svg viewBox="0 0 100 56" preserveAspectRatio="none" style={{ width: '100%', height: '100%', display: 'block' }}>
          <line x1="0" y1="14" x2="100" y2="14" stroke="rgba(255,255,255,0.05)" strokeWidth="0.2" />
          <line x1="0" y1="28" x2="100" y2="28" stroke="rgba(255,255,255,0.12)" strokeWidth="0.25" strokeDasharray="1 1" />
          <line x1="0" y1="42" x2="100" y2="42" stroke="rgba(255,255,255,0.05)" strokeWidth="0.2" />
          <line x1="0" y1="20.5" x2="100" y2="20.5" stroke="rgba(240,180,41,0.22)" strokeWidth="0.2" strokeDasharray="1.5 1" />
          <line x1="0" y1="35.5" x2="100" y2="35.5" stroke="rgba(240,180,41,0.22)" strokeWidth="0.2" strokeDasharray="1.5 1" />
          {points.map((pt, i) => (
            <circle key={i} cx={pt.cx} cy={pt.cy} r={pt.r} fill={pt.fill} opacity={pt.op} />
          ))}
        </svg>
        <span style={{ position: 'absolute', top: 7, left: 9, fontSize: 9, color: C.textVeryFaint, fontFamily: FONT.mono }}>+2σ</span>
        <span style={{ position: 'absolute', bottom: 7, left: 9, fontSize: 9, color: C.textVeryFaint, fontFamily: FONT.mono }}>-2σ</span>
      </div>
      <div style={{ display: 'flex', gap: 16, marginTop: 9 }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 10.5, color: C.textSub }}>
          <span style={{ width: 8, height: 8, borderRadius: '50%', background: C.goldLight, boxShadow: '0 0 6px rgba(247,199,90,0.7)', display: 'inline-block' }} />
          z<sub>j</sub> outlier (tradeable)
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 10.5, color: C.textSub }}>
          <span style={{ width: 8, height: 8, borderRadius: '50%', background: '#2f5488', display: 'inline-block' }} />
          within band
        </span>
      </div>
    </div>
  )
}

function ZSparkline({ history, stopZ = 3.5 }: { history: number[]; stopZ?: number }) {
  if (!history || history.length < 2) return null
  const W = 72, H = 22, PAD = 1.5
  const maxZ = Math.max(stopZ + 0.2, ...history.map(Math.abs)) || 3.5
  const toX = (i: number) => PAD + ((i / (history.length - 1)) * (W - PAD * 2))
  const toY = (z: number) => H / 2 - (z / maxZ) * (H / 2 - PAD)
  const pts = history.map((z, i) => `${toX(i).toFixed(1)},${toY(z).toFixed(1)}`).join(' ')
  const entryY  = toY(2.0).toFixed(1)
  const exitY   = toY(0.5).toFixed(1)
  const stopY   = toY(stopZ).toFixed(1)
  const nstopY  = toY(-stopZ).toFixed(1)
  const midY    = (H / 2).toFixed(1)
  const lastZ   = history[history.length - 1]
  const dotColor = Math.abs(lastZ) >= stopZ ? '#ff6b6b' : Math.abs(lastZ) >= 2 ? C.goldLight : '#4e9af1'
  return (
    <svg width={W} height={H} style={{ display: 'block', overflow: 'visible' }}>
      {/* zero line */}
      <line x1={PAD} y1={midY} x2={W - PAD} y2={midY} stroke="rgba(255,255,255,0.08)" strokeWidth="0.5" />
      {/* entry band */}
      <line x1={PAD} y1={entryY}  x2={W - PAD} y2={entryY}  stroke="rgba(247,199,90,0.35)"  strokeWidth="0.5" strokeDasharray="1.5 1" />
      <line x1={PAD} y1={exitY}   x2={W - PAD} y2={exitY}   stroke="rgba(52,210,123,0.30)"  strokeWidth="0.5" strokeDasharray="1 1.5" />
      {/* stop lines */}
      <line x1={PAD} y1={stopY}   x2={W - PAD} y2={stopY}   stroke="rgba(255,107,107,0.40)" strokeWidth="0.5" strokeDasharray="1 1" />
      <line x1={PAD} y1={nstopY}  x2={W - PAD} y2={nstopY}  stroke="rgba(255,107,107,0.40)" strokeWidth="0.5" strokeDasharray="1 1" />
      {/* sparkline */}
      <polyline points={pts} fill="none" stroke="rgba(78,154,241,0.6)" strokeWidth="0.9" strokeLinejoin="round" />
      {/* current dot */}
      <circle cx={toX(history.length - 1).toFixed(1)} cy={toY(lastZ).toFixed(1)} r="1.4" fill={dotColor} />
    </svg>
  )
}

function PairsTable({ pairs }: { pairs: PairRow[] }) {
  const COL = '1.4fr 1.05fr 0.58fr 0.58fr 0.55fr 0.95fr'
  return (
    <div style={{ marginTop: 18 }}>
      <div style={{ display: 'grid', gridTemplateColumns: COL, gap: 8, padding: '0 4px 8px', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textVeryFaint, fontWeight: 600 }}>
        <span>Long / Short pair</span>
        <span style={{ textAlign: 'right' }}>z<sub>j</sub></span>
        <span style={{ textAlign: 'right' }} title="Stop-loss z-level">Stop</span>
        <span style={{ textAlign: 'right' }}>β</span>
        <span style={{ textAlign: 'right' }} title="Holding period in days">Days</span>
        <span style={{ textAlign: 'right' }}>P&amp;L</span>
      </div>
      {pairs.map((p, i) => {
        const zColor   = Math.abs(p.z) > (p.stop_z ?? 3.5) ? '#ff6b6b' : Math.abs(p.z) > 2 ? C.goldLight : C.textMuted
        const pnlColor = p.pnl >= 0 ? '#34d27b' : '#ff6b6b'
        return (
          <div key={i} style={{ display: 'grid', gridTemplateColumns: COL, gap: 8, padding: '8px 4px', borderTop: `1px solid rgba(255,255,255,0.05)`, alignItems: 'center' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 2, fontFamily: FONT.mono, fontSize: 12 }}>
              <span style={{ color: C.textHigh }}><span style={{ color: '#34d27b', fontWeight: 600 }}>L</span> {p.long}</span>
              <span style={{ color: C.textMuted }}><span style={{ color: '#ff6b6b', fontWeight: 600 }}>S</span> {p.short}</span>
            </div>
            {/* z-score + sparkline */}
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 3 }}>
              <span style={{ fontFamily: FONT.mono, fontSize: 13, color: zColor, fontVariantNumeric: 'tabular-nums' }}>{signed(p.z)}</span>
              {p.z_history && p.z_history.length > 0 && <ZSparkline history={p.z_history} stopZ={p.stop_z} />}
            </div>
            <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: '#ff6b6b', textAlign: 'right', fontVariantNumeric: 'tabular-nums', opacity: 0.75 }}>
              {p.stop_z != null ? '±' + p.stop_z.toFixed(1) : '—'}
            </span>
            <span style={{ fontFamily: FONT.mono, fontSize: 12, color: C.textMuted, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{signed(p.beta)}</span>
            <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textVeryFaint, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
              {p.holding_days != null ? p.holding_days + 'd' : '—'}
            </span>
            <span style={{ fontFamily: FONT.mono, fontSize: 13, color: pnlColor, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{inrSigned(p.pnl)}</span>
          </div>
        )
      })}
    </div>
  )
}

function BetaGauge({ beta }: { beta: number }) {
  const betaColor = Math.abs(beta) <= 0.15 ? '#34d27b' : C.gold
  const needle = (((beta + 0.20) / 0.40) * 100).toFixed(1) + '%'
  return (
    <div style={{ marginTop: 16, background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: '13px 15px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 10 }}>
        <span style={{ fontSize: 11, color: C.textSub, fontWeight: 600 }}>Portfolio β · beta-neutral target</span>
        <span style={{ fontSize: 14, fontFamily: FONT.mono, fontWeight: 600, color: betaColor, fontVariantNumeric: 'tabular-nums' }}>{signed(beta)}</span>
      </div>
      <div style={{ position: 'relative', height: 10, borderRadius: 6, background: '#0b1f3a', border: `1px solid rgba(255,255,255,0.06)`, overflow: 'hidden' }}>
        <div style={{ position: 'absolute', top: 0, bottom: 0, left: '12.5%', right: '12.5%', background: 'rgba(52,210,123,0.18)', borderLeft: '1px solid rgba(52,210,123,0.5)', borderRight: '1px solid rgba(52,210,123,0.5)' }} />
        <div style={{ position: 'absolute', top: -2, width: 3, height: 14, borderRadius: 2, background: '#fff', boxShadow: '0 0 7px rgba(255,255,255,0.7)', left: needle, transition: 'left 0.6s ease' }} />
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 6, fontSize: 9.5, color: C.textVeryFaint, fontFamily: FONT.mono }}>
        <span>-0.20</span><span style={{ color: '#34d27b' }}>-0.15</span><span>0.00</span><span style={{ color: '#34d27b' }}>+0.15</span><span>+0.20</span>
      </div>
    </div>
  )
}

function OvbFlagsTable({ flags }: { flags: OvbFlag[] }) {
  const COL = '1.2fr 0.65fr 0.65fr 0.65fr 0.75fr'
  const latestDate = flags[0]?.window_end ?? ''

  return (
    <div style={{ marginTop: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 6 }}>
        <span style={{ fontSize: 11, color: C.textSub, fontWeight: 600 }}>OVB Scanner · Flagged Symbols</span>
        {latestDate && (
          <span style={{ fontSize: 10, color: C.textVeryFaint, fontFamily: FONT.mono }}>{latestDate}</span>
        )}
      </div>
      <div style={{ fontSize: 10.5, color: C.textVeryFaint, marginBottom: 9, lineHeight: 1.5 }}>
        OVB = β-Nifty-only minus β-sector-controlled. High |OVB| means sector/macro factors drive this stock beyond Nifty exposure — Strategy A exploits this residual component.
      </div>

      <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, overflow: 'hidden' }}>
        {flags.length === 0 ? (
          <div style={{ padding: '13px 14px', fontSize: 11.5, color: C.textVeryFaint, fontStyle: 'italic' }}>
            No flagged symbols in latest OVB scan.
          </div>
        ) : (
          <>
            <div style={{ display: 'grid', gridTemplateColumns: COL, gap: 7, padding: '7px 13px', fontSize: 9.5, textTransform: 'uppercase', letterSpacing: '0.09em', color: C.textVeryFaint, fontWeight: 600, borderBottom: `1px solid rgba(255,255,255,0.06)` }}>
              <span>Symbol</span>
              <span style={{ textAlign: 'right' }}>OVB</span>
              <span style={{ textAlign: 'right' }}>β-Nifty</span>
              <span style={{ textAlign: 'right' }}>β-Ctrl</span>
              <span style={{ textAlign: 'right' }}>Regime</span>
            </div>
            {flags.slice(0, 12).map((f) => {
              const ovbAbs = Math.abs(f.ovb)
              const ovbColor = ovbAbs >= 0.4 ? C.goldLight : ovbAbs >= 0.25 ? C.gold : C.textMuted
              const regimeColor = f.regime === 'bull' ? '#34d27b' : f.regime === 'bear' ? '#ff6b6b' : C.textMuted
              return (
                <div key={f.symbol} style={{ display: 'grid', gridTemplateColumns: COL, gap: 7, padding: '6px 13px', borderTop: `1px solid rgba(255,255,255,0.04)`, alignItems: 'center' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontFamily: FONT.mono, fontSize: 12, color: C.textHigh, fontWeight: 600 }}>{f.symbol}</span>
                    {f.is_negative_sector && (
                      <span
                        title={`Negative sector: ${f.sector || 'Unknown'}`}
                        style={{
                          fontSize: 9,
                          fontWeight: 700,
                          color: '#ff6b6b',
                          background: 'rgba(255,107,107,0.12)',
                          border: '1px solid rgba(255,107,107,0.3)',
                          padding: '1px 4px',
                          borderRadius: '4px',
                          textTransform: 'uppercase',
                          cursor: 'help',
                        }}
                      >
                        NEG
                      </span>
                    )}
                  </div>
                  <span style={{ fontFamily: FONT.mono, fontSize: 12, color: ovbColor, textAlign: 'right', fontVariantNumeric: 'tabular-nums', fontWeight: 600 }}>
                    {(f.ovb >= 0 ? '+' : '') + f.ovb.toFixed(3)}
                  </span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textVeryFaint, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                    {f.beta_short.toFixed(3)}
                  </span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textVeryFaint, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                    {f.beta_long.toFixed(3)}
                  </span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: regimeColor, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                    {f.regime}
                  </span>
                </div>
              )
            })}
          </>
        )}
      </div>
    </div>
  )
}

// ---- Pair-leg correlation matrix (ACTION-023) --------------------------------

function corrColor(r: number): string {
  // -1 = red, 0 = dim, +1 = green
  if (r >= 0.6) return 'rgba(52,210,123,0.75)'
  if (r >= 0.3) return 'rgba(52,210,123,0.38)'
  if (r <= -0.6) return 'rgba(255,107,107,0.75)'
  if (r <= -0.3) return 'rgba(255,107,107,0.38)'
  return 'rgba(255,255,255,0.06)'
}

function PairLegCorrelationMatrix({ pairs }: { pairs: PairRow[] }) {
  const [matrix, setMatrix] = useState<number[][] | null>(null)
  const [symbols, setSymbols] = useState<string[]>([])
  const [nDays, setNDays] = useState(0)

  useEffect(() => {
    const unique = [...new Set(pairs.flatMap(p => [p.long, p.short]))].slice(0, 8)
    if (unique.length < 2) return
    fetch(`http://localhost:8765/strategy_a/correlation?symbols=${unique.join(',')}`)
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (d && d.symbols?.length > 0) {
          setSymbols(d.symbols)
          setMatrix(d.matrix)
          setNDays(d.n_days ?? 0)
        }
      })
      .catch(() => {/* non-fatal */})
  }, [pairs])

  if (!matrix || symbols.length < 2) return (
    <div style={{ marginTop: 20, background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: '18px 14px' }}>
      <div style={{ fontSize: 11, color: C.textSub, fontWeight: 600, marginBottom: 8 }}>
        Pair-Leg Return Correlation · 63d
      </div>
      <div style={{ fontSize: 11, color: C.textVeryFaint, fontStyle: 'italic' }}>
        No pairs data — correlation matrix requires ≥2 symbols in the gatekeeper.
      </div>
    </div>
  )

  const cellSize = Math.min(46, Math.floor(340 / symbols.length))

  return (
    <div style={{ marginTop: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 8 }}>
        <span style={{ fontSize: 11, color: C.textSub, fontWeight: 600 }}>Pair-Leg Return Correlation · 63d window</span>
        {nDays > 0 && <span style={{ fontSize: 10, color: C.textVeryFaint, fontFamily: FONT.mono }}>{nDays}d</span>}
      </div>
      <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: '10px 12px', overflowX: 'auto' }}>
        <div style={{ display: 'inline-grid', gridTemplateColumns: `${cellSize}px repeat(${symbols.length}, ${cellSize}px)`, gap: 3 }}>
          {/* Top-left empty corner */}
          <div />
          {/* Column headers */}
          {symbols.map(s => (
            <div key={s} style={{ fontFamily: FONT.mono, fontSize: 9, color: C.textVeryFaint, textAlign: 'center', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {s.length > 6 ? s.slice(0, 6) : s}
            </div>
          ))}
          {/* Rows */}
          {symbols.map((rowSym, i) => (
            <>
              {/* Row label */}
              <div key={`lbl-${rowSym}`} style={{ fontFamily: FONT.mono, fontSize: 9, color: C.textVeryFaint, display: 'flex', alignItems: 'center', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {rowSym.length > 6 ? rowSym.slice(0, 6) : rowSym}
              </div>
              {/* Cells */}
              {symbols.map((_, j) => {
                const val = matrix[i]?.[j] ?? 0
                const isDiag = i === j
                const bg = isDiag ? 'rgba(240,180,41,0.22)' : corrColor(val)
                return (
                  <div
                    key={`${i}-${j}`}
                    title={`${rowSym} / ${symbols[j]}: ${val.toFixed(2)}`}
                    style={{
                      width: cellSize, height: cellSize,
                      background: bg,
                      borderRadius: 3,
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                    }}
                  >
                    <span style={{ fontFamily: FONT.mono, fontSize: 8.5, color: isDiag ? C.goldLight : 'rgba(255,255,255,0.75)', fontVariantNumeric: 'tabular-nums' }}>
                      {val.toFixed(2)}
                    </span>
                  </div>
                )
              })}
            </>
          ))}
        </div>
        <div style={{ marginTop: 8, display: 'flex', gap: 12, fontSize: 9.5, color: C.textVeryFaint }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <span style={{ width: 10, height: 10, background: 'rgba(52,210,123,0.75)', borderRadius: 2, display: 'inline-block' }} />
            High positive
          </span>
          <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <span style={{ width: 10, height: 10, background: 'rgba(255,107,107,0.75)', borderRadius: 2, display: 'inline-block' }} />
            High negative
          </span>
          <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <span style={{ width: 10, height: 10, background: 'rgba(240,180,41,0.22)', borderRadius: 2, display: 'inline-block' }} />
            Diagonal (self)
          </span>
        </div>
      </div>
    </div>
  )
}

export function StrategyAPanel({ scatter, pairs, beta, n_outliers = 0, n_symbols = 0, ovbFlags = [] }: Props) {
  const stats = `Target beta ±0.15 · Current beta ${beta == null ? '—' : `${beta >= 0 ? '+' : ''}${beta.toFixed(3)}`} · ${n_outliers} outlier signals · ${n_symbols} symbol universe`
  return (
    <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
      <PanelHeader title="Strategy A · Idiosyncratic Residual Engine" live />
      <ContextStrip
        storageKey="strategy-a"
        variant="paper"
        badge="PAPER — NO REAL CAPITAL AT RISK"
        description="Strips Nifty 50 and sector beta from each stock's daily return via rolling 63-day OLS orthogonalization, then z-scores the idiosyncratic residual. Long-short pairs are assembled from outlier stocks (|z| > 2σ) while keeping portfolio beta within ±0.15."
        stats={stats}
      />
      <div style={{ padding: 16 }}>
        <ScatterChart scatter={scatter} />
        <PairsTable pairs={pairs} />
        <PairLegCorrelationMatrix pairs={pairs} />
        {beta != null && <BetaGauge beta={beta} />}
        <OvbFlagsTable flags={ovbFlags} />
      </div>
    </div>
  )
}
