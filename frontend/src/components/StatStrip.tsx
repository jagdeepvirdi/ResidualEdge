import type React from 'react'
import { C, FONT, RADIUS } from '../theme'

interface StatStripProps {
  pnl: number | null       // last stored session, ₹
  pnlPct: number | null
  pnlAsOf: string | null
  pnlMissing?: number
  beta: number | null
  capital: number | null
  isLive?: boolean
  realised_pnl?: number | null
  unrealised_pnl?: number | null
  nifty_level?: number | null      // ACTION-036: Nifty 50 last close
  nifty_change_pct?: number | null // ACTION-036: day change %
}

function signedInr(n: number): string {
  return (n >= 0 ? '+₹' : '-₹') + Math.abs(Math.round(n)).toLocaleString('en-IN')
}

function GoldDot() {
  return <span style={{ width: 5, height: 5, borderRadius: '50%', background: C.gold, boxShadow: `0 0 6px ${C.gold}`, display: 'inline-block' }} />
}

function CardLabel({ label }: { label: string }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 10, letterSpacing: '0.13em', textTransform: 'uppercase', color: C.textSub, fontWeight: 600 }}>
      <GoldDot />
      {label}
    </span>
  )
}

const goldNumStyle: React.CSSProperties = {
  marginTop: 10, fontSize: 27, fontWeight: 700, letterSpacing: '-0.03em',
  fontVariantNumeric: 'tabular-nums',
  backgroundImage: `linear-gradient(180deg,${C.goldLight},${C.gold})`,
  WebkitBackgroundClip: 'text', backgroundClip: 'text',
  WebkitTextFillColor: 'transparent',
}

function StatCard({ children }: { children: React.ReactNode }) {
  return (
    <div style={{
      background: C.bgCard, border: `1px solid ${C.border}`,
      borderRadius: RADIUS.xl, padding: '14px 16px',
      position: 'relative', overflow: 'hidden',
    }}>
      <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: 1, background: `linear-gradient(90deg,transparent,${C.borderGold},transparent)` }} />
      {children}
    </div>
  )
}

function PnlValue({ n, dim }: { n: number | null | undefined; dim?: string }) {
  if (n == null) {
    return <div style={{ ...goldNumStyle, fontSize: 18, marginTop: 12, WebkitTextFillColor: C.textVeryFaint }}>{dim ?? '—'}</div>
  }
  const color = n >= 0 ? '#34d27b' : '#ff6b6b'
  return (
    <div style={{ marginTop: 10, fontSize: 27, fontWeight: 700, letterSpacing: '-0.03em', fontVariantNumeric: 'tabular-nums', color }}>
      {signedInr(n)}
    </div>
  )
}

export function StatStrip({ pnl, pnlPct, pnlAsOf, pnlMissing = 0, beta, capital, isLive = false, realised_pnl, unrealised_pnl, nifty_level, nifty_change_pct }: StatStripProps) {
  const betaNeedle  = beta == null ? null : (((beta + 0.20) / 0.40) * 100).toFixed(1) + '%'

  return (
    <div style={{ position: 'relative' }}>
      {!isLive && (
        <div style={{
          position: 'absolute', top: -2, right: 0, zIndex: 1,
          background: 'rgba(247,199,90,0.12)', color: C.gold, border: '1px solid rgba(247,199,90,0.28)',
          borderRadius: 5, padding: '3px 9px',
          fontSize: 9.5, fontWeight: 700, letterSpacing: '0.1em', textTransform: 'uppercase',
          fontFamily: FONT.mono,
        }}>
          NO DATA
        </div>
      )}
      <section style={{ display: 'grid', gridTemplateColumns: 'repeat(6,1fr)', gap: 12 }}>

        {/* Last stored session's P&L on real holdings */}
        <StatCard>
          <CardLabel label="Last Session P&L" />
          <PnlValue n={pnl} dim="no data" />
          <div style={{ marginTop: 5, fontSize: 10, color: C.textVeryFaint }}>
            {pnl == null
              ? 'needs imported holdings and prices'
              : `${pnlPct != null ? `${pnlPct >= 0 ? '+' : ''}${pnlPct.toFixed(2)}% · ` : ''}close of ${pnlAsOf}${pnlMissing ? ` · ${pnlMissing} not priced` : ''}`}
          </div>
        </StatCard>

        {/* Realised P&L cumulative */}
        <StatCard>
          <CardLabel label="Realised P&L" />
          <PnlValue n={realised_pnl} dim="awaiting data" />
          <div style={{ marginTop: 5, fontSize: 10, color: C.textVeryFaint }}>cumulative · booked gains</div>
        </StatCard>

        {/* Unrealised MTM */}
        <StatCard>
          <CardLabel label="Unrealised MTM" />
          <PnlValue n={unrealised_pnl} dim="awaiting data" />
          <div style={{ marginTop: 5, fontSize: 10, color: C.textVeryFaint }}>open positions · mark-to-market</div>
        </StatCard>

        {/* Strategy A beta */}
        <StatCard>
          <CardLabel label="Strat A Residual β" />
          <div style={{ marginTop: 10, display: 'flex', alignItems: 'baseline', gap: 8 }}>
            <div style={goldNumStyle}>{beta == null ? '—' : (beta >= 0 ? '+' : '') + beta.toFixed(2)}</div>
            <span style={{ fontSize: 10, color: C.textVeryFaint, fontFamily: FONT.mono }}>target ±0.15</span>
          </div>
          <div style={{ marginTop: 11, height: 7, borderRadius: 6, background: C.bgInset, position: 'relative', border: `1px solid rgba(255,255,255,0.06)`, overflow: 'hidden' }}>
            <div style={{ position: 'absolute', top: 0, bottom: 0, left: '12.5%', right: '12.5%', background: 'rgba(52,210,123,0.16)', borderLeft: '1px solid rgba(52,210,123,0.45)', borderRight: '1px solid rgba(52,210,123,0.45)' }} />
            {betaNeedle != null && <div style={{ position: 'absolute', top: -2, width: 3, height: 11, borderRadius: 2, background: '#fff', boxShadow: '0 0 6px rgba(255,255,255,0.6)', left: betaNeedle, transition: 'left 0.6s ease' }} />}
          </div>
        </StatCard>

        {/* Strategy B capital */}
        <StatCard>
          <CardLabel label="Strat B Live Capital" />
          <div style={goldNumStyle}>{capital == null ? '—' : '₹' + (capital / 100000).toFixed(1) + 'L'}</div>
          <div style={{ marginTop: 5 }}>
            <span style={{ fontSize: 10, color: C.textVeryFaint }}>live capital deployed · CNC delivery</span>
          </div>
        </StatCard>

        {/* Nifty 50 (ACTION-036) */}
        <StatCard>
          <CardLabel label="Nifty 50" />
          {nifty_level != null ? (
            <>
              <div style={goldNumStyle}>{nifty_level.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</div>
              <div style={{ marginTop: 5, display: 'flex', alignItems: 'center', gap: 6 }}>
                <span style={{ fontSize: 12, fontWeight: 600, color: (nifty_change_pct ?? 0) >= 0 ? '#34d27b' : '#ff6b6b', fontVariantNumeric: 'tabular-nums' }}>
                  {((nifty_change_pct ?? 0) >= 0 ? '+' : '') + (nifty_change_pct ?? 0).toFixed(2)}%
                </span>
                <span style={{ fontSize: 10, color: C.textVeryFaint }}>day</span>
              </div>
            </>
          ) : (
            <div style={{ ...goldNumStyle, fontSize: 18, marginTop: 12, WebkitTextFillColor: C.textVeryFaint }}>—</div>
          )}
        </StatCard>
      </section>
    </div>
  )
}
