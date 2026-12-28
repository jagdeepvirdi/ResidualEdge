import { authFetch } from '../api'
import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'

interface Brief {
  id: number
  symbol: string
  brief_date: string
  generated_at: string | null
  summary: string
  bull_case: string
  bear_case: string
  risk_flags: string[]
  thesis_status: 'intact' | 'weakening' | 'broken' | 'new'
  confidence: number
  sources_used: string[]
  raw_model_output: string
  human_rating: 'useful' | 'noise' | 'wrong' | 'unrated'
}

type SortField = 'symbol' | 'thesis_status' | 'confidence' | 'brief_date' | 'human_rating'
type SortOrder = 'asc' | 'desc'

interface CalibrationWindow {
  total: number
  correct: number
  accuracy_pct: number | null
  min_threshold: number
  sufficient_data: boolean
  lookback_days: number
}

interface CalibrationData {
  d5: CalibrationWindow | null
  d30: CalibrationWindow | null
  d90: CalibrationWindow | null
}

export function ResearchPanel() {
  const [briefs, setBriefs] = useState<Brief[]>([])
  const [selectedSymbol, setSelectedSymbol] = useState<string | null>(null)
  const [histories, setHistories] = useState<Record<string, Brief[]>>({})
  const [loadingList, setLoadingList] = useState<boolean>(true)
  const [regenerating, setRegenerating] = useState<Record<string, boolean>>({})
  const [ratingLoading, setRatingLoading] = useState<Record<string, boolean>>({})
  const [sortField, setSortField] = useState<SortField>('symbol')
  const [sortOrder, setSortOrder] = useState<SortOrder>('asc')
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [calibration, setCalibration] = useState<CalibrationData | null>(null)

  // Fetch all latest briefs
  const fetchBriefs = async () => {
    try {
      setLoadingList(true)
      const res = await fetch('http://localhost:8765/research/briefs')
      if (!res.ok) throw new Error(`HTTP error ${res.status}`)
      const data = await res.json()
      setBriefs(data)
      setErrorMsg(null)

      // Fetch history for each symbol to detect changes
      data.forEach((b: Brief) => {
        fetchHistory(b.symbol)
      })
    } catch (err: any) {
      console.error(err)
      setErrorMsg('Failed to load research briefs from server.')
    } finally {
      setLoadingList(false)
    }
  }

  // Fetch brief history for a specific symbol
  const fetchHistory = async (symbol: string) => {
    try {
      const res = await fetch(`http://localhost:8765/research/briefs/${symbol}`)
      if (!res.ok) return
      const data = await res.json()
      if (data.history) {
        setHistories(prev => ({ ...prev, [symbol.toUpperCase()]: data.history }))
      }
    } catch (err) {
      console.error(`Failed to fetch history for ${symbol}:`, err)
    }
  }

  useEffect(() => {
    fetchBriefs()
    fetch('http://localhost:8765/research/calibration')
      .then(r => r.ok ? r.json() : null)
      .then(d => { if (d) setCalibration(d) })
      .catch(() => {/* non-fatal */})
  }, [])

  // Manual regenerate handler
  const handleRegenerate = async (symbol: string) => {
    if (regenerating[symbol]) return
    setRegenerating(prev => ({ ...prev, [symbol]: true }))
    try {
      const res = await authFetch(`http://localhost:8765/research/regenerate/${symbol}`, {
        method: 'POST',
      })
      if (!res.ok) throw new Error('Regeneration failed')
      await res.json()

      // Re-fetch everything to update UI
      await fetchBriefs()
      if (selectedSymbol?.toUpperCase() === symbol.toUpperCase()) {
        await fetchHistory(symbol)
      }
    } catch (err) {
      console.error(err)
      alert(`Failed to regenerate research brief for ${symbol}`)
    } finally {
      setRegenerating(prev => ({ ...prev, [symbol]: false }))
    }
  }

  // Submit human feedback rating
  const handleRate = async (symbol: string, dateStr: string, rating: string) => {
    const key = `${symbol}-${dateStr}`
    if (ratingLoading[key]) return
    setRatingLoading(prev => ({ ...prev, [key]: true }))
    try {
      const res = await authFetch(`http://localhost:8765/research/rate/${symbol}/${dateStr}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rating }),
      })
      if (!res.ok) throw new Error('Rating submission failed')

      // Update local state directly
      setBriefs(prev =>
        prev.map(b =>
          b.symbol.toUpperCase() === symbol.toUpperCase() && b.brief_date === dateStr
            ? { ...b, human_rating: rating as any }
            : b
        )
      )
      setHistories(prev => {
        const hist = prev[symbol.toUpperCase()]
        if (!hist) return prev
        return {
          ...prev,
          [symbol.toUpperCase()]: hist.map(b =>
            b.brief_date === dateStr ? { ...b, human_rating: rating as any } : b
          ),
        }
      })
    } catch (err) {
      console.error(err)
      alert('Failed to submit rating feedback.')
    } finally {
      setRatingLoading(prev => ({ ...prev, [key]: false }))
    }
  }

  // Handle sorting logic
  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc')
    } else {
      setSortField(field)
      setSortOrder('asc')
    }
  }

  const getSortedBriefs = () => {
    const sorted = [...briefs]
    sorted.sort((a, b) => {
      let valA: any = a[sortField]
      let valB: any = b[sortField]

      if (sortField === 'symbol') {
        valA = a.symbol.toLowerCase()
        valB = b.symbol.toLowerCase()
      } else if (sortField === 'thesis_status') {
        const order = { intact: 3, weakening: 2, broken: 1, new: 0 }
        valA = order[a.thesis_status] ?? 0
        valB = order[b.thesis_status] ?? 0
      } else if (sortField === 'confidence') {
        valA = a.confidence
        valB = b.confidence
      } else if (sortField === 'brief_date') {
        valA = new Date(a.brief_date).getTime()
        valB = new Date(b.brief_date).getTime()
      } else if (sortField === 'human_rating') {
        const order = { useful: 3, noise: 2, wrong: 1, unrated: 0 }
        valA = order[a.human_rating] ?? 0
        valB = order[b.human_rating] ?? 0
      }

      if (valA < valB) return sortOrder === 'asc' ? -1 : 1
      if (valA > valB) return sortOrder === 'asc' ? 1 : -1
      return 0
    })
    return sorted
  }

  const selectedBrief = briefs.find(b => b.symbol.toUpperCase() === selectedSymbol?.toUpperCase())
  const selectedHistory = selectedSymbol ? (histories[selectedSymbol.toUpperCase()] || []) : []

  // Check if status changed compared to prior brief
  const hasStatusChanged = (symbol: string): { changed: boolean; priorStatus?: string } => {
    const hist = histories[symbol.toUpperCase()]
    if (hist && hist.length > 1) {
      const current = hist[0].thesis_status
      const prior = hist[1].thesis_status
      if (current !== prior) {
        return { changed: true, priorStatus: prior }
      }
    }
    return { changed: false }
  }

  // Calculate Calibration Metrics
  const totalRated = briefs.filter(b => b.human_rating !== 'unrated').length
  const usefulCount = briefs.filter(b => b.human_rating === 'useful').length
  const noiseCount = briefs.filter(b => b.human_rating === 'noise').length
  const wrongCount = briefs.filter(b => b.human_rating === 'wrong').length

  const usefulPct = totalRated > 0 ? ((usefulCount / totalRated) * 100).toFixed(1) : '0.0'
  const noisePct = totalRated > 0 ? ((noiseCount / totalRated) * 100).toFixed(1) : '0.0'
  const wrongPct = totalRated > 0 ? ((wrongCount / totalRated) * 100).toFixed(1) : '0.0'

  // 3-window directional accuracy (ACTION-029)
  const calWindows: { key: 'd5' | 'd30' | 'd90'; label: string }[] = [
    { key: 'd5', label: '5-day' },
    { key: 'd30', label: '30-day' },
    { key: 'd90', label: '90-day' },
  ]
  const primaryWindow = calibration?.d5 ?? null
  const directionalAccuracyPct = primaryWindow?.accuracy_pct ?? null
  const calibrationSufficient = primaryWindow?.sufficient_data ?? false
  const calibrationTotal = primaryWindow?.total ?? 0
  const calibrationCorrect = primaryWindow?.correct ?? 0
  const calibrationThreshold = primaryWindow?.min_threshold ?? 55.0

  const renderSortIndicator = (field: SortField) => {
    if (sortField !== field) return <span style={{ color: C.textVeryFaint, marginLeft: 4 }}>↕</span>
    return sortOrder === 'asc'
      ? <span style={{ color: C.gold, marginLeft: 4 }}>↑</span>
      : <span style={{ color: C.gold, marginLeft: 4 }}>↓</span>
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* 6-C: Persistent, non-dismissible Advisory Warning Banner */}
      <div style={{
        background: 'rgba(255,107,107,0.11)',
        border: `1px solid rgba(255,107,107,0.35)`,
        borderRadius: RADIUS.md,
        padding: '12px 18px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        boxShadow: '0 4px 20px rgba(255,107,107,0.05)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 16 }}>⚠️</span>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
            <span style={{ fontWeight: 800, color: C.red, letterSpacing: '0.04em', fontSize: 13 }}>
              ADVISORY · NOT WIRED TO EXECUTION
            </span>
            <span style={{ fontSize: 11, color: C.textSub }}>
              This AI Research Layer operates within strict read-only database scopes. It has zero broker connections and cannot place orders or trigger adjustments automatically.
            </span>
          </div>
        </div>
        <div style={{
          fontSize: 9.5,
          fontWeight: 700,
          color: C.red,
          background: 'rgba(255,107,107,0.15)',
          padding: '2px 8px',
          borderRadius: 4,
          letterSpacing: '0.05em',
        }}>
          READ-ONLY ENVIRONMENT
        </div>
      </div>

      <div style={{
        background: C.bgCard,
        border: `1px solid ${C.border}`,
        borderRadius: 16,
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
      }}>
        <PanelHeader title="Daily AI Research Briefs · pre-market pre-synthesized briefs" live />

        <div style={{ padding: 16, display: 'grid', gridTemplateColumns: '1.2fr 1.8fr', gap: 20, alignItems: 'start' }}>

          {/* Left Column: Universe Table */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
                Active Universe Symbols ({briefs.length})
              </h3>
              <button
                onClick={fetchBriefs}
                style={{
                  background: 'rgba(255,255,255,0.04)',
                  border: '1px solid rgba(255,255,255,0.08)',
                  borderRadius: 4,
                  padding: '3px 8px',
                  fontSize: 10,
                  color: C.textMuted,
                  cursor: 'pointer',
                  fontWeight: 600,
                }}
              >
                Refresh List
              </button>
            </div>

            <div style={{
              background: C.bgInset,
              border: `1px solid ${C.borderLight}`,
              borderRadius: RADIUS.md,
              overflow: 'hidden',
            }}>
              {loadingList ? (
                <div style={{ padding: 40, textAlign: 'center', color: C.textVeryFaint, fontSize: 12 }}>
                  Loading active universe briefs...
                </div>
              ) : errorMsg ? (
                <div style={{ padding: 40, textAlign: 'center', color: C.red, fontSize: 12 }}>
                  {errorMsg}
                </div>
              ) : briefs.length === 0 ? (
                <div style={{ padding: 40, textAlign: 'center', color: C.textVeryFaint, fontSize: 12, fontStyle: 'italic' }}>
                  No research briefs found in database. Run the daily brief ingestion tool.
                </div>
              ) : (
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11.5 }}>
                    <thead>
                      <tr style={{
                        borderBottom: `1px solid ${C.borderBright}`,
                        textAlign: 'left',
                        color: C.textVeryFaint,
                        fontWeight: 700,
                        textTransform: 'uppercase',
                        fontSize: 9.5,
                        letterSpacing: '0.06em',
                      }}>
                        <th style={{ padding: '8px 12px', cursor: 'pointer' }} onClick={() => handleSort('symbol')}>
                          Symbol {renderSortIndicator('symbol')}
                        </th>
                        <th style={{ padding: '8px 12px', cursor: 'pointer' }} onClick={() => handleSort('thesis_status')}>
                          Status {renderSortIndicator('thesis_status')}
                        </th>
                        <th style={{ padding: '8px 12px', cursor: 'pointer', textAlign: 'center' }} onClick={() => handleSort('confidence')}>
                          Conf {renderSortIndicator('confidence')}
                        </th>
                        <th style={{ padding: '8px 12px', cursor: 'pointer', textAlign: 'right' }} onClick={() => handleSort('brief_date')}>
                          Date {renderSortIndicator('brief_date')}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {getSortedBriefs().map((b) => {
                        const isSelected = selectedSymbol?.toUpperCase() === b.symbol.toUpperCase()
                        const changeInfo = hasStatusChanged(b.symbol)
                        const statusColors = {
                          intact: { bg: 'rgba(52,210,123,0.12)', text: '#34d27b', border: 'rgba(52,210,123,0.25)' },
                          weakening: { bg: 'rgba(240,180,41,0.12)', text: '#f0b429', border: 'rgba(240,180,41,0.25)' },
                          broken: { bg: 'rgba(255,107,107,0.14)', text: '#ff6b6b', border: 'rgba(255,107,107,0.25)' },
                          new: { bg: 'rgba(142,163,194,0.12)', text: '#8ea3c2', border: 'rgba(142,163,194,0.25)' },
                        }
                        const sc = statusColors[b.thesis_status] || statusColors.new

                        return (
                          <tr
                            key={b.id}
                            onClick={() => setSelectedSymbol(b.symbol)}
                            style={{
                              borderBottom: `1px solid rgba(255,255,255,0.03)`,
                              cursor: 'pointer',
                              background: isSelected
                                ? 'rgba(240,180,41,0.06)'
                                : changeInfo.changed
                                  ? 'rgba(240,180,41,0.02)'
                                  : 'transparent',
                              transition: 'background 0.15s',
                            }}
                            className="hover-row"
                          >
                            <td style={{ padding: '9px 12px', fontWeight: 600 }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                <span style={{ fontFamily: FONT.mono, color: isSelected ? C.goldLight : C.textHigh }}>
                                  {b.symbol}
                                </span>
                                {changeInfo.changed && (
                                  <span
                                    title={`Thesis status changed from ${changeInfo.priorStatus?.toUpperCase()} to ${b.thesis_status.toUpperCase()}`}
                                    style={{
                                      fontSize: 8.5,
                                      fontWeight: 800,
                                      color: C.gold,
                                      background: 'rgba(240,180,41,0.15)',
                                      border: '1px solid rgba(240,180,41,0.3)',
                                      padding: '1px 4px',
                                      borderRadius: 3,
                                      textTransform: 'uppercase',
                                    }}
                                  >
                                    ⚡ CHANGED
                                  </span>
                                )}
                              </div>
                            </td>
                            <td style={{ padding: '9px 12px' }}>
                              <span style={{
                                fontSize: 9.5,
                                fontWeight: 700,
                                background: sc.bg,
                                color: sc.text,
                                border: `1px solid ${sc.border}`,
                                padding: '2px 6px',
                                borderRadius: 4,
                                textTransform: 'uppercase',
                                letterSpacing: '0.02em',
                              }}>
                                {b.thesis_status}
                              </span>
                            </td>
                            <td style={{ padding: '9px 12px', textAlign: 'center', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', color: C.textSub }}>
                              {'★'.repeat(b.confidence) + '☆'.repeat(5 - b.confidence)}
                            </td>
                            <td style={{ padding: '9px 12px', textAlign: 'right', fontFamily: FONT.mono, color: C.textMuted }}>
                              {b.brief_date}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          {/* Right Column: Detail Card */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
              Research Details & Verification
            </h3>

            {selectedBrief ? (
              <div style={{
                background: C.bgInset,
                border: `1px solid ${C.border}`,
                borderRadius: RADIUS.md,
                padding: 16,
                display: 'flex',
                flexDirection: 'column',
                gap: 16,
              }}>
                {/* Header */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', borderBottom: `1px solid ${C.border}`, paddingBottom: 12 }}>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <span style={{ fontSize: 20, fontWeight: 800, fontFamily: FONT.mono, color: '#fff' }}>
                        {selectedBrief.symbol}
                      </span>
                      <span style={{
                        fontSize: 10,
                        fontWeight: 700,
                        background: selectedBrief.thesis_status === 'intact' ? 'rgba(52,210,123,0.12)' : selectedBrief.thesis_status === 'weakening' ? 'rgba(240,180,41,0.12)' : 'rgba(255,107,107,0.14)',
                        color: selectedBrief.thesis_status === 'intact' ? '#34d27b' : selectedBrief.thesis_status === 'weakening' ? '#f0b429' : '#ff6b6b',
                        border: `1px solid ${selectedBrief.thesis_status === 'intact' ? 'rgba(52,210,123,0.25)' : selectedBrief.thesis_status === 'weakening' ? 'rgba(240,180,41,0.25)' : 'rgba(255,107,107,0.25)'}`,
                        padding: '3px 8px',
                        borderRadius: 4,
                        textTransform: 'uppercase',
                      }}>
                        Thesis: {selectedBrief.thesis_status}
                      </span>
                    </div>
                    <span style={{ fontSize: 10.5, color: C.textVeryFaint, fontFamily: FONT.mono }}>
                      Brief Date: {selectedBrief.brief_date} · Generated at {selectedBrief.generated_at ? new Date(selectedBrief.generated_at).toLocaleString() : 'N/A'}
                    </span>
                  </div>

                  {/* Regenerate Action */}
                  <button
                    onClick={() => handleRegenerate(selectedBrief.symbol)}
                    disabled={regenerating[selectedBrief.symbol]}
                    style={{
                      background: regenerating[selectedBrief.symbol] ? 'rgba(240,180,41,0.06)' : 'rgba(240,180,41,0.12)',
                      border: `1px solid ${regenerating[selectedBrief.symbol] ? 'rgba(240,180,41,0.2)' : C.borderGold}`,
                      color: C.goldLight,
                      borderRadius: RADIUS.sm,
                      padding: '6px 12px',
                      fontSize: 11,
                      fontWeight: 600,
                      cursor: regenerating[selectedBrief.symbol] ? 'not-allowed' : 'pointer',
                      transition: 'background 0.2s',
                    }}
                  >
                    {regenerating[selectedBrief.symbol] ? 'Regenerating...' : 'Regenerate Brief'}
                  </button>
                </div>

                {/* Footnote verification block */}
                {(() => {
                  const hasDisclaimer = selectedBrief.summary.includes('This is not a trade recommendation.')
                  return (
                    <div style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      background: hasDisclaimer ? 'rgba(52,210,123,0.05)' : 'rgba(255,107,107,0.05)',
                      border: `1px solid ${hasDisclaimer ? 'rgba(52,210,123,0.15)' : 'rgba(255,107,107,0.15)'}`,
                      borderRadius: 6,
                      padding: '6px 10px',
                      fontSize: 10.5,
                    }}>
                      <span style={{ color: hasDisclaimer ? '#34d27b' : '#ff6b6b', fontWeight: 800 }}>
                        {hasDisclaimer ? '✓ DISCLAIMER VERIFIED' : '⚠ DISCLAIMER MISSING'}
                      </span>
                      <span style={{ color: C.textSub }}>
                        {hasDisclaimer
                          ? 'Summary strictly conforms to systemic disclaimer requirements.'
                          : 'Warning: Model summary omitted the safety disclaimer statement.'}
                      </span>
                    </div>
                  )
                })()}

                {/* Plain English Summary */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <span style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', color: C.textSub, letterSpacing: '0.04em' }}>
                    Executive Summary
                  </span>
                  <p style={{ fontSize: 12.5, color: C.textHigh, lineHeight: 1.5, margin: 0 }}>
                    {selectedBrief.summary}
                  </p>
                </div>

                {/* Bull & Bear Cases */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                  <div style={{
                    background: 'rgba(52,210,123,0.03)',
                    border: '1px solid rgba(52,210,123,0.08)',
                    borderRadius: RADIUS.sm,
                    padding: 12,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 6,
                  }}>
                    <span style={{ fontSize: 10.5, fontWeight: 800, color: '#34d27b', letterSpacing: '0.05em' }}>
                      BULL THESIS (ARGUMENTS)
                    </span>
                    <p style={{ fontSize: 11.5, color: C.textMid, lineHeight: 1.45, margin: 0 }}>
                      {selectedBrief.bull_case}
                    </p>
                  </div>

                  <div style={{
                    background: 'rgba(255,107,107,0.03)',
                    border: '1px solid rgba(255,107,107,0.08)',
                    borderRadius: RADIUS.sm,
                    padding: 12,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 6,
                  }}>
                    <span style={{ fontSize: 10.5, fontWeight: 800, color: '#ff6b6b', letterSpacing: '0.05em' }}>
                      BEAR THESIS (RISKS)
                    </span>
                    <p style={{ fontSize: 11.5, color: C.textMid, lineHeight: 1.45, margin: 0 }}>
                      {selectedBrief.bear_case}
                    </p>
                  </div>
                </div>

                {/* Risk Flags & Sources */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <span style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', color: C.textSub }}>
                      Specific Risk Flags
                    </span>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                      {selectedBrief.risk_flags.length === 0 ? (
                        <span style={{ fontSize: 11, color: C.textVeryFaint, fontStyle: 'italic' }}>None flagged</span>
                      ) : (
                        selectedBrief.risk_flags.map((flag, idx) => (
                          <span key={idx} style={{
                            fontSize: 10,
                            color: '#ff6b6b',
                            background: 'rgba(255,107,107,0.1)',
                            border: '1px solid rgba(255,107,107,0.2)',
                            padding: '2px 6px',
                            borderRadius: 4,
                            fontFamily: FONT.mono,
                          }}>
                            {flag}
                          </span>
                        ))
                      )}
                    </div>
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <span style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', color: C.textSub }}>
                      Sources Consumed
                    </span>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                      {selectedBrief.sources_used.length === 0 ? (
                        <span style={{ fontSize: 11, color: C.textVeryFaint, fontStyle: 'italic' }}>None listed</span>
                      ) : (
                        selectedBrief.sources_used.map((source, idx) => (
                          <span key={idx} style={{
                            fontSize: 10,
                            color: C.goldLight,
                            background: 'rgba(240,180,41,0.08)',
                            border: '1px solid rgba(240,180,41,0.2)',
                            padding: '2px 6px',
                            borderRadius: 4,
                            fontFamily: FONT.mono,
                          }}>
                            {source}
                          </span>
                        ))
                      )}
                    </div>
                  </div>
                </div>

                {/* Human Feedback Rating UI */}
                <div style={{
                  background: 'rgba(255,255,255,0.02)',
                  border: `1px solid ${C.border}`,
                  borderRadius: RADIUS.sm,
                  padding: 12,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                }}>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                    <span style={{ fontSize: 11, fontWeight: 700, color: C.textHigh }}>
                      AI Research Layer Calibration
                    </span>
                    <span style={{ fontSize: 10, color: C.textVeryFaint }}>
                      Is this synthesized analysis useful for research?
                    </span>
                  </div>

                  <div style={{ display: 'flex', gap: 6 }}>
                    {(['useful', 'noise', 'wrong'] as const).map((r) => {
                      const isActive = selectedBrief.human_rating === r
                      const ratingColors = {
                        useful: { activeBg: 'rgba(52,210,123,0.18)', activeBorder: '#34d27b', activeText: '#34d27b' },
                        noise: { activeBg: 'rgba(240,180,41,0.18)', activeBorder: '#f0b429', activeText: '#f0b429' },
                        wrong: { activeBg: 'rgba(255,107,107,0.18)', activeBorder: '#ff6b6b', activeText: '#ff6b6b' },
                      }
                      const rc = ratingColors[r]
                      const btnKey = `${selectedBrief.symbol}-${selectedBrief.brief_date}`
                      const loading = ratingLoading[btnKey]

                      return (
                        <button
                          key={r}
                          onClick={() => handleRate(selectedBrief.symbol, selectedBrief.brief_date, r)}
                          disabled={loading}
                          style={{
                            background: isActive ? rc.activeBg : 'transparent',
                            border: `1px solid ${isActive ? rc.activeBorder : 'rgba(255,255,255,0.08)'}`,
                            color: isActive ? rc.activeText : C.textSub,
                            padding: '4px 10px',
                            borderRadius: 4,
                            fontSize: 10.5,
                            fontWeight: 600,
                            cursor: loading ? 'not-allowed' : 'pointer',
                            textTransform: 'uppercase',
                            transition: 'all 0.15s',
                          }}
                        >
                          {r}
                        </button>
                      )
                    })}
                  </div>
                </div>

                {/* Timeline / History view */}
                {selectedHistory.length > 1 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8, borderTop: `1px solid ${C.border}`, paddingTop: 12 }}>
                    <span style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', color: C.textSub, letterSpacing: '0.04em' }}>
                      Thesis Evolution History
                    </span>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {selectedHistory.slice(1, 5).map((h, index) => {
                        const historyStatusColors = {
                          intact: '#34d27b',
                          weakening: '#f0b429',
                          broken: '#ff6b6b',
                          new: '#8ea3c2',
                        }
                        const col = historyStatusColors[h.thesis_status] || '#fff'
                        return (
                          <div key={index} style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            fontSize: 11,
                            background: 'rgba(255,255,255,0.01)',
                            padding: '4px 8px',
                            borderRadius: 4,
                          }}>
                            <span style={{ fontFamily: FONT.mono, color: C.textMuted }}>{h.brief_date}</span>
                            <span style={{ color: col, fontWeight: 700, textTransform: 'uppercase', fontSize: 10 }}>
                              {h.thesis_status}
                            </span>
                            <span style={{
                              color: C.textVeryFaint,
                              fontSize: 10.5,
                              maxWidth: '60%',
                              overflow: 'hidden',
                              textOverflow: 'ellipsis',
                              whiteSpace: 'nowrap',
                              fontStyle: 'italic',
                            }}>
                              {h.summary}
                            </span>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                )}

              </div>
            ) : (
              <div style={{
                background: C.bgInset,
                border: `1px solid ${C.border}`,
                borderRadius: RADIUS.md,
                padding: '40px 20px',
                textAlign: 'center',
                color: C.textVeryFaint,
                fontSize: 12.5,
              }}>
                No symbol selected. Select a symbol on the left to review executive summaries, bull/bear theses, risk flags, and provide quality calibration feedback.
              </div>
            )}

          </div>

        </div>
      </div>

      {/* Research Calibration Dashboard Panel (Mandatory 6-C Details) */}
      <div style={{
        background: C.bgCard,
        border: `1px solid ${C.border}`,
        borderRadius: 16,
        padding: 18,
        display: 'flex',
        flexDirection: 'column',
        gap: 14,
      }}>
        <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
          Research Layer Calibration Scorecard
        </h3>

        <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1.6fr', gap: 20 }}>
          {/* Left Stats Grid */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <div style={{ background: C.bgInset, border: `1px solid ${C.borderLight}`, borderRadius: RADIUS.md, padding: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Briefs Calibrated</span>
              <span style={{ fontSize: 22, fontWeight: 800, color: '#fff', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums' }}>
                {totalRated}
              </span>
            </div>

            {/* 3-window directional accuracy table (ACTION-029) */}
            <div style={{ background: C.bgInset, border: `1px solid ${C.borderLight}`, borderRadius: RADIUS.md, padding: 12, display: 'flex', flexDirection: 'column', gap: 6 }}>
              <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Directional Accuracy</span>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 6, marginTop: 4 }}>
                {calWindows.map(({ key, label }) => {
                  const w = calibration?.[key]
                  const pct = w?.accuracy_pct ?? null
                  const ok = w?.sufficient_data && pct !== null && pct >= (w?.min_threshold ?? 55)
                  const color = !w?.sufficient_data ? C.textVeryFaint : ok ? '#34d27b' : C.red
                  return (
                    <div key={key} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2 }}>
                      <span style={{ fontSize: 9, color: C.textVeryFaint, textTransform: 'uppercase' }}>{label}</span>
                      <span style={{ fontFamily: FONT.mono, fontSize: 15, fontWeight: 800, color, fontVariantNumeric: 'tabular-nums' }}>
                        {pct != null ? `${pct}%` : '—'}
                      </span>
                      <span style={{ fontSize: 8.5, color: C.textVeryFaint, fontFamily: FONT.mono }}>
                        {w ? `${w.correct}/${w.total}` : '—'}
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>

            <div style={{ background: C.bgInset, border: `1px solid ${C.borderLight}`, borderRadius: RADIUS.md, padding: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Useful Score Ratio</span>
              <span style={{ fontSize: 22, fontWeight: 800, color: C.goldLight, fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums' }}>
                {usefulPct}%
              </span>
            </div>

            <div style={{ background: C.bgInset, border: `1px solid ${C.borderLight}`, borderRadius: RADIUS.md, padding: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Noise &amp; Wrong Ratios</span>
              <span style={{ fontSize: 14, fontWeight: 700, color: C.red, fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', marginTop: 6 }}>
                N: {noisePct}% · W: {wrongPct}%
              </span>
            </div>
          </div>

          {/* Right Info Explainer */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8, justifyContent: 'center', fontSize: 11.5, lineHeight: 1.5, color: C.textSub }}>
            <p style={{ margin: 0 }}>
              The <strong>AI Research Layer Calibration</strong> monitors system performance based on historical alerts and human audit ratings.
            </p>
            <p style={{ margin: 0 }}>
              <strong>Weekly Accuracy Audit:</strong> Evaluates if <code>weakening</code> or <code>broken</code> warnings correctly preceded a price decline across 5-day, 30-day, and 90-day horizons. The system targets ≥55% directional accuracy at the 5-day window. Investment thesis changes take 30–90 days to manifest in price — all three windows are shown to distinguish short-term noise from structural deterioration.
            </p>
            <div style={{ display: 'flex', gap: 6, alignItems: 'center', marginTop: 4 }}>
              {!calibrationSufficient ? (
                <>
                  <span style={{ display: 'inline-block', width: 6, height: 6, borderRadius: '50%', background: C.textSub }} />
                  <span style={{ fontSize: 10, color: C.textVeryFaint }}>
                    Status: AWAITING DATA ({calibrationTotal}/5 bearish calls evaluated)
                  </span>
                </>
              ) : directionalAccuracyPct !== null && directionalAccuracyPct >= calibrationThreshold ? (
                <>
                  <span style={{ display: 'inline-block', width: 6, height: 6, borderRadius: '50%', background: '#34d27b' }} />
                  <span style={{ fontSize: 10, color: C.textVeryFaint }}>
                    Status: OPERATIONAL — {directionalAccuracyPct}% ≥ {calibrationThreshold}% target ({calibrationCorrect}/{calibrationTotal})
                  </span>
                </>
              ) : (
                <>
                  <span style={{ display: 'inline-block', width: 6, height: 6, borderRadius: '50%', background: C.red }} />
                  <span style={{ fontSize: 10, color: C.red }}>
                    BELOW THRESHOLD — {directionalAccuracyPct}% &lt; {calibrationThreshold}% · Prompt recalibration recommended
                  </span>
                </>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
