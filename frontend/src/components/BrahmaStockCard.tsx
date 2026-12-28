import { useState } from 'react'
import { C, FONT, RADIUS } from '../theme'

export type BottleneckCategory = 'Power Generation' | 'Grid Transmission' | 'High-Density Cooling' | 'Industrial RE' | 'Other'

export interface BrahmaStock {
  ticker: string
  name: string
  score: number                      // 0–100 Infrastructure Score
  category: BottleneckCategory
  datacenter_exposure: boolean
  capacity_mw_announced: number
  capacity_mw_commissioned?: number  // ACTION-021
  order_book_cr: number
  confidence: number                 // 0–1
  pe_ratio: number
  is_high_hype_risk: boolean
  evidence_snippet?: string
  management_quote?: string
  score_delta_qoq?: number           // +/- change from prior quarter
  score_history?: number[]           // ACTION-022: last 4 quarterly scores
}

interface Props {
  stock: BrahmaStock
}

const CATEGORY_COLOR: Record<BottleneckCategory, string> = {
  'Power Generation':    '#f0b429',
  'Grid Transmission':  '#60a5fa',
  'High-Density Cooling': '#34d27b',
  'Industrial RE':       '#a78bfa',
  'Other':               '#7d93b2',
}

function ScoreBar({ score }: { score: number }) {
  const color = score >= 70 ? '#34d27b' : score >= 40 ? '#f0b429' : '#ff6b6b'
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <div style={{ flex: 1, height: 6, background: '#0b1f3a', borderRadius: 3, overflow: 'hidden' }}>
        <div style={{ height: '100%', width: `${score}%`, background: color, borderRadius: 3, transition: 'width 0.4s' }} />
      </div>
      <span style={{ fontFamily: FONT.mono, fontSize: 12, color, fontVariantNumeric: 'tabular-nums', minWidth: 30 }}>
        {score.toFixed(0)}
      </span>
    </div>
  )
}

export function BrahmaStockCard({ stock: s }: Props) {
  const [expanded, setExpanded] = useState(false)
  const catColor = CATEGORY_COLOR[s.category]

  return (
    <div style={{
      background: C.bgCard, border: `1px solid ${C.border}`,
      borderRadius: RADIUS.xl, overflow: 'hidden',
    }}>
      {/* Header row */}
      <div style={{
        padding: '12px 14px', background: C.bgHeader,
        borderBottom: `1px solid ${C.border}`,
        display: 'flex', alignItems: 'center', gap: 10,
      }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontFamily: FONT.mono, fontWeight: 700, fontSize: 14, color: C.textHigh }}>{s.ticker}</span>
            {s.is_high_hype_risk && (
              <span style={{
                fontSize: 9, padding: '1px 6px', borderRadius: 999,
                background: 'rgba(255,107,107,0.12)', border: '1px solid rgba(255,107,107,0.3)',
                color: '#ff6b6b', fontWeight: 700, letterSpacing: '0.05em',
              }}>
                HIGH HYPE RISK
              </span>
            )}
          </div>
          <div style={{ fontSize: 10.5, color: C.textSub, marginTop: 2 }}>{s.name}</div>
        </div>

        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{
            fontSize: 9.5, padding: '2px 8px', borderRadius: 999,
            background: `${catColor}15`, border: `1px solid ${catColor}40`,
            color: catColor, fontWeight: 600, letterSpacing: '0.05em',
          }}>
            {s.category}
          </span>
          {s.score_delta_qoq != null && (
            <span style={{ fontFamily: FONT.mono, fontSize: 11, color: s.score_delta_qoq >= 0 ? '#34d27b' : '#ff6b6b' }}>
              {s.score_delta_qoq >= 0 ? '▲' : '▼'} {Math.abs(s.score_delta_qoq).toFixed(1)}
            </span>
          )}
        </div>
      </div>

      {/* Score + key metrics */}
      <div style={{ padding: '12px 14px' }}>
        <div style={{ marginBottom: 10 }}>
          <div style={{ fontSize: 10, color: C.textVeryFaint, marginBottom: 5, textTransform: 'uppercase', letterSpacing: '0.07em' }}>
            Infrastructure Score
          </div>
          <ScoreBar score={s.score} />
        </div>

        {/* Announced vs Commissioned MW (ACTION-021) */}
        {s.capacity_mw_announced > 0 && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase', flexShrink: 0 }}>MW</span>
            <div style={{ flex: 1, background: 'rgba(255,255,255,0.05)', borderRadius: 4, overflow: 'hidden', height: 14, position: 'relative' }}>
              <div style={{ position: 'absolute', inset: 0, background: 'rgba(96,165,250,0.25)', borderRadius: 4 }} />
              {(s.capacity_mw_commissioned ?? 0) > 0 && (
                <div style={{
                  position: 'absolute', top: 0, left: 0, bottom: 0,
                  width: `${Math.min(100, ((s.capacity_mw_commissioned ?? 0) / s.capacity_mw_announced) * 100)}%`,
                  background: '#34d27b', borderRadius: 4,
                }} />
              )}
            </div>
            <span style={{ fontFamily: FONT.mono, fontSize: 10, color: '#60a5fa', whiteSpace: 'nowrap' }}>
              {(s.capacity_mw_commissioned ?? 0) > 0
                ? `${s.capacity_mw_commissioned}/${s.capacity_mw_announced} MW`
                : `${s.capacity_mw_announced} MW announced`}
            </span>
          </div>
        )}

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8, marginBottom: 10 }}>
          {[
            { label: 'Capacity MW', value: s.capacity_mw_announced > 0 ? s.capacity_mw_announced.toLocaleString('en-IN') : 'N/A' },
            { label: 'Order Book', value: s.order_book_cr > 0 ? `₹${s.order_book_cr.toLocaleString('en-IN')}Cr` : 'N/A' },
            { label: 'P/E Ratio', value: s.pe_ratio > 0 ? s.pe_ratio.toFixed(1) + 'x' : 'N/A' },
          ].map((m) => (
            <div key={m.label} style={{ background: C.bgInset, borderRadius: RADIUS.sm, padding: '7px 9px' }}>
              <div style={{ fontSize: 9.5, color: C.textVeryFaint, marginBottom: 3 }}>{m.label}</div>
              <div style={{ fontFamily: FONT.mono, fontSize: 12, color: C.textMid }}>{m.value}</div>
            </div>
          ))}
        </div>

        {/* Confidence + datacenter */}
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 10 }}>
          <div style={{ fontSize: 10, color: C.textVeryFaint }}>
            Confidence: <span style={{ color: s.confidence >= 0.7 ? '#34d27b' : s.confidence >= 0.4 ? '#f0b429' : '#ff6b6b', fontFamily: FONT.mono }}>
              {(s.confidence * 100).toFixed(0)}%
            </span>
          </div>
          <div style={{
            fontSize: 9.5, padding: '1px 7px', borderRadius: 999,
            background: s.datacenter_exposure ? 'rgba(96,165,250,0.1)' : 'rgba(255,255,255,0.04)',
            border: s.datacenter_exposure ? '1px solid rgba(96,165,250,0.3)' : '1px solid rgba(255,255,255,0.07)',
            color: s.datacenter_exposure ? '#60a5fa' : C.textVeryFaint,
          }}>
            {s.datacenter_exposure ? 'DC Exposure Confirmed' : 'No DC Exposure'}
          </div>
        </div>

        {/* Expand/collapse for evidence */}
        {(s.evidence_snippet || s.management_quote) && (
          <>
            <button
              onClick={() => setExpanded((p) => !p)}
              style={{
                background: 'rgba(255,255,255,0.04)', border: `1px solid ${C.border}`,
                borderRadius: RADIUS.sm, padding: '4px 10px',
                fontSize: 10.5, color: C.textSub, cursor: 'pointer', fontFamily: FONT.sans,
                width: '100%',
              }}
            >
              {expanded ? '▾ Hide evidence' : '▸ Show filing evidence'}
            </button>

            {expanded && (
              <div style={{ marginTop: 10, display: 'flex', flexDirection: 'column', gap: 8 }}>
                {s.evidence_snippet && (
                  <div style={{
                    padding: '8px 10px', borderRadius: RADIUS.sm,
                    background: 'rgba(96,165,250,0.06)', border: '1px solid rgba(96,165,250,0.2)',
                    fontSize: 11, color: C.textSub, lineHeight: 1.6, fontStyle: 'italic',
                  }}>
                    <span style={{ fontSize: 9.5, color: '#60a5fa', fontStyle: 'normal', fontWeight: 600, display: 'block', marginBottom: 4 }}>
                      FILING EXTRACT
                    </span>
                    "{s.evidence_snippet}"
                  </div>
                )}
                {s.management_quote && (
                  <div style={{
                    padding: '8px 10px', borderRadius: RADIUS.sm,
                    background: 'rgba(167,139,250,0.06)', border: '1px solid rgba(167,139,250,0.2)',
                    fontSize: 11, color: C.textSub, lineHeight: 1.6, fontStyle: 'italic',
                  }}>
                    <span style={{ fontSize: 9.5, color: '#a78bfa', fontStyle: 'normal', fontWeight: 600, display: 'block', marginBottom: 4 }}>
                      MANAGEMENT QUOTE
                    </span>
                    "{s.management_quote}"
                  </div>
                )}
              </div>
            )}
          </>
        )}

        <div style={{ marginTop: 10, fontSize: 9.5, color: C.textVeryFaint, fontStyle: 'italic' }}>
          Brahma-AI surfaces research signals only. Not a buy recommendation. Verify against primary BSE/NSE filings.
        </div>
      </div>
    </div>
  )
}

// ─── Hypothetical Allocation sub-panel ───────────────────────────────────────

interface HypotheticalAllocationProps {
  stocks: BrahmaStock[]
}

type WeightMode = 'equal' | 'score'

export function HypotheticalAllocationPanel({ stocks }: HypotheticalAllocationProps) {
  const [capital, setCapital] = useState(500000)
  const [mode, setMode] = useState<WeightMode>('score')

  const topStocks = [...stocks].sort((a, b) => b.score - a.score).slice(0, 10)
  const totalScore = topStocks.reduce((s, st) => s + st.score, 0)

  const rows = topStocks.map((st) => {
    const weight = mode === 'equal' ? 1 / topStocks.length : st.score / totalScore
    const allocated = capital * weight
    return { ...st, weight, allocated }
  })

  return (
    <div style={{
      background: C.bgCard, border: `1px solid ${C.border}`,
      borderRadius: RADIUS.xl, padding: '16px 18px',
    }}>
      <div style={{ fontSize: 12, fontWeight: 700, color: C.textHigh, marginBottom: 12 }}>
        Hypothetical Allocation
      </div>

      <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 14, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <label style={{ fontSize: 11, color: C.textSub }}>Capital (₹)</label>
          <input
            type="number" min={10000} step={10000} value={capital}
            onChange={(e) => setCapital(Number(e.target.value))}
            style={{
              background: C.bgInset, border: `1px solid ${C.border}`,
              borderRadius: RADIUS.sm, padding: '4px 9px',
              fontFamily: FONT.mono, fontSize: 11, color: C.textHigh, width: 120, outline: 'none',
            }}
          />
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          {(['equal', 'score'] as WeightMode[]).map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              style={{
                background: mode === m ? 'rgba(240,180,41,0.12)' : 'transparent',
                border: `1px solid ${mode === m ? 'rgba(240,180,41,0.3)' : C.border}`,
                borderRadius: RADIUS.sm, padding: '4px 10px',
                fontSize: 10.5, color: mode === m ? C.gold : C.textSub,
                cursor: 'pointer', fontFamily: FONT.sans, textTransform: 'capitalize',
              }}
            >
              {m}-weight
            </button>
          ))}
        </div>
      </div>

      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontFamily: FONT.mono }}>
          <thead>
            <tr style={{ fontSize: 9.5, textTransform: 'uppercase', letterSpacing: '0.07em', color: C.textVeryFaint }}>
              {['Stock', 'Score', 'Category', 'Weight', '₹ Allocated'].map((h) => (
                <th key={h} style={{ textAlign: h === 'Stock' || h === 'Category' ? 'left' : 'right', padding: '4px 8px 8px', fontWeight: 600 }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.ticker} style={{ borderTop: `1px solid ${C.border}` }}>
                <td style={{ padding: '6px 8px', fontSize: 12, color: C.textHigh, fontWeight: 600 }}>{r.ticker}</td>
                <td style={{ padding: '6px 8px', fontSize: 11, color: C.gold, textAlign: 'right' }}>{r.score.toFixed(0)}</td>
                <td style={{ padding: '6px 8px', fontSize: 10, color: CATEGORY_COLOR[r.category], textAlign: 'left' }}>{r.category}</td>
                <td style={{ padding: '6px 8px', fontSize: 11, color: C.textMuted, textAlign: 'right' }}>{(r.weight * 100).toFixed(1)}%</td>
                <td style={{ padding: '6px 8px', fontSize: 11, color: C.textMid, textAlign: 'right' }}>₹{Math.round(r.allocated).toLocaleString('en-IN')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div style={{ marginTop: 10, fontSize: 10, color: C.textVeryFaint, lineHeight: 1.5, fontStyle: 'italic' }}>
        Hypothetical research scenario only. Not a buy recommendation. Allocations are model outputs — verify against current filings, valuations, and your own risk tolerance before acting.
      </div>
    </div>
  )
}
