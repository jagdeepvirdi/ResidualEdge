import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'

interface SectorScoreInfo {
  score: number
  label: 'POSITIVE' | 'NEUTRAL' | 'NEGATIVE'
  rbi_pts: number
  budget_pts: number
  pli_pts: number
  momentum_pts: number
  momentum_z: number
}

interface MacroRegimeData {
  last_updated: string
  is_stale: boolean
  sectors: Record<string, SectorScoreInfo>
}

export function MacroPanel() {
  const [data, setData] = useState<MacroRegimeData | null>(null)
  const [loading, setLoading] = useState<boolean>(true)

  useEffect(() => {
    fetch('http://localhost:8765/macro/regime')
      .then(r => r.ok ? r.json() : null)
      .then((res: MacroRegimeData | null) => {
        setData(res)
        setLoading(false)
      })
      .catch(err => {
        console.error('Failed to fetch macro regime:', err)
        setLoading(false)
      })
  }, [])

  if (loading) {
    return (
      <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, padding: 24, textAlign: 'center', color: C.textVeryFaint }}>
        Loading Macro Sector Scorecard...
      </div>
    )
  }

  if (!data || !data.sectors || Object.keys(data.sectors).length === 0) {
    return (
      <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, padding: 24, textAlign: 'center', color: C.textVeryFaint, fontStyle: 'italic' }}>
        No macro sector scoring data available.
      </div>
    )
  }

  const sectorsList = Object.entries(data.sectors).map(([name, info]) => ({
    name,
    ...info
  })).sort((a, b) => b.score - a.score)

  const labelColors = {
    POSITIVE: { bg: 'rgba(52,210,123,0.12)', text: '#34d27b', border: 'rgba(52,210,123,0.25)' },
    NEUTRAL: { bg: 'rgba(240,180,41,0.12)', text: '#f0b429', border: 'rgba(240,180,41,0.25)' },
    NEGATIVE: { bg: 'rgba(255,107,107,0.14)', text: '#ff6b6b', border: 'rgba(255,107,107,0.25)' },
  }

  return (
    <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
      <PanelHeader title="Macro Policy-X Sector Scorecard" live={false} />
      
      {/* Staleness Warning */}
      {data.is_stale && (
        <div style={{
          background: 'rgba(240,180,41,0.08)',
          borderBottom: `1px solid rgba(240,180,41,0.2)`,
          padding: '8px 16px',
          fontSize: 11,
          color: C.goldLight,
          display: 'flex',
          alignItems: 'center',
          gap: 8,
        }}>
          <span>⚠️</span>
          <span>
            <strong>Macro Policy Config is Stale:</strong> Last updated on {data.last_updated || 'Unknown'}. Re-assess after the latest RBI MPC meeting or Union Budget announcements.
          </span>
        </div>
      )}

      <div style={{ padding: 16 }}>
        <div style={{ fontSize: 11.5, color: C.textSub, marginBottom: 12, lineHeight: 1.5 }}>
          Scores sectors on a scale of 0 to 10 based on: RBI Stance (max 4 pts), Union Budget Capex allocation (max 3 pts), active PLI schemes (max 2 pts), and 3-month momentum z-score (max 1 pt). Sector regime tilts Strategy B weight caps and scales Strategy E position sizes.
        </div>

        <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, overflow: 'hidden' }}>
          <div style={{
            display: 'grid',
            gridTemplateColumns: '1.5fr 0.8fr 1fr 0.8fr 0.8fr 0.8fr 0.8fr',
            gap: 8,
            padding: '8px 14px',
            fontSize: 9.5,
            textTransform: 'uppercase',
            letterSpacing: '0.08em',
            color: C.textVeryFaint,
            fontWeight: 600,
            borderBottom: `1px solid rgba(255,255,255,0.06)`
          }}>
            <span>Sector</span>
            <span style={{ textAlign: 'right' }}>Score</span>
            <span style={{ textAlign: 'center' }}>Regime</span>
            <span style={{ textAlign: 'right' }}>RBI (4p)</span>
            <span style={{ textAlign: 'right' }}>Budget (3p)</span>
            <span style={{ textAlign: 'right' }}>PLI (2p)</span>
            <span style={{ textAlign: 'right' }}>Mom (1p)</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column' }}>
            {sectorsList.map((s) => {
              const lc = labelColors[s.label] || labelColors.NEUTRAL
              return (
                <div key={s.name} style={{
                  display: 'grid',
                  gridTemplateColumns: '1.5fr 0.8fr 1fr 0.8fr 0.8fr 0.8fr 0.8fr',
                  gap: 8,
                  padding: '9px 14px',
                  borderTop: `1px solid rgba(255,255,255,0.04)`,
                  alignItems: 'center'
                }}>
                  <span style={{ fontFamily: FONT.sans, fontSize: 12, color: C.textHigh, fontWeight: 600 }}>
                    {s.name}
                  </span>
                  
                  <span style={{ fontFamily: FONT.mono, fontSize: 12.5, color: C.goldLight, textAlign: 'right', fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
                    {s.score}/10
                  </span>

                  <div style={{ display: 'flex', justifyContent: 'center' }}>
                    <span style={{
                      fontSize: 8.5,
                      fontWeight: 800,
                      background: lc.bg,
                      color: lc.text,
                      border: `1px solid ${lc.border}`,
                      padding: '1px 5px',
                      borderRadius: 3,
                      textTransform: 'uppercase',
                    }}>
                      {s.label}
                    </span>
                  </div>

                  <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: C.textMuted, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                    {s.rbi_pts}
                  </span>

                  <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: C.textMuted, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                    {s.budget_pts}
                  </span>

                  <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: C.textMuted, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                    {s.pli_pts}
                  </span>

                  <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: C.textMuted, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }} title={`Z-score: ${s.momentum_z}`}>
                    {s.momentum_pts}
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
