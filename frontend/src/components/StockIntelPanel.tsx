import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'

interface NewsItem {
  title: string
  publisher: string
  link: string
  time: number
}

interface StockIntelData {
  symbol: string
  earnings_date: string
  earnings_countdown: number | null
  ex_div_date: string
  ex_div_amount: number
  ex_div_countdown: number | null
  is_ex_div_upcoming: boolean
  news: NewsItem[]
}

interface Props {
  open: boolean
  initialSymbol?: string | null
  onClose: () => void
}

export function StockIntelPanel({ open, initialSymbol, onClose }: Props) {
  const [searchSymbol, setSearchSymbol] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [data, setData] = useState<StockIntelData | null>(null)

  useEffect(() => {
    if (initialSymbol) {
      setSearchSymbol(initialSymbol)
      fetchIntel(initialSymbol)
    } else {
      setSearchSymbol('')
      setData(null)
      setError(null)
    }
  }, [initialSymbol, open])

  async function fetchIntel(sym: string) {
    if (!sym) return
    setLoading(true)
    setError(null)
    try {
      const response = await fetch(`http://localhost:8765/api/stock_intel/${sym.toUpperCase()}`)
      if (!response.ok) {
        throw new Error(`Failed to fetch: ${response.statusText}`)
      }
      const json = await response.json()
      setData(json)
    } catch (err: any) {
      setError(err.message || 'Failed to fetch stock intelligence.')
    } finally {
      setLoading(false)
    }
  }

  function handleSearch(e: React.FormEvent) {
    e.preventDefault()
    if (searchSymbol.trim()) {
      fetchIntel(searchSymbol.trim())
    }
  }

  if (!open) return null

  return (
    <div
      style={{
        position: 'fixed', inset: 0, zIndex: 1000,
        background: 'rgba(7,22,48,0.85)', backdropFilter: 'blur(8px)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        padding: 24,
      }}
      onClick={onClose}
    >
      <div
        style={{
          background: C.bgCard, border: `1px solid ${C.borderGold}`,
          borderRadius: RADIUS.xxl, maxWidth: 580, width: '100%',
          maxHeight: '85vh', overflowY: 'auto',
          boxShadow: '0 24px 80px rgba(0,0,0,0.7)',
          display: 'flex', flexDirection: 'column',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div style={{
          padding: '16px 20px', borderBottom: `1px solid ${C.border}`,
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          background: C.bgHeader, borderRadius: `${RADIUS.xxl} ${RADIUS.xxl} 0 0`,
        }}>
          <span style={{ fontFamily: FONT.sans, fontSize: 13, fontWeight: 700, color: C.textHigh, letterSpacing: '0.03em' }}>
            STOCK INTELLIGENCE FEED
          </span>
          <button
            onClick={onClose}
            style={{
              background: 'rgba(255,255,255,0.07)', border: `1px solid ${C.border}`,
              borderRadius: RADIUS.sm, padding: '4px 10px', cursor: 'pointer',
              fontFamily: FONT.sans, fontSize: 11, color: C.textSub,
            }}
          >
            Close ✕
          </button>
        </div>

        {/* Search bar */}
        <div style={{ padding: '16px 20px', borderBottom: `1px solid rgba(255,255,255,0.05)`, background: C.bgInset }}>
          <form onSubmit={handleSearch} style={{ display: 'flex', gap: 10 }}>
            <input
              type="text"
              placeholder="Enter symbol (e.g. RELIANCE, ITC)..."
              value={searchSymbol}
              onChange={(e) => setSearchSymbol(e.target.value)}
              style={{
                flex: 1,
                background: C.bgRoot,
                border: `1px solid ${C.border}`,
                borderRadius: RADIUS.sm,
                padding: '8px 12px',
                fontSize: 12.5,
                color: '#fff',
                fontFamily: FONT.sans,
                outline: 'none',
              }}
            />
            <button
              type="submit"
              style={{
                background: C.gold,
                border: 'none',
                borderRadius: RADIUS.sm,
                padding: '8px 16px',
                fontSize: 12,
                fontWeight: 700,
                color: C.bgRoot,
                cursor: 'pointer',
                fontFamily: FONT.sans,
                letterSpacing: '0.02em',
              }}
            >
              Search
            </button>
          </form>
        </div>

        {/* Content body */}
        <div style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 16 }}>
          {loading && (
            <div style={{ textAlign: 'center', padding: '40px 0', color: C.textSub, fontFamily: FONT.mono, fontSize: 12 }}>
              <span style={{ display: 'inline-block', marginRight: 8 }}>↻</span>
              Fetching market intelligence...
            </div>
          )}

          {error && (
            <div style={{ padding: 12, borderRadius: RADIUS.sm, background: 'rgba(255,107,107,0.08)', border: `1px solid rgba(255,107,107,0.25)`, color: C.red, fontSize: 12 }}>
              Error: {error}
            </div>
          )}

          {!loading && !error && !data && (
            <div style={{ textAlign: 'center', padding: '50px 20px', color: C.textVeryFaint, fontSize: 12, lineHeight: 1.6 }}>
              Enter an NSE symbol above or click a holding row in the Strategy B panel to fetch upcoming corporate actions, earnings dates, and institutional news headlines.
            </div>
          )}

          {!loading && !error && data && (
            <>
              {/* Top Symbol banner */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 14px', background: C.bgInset, border: `1px solid rgba(255,255,255,0.05)`, borderRadius: RADIUS.md }}>
                <span style={{ fontSize: 18, fontWeight: 700, color: '#fff', fontFamily: FONT.mono }}>
                  {data.symbol}
                </span>
                <span style={{ fontSize: 10, color: C.textVeryFaint, fontFamily: FONT.mono }}>
                  NSE IN
                </span>
              </div>

              {/* Grid of details */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                {/* Earnings card */}
                <div style={{ background: C.bgInset, border: `1px solid ${C.border}`, borderRadius: RADIUS.md, padding: 12 }}>
                  <div style={{ fontSize: 9.5, textTransform: 'uppercase', color: C.textVeryFaint, letterSpacing: '0.07em', fontWeight: 600, marginBottom: 8 }}>
                    Upcoming Earnings
                  </div>
                  <div style={{ fontSize: 14, fontWeight: 700, color: C.textHigh, fontFamily: FONT.mono, marginBottom: 4 }}>
                    {data.earnings_date}
                  </div>
                  <div style={{ fontSize: 11, color: data.earnings_countdown != null && data.earnings_countdown >= 0 ? C.yellow : C.textSub, fontFamily: FONT.sans }}>
                    {data.earnings_countdown != null
                      ? (data.earnings_countdown >= 0 
                          ? `${data.earnings_countdown} days left` 
                          : `${Math.abs(data.earnings_countdown)} days ago`)
                      : 'Not scheduled'
                    }
                  </div>
                </div>

                {/* Dividend card */}
                <div style={{ background: C.bgInset, border: `1px solid ${C.border}`, borderRadius: RADIUS.md, padding: 12 }}>
                  <div style={{ fontSize: 9.5, textTransform: 'uppercase', color: C.textVeryFaint, letterSpacing: '0.07em', fontWeight: 600, marginBottom: 8 }}>
                    Ex-Dividend Event
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 4 }}>
                    <span style={{ fontSize: 14, fontWeight: 700, color: C.textHigh, fontFamily: FONT.mono }}>
                      {data.ex_div_date}
                    </span>
                    {data.ex_div_amount > 0 && (
                      <span style={{ fontSize: 12, fontWeight: 700, color: C.green, fontFamily: FONT.mono }}>
                        ₹{data.ex_div_amount.toFixed(2)}
                      </span>
                    )}
                  </div>
                  <div style={{ fontSize: 11, color: data.ex_div_countdown != null && data.ex_div_countdown >= 0 ? C.green : C.textSub, fontFamily: FONT.sans, display: 'flex', justifyContent: 'space-between' }}>
                    <span>
                      {data.ex_div_countdown != null
                        ? (data.ex_div_countdown >= 0 
                            ? `${data.ex_div_countdown} days left` 
                            : `${Math.abs(data.ex_div_countdown)} days ago`)
                        : 'No recent dividends'
                      }
                    </span>
                    {data.is_ex_div_upcoming && (
                      <span style={{ fontSize: 8.5, fontWeight: 800, color: C.bgRoot, background: C.green, padding: '1px 5px', borderRadius: 4, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                        Upcoming
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* News Section */}
              <div>
                <div style={{ fontSize: 10, textTransform: 'uppercase', color: C.textSub, letterSpacing: '0.07em', fontWeight: 600, marginBottom: 8 }}>
                  Recent Headlines
                </div>
                {data.news && data.news.length > 0 ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {data.news.map((item, i) => {
                      const dateStr = item.time 
                        ? new Date(item.time * 1000).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) 
                        : ''
                      return (
                        <a
                          key={i}
                          href={item.link}
                          target="_blank"
                          rel="noopener noreferrer"
                          style={{
                            display: 'block',
                            background: C.bgInset,
                            border: `1px solid ${C.border}`,
                            borderRadius: RADIUS.sm,
                            padding: '10px 12px',
                            textDecoration: 'none',
                            transition: 'border-color 0.15s, background 0.15s',
                          }}
                        >
                          <div style={{ fontSize: 11.5, fontWeight: 600, color: C.textHigh, lineHeight: 1.4, marginBottom: 5 }}>
                            {item.title}
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 9.5, color: C.textVeryFaint, fontFamily: FONT.mono }}>
                            <span>{item.publisher || 'Unknown Publisher'}</span>
                            <span>{dateStr}</span>
                          </div>
                        </a>
                      )
                    })}
                  </div>
                ) : (
                  <div style={{ padding: '20px 0', textAlign: 'center', color: C.textVeryFaint, fontStyle: 'italic', fontSize: 11 }}>
                    No recent news articles found for this ticker.
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
