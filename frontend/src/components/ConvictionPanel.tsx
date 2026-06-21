import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'

interface ConvictionItem {
  symbol: string
  votes: number
  tier: 'HIGH' | 'MEDIUM' | 'LOW'
  voters: string[]
  details: {
    strategy_a_z?: number
    strategy_b_score?: number
    strategy_e_pair?: string
    strategy_e_signal?: string
    macro_sector?: string
    macro_score?: number
  }
}

interface ConvictionState {
  conviction: ConvictionItem[]
  total_scored: number
}

export function ConvictionPanel() {
  const [data, setData] = useState<ConvictionState | null>(null)
  const [loading, setLoading] = useState<boolean>(true)

  useEffect(() => {
    fetch('http://localhost:8765/conviction/latest')
      .then(r => r.ok ? r.json() : null)
      .then((res: ConvictionState | null) => {
        setData(res)
        setLoading(false)
      })
      .catch(err => {
        console.error('Failed to fetch conviction results:', err)
        setLoading(false)
      })
  }, [])

  if (loading) {
    return (
      <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, padding: 24, textAlign: 'center', color: C.textVeryFaint }}>
        Loading Unified Conviction Candidates...
      </div>
    )
  }

  if (!data || !data.conviction || data.conviction.length === 0) {
    return (
      <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, padding: 24, textAlign: 'center', color: C.textVeryFaint, fontStyle: 'italic' }}>
        No conviction candidate data available. Run the daily conviction engine.
      </div>
    )
  }

  const voterColors: Record<string, string> = {
    'Strategy A': '#34d27b', // green
    'Strategy B': '#f0b429', // gold
    'Strategy E': '#8ea3c2', // blue-grey
    'Macro':      '#ff6b6b', // red
  }

  return (
    <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
      <PanelHeader title="Unified Conviction Leaders" live={false} />
      
      {/* 6-B: Non-dismissible disclaimer footer */}
      <div style={{
        background: 'rgba(240,180,41,0.06)',
        borderBottom: `1px solid ${C.border}`,
        padding: '10px 16px',
        fontSize: 11,
        color: C.goldLight,
        fontWeight: 600,
        letterSpacing: '0.01em',
      }}>
        ℹ ADVISORY ONLY · Conviction scores are informational research metrics and do not trigger order placement or allocations.
      </div>

      <div style={{ padding: 16 }}>
        <div style={{ fontSize: 11.5, color: C.textSub, marginBottom: 12, lineHeight: 1.5 }}>
          Aggregates votes across four active models: Strategy A (residual outlier |z| ≥ 2.0), Strategy B (top-15 ranking), Strategy E (active cointegration entry), and Macro Policy (positive sector scoring). Ranks top consensus candidates daily.
        </div>

        <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, overflow: 'hidden' }}>
          <div style={{
            display: 'grid',
            gridTemplateColumns: '1fr 0.8fr 0.8fr 1.6fr 1.8fr',
            gap: 8,
            padding: '8px 14px',
            fontSize: 9.5,
            textTransform: 'uppercase',
            letterSpacing: '0.08em',
            color: C.textVeryFaint,
            fontWeight: 600,
            borderBottom: `1px solid rgba(255,255,255,0.06)`
          }}>
            <span>Symbol</span>
            <span style={{ textAlign: 'center' }}>Tier</span>
            <span style={{ textAlign: 'right' }}>Votes</span>
            <span>Voters</span>
            <span>Voter Details</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column' }}>
            {data.conviction.slice(0, 10).map((c) => {
              const tierColor = c.tier === 'HIGH' ? C.goldLight : C.textMuted
              const tierBg = c.tier === 'HIGH' ? 'rgba(240,180,41,0.12)' : 'rgba(255,255,255,0.04)'
              const tierBorder = c.tier === 'HIGH' ? C.borderGoldFaint : 'rgba(255,255,255,0.06)'

              // Formulate readable details
              const detailsList: string[] = []
              if (c.details.strategy_a_z != null) {
                detailsList.push(`A: z=${c.details.strategy_a_z >= 0 ? '+' : ''}${c.details.strategy_a_z.toFixed(2)}`)
              }
              if (c.details.strategy_b_score != null) {
                detailsList.push(`B: score=${c.details.strategy_b_score.toFixed(2)}`)
              }
              if (c.details.strategy_e_pair) {
                detailsList.push(`E: pair=${c.details.strategy_e_pair} (${c.details.strategy_e_signal === 'LONG_A_SHORT_B' ? 'Long' : 'Short'})`)
              }
              if (c.details.macro_sector) {
                detailsList.push(`Macro: ${c.details.macro_sector} (${c.details.macro_score}/10)`)
              }

              return (
                <div key={c.symbol} style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr 0.8fr 0.8fr 1.6fr 1.8fr',
                  gap: 8,
                  padding: '9px 14px',
                  borderTop: `1px solid rgba(255,255,255,0.04)`,
                  alignItems: 'center'
                }}>
                  <span style={{ fontFamily: FONT.mono, fontSize: 13, color: '#fff', fontWeight: 700 }}>
                    {c.symbol}
                  </span>

                  <div style={{ display: 'flex', justifyContent: 'center' }}>
                    <span style={{
                      fontSize: 9,
                      fontWeight: 800,
                      background: tierBg,
                      color: tierColor,
                      border: `1px solid ${tierBorder}`,
                      padding: '2px 6px',
                      borderRadius: 4,
                      letterSpacing: '0.02em',
                    }}>
                      {c.tier}
                    </span>
                  </div>

                  <span style={{ fontFamily: FONT.mono, fontSize: 12.5, color: C.textHigh, textAlign: 'right', fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
                    {c.votes}/4
                  </span>

                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                    {c.voters.map((v) => (
                      <span key={v} style={{
                        fontSize: 9,
                        fontWeight: 700,
                        color: voterColors[v] || '#fff',
                        background: 'rgba(255,255,255,0.03)',
                        border: `1px solid rgba(255,255,255,0.06)`,
                        padding: '1px 5px',
                        borderRadius: 3,
                      }}>
                        {v}
                      </span>
                    ))}
                  </div>

                  <span style={{ fontSize: 10.5, color: C.textMuted, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {detailsList.join(' · ')}
                  </span>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
