/**
 * Universe Panel — NSE stock universe browser.
 * Shows all equities with their latest fundamental ratios.
 * Data source: GET /api/universe
 */
import { useEffect, useMemo, useState } from 'react'

const C = {
  bg:       '#0b1f3a',
  surface:  '#0e2647',
  border:   '#1a3a5c',
  gold:     '#f7c75a',
  text:     '#e2e8f0',
  muted:    '#64748b',
  green:    '#4ade80',
  red:      '#f87171',
  amber:    '#fbbf24',
  blue:     '#60a5fa',
}

interface StockFundamentals {
  symbol: string
  name: string
  sector: string
  industry: string
  is_active: boolean
  isin: string
  pe_ratio: number | null
  price_to_book: number | null
  roe: number | null
  de_ratio: number | null
  net_margin: number | null
  ebitda_margin: number | null
  dividend_yield: number | null
  fcf_yield: number | null
  revenue_growth: number | null
  eps_growth_5y: number | null
  promoter_pct: number | null
  market_cap: number | null
  beta_1y: number | null
  week52_high: number | null
  week52_low: number | null
  fundamentals_date: string | null
}

type SortKey = keyof StockFundamentals
type SortDir = 'asc' | 'desc'

const PCT_COLS: SortKey[] = ['roe', 'net_margin', 'ebitda_margin', 'dividend_yield', 'fcf_yield', 'revenue_growth', 'eps_growth_5y', 'promoter_pct']
const RATIO_COLS: SortKey[] = ['pe_ratio', 'price_to_book', 'de_ratio', 'beta_1y']

function fmt(v: number | null, type: 'pct' | 'ratio' | 'cr' | 'price' | 'raw'): string {
  if (v === null || v === undefined) return '—'
  switch (type) {
    case 'pct':   return (v * 100).toFixed(1) + '%'
    case 'ratio': return v.toFixed(2)
    case 'cr':    return '₹' + (v / 1e7).toFixed(0) + ' Cr'
    case 'price': return '₹' + v.toFixed(0)
    case 'raw':   return v.toFixed(2)
  }
}

function colorPct(v: number | null): string {
  if (v === null) return C.muted
  return v >= 0 ? C.green : C.red
}

function colorRatio(v: number | null, goodHigh: boolean): string {
  if (v === null) return C.muted
  return goodHigh ? (v > 0 ? C.green : C.red) : (v < 15 ? C.green : v < 30 ? C.amber : C.red)
}

const COLUMNS: { key: SortKey; label: string; type: 'pct' | 'ratio' | 'cr' | 'price' | 'raw' | 'text'; color?: (v: number | null) => string }[] = [
  { key: 'market_cap',     label: 'Mkt Cap',    type: 'cr' },
  { key: 'pe_ratio',       label: 'P/E',         type: 'ratio', color: (v) => colorRatio(v, false) },
  { key: 'price_to_book',  label: 'P/B',         type: 'ratio', color: (v) => v === null ? C.muted : v < 3 ? C.green : v < 6 ? C.amber : C.red },
  { key: 'roe',            label: 'ROE',          type: 'pct',   color: (v) => v === null ? C.muted : v > 0.15 ? C.green : v > 0.08 ? C.amber : C.red },
  { key: 'de_ratio',       label: 'D/E',          type: 'ratio', color: (v) => v === null ? C.muted : v < 1 ? C.green : v < 2 ? C.amber : C.red },
  { key: 'net_margin',     label: 'Net Mgn',      type: 'pct',   color: colorPct },
  { key: 'ebitda_margin',  label: 'EBITDA Mgn',   type: 'pct',   color: colorPct },
  { key: 'dividend_yield', label: 'Div Yield',    type: 'pct',   color: colorPct },
  { key: 'revenue_growth', label: 'Rev Growth',   type: 'pct',   color: colorPct },
  { key: 'promoter_pct',   label: 'Promoter %',   type: 'pct',   color: (v) => v === null ? C.muted : v > 0.50 ? C.green : v > 0.30 ? C.amber : C.red },
  { key: 'beta_1y',        label: 'Beta',         type: 'ratio' },
]

function SortIcon({ dir }: { dir: SortDir | null }) {
  if (!dir) return <span style={{ color: C.muted, fontSize: 10 }}>⇅</span>
  return <span style={{ color: C.gold, fontSize: 10 }}>{dir === 'asc' ? '↑' : '↓'}</span>
}

export function UniversePanel() {
  const [stocks, setStocks] = useState<StockFundamentals[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [sectorFilter, setSectorFilter] = useState('')
  const [showDelisted, setShowDelisted] = useState(false)
  const [sortKey, setSortKey] = useState<SortKey>('market_cap')
  const [sortDir, setSortDir] = useState<SortDir>('desc')
  const [page, setPage] = useState(0)
  const PAGE_SIZE = 50

  useEffect(() => {
    setLoading(true)
    fetch('http://localhost:8765/api/universe')
      .then(r => r.json())
      .then(d => { setStocks(d.stocks || []); setLoading(false) })
      .catch(e => { setError(String(e)); setLoading(false) })
  }, [])

  const sectors = useMemo(() => {
    const s = new Set(stocks.map(x => x.sector).filter(Boolean))
    return ['', ...Array.from(s).sort()]
  }, [stocks])

  const filtered = useMemo(() => {
    let s = stocks
    if (!showDelisted) s = s.filter(x => x.is_active)
    if (sectorFilter) s = s.filter(x => x.sector === sectorFilter || x.industry === sectorFilter)
    if (search) {
      const q = search.toLowerCase()
      s = s.filter(x => x.symbol.toLowerCase().includes(q) || x.name.toLowerCase().includes(q))
    }
    return [...s].sort((a, b) => {
      const av = a[sortKey] as number | null
      const bv = b[sortKey] as number | null
      if (av === null && bv === null) return 0
      if (av === null) return 1
      if (bv === null) return -1
      return sortDir === 'asc' ? (av > bv ? 1 : -1) : (av < bv ? 1 : -1)
    })
  }, [stocks, search, sectorFilter, showDelisted, sortKey, sortDir])

  const page_stocks = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)
  const total_pages = Math.ceil(filtered.length / PAGE_SIZE)

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir(d => d === 'asc' ? 'desc' : 'asc')
    } else {
      setSortKey(key)
      setSortDir('desc')
    }
    setPage(0)
  }

  const TH: React.CSSProperties = {
    padding: '6px 10px', textAlign: 'right', fontSize: 11, color: C.muted,
    fontWeight: 600, letterSpacing: '0.05em', cursor: 'pointer',
    borderBottom: `1px solid ${C.border}`, whiteSpace: 'nowrap',
    userSelect: 'none',
  }
  const TD: React.CSSProperties = {
    padding: '5px 10px', fontSize: 12, textAlign: 'right',
    borderBottom: `1px solid ${C.border}22`, fontVariantNumeric: 'tabular-nums',
  }

  const hasFundamentals = stocks.some(s => s.fundamentals_date !== null)

  return (
    <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        <h2 style={{ margin: 0, color: C.gold, fontSize: 16, fontWeight: 700 }}>
          NSE Universe
        </h2>
        <span style={{ fontSize: 12, color: C.muted }}>
          {loading ? 'Loading…' : `${filtered.length} stocks`}
          {hasFundamentals ? '' : ' · No fundamentals yet — run fetch_fundamentals()'}
        </span>
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          {/* Search */}
          <input
            placeholder="Search symbol / name…"
            value={search}
            onChange={e => { setSearch(e.target.value); setPage(0) }}
            style={{
              background: C.surface, border: `1px solid ${C.border}`, color: C.text,
              borderRadius: 4, padding: '4px 10px', fontSize: 12, width: 180,
            }}
          />
          {/* Sector filter */}
          <select
            value={sectorFilter}
            onChange={e => { setSectorFilter(e.target.value); setPage(0) }}
            style={{
              background: C.surface, border: `1px solid ${C.border}`, color: C.text,
              borderRadius: 4, padding: '4px 8px', fontSize: 12,
            }}
          >
            {sectors.map(s => (
              <option key={s} value={s}>{s || 'All Sectors'}</option>
            ))}
          </select>
          {/* Delisted toggle */}
          <label style={{ fontSize: 12, color: C.muted, display: 'flex', alignItems: 'center', gap: 4, cursor: 'pointer' }}>
            <input type="checkbox" checked={showDelisted} onChange={e => setShowDelisted(e.target.checked)} />
            Show delisted
          </label>
        </div>
      </div>

      {error && (
        <div style={{ background: '#3f1010', border: `1px solid #7f1f1f`, borderRadius: 4, padding: '8px 12px', fontSize: 12, color: C.red }}>
          Backend error: {error}
        </div>
      )}

      {/* Table */}
      <div style={{ overflowX: 'auto', borderRadius: 6, border: `1px solid ${C.border}` }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
          <thead>
            <tr style={{ background: C.surface }}>
              <th style={{ ...TH, textAlign: 'left', minWidth: 90 }} onClick={() => toggleSort('symbol')}>
                Symbol <SortIcon dir={sortKey === 'symbol' ? sortDir : null} />
              </th>
              <th style={{ ...TH, textAlign: 'left', minWidth: 160 }}>Name</th>
              <th style={{ ...TH, textAlign: 'left', minWidth: 90 }}>Sector</th>
              {COLUMNS.map(col => (
                <th key={col.key} style={{ ...TH, minWidth: 72 }} onClick={() => toggleSort(col.key)}>
                  {col.label} <SortIcon dir={sortKey === col.key ? sortDir : null} />
                </th>
              ))}
              <th style={{ ...TH, minWidth: 100 }} onClick={() => toggleSort('week52_high')}>
                52W Range <SortIcon dir={sortKey === 'week52_high' ? sortDir : null} />
              </th>
            </tr>
          </thead>
          <tbody>
            {page_stocks.map((s, i) => (
              <tr
                key={s.symbol}
                style={{ background: i % 2 === 0 ? 'transparent' : `${C.surface}55` }}
              >
                <td style={{ ...TD, textAlign: 'left' }}>
                  <span style={{ color: C.gold, fontWeight: 700, fontFamily: 'monospace' }}>{s.symbol}</span>
                  {!s.is_active && (
                    <span style={{ marginLeft: 4, fontSize: 9, color: C.red, border: `1px solid ${C.red}`, borderRadius: 2, padding: '1px 3px' }}>DLIST</span>
                  )}
                </td>
                <td style={{ ...TD, textAlign: 'left', color: C.text, maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {s.name}
                </td>
                <td style={{ ...TD, textAlign: 'left', color: C.muted, fontSize: 11 }}>
                  {s.sector || s.industry || '—'}
                </td>
                {COLUMNS.map(col => {
                  const v = s[col.key] as number | null
                  const clr = col.color ? col.color(v) : C.text
                  return (
                    <td key={col.key} style={{ ...TD, color: clr }}>
                      {fmt(v, col.type as 'pct' | 'ratio' | 'cr' | 'price' | 'raw')}
                    </td>
                  )
                })}
                {/* 52W range spark */}
                <td style={{ ...TD }}>
                  {s.week52_high !== null && s.week52_low !== null ? (
                    <span style={{ color: C.muted, fontSize: 11 }}>
                      {fmt(s.week52_low, 'price')} – {fmt(s.week52_high, 'price')}
                    </span>
                  ) : '—'}
                </td>
              </tr>
            ))}
            {page_stocks.length === 0 && !loading && (
              <tr>
                <td colSpan={COLUMNS.length + 4} style={{ ...TD, textAlign: 'center', color: C.muted, padding: 24 }}>
                  {stocks.length === 0 ? 'No stocks loaded — run load_universe() or refresh_from_niftyindices()' : 'No results match the current filter.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {total_pages > 1 && (
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', justifyContent: 'center', fontSize: 12 }}>
          <button
            onClick={() => setPage(p => Math.max(0, p - 1))}
            disabled={page === 0}
            style={{ background: C.surface, border: `1px solid ${C.border}`, color: C.text, borderRadius: 4, padding: '3px 10px', cursor: page === 0 ? 'not-allowed' : 'pointer', opacity: page === 0 ? 0.4 : 1 }}
          >← Prev</button>
          <span style={{ color: C.muted }}>Page {page + 1} / {total_pages} · {filtered.length} stocks</span>
          <button
            onClick={() => setPage(p => Math.min(total_pages - 1, p + 1))}
            disabled={page >= total_pages - 1}
            style={{ background: C.surface, border: `1px solid ${C.border}`, color: C.text, borderRadius: 4, padding: '3px 10px', cursor: page >= total_pages - 1 ? 'not-allowed' : 'pointer', opacity: page >= total_pages - 1 ? 0.4 : 1 }}
          >Next →</button>
        </div>
      )}

      {/* Legend */}
      <div style={{ display: 'flex', gap: 16, fontSize: 10, color: C.muted, flexWrap: 'wrap' }}>
        <span style={{ color: C.green }}>■</span> Good &nbsp;
        <span style={{ color: C.amber }}>■</span> Caution &nbsp;
        <span style={{ color: C.red }}>■</span> Watch &nbsp;
        <span>· Mkt Cap in ₹ Cr · ROE/margins/yields as % · P/E and P/B as multiples</span>
        <span>· Fundamentals from yfinance — refresh daily via fetch_fundamentals()</span>
      </div>
    </div>
  )
}
