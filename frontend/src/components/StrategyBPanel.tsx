import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import { ContextStrip } from './ContextStrip'
import type { Holding, DividendRow, LedgerRow, OvbFlag } from '../types'

interface Props {
  holdings: Holding[]
  capital: number
  dividends: DividendRow[]
  ovbFlags?: OvbFlag[]
  // 2-D: Capital ledger expanded fields
  seed_capital?: number | null
  topups_total?: number | null
  total_invested?: number | null
  idle_cash?: number | null
  unrealised_pnl?: number | null
  realised_pnl?: number | null
  dividend_income?: number | null
  total_return_pct?: number | null
  // Legacy compat
  baseCapital?: number | null
  realisedPnl?: number | null
  onHoldingClick?: (symbol: string) => void
}

function fmtInr(n: number | null | undefined, prefix = '₹'): string {
  return n != null ? prefix + Math.abs(Math.round(n)).toLocaleString('en-IN') : '[awaiting data]'
}

function fmtPnl(n: number | null | undefined): string {
  if (n == null) return '[awaiting data]'
  const sign = n >= 0 ? '+' : '-'
  return sign + '₹' + Math.abs(Math.round(n)).toLocaleString('en-IN')
}

function HoldingsTable({
  holdings,
  totalInvested,
  n,
  ovbFlagged,
  onHoldingClick,
}: {
  holdings: Holding[]
  totalInvested?: number | null
  n: number
  ovbFlagged: Set<string>
  onHoldingClick?: (symbol: string) => void
}) {
  const hasExtended = holdings.some((h) => h.invested_rs != null)
  const hasKelly    = holdings.some((h) => h.kelly_f != null)
  // Columns: # | Ticker | EN score | Wt | P&L | [½K] | [Invested | Value]
  const COL = hasExtended
    ? (hasKelly ? '16px 1.2fr 1.2fr 0.6fr 0.8fr 0.55fr 0.75fr 0.75fr' : '16px 1.2fr 1.2fr 0.6fr 0.8fr 0.8fr 0.8fr')
    : (hasKelly ? '18px 1.5fr 1.5fr 0.7fr 1fr 0.6fr'                  : '18px 1.5fr 1.5fr 0.7fr 1fr')

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 8 }}>
        <span style={{ fontSize: 11, color: C.textSub, fontWeight: 600 }}>Top-15 ranked holdings · Elastic-Net score</span>
        <span style={{ fontSize: 11, color: C.textVeryFaint, fontFamily: FONT.mono }}>rebal: weekly</span>
      </div>

      {totalInvested != null && (
        <div style={{ marginBottom: 9, fontSize: 11, color: C.textVeryFaint, lineHeight: 1.5 }}>
          How the model allocated <span style={{ color: C.textMuted }}>₹{Math.round(totalInvested).toLocaleString('en-IN')}</span> across{' '}
          <span style={{ color: C.textMuted }}>{n} holdings</span>. Weights are Elastic-Net scores normalised to 100%, capped at 15% per stock.
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: COL, gap: 8, padding: '0 4px 7px', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.09em', color: C.textVeryFaint, fontWeight: 600 }}>
        <span>#</span><span>Ticker</span><span>EN score</span><span style={{ textAlign: 'right' }}>Wt</span><span style={{ textAlign: 'right' }}>P&amp;L</span>
        {hasKelly    && <span style={{ textAlign: 'right' }} title="Half-Kelly advisory sizing fraction">½K</span>}
        {hasExtended && <><span style={{ textAlign: 'right' }}>Invested</span><span style={{ textAlign: 'right' }}>Value</span></>}
      </div>
      <div style={{ maxHeight: 268, overflowY: 'auto' }}>
        {holdings.map((h, i) => {
          const pnlColor = h.pnl >= 0 ? '#34d27b' : '#ff6b6b'
          return (
            <div
              key={h.tkr + i}
              onClick={() => onHoldingClick?.(h.tkr)}
              style={{
                display: 'grid',
                gridTemplateColumns: COL,
                gap: 8,
                padding: '7px 4px',
                borderTop: `1px solid rgba(255,255,255,0.05)`,
                alignItems: 'center',
                cursor: 'pointer',
                transition: 'background 0.15s',
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = 'rgba(255,255,255,0.02)'
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = 'transparent'
              }}
            >
              <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textVeryFaint }}>{String(i + 1).padStart(2, '0')}</span>
              <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                <span style={{ fontFamily: FONT.mono, fontSize: 12.5, color: C.textHigh, fontWeight: 500 }}>{h.tkr}</span>
                {ovbFlagged.has(h.tkr) && (
                  <span title="OVB flag: sector/macro factors create significant omitted variable bias in this stock's Nifty β estimate" style={{ fontSize: 8.5, fontWeight: 700, color: '#f0b429', background: 'rgba(240,180,41,0.14)', borderRadius: 3, padding: '1px 4px', letterSpacing: '0.06em', cursor: 'help', flexShrink: 0 }}>OVB</span>
                )}
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                <span style={{ flex: 1, height: 5, borderRadius: 3, background: C.bgRoot, overflow: 'hidden' }}>
                  <span style={{ display: 'block', height: '100%', width: Math.round(h.score * 100) + '%', background: `linear-gradient(90deg,${C.goldDark},${C.goldLight})`, borderRadius: 3 }} />
                </span>
                <span style={{ fontFamily: FONT.mono, fontSize: 11, color: '#c9b06a', fontVariantNumeric: 'tabular-nums' }}>{h.score.toFixed(2)}</span>
              </span>
              <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: C.textMuted, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{h.wt.toFixed(1)}%</span>
              <span style={{ fontFamily: FONT.mono, fontSize: 12, color: pnlColor, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                {(h.pnl >= 0 ? '+' : '-') + '₹' + Math.abs(Math.round(h.pnl)).toLocaleString('en-IN')}
              </span>
              {hasKelly && (
                <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.goldLight, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                  {h.kelly_f != null ? h.kelly_f.toFixed(3) : '—'}
                </span>
              )}
              {hasExtended && (
                <>
                  <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textVeryFaint, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                    {h.invested_rs != null ? '₹' + Math.round(h.invested_rs).toLocaleString('en-IN') : '—'}
                  </span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textMuted, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                    {h.current_value_rs != null ? '₹' + Math.round(h.current_value_rs).toLocaleString('en-IN') : '—'}
                  </span>
                </>
              )}
            </div>
          )
        })}
      </div>

      {/* Footer totals row */}
      {hasExtended && (() => {
        const totalInv = holdings.reduce((s, h) => s + (h.invested_rs ?? 0), 0)
        const totalVal = holdings.reduce((s, h) => s + (h.current_value_rs ?? 0), 0)
        const totalPnl = holdings.reduce((s, h) => s + h.pnl, 0)
        return (
          <div style={{
            display: 'grid', gridTemplateColumns: COL, gap: 8,
            padding: '7px 4px', borderTop: `2px solid rgba(255,255,255,0.1)`,
            alignItems: 'center', background: 'rgba(240,180,41,0.03)',
          }}>
            <span />
            <span style={{ fontSize: 10.5, fontWeight: 600, color: C.textSub }}>TOTAL</span>
            <span /><span />
            <span style={{ fontFamily: FONT.mono, fontSize: 12, color: totalPnl >= 0 ? '#34d27b' : '#ff6b6b', textAlign: 'right', fontWeight: 700 }}>
              {(totalPnl >= 0 ? '+' : '-') + '₹' + Math.abs(Math.round(totalPnl)).toLocaleString('en-IN')}
            </span>
            {hasKelly && <span />}
            <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textSub, textAlign: 'right' }}>
              ₹{Math.round(totalInv).toLocaleString('en-IN')}
            </span>
            <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textMuted, textAlign: 'right' }}>
              ₹{Math.round(totalVal).toLocaleString('en-IN')}
            </span>
          </div>
        )
      })()}
    </div>
  )
}

function CapitalLedger({
  capital, seed_capital, topups_total, total_invested, idle_cash,
  unrealised_pnl, realised_pnl, dividend_income, total_return_pct,
  baseCapital, realisedPnl,
}: {
  capital: number
  seed_capital?: number | null
  topups_total?: number | null
  total_invested?: number | null
  idle_cash?: number | null
  unrealised_pnl?: number | null
  realised_pnl?: number | null
  dividend_income?: number | null
  total_return_pct?: number | null
  baseCapital?: number | null
  realisedPnl?: number | null
}) {
  // Use legacy fields as fallbacks
  const seed = seed_capital ?? baseCapital
  const topups = topups_total
  const realised = realised_pnl ?? realisedPnl
  const dimmed = C.textVeryFaint

  const isExpanded = seed != null || topups != null || idle_cash != null || unrealised_pnl != null

  const baseRows: LedgerRow[] = [
    { label: 'Seed capital',     val: fmtInr(seed),                    color: seed != null ? C.textHigh : dimmed,    weight: 500 },
    { label: 'Monthly top-ups',  val: fmtInr(topups, '+₹'),            color: topups != null ? '#34d27b' : dimmed,   weight: 500 },
    { label: 'Total invested',   val: fmtInr(total_invested ?? capital), color: C.textMuted,                           weight: 500 },
    { label: 'Total deployed',   val: '₹' + Math.round(capital).toLocaleString('en-IN'), color: C.goldLight,        weight: 700 },
  ]

  const extRows: LedgerRow[] = isExpanded ? [
    { label: 'Idle cash',        val: fmtInr(idle_cash),               color: idle_cash != null ? C.textMuted : dimmed,        weight: 500 },
    { label: 'Unrealised P&L',   val: fmtPnl(unrealised_pnl),          color: unrealised_pnl != null ? (unrealised_pnl >= 0 ? '#34d27b' : '#ff6b6b') : dimmed, weight: 500 },
    { label: 'Realised P&L',     val: fmtPnl(realised),                color: realised != null ? (realised >= 0 ? '#34d27b' : '#ff6b6b') : dimmed,             weight: 500 },
    { label: 'Dividend income',  val: fmtInr(dividend_income, '+₹'),   color: dividend_income != null ? '#34d27b' : dimmed,     weight: 500 },
    {
      label: 'Total return',
      val: total_return_pct != null ? (total_return_pct >= 0 ? '+' : '') + total_return_pct.toFixed(2) + '%' : '[awaiting data]',
      color: total_return_pct != null ? (total_return_pct >= 0 ? '#34d27b' : '#ff6b6b') : dimmed,
      weight: 700,
    },
  ] : []

  const rows = [...baseRows, ...extRows]

  return (
    <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: '13px 14px' }}>
      <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textSub, fontWeight: 600, marginBottom: 11 }}>Capital Ledger</div>
      {rows.map((l) => (
        <div key={l.label} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', padding: '5px 0', borderTop: `1px solid rgba(255,255,255,0.04)` }}>
          <span style={{ fontSize: 11.5, color: C.textMuted }}>{l.label}</span>
          <span style={{ fontFamily: FONT.mono, fontSize: 12, color: l.color, fontWeight: l.weight, fontVariantNumeric: 'tabular-nums' }}>{l.val}</span>
        </div>
      ))}
    </div>
  )
}

type BWeightMode = 'score' | 'equal'

function HypotheticalAllocationB({ holdings }: { holdings: Holding[] }) {
  const [capital, setCapital] = useState(25000)
  const [mode, setMode] = useState<BWeightMode>('score')

  if (holdings.length === 0) return null

  const totalWeight = holdings.reduce((s, h) => s + h.wt, 0) || 1
  const rows = holdings.map((h) => {
    const weight = mode === 'equal' ? 1 / holdings.length : h.wt / totalWeight
    const allocated = capital * weight
    return { ...h, weight, allocated }
  })

  return (
    <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: '13px 14px' }}>
      <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textSub, fontWeight: 600, marginBottom: 11 }}>
        Hypothetical Allocation — How Would Your Capital Be Split?
      </div>
      <div style={{ fontSize: 11, color: C.textVeryFaint, lineHeight: 1.5, marginBottom: 12 }}>
        Enter any amount to see how the Elastic-Net model would allocate it across the current {holdings.length} ranked holdings.
      </div>

      <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 14, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <label style={{ fontSize: 11, color: C.textSub }}>Capital (₹)</label>
          <input
            type="number" min={1000} step={5000} value={capital}
            onChange={(e) => setCapital(Math.max(1000, Number(e.target.value)))}
            style={{
              background: C.bgCard, border: `1px solid ${C.border}`,
              borderRadius: RADIUS.sm, padding: '4px 9px',
              fontFamily: FONT.mono, fontSize: 11, color: C.textHigh, width: 130, outline: 'none',
            }}
          />
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          {(['score', 'equal'] as BWeightMode[]).map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              style={{
                background: mode === m ? 'rgba(240,180,41,0.12)' : 'transparent',
                border: `1px solid ${mode === m ? 'rgba(240,180,41,0.3)' : C.border}`,
                borderRadius: RADIUS.sm, padding: '4px 10px',
                fontSize: 10.5, color: mode === m ? C.gold : C.textSub,
                cursor: 'pointer', fontFamily: FONT.sans,
              }}
            >
              {m === 'score' ? 'EN-score weight' : 'Equal weight'}
            </button>
          ))}
        </div>
      </div>

      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontFamily: FONT.mono }}>
          <thead>
            <tr style={{ fontSize: 9.5, textTransform: 'uppercase', letterSpacing: '0.07em', color: C.textVeryFaint }}>
              {['#', 'Ticker', 'EN Score', 'Weight', '₹ Allocated'].map((h, i) => (
                <th key={h} style={{ textAlign: i <= 1 ? 'left' : 'right', padding: '4px 8px 8px', fontWeight: 600 }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.tkr} style={{ borderTop: `1px solid rgba(255,255,255,0.04)` }}>
                <td style={{ padding: '6px 8px', fontSize: 10.5, color: C.textVeryFaint }}>{String(i + 1).padStart(2, '0')}</td>
                <td style={{ padding: '6px 8px', fontSize: 12, color: C.textHigh, fontWeight: 600 }}>{r.tkr}</td>
                <td style={{ padding: '6px 8px', fontSize: 11, color: '#c9b06a', textAlign: 'right' }}>{r.score.toFixed(2)}</td>
                <td style={{ padding: '6px 8px', fontSize: 11, color: C.textMuted, textAlign: 'right' }}>{(r.weight * 100).toFixed(1)}%</td>
                <td style={{ padding: '6px 8px', fontSize: 12, color: C.textMid, textAlign: 'right', fontWeight: 600 }}>
                  ₹{Math.round(r.allocated).toLocaleString('en-IN')}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr style={{ borderTop: `2px solid rgba(255,255,255,0.1)` }}>
              <td colSpan={4} style={{ padding: '7px 8px', fontSize: 10.5, fontWeight: 600, color: C.textSub }}>TOTAL</td>
              <td style={{ padding: '7px 8px', fontSize: 12, color: C.gold, fontWeight: 700, textAlign: 'right', fontFamily: FONT.mono }}>
                ₹{capital.toLocaleString('en-IN')}
              </td>
            </tr>
          </tfoot>
        </table>
      </div>

      <div style={{ marginTop: 10, fontSize: 10, color: C.textVeryFaint, lineHeight: 1.5, fontStyle: 'italic' }}>
        Hypothetical research scenario only. Not a trade recommendation. Weights are Elastic-Net scores normalised to 100%, capped at 15% per stock. Rebalanced monthly.
      </div>
    </div>
  )
}

function DividendTracker({ dividends }: { dividends: DividendRow[] }) {
  const dvMap: Record<string, string> = { up: C.gold, paid: '#34d27b', announced: C.textSub }
  return (
    <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: '13px 14px' }}>
      <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textSub, fontWeight: 600, marginBottom: 9 }}>Dividend Tracker</div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 0.9fr 0.9fr', gap: 4, fontSize: 9, textTransform: 'uppercase', letterSpacing: '0.06em', color: C.textVeryFaint, paddingBottom: 5 }}>
        <span>Sym</span><span>Ex-Date</span><span style={{ textAlign: 'right' }}>Payout</span>
      </div>
      {dividends.map((d) => (
        <div key={d.tkr + d.ex} style={{ display: 'grid', gridTemplateColumns: '1fr 0.9fr 0.9fr', gap: 4, padding: '5px 0', borderTop: `1px solid rgba(255,255,255,0.04)`, alignItems: 'center' }}>
          <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textHigh }}>{d.tkr}</span>
          <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: C.textMuted }}>{d.ex}</span>
          <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: dvMap[d.status] ?? C.textSub, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
            {(d.amt >= 0 ? '+' : '') + Math.abs(d.amt).toLocaleString('en-IN')}
          </span>
        </div>
      ))}
    </div>
  )
}

export function StrategyBPanel({
  holdings, capital, dividends, ovbFlags = [],
  seed_capital, topups_total, total_invested, idle_cash,
  unrealised_pnl, realised_pnl, dividend_income, total_return_pct,
  baseCapital, realisedPnl,
  onHoldingClick,
}: Props) {
  const stats = `Seed ₹25,000 · Top-up ₹10,000–₹20,000/mo · ${holdings.length} holdings · Max weight 15%`
  const ovbFlagged = new Set(ovbFlags.map((f) => f.symbol))

  // Local state for Panic-X alerts
  const [panicAlerts, setPanicAlerts] = useState<any[]>([])
  // Local state for CSV Import
  const [previewModalOpen, setPreviewModalOpen] = useState(false)
  const [previewHoldings, setPreviewHoldings] = useState<any[]>([])
  const [importing, setImporting] = useState(false)
  const [committing, setCommitting] = useState(false)

  async function fetchPanicAlerts() {
    try {
      const res = await fetch('http://localhost:8765/api/strategy_b/panic_alerts')
      if (res.ok) {
        const json = await res.json()
        setPanicAlerts(json.alerts || [])
      }
    } catch (e) {
      console.error('Failed to fetch panic alerts', e)
    }
  }

  useEffect(() => {
    fetchPanicAlerts()
    const id = setInterval(fetchPanicAlerts, 30000)
    return () => clearInterval(id)
  }, [])

  async function handleCsvUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return

    setImporting(true)
    const formData = new FormData()
    formData.append('file', file)

    try {
      const response = await fetch('http://localhost:8765/api/strategy_b/holdings/import', {
        method: 'POST',
        body: formData,
      })
      if (!response.ok) {
        const err = await response.json()
        throw new Error(err.detail || 'Import failed')
      }
      const data = await response.json()
      setPreviewHoldings(data.preview)
      setPreviewModalOpen(true)
    } catch (err: any) {
      alert('CSV Import Error: ' + err.message)
    } finally {
      setImporting(false)
      e.target.value = ''
    }
  }

  async function handleCommitImport() {
    setCommitting(true)
    try {
      const payload = {
        holdings: previewHoldings.map((h) => ({
          symbol: h.tkr,
          quantity: h.qty,
          avg_buy_price: h.avg_buy_price,
          buy_date: h.buy_date || new Date().toISOString().split('T')[0],
        }))
      }
      const response = await fetch('http://localhost:8765/api/strategy_b/holdings/commit', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      })
      if (!response.ok) {
        throw new Error('Commit failed')
      }
      setPreviewModalOpen(false)
    } catch (err: any) {
      alert('Commit Error: ' + err.message)
    } finally {
      setCommitting(false)
    }
  }

  return (
    <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
      <PanelHeader title="Strategy B · Saturated Capital Compounder" live />
      <ContextStrip
        storageKey="strategy-b"
        variant="live"
        badge="LIVE — CNC DELIVERY ONLY · NO MARGIN · NO DERIVATIVES"
        description="Elastic-Net regression ranks NSE stocks on dividend consistency, yield, growth, market cap, ADTV, momentum, and volatility. Top 15 stocks receive capital allocated in proportion to their EN score, capped at 15% per stock, rebalanced monthly."
        stats={stats}
      />

      {/* Panic-X Alert Strip */}
      <div style={{
        margin: '12px 16px 0',
        padding: '10px 14px',
        borderRadius: RADIUS.md,
        background: panicAlerts.length > 0 ? 'rgba(255,107,107,0.1)' : 'rgba(255,255,255,0.02)',
        border: `1px solid ${panicAlerts.length > 0 ? 'rgba(255,107,107,0.3)' : C.border}`,
        display: 'flex',
        flexDirection: 'column',
        gap: 4,
      }}>
        {panicAlerts.length > 0 ? (
          <>
            <div style={{ fontSize: 11, fontWeight: 700, color: C.red, display: 'flex', alignItems: 'center', gap: 6 }}>
              <span>🚨</span>
              <span>PANIC-X ALERT: High Volume Sell-off Detected</span>
            </div>
            <div style={{ fontSize: 10.5, color: C.textSub, lineHeight: 1.4 }}>
              The following holdings have experienced large price drops (≥8%) on high volume (≥3× average):{' '}
              {panicAlerts.map((p, idx) => (
                <span key={p.symbol} style={{ color: '#fff', fontWeight: 600, fontFamily: FONT.mono }}>
                  {p.symbol} ({p.drop_pct.toFixed(1)}% drop, {p.volume_multiplier.toFixed(1)}x vol)
                  {idx < panicAlerts.length - 1 ? ', ' : ''}
                </span>
              ))}
            </div>
          </>
        ) : (
          <div style={{ fontSize: 10.5, color: C.textVeryFaint, fontStyle: 'italic', display: 'flex', alignItems: 'center', gap: 6 }}>
            <span>✓</span>
            <span>No Strategy B holdings in panic territory (large drops on high volume).</span>
          </div>
        )}
      </div>

      <div style={{ padding: 16 }}>
        <HoldingsTable
          holdings={holdings}
          totalInvested={total_invested ?? capital}
          n={holdings.length}
          ovbFlagged={ovbFlagged}
          onHoldingClick={onHoldingClick}
        />

        {/* CSV Import/Export Controls Row */}
        <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 10 }}>
          <button
            onClick={() => document.getElementById('csv-import-input')?.click()}
            disabled={importing}
            style={{
              background: 'transparent',
              border: `1px solid ${C.border}`,
              borderRadius: RADIUS.sm,
              padding: '5px 12px',
              fontSize: 11,
              color: C.textSub,
              cursor: 'pointer',
              fontFamily: FONT.sans,
            }}
          >
            {importing ? 'Importing...' : '📥 Import CSV'}
          </button>
          <input
            id="csv-import-input"
            type="file"
            accept=".csv"
            onChange={handleCsvUpload}
            style={{ display: 'none' }}
          />
          <a
            href="http://localhost:8765/api/strategy_b/holdings/export"
            download="holdings_b.csv"
            style={{
              background: 'transparent',
              border: `1px solid ${C.border}`,
              borderRadius: RADIUS.sm,
              padding: '5px 12px',
              fontSize: 11,
              color: C.textSub,
              textDecoration: 'none',
              fontFamily: FONT.sans,
              display: 'inline-block',
            }}
          >
            📤 Export CSV
          </a>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 13, marginTop: 16 }}>
          <CapitalLedger
            capital={capital}
            seed_capital={seed_capital}
            topups_total={topups_total}
            total_invested={total_invested}
            idle_cash={idle_cash}
            unrealised_pnl={unrealised_pnl}
            realised_pnl={realised_pnl}
            dividend_income={dividend_income}
            total_return_pct={total_return_pct}
            baseCapital={baseCapital}
            realisedPnl={realisedPnl}
          />
          <DividendTracker dividends={dividends} />
        </div>

        <div style={{ marginTop: 16 }}>
          <HypotheticalAllocationB holdings={holdings} />
        </div>
      </div>

      {/* CSV Import Preview Modal */}
      {previewModalOpen && (
        <div style={{
          position: 'fixed', inset: 0, zIndex: 1001,
          background: 'rgba(7,22,48,0.85)', backdropFilter: 'blur(8px)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          padding: 24,
        }}>
          <div style={{
            background: C.bgCard, border: `1px solid ${C.borderGold}`,
            borderRadius: RADIUS.xxl, maxWidth: 580, width: '100%',
            maxHeight: '80vh', overflowY: 'auto',
            boxShadow: '0 24px 80px rgba(0,0,0,0.7)',
            display: 'flex', flexDirection: 'column',
          }}>
            <div style={{
              padding: '16px 20px', borderBottom: `1px solid ${C.border}`,
              display: 'flex', alignItems: 'center', justifyContent: 'space-between',
              background: C.bgHeader, borderRadius: `${RADIUS.xxl} ${RADIUS.xxl} 0 0`,
            }}>
              <span style={{ fontFamily: FONT.sans, fontSize: 13, fontWeight: 700, color: C.textHigh }}>
                CSV Import Preview
              </span>
              <button
                onClick={() => setPreviewModalOpen(false)}
                style={{
                  background: 'rgba(255,255,255,0.07)', border: `1px solid ${C.border}`,
                  borderRadius: RADIUS.sm, padding: '4px 10px', cursor: 'pointer',
                  fontFamily: FONT.sans, fontSize: 11, color: C.textSub,
                }}
              >
                Cancel ✕
              </button>
            </div>

            <div style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div style={{ fontSize: 11.5, color: C.textSub, lineHeight: 1.5 }}>
                Verify the extracted holdings before committing them. This will overwrite the active holdings list.
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr 1.2fr', gap: 8, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.07em', color: C.textVeryFaint, fontWeight: 600, paddingBottom: 6, borderBottom: `1px solid ${C.border}` }}>
                <span>Symbol</span><span style={{ textAlign: 'right' }}>Qty</span><span style={{ textAlign: 'right' }}>Buy Price</span><span style={{ textAlign: 'center' }}>Buy Date</span>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 250, overflowY: 'auto' }}>
                {previewHoldings.map((h, idx) => (
                  <div key={idx} style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr 1.2fr', gap: 8, fontSize: 11, color: C.textMuted, fontFamily: FONT.mono, alignItems: 'center' }}>
                    <span style={{ color: '#fff', fontWeight: 600 }}>{h.tkr}</span>
                    <span style={{ textAlign: 'right' }}>{h.qty}</span>
                    <span style={{ textAlign: 'right' }}>₹{h.avg_buy_price.toFixed(2)}</span>
                    <span style={{ textAlign: 'center', fontSize: 10.5, color: C.textVeryFaint }}>{h.buy_date}</span>
                  </div>
                ))}
              </div>

              <div style={{ display: 'flex', gap: 12, justifyContent: 'flex-end', marginTop: 14, borderTop: `1px solid ${C.border}`, paddingTop: 14 }}>
                <button
                  onClick={() => setPreviewModalOpen(false)}
                  style={{
                    background: 'transparent', border: `1px solid ${C.border}`,
                    borderRadius: RADIUS.sm, padding: '8px 16px', fontSize: 12,
                    color: C.textSub, cursor: 'pointer', fontFamily: FONT.sans,
                  }}
                >
                  Cancel
                </button>
                <button
                  onClick={handleCommitImport}
                  disabled={committing}
                  style={{
                    background: C.gold, border: 'none',
                    borderRadius: RADIUS.sm, padding: '8px 20px', fontSize: 12,
                    fontWeight: 700, color: C.bgRoot, cursor: 'pointer', fontFamily: FONT.sans,
                  }}
                >
                  {committing ? 'Committing...' : 'Confirm & Commit'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
