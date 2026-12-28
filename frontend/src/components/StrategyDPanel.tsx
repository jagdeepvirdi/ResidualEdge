import { authFetch } from '../api'
import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { ContextStrip } from './ContextStrip'
import { BrahmaStockCard, HypotheticalAllocationPanel } from './BrahmaStockCard'
import type { BrahmaStock, BottleneckCategory } from './BrahmaStockCard'

interface PipelineStatus {
  stage: string
  status: 'idle' | 'running' | 'done' | 'error'
  message: string
  rows_processed: number
  timestamp: string
}

const CATEGORY_COLOR: Record<BottleneckCategory, string> = {
  'Power Generation':    '#f0b429',
  'Grid Transmission':  '#60a5fa',
  'High-Density Cooling': '#34d27b',
  'Industrial RE':       '#a78bfa',
  'Other':               '#7d93b2',
}

const MOCK_BRAHMA_STOCKS: BrahmaStock[] = [
  {
    ticker: 'ABB',
    name: 'ABB India Ltd',
    score: 82.5,
    category: 'Grid Transmission',
    datacenter_exposure: true,
    capacity_mw_announced: 250,
    order_book_cr: 7800,
    confidence: 0.90,
    pe_ratio: 75.2,
    is_high_hype_risk: false,
    evidence_snippet: 'Secured major substation orders for high-density AI data centers in Mumbai.',
    management_quote: 'We are witnessing unprecedented grid connection demand for modern workloads.',
    score_delta_qoq: 4.5,
  },
  {
    ticker: 'TATAPOWER',
    name: 'Tata Power Company Ltd',
    score: 78.2,
    category: 'Power Generation',
    datacenter_exposure: true,
    capacity_mw_announced: 1200,
    order_book_cr: 12000,
    confidence: 0.88,
    pe_ratio: 30.5,
    is_high_hype_risk: false,
    evidence_snippet: 'MoU signed for 200MW dedicated solar-plus-battery setup for Chennai data park.',
    management_quote: 'Green power supply is the single biggest bottleneck for Indian AI growth.',
    score_delta_qoq: 2.1,
  },
  {
    ticker: 'BHEL',
    name: 'Bharat Heavy Electricals Ltd',
    score: 65.4,
    category: 'Power Generation',
    datacenter_exposure: true,
    capacity_mw_announced: 800,
    order_book_cr: 9500,
    confidence: 0.82,
    pe_ratio: 45.0,
    is_high_hype_risk: false,
    evidence_snippet: 'Received supply orders for grid-scale generator turbines.',
    management_quote: 'Utility supply cycles remain long but we are expanding thermal capabilities.',
    score_delta_qoq: -1.2,
  },
  {
    ticker: 'KEC',
    name: 'KEC International Ltd',
    score: 61.1,
    category: 'Grid Transmission',
    datacenter_exposure: true,
    capacity_mw_announced: 150,
    order_book_cr: 5600,
    confidence: 0.85,
    pe_ratio: 25.4,
    is_high_hype_risk: false,
    evidence_snippet: 'Erecting dedicated transmission corridors for tech park clients.',
    management_quote: 'We see sustained growth in transmission network expansion driven by green corridor requirements.',
    score_delta_qoq: 0.8,
  },
  {
    ticker: 'SUZLON',
    name: 'Suzlon Energy Ltd',
    score: 38.0,
    category: 'Power Generation',
    datacenter_exposure: false,
    capacity_mw_announced: 0,
    order_book_cr: 0,
    confidence: 0.70,
    pe_ratio: 95.0,
    is_high_hype_risk: true,
    evidence_snippet: 'Mentions AI wind-farm optimization software algorithms but zero physical grid expansions planned.',
    management_quote: 'Our AI-powered turbines will revolutionize predictive efficiency across Asia.',
    score_delta_qoq: -5.4,
  }
]

function MiniSparkline({ history }: { history?: number[] }) {
  if (!history || history.length < 2) return <span style={{ color: C.textVeryFaint, fontSize: 9 }}>—</span>
  const W = 36, H = 14, gap = 2
  const barW = (W - gap * (history.length - 1)) / history.length
  const min = Math.min(...history)
  const max = Math.max(...history, min + 1)
  const range = max - min
  const lastVal = history[history.length - 1]
  const prevVal = history[history.length - 2]
  const trendColor = lastVal >= prevVal ? '#34d27b' : '#ff6b6b'
  return (
    <svg width={W} height={H} style={{ overflow: 'visible', display: 'block' }}>
      {history.map((v, i) => {
        const h = Math.max(2, ((v - min) / range) * (H - 2) + 2)
        const x = i * (barW + gap)
        return (
          <rect key={i} x={x} y={H - h} width={barW} height={h} rx={1}
            fill={i === history.length - 1 ? trendColor : 'rgba(255,255,255,0.14)'} />
        )
      })}
    </svg>
  )
}

export function StrategyDPanel() {
  const [stocks, setStocks] = useState<BrahmaStock[]>(MOCK_BRAHMA_STOCKS)
  const [selectedStock, setSelectedStock] = useState<BrahmaStock>(MOCK_BRAHMA_STOCKS[0])
  const [running, setRunning] = useState<boolean>(false)
  const [loading, setLoading] = useState<boolean>(true)
  const [sortField, setSortField] = useState<'score' | 'ticker' | 'order_book_cr' | 'pe_ratio'>('score')
  const [sortAsc, setSortAsc] = useState<boolean>(false)
  const [showScoreCalc, setShowScoreCalc] = useState<boolean>(false)
  const [lastUpdated, setLastUpdated] = useState<string>('')
  const [isLiveData, setIsLiveData] = useState<boolean>(false)
  const [telegramConfigured, setTelegramConfigured] = useState<boolean>(false)

  // Pipeline status for Strategy D
  const [dStages, setDStages] = useState<Record<string, PipelineStatus>>({
    'Brahma Ingestion': { stage: 'Brahma Ingestion', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
    'LLM Extraction': { stage: 'LLM Extraction', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
    'Infrastructure Scoring': { stage: 'Infrastructure Scoring', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
  })

  const loadData = async () => {
    try {
      const res = await fetch('http://localhost:8765/brahma/stocks')
      if (res.ok) {
        const d = await res.json()
        if (d && Array.isArray(d.leaderboard) && d.leaderboard.length > 0) {
          const mapped: BrahmaStock[] = d.leaderboard.map((item: any) => ({
            ticker: item.symbol,
            name: item.name || `${item.symbol} Infrastructure`,
            score: item.infrastructure_score ?? 0,
            category: (item.bottleneck_category || 'Other') as BottleneckCategory,
            datacenter_exposure: !!item.datacenter_exposure,
            capacity_mw_announced: item.capacity_mw_announced ?? 0,
            capacity_mw_commissioned: item.capacity_mw_commissioned ?? undefined,
            order_book_cr: item.order_book_cr ?? 0,
            confidence: item.confidence_score ?? 0,
            pe_ratio: item.pe_ratio ?? 0,
            is_high_hype_risk: !!item.hype_risk,
            evidence_snippet: item.text_evidence,
            management_quote: item.management_quote || undefined,
            score_delta_qoq: item.score_delta_qoq || undefined,
            score_history: Array.isArray(item.score_history) ? item.score_history : undefined,
          }))
          setStocks(mapped)
          setSelectedStock(mapped[0])
          setLastUpdated(d.last_updated || '')
          setIsLiveData(true)
          setTelegramConfigured(!!d.telegram_configured)
        }
      }
    } catch (err) {
      console.error('Failed to load Brahma stocks:', err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()

    // Subscribe to SSE updates for progress metrics
    const es = new EventSource('http://localhost:8765/events')
    es.onmessage = (e) => {
      try {
        const ev = JSON.parse(e.data)
        if (ev.stage && ev.stage in dStages) {
          setDStages(prev => ({
            ...prev,
            [ev.stage]: {
              stage: ev.stage,
              status: ev.status,
              message: ev.message,
              rows_processed: ev.rows_processed,
              timestamp: ev.timestamp || new Date().toLocaleTimeString()
            }
          }))

          if (ev.stage === 'Infrastructure Scoring' && ev.status === 'done') {
            setRunning(false)
            loadData() // Reload stocks when done
          }
        }
      } catch (err) {
        // ignore
      }
    }
    return () => es.close()
  }, [])

  const triggerPipeline = async () => {
    if (running) return
    setRunning(true)

    // Reset stages
    const reset = { ...dStages }
    Object.keys(reset).forEach(k => {
      reset[k] = { ...reset[k], status: 'idle', message: 'Queued...', rows_processed: 0 }
    })
    setDStages(reset)

    try {
      const res = await authFetch('http://localhost:8765/brahma/run', { method: 'POST' })
      if (!res.ok) throw new Error('Failed to start Brahma-AI pipeline')
    } catch (err) {
      console.error(err)
      setRunning(false)
      alert('Could not launch Brahma-AI scraper pipeline.')
    }
  }

  const handleSort = (field: 'score' | 'ticker' | 'order_book_cr' | 'pe_ratio') => {
    if (sortField === field) {
      setSortAsc(!sortAsc)
    } else {
      setSortField(field)
      setSortAsc(false)
    }
  }

  const sortedStocks = [...stocks].sort((a, b) => {
    let valA = a[sortField]
    let valB = b[sortField]
    if (typeof valA === 'string' && typeof valB === 'string') {
      return sortAsc ? valA.localeCompare(valB) : valB.localeCompare(valA)
    }
    return sortAsc ? (valA as number) - (valB as number) : (valB as number) - (valA as number)
  })

  // Computations for stats
  const totalScored = stocks.length
  const dcExposures = stocks.filter(s => s.datacenter_exposure).length
  const hypeRisks = stocks.filter(s => s.is_high_hype_risk).length
  const avgScore = stocks.length > 0 ? stocks.reduce((sum, s) => sum + s.score, 0) / stocks.length : 0

  // Category breakdown for Bottleneck Map
  const categories: BottleneckCategory[] = ['Power Generation', 'Grid Transmission', 'High-Density Cooling', 'Industrial RE', 'Other']
  const bottleneckStats = categories.map(cat => {
    const catStocks = stocks.filter(s => s.category === cat)
    const totalCapacity = catStocks.reduce((sum, s) => sum + s.capacity_mw_announced, 0)
    const count = catStocks.length
    return { category: cat, totalCapacity, count }
  })
  const maxCapacity = Math.max(...bottleneckStats.map(b => b.totalCapacity), 1)

  const highHypeList = stocks.filter(s => s.is_high_hype_risk)

  if (loading) {
    return <div style={{ padding: 40, textAlign: 'center', color: C.textVeryFaint }}>Loading Brahma-AI dashboard...</div>
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>

      {/* Advisory warning banner */}
      <div style={{
        background: 'rgba(255,107,107,0.06)',
        border: `1px solid rgba(255,107,107,0.22)`,
        borderRadius: RADIUS.md,
        padding: '12px 18px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        flexWrap: 'wrap',
        gap: 12
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 16 }}>⚠️</span>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
            <span style={{ fontWeight: 800, color: '#ff6b6b', letterSpacing: '0.04em', fontSize: 13 }}>
              ADVISORY · READ-ONLY ANALYTICS
            </span>
            <span style={{ fontSize: 11, color: C.textSub }}>
              Brahma-AI surfaces physical value-chain bottlenecks (power, grid, cooling, land) for high-density AI data centers. Zero order placement paths are active in this panel.
            </span>
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          {/* Live/Mock data indicator (ACTION-020) */}
          <span style={{
            fontSize: 9.5, padding: '2px 8px', borderRadius: 999, fontWeight: 700, letterSpacing: '0.05em',
            background: isLiveData ? 'rgba(52,210,123,0.1)' : 'rgba(255,107,107,0.08)',
            border: `1px solid ${isLiveData ? 'rgba(52,210,123,0.3)' : 'rgba(255,107,107,0.2)'}`,
            color: isLiveData ? '#34d27b' : '#ff6b6b',
          }}>
            {isLiveData ? 'SAVED FILE' : 'MOCK DATA'}
          </span>

          {/* Telegram status chip (ACTION-028) */}
          <span style={{
            fontSize: 9.5, padding: '2px 8px', borderRadius: 999, fontWeight: 600, letterSpacing: '0.04em',
            background: telegramConfigured ? 'rgba(96,165,250,0.1)' : 'rgba(255,255,255,0.04)',
            border: `1px solid ${telegramConfigured ? 'rgba(96,165,250,0.3)' : C.border}`,
            color: telegramConfigured ? '#60a5fa' : C.textVeryFaint,
          }}>
            {telegramConfigured ? 'TG Alerts Active' : 'TG Not Configured'}
          </span>

          {lastUpdated && (
            <span style={{ fontSize: 10, color: C.textVeryFaint, fontFamily: FONT.mono }}>
              Updated {lastUpdated}
            </span>
          )}

          <button
            onClick={triggerPipeline}
            disabled={running}
            style={{
              background: running ? 'rgba(96,165,250,0.1)' : '#60a5fa',
              border: 'none',
              color: running ? C.textSub : C.bgRoot,
              borderRadius: RADIUS.sm,
              padding: '8px 16px',
              fontSize: 12,
              fontWeight: 700,
              cursor: running ? 'not-allowed' : 'pointer',
              transition: 'background 0.2s',
            }}
          >
            {running ? 'Running Scraper...' : 'Run Scraper Pipeline'}
          </button>
        </div>
      </div>

      {/* Collapsible Context Description Row */}
      <ContextStrip
        storageKey="strategy-d-context"
        variant="readonly"
        badge="Brahma-AI"
        description="Tracks data center value chain bottlenecks (power grid transmission, cooling capacity, and specialized real estate) by scraping regulatory documents and NSE disclosures. Employs structured LLM extractions to filter software hype traps from genuine physical infrastructure capex."
        stats={`Scored Universe: ${totalScored} stocks · DC Exposures: ${dcExposures} · Flagged Hype Traps: ${hypeRisks}`}
        disclaimer="Brahma-AI calculations are strictly advisory. The Infrastructure Score ranks companies by physical supply-chain capacity growth scaled against trailing valuation multiple."
      />

      {/* Pipeline Status Row */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 10 }}>
        {Object.values(dStages).map((s) => {
          const statusColors = {
            done: '#34d27b',
            running: C.gold,
            error: '#ff6b6b',
            idle: C.textVeryFaint,
          }
          const col = statusColors[s.status] || C.textSub
          return (
            <div key={s.stage} style={{
              background: C.bgInset,
              border: `1px solid ${C.border}`,
              borderRadius: RADIUS.md,
              padding: '12px 14px',
              display: 'flex',
              flexDirection: 'column',
              gap: 8,
              position: 'relative'
            }}>
              <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: 2, background: s.status === 'idle' ? 'transparent' : col }} />
              <span style={{ fontSize: 9.5, fontWeight: 700, textTransform: 'uppercase', color: col, letterSpacing: '0.05em' }}>
                {s.status}
              </span>
              <span style={{ fontSize: 12, fontWeight: 700, color: '#fff' }}>{s.stage}</span>
              <span style={{ fontSize: 10.5, color: C.textMuted, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={s.message}>
                {s.message}
              </span>
            </div>
          )
        })}
      </div>

      {/* KPI Stats Strip */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 14 }}>
        {[
          { label: 'Scored Universe', value: totalScored, sub: 'total companies tracked' },
          { label: 'Confirmed DC Exposure', value: dcExposures, sub: 'with direct contract evidence', color: '#60a5fa' },
          { label: 'Software Hype Traps', value: hypeRisks, sub: 'zero physical capex allocation', color: '#ff6b6b' },
          { label: 'Avg Infrastructure Score', value: avgScore.toFixed(1), sub: 'out of 100 max score', color: C.gold },
        ].map((k) => (
          <div key={k.label} style={{
            background: C.bgCard,
            border: `1px solid ${C.border}`,
            borderRadius: RADIUS.lg,
            padding: '14px 18px',
          }}>
            <div style={{ fontSize: 11, color: C.textVeryFaint, textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 6 }}>
              {k.label}
            </div>
            <div style={{
              fontSize: 26,
              fontWeight: 800,
              color: k.color || '#fff',
              fontFamily: FONT.mono,
              fontVariantNumeric: 'tabular-nums',
            }}>
              {k.value}
            </div>
            <div style={{ fontSize: 10, color: C.textDim, marginTop: 4 }}>
              {k.sub}
            </div>
          </div>
        ))}
      </div>

      {/* Main Grid Section */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1.6fr', gap: 18, alignItems: 'start' }}>

        {/* Left Column: Leaderboard and Hype Risks */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>

          {/* Leaderboard Card */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
              Brahma Bottleneck Leaderboard
            </h3>

            {/* Collapsible score methodology */}
            <div style={{ border: `1px solid ${C.border}`, borderRadius: RADIUS.sm, overflow: 'hidden' }}>
              <button
                onClick={() => setShowScoreCalc(p => !p)}
                style={{
                  width: '100%', background: 'rgba(7,22,48,0.6)', border: 'none', cursor: 'pointer',
                  display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                  padding: '7px 12px', color: C.textVeryFaint, fontSize: 10.5, fontFamily: FONT.sans,
                }}
              >
                <span style={{ fontWeight: 600, letterSpacing: '0.04em' }}>How is the Infrastructure Score calculated?</span>
                <span style={{ fontSize: 10, fontFamily: FONT.mono }}>{showScoreCalc ? '▾ hide' : '▸ show'}</span>
              </button>
              {showScoreCalc && (
                <div style={{ background: 'rgba(7,22,48,0.4)', padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 10, fontSize: 11, color: C.textSub, fontFamily: FONT.sans }}>
                  <div style={{ fontFamily: FONT.mono, fontSize: 12, color: C.gold, padding: '6px 10px', background: 'rgba(240,180,41,0.06)', borderRadius: RADIUS.sm, letterSpacing: '0.02em' }}>
                    Infrastructure Score = (Order Book Growth YoY × Capex Allocation) ÷ Trailing P/E
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    {[
                      { term: 'Order Book Growth YoY', def: 'Quarter-on-quarter growth in total order book (₹ Cr) from BSE/NSE filings. Higher growth = more infrastructure work in pipeline.' },
                      { term: 'Capex Allocation', def: 'Fraction of capex explicitly directed at power, cooling, or data-center adjacent projects. Derived by LLM extraction from annual reports and announcements.' },
                      { term: 'Trailing P/E', def: 'Acts as a denominator penalty — high P/E dilutes the score to de-rank companies where narrative is already priced in.' },
                      { term: 'Anti-Hype Filter', def: 'Flagged ⚠️ if AI keyword density > 5 AND physical capex = ₹0 AND P/E > 80. Prevents marketing-driven mentions from inflating rankings.' },
                    ].map(({ term, def }) => (
                      <div key={term} style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                        <span style={{ fontSize: 9.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: C.textMuted }}>{term}</span>
                        <span style={{ fontSize: 10.5, color: C.textSub, lineHeight: 1.5 }}>{def}</span>
                      </div>
                    ))}
                  </div>
                  <p style={{ margin: 0, fontSize: 10, color: C.textVeryFaint, fontStyle: 'italic' }}>
                    Score recalculates daily after each Brahma pipeline run. Confidence score (0–1) reflects LLM extraction certainty from source documents.
                  </p>
                </div>
              )}
            </div>

            <div style={{
              background: C.bgInset,
              border: `1px solid ${C.borderLight}`,
              borderRadius: RADIUS.md,
              overflow: 'hidden'
            }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                <thead>
                  <tr style={{
                    borderBottom: `1px solid ${C.borderBright}`,
                    textAlign: 'left',
                    color: C.textVeryFaint,
                    fontWeight: 700,
                    textTransform: 'uppercase',
                    fontSize: 9.5,
                    letterSpacing: '0.06em',
                    cursor: 'pointer'
                  }}>
                    <th style={{ padding: '10px 14px' }}>Rank</th>
                    <th style={{ padding: '10px 14px' }} onClick={() => handleSort('ticker')}>
                      Stock {sortField === 'ticker' && (sortAsc ? '▲' : '▼')}
                    </th>
                    <th style={{ padding: '10px 14px' }}>Category</th>
                    <th style={{ padding: '10px 14px', textAlign: 'right' }} onClick={() => handleSort('score')}>
                      Infra Score {sortField === 'score' && (sortAsc ? '▲' : '▼')}
                    </th>
                    <th style={{ padding: '10px 14px', textAlign: 'center' }}>4Q Trend</th>
                    <th style={{ padding: '10px 14px', textAlign: 'right' }} onClick={() => handleSort('order_book_cr')}>
                      Order Book {sortField === 'order_book_cr' && (sortAsc ? '▲' : '▼')}
                    </th>
                    <th style={{ padding: '10px 14px', textAlign: 'right' }} onClick={() => handleSort('pe_ratio')}>
                      P/E {sortField === 'pe_ratio' && (sortAsc ? '▲' : '▼')}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {sortedStocks.map((s, idx) => {
                    const isSelected = selectedStock.ticker === s.ticker
                    const catColor = CATEGORY_COLOR[s.category]
                    const scoreColor = s.score >= 70 ? '#34d27b' : s.score >= 40 ? '#f0b429' : '#ff6b6b'

                    return (
                      <tr
                        key={s.ticker}
                        onClick={() => setSelectedStock(s)}
                        style={{
                          borderBottom: `1px solid rgba(255,255,255,0.03)`,
                          cursor: 'pointer',
                          background: isSelected ? 'rgba(96,165,250,0.06)' : 'transparent',
                          transition: 'background 0.15s'
                        }}
                      >
                        <td style={{ padding: '11px 14px', fontWeight: 600, color: isSelected ? C.gold : C.textVeryFaint }}>
                          #{idx + 1}
                        </td>
                        <td style={{ padding: '11px 14px' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                            <span style={{ fontFamily: FONT.mono, fontWeight: 700, color: '#fff' }}>{s.ticker}</span>
                            {s.is_high_hype_risk && (
                              <span title="Software Hype Trap Alert" style={{ color: '#ff6b6b', fontSize: 11, cursor: 'help' }}>⚠️</span>
                            )}
                          </div>
                          {/* Commissioned MW sub-line (ACTION-021) */}
                          {s.capacity_mw_announced > 0 && (
                            <div style={{ fontSize: 9, color: C.textVeryFaint, fontFamily: FONT.mono, marginTop: 2 }}>
                              {(s.capacity_mw_commissioned ?? 0) > 0
                                ? <span><span style={{ color: '#34d27b' }}>{s.capacity_mw_commissioned}</span>/{s.capacity_mw_announced} MW</span>
                                : `${s.capacity_mw_announced} MW`}
                            </div>
                          )}
                        </td>
                        <td style={{ padding: '11px 14px' }}>
                          <span style={{
                            fontSize: 9.5, padding: '2px 8px', borderRadius: 999,
                            background: `${catColor}15`, border: `1px solid ${catColor}40`,
                            color: catColor, fontWeight: 600, letterSpacing: '0.05em',
                          }}>
                            {s.category}
                          </span>
                        </td>
                        <td style={{ padding: '11px 14px', textAlign: 'right', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', fontWeight: 700, color: scoreColor }}>
                          {s.score.toFixed(1)}
                        </td>
                        {/* QoQ 4-quarter sparkline (ACTION-022) */}
                        <td style={{ padding: '11px 14px', textAlign: 'center' }}>
                          <MiniSparkline history={s.score_history} />
                        </td>
                        <td style={{ padding: '11px 14px', textAlign: 'right', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', color: C.textSub }}>
                          {s.order_book_cr > 0 ? `₹${s.order_book_cr.toLocaleString('en-IN')}Cr` : '—'}
                        </td>
                        <td style={{ padding: '11px 14px', textAlign: 'right', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', color: s.pe_ratio > 50 ? '#ff6b6b' : C.textSub }}>
                          {s.pe_ratio > 0 ? `${s.pe_ratio.toFixed(1)}x` : '—'}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Anti-Hype Wall */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: '#ff6b6b', margin: 0 }}>
              The Software Hype Trap Wall
            </h3>
            <div style={{
              background: C.bgCard,
              border: `1px solid rgba(255,107,107,0.2)`,
              borderRadius: RADIUS.lg,
              padding: 16,
              display: 'flex',
              flexDirection: 'column',
              gap: 12
            }}>
              <span style={{ fontSize: 11, color: C.textSub, lineHeight: 1.5 }}>
                Companies with high valuation multiples (P/E &gt; 80) referencing AI keywords heavily in filings, while registering <strong>zero MW capacity expansion</strong> and minimal capital expenditure.
              </span>

              {highHypeList.length === 0 ? (
                <div style={{ padding: '12px 0', textAlign: 'center', color: '#34d27b', fontSize: 11.5, fontWeight: 600 }}>
                  ✓ No stocks flagged in high hype trap territory.
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {highHypeList.map(h => (
                    <div key={h.ticker} style={{
                      background: 'rgba(255,107,107,0.04)',
                      border: '1px solid rgba(255,107,107,0.15)',
                      borderRadius: RADIUS.sm,
                      padding: 12
                    }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                        <span style={{ fontFamily: FONT.mono, fontWeight: 700, color: '#ff6b6b', fontSize: 13 }}>{h.ticker}</span>
                        <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textSub }}>P/E: {h.pe_ratio.toFixed(1)}x</span>
                      </div>
                      <div style={{ fontSize: 11, color: C.textMuted, lineHeight: 1.45, fontStyle: 'italic' }}>
                        "{h.evidence_snippet}"
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

        </div>

        {/* Right Column: Bottleneck Map, Selected Details & Hypothetical Allocation */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>

          {/* The Bottleneck Map */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
              The Bottleneck Map (Sector Capacity Concentration)
            </h3>
            <div style={{
              background: C.bgCard,
              border: `1px solid ${C.border}`,
              borderRadius: RADIUS.lg,
              padding: 16,
              display: 'flex',
              flexDirection: 'column',
              gap: 12
            }}>
              <span style={{ fontSize: 11, color: C.textSub, lineHeight: 1.45 }}>
                Current distribution of planned high-density power capacity (MW) across supply chain components:
              </span>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {bottleneckStats.map(b => {
                  const pct = (b.totalCapacity / maxCapacity) * 100
                  const color = CATEGORY_COLOR[b.category]
                  return (
                    <div key={b.category} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
                        <span style={{ fontWeight: 600, color: '#fff' }}>{b.category}</span>
                        <span style={{ fontFamily: FONT.mono, color: color, fontWeight: 700 }}>
                          {b.totalCapacity.toLocaleString('en-IN')} MW <span style={{ color: C.textVeryFaint, fontWeight: 500 }}>({b.count} stocks)</span>
                        </span>
                      </div>
                      <div style={{ height: 8, background: C.bgRoot, borderRadius: 4, overflow: 'hidden' }}>
                        <div style={{ height: '100%', width: `${pct}%`, background: color, borderRadius: 4, transition: 'width 0.5s' }} />
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </div>

          {/* Details Card */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
              Company Valuation & Extraction Details
            </h3>
            {selectedStock ? (
              <BrahmaStockCard stock={selectedStock} />
            ) : (
              <div style={{
                background: C.bgCard,
                border: `1px solid ${C.border}`,
                borderRadius: RADIUS.lg,
                padding: '40px 20px',
                textAlign: 'center',
                color: C.textVeryFaint,
                fontSize: 12
              }}>
                Select a stock from the leaderboard to view structured extraction evidence.
              </div>
            )}
          </div>

          {/* Hypothetical Allocation Panel */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
              Hypothetical Allocation Model
            </h3>
            <HypotheticalAllocationPanel stocks={stocks} />
          </div>

        </div>

      </div>

    </div>
  )
}
