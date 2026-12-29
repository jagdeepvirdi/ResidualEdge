import { useState } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import type { VolRow, SectorConcentrationRow } from '../types'

interface Props {
  volRows: VolRow[]
  openOrders: number | null
  killArmed: boolean
  onToggleKill: () => void
  var95?: number        // 1-day 95% portfolio VaR in ₹
  autoHalt?: boolean    // true when circuit breaker fired
  autoHaltReason?: string
  sectorConcentration?: SectorConcentrationRow[]  // ACTION-038
  holdingsError?: string  // set when risk checks could not run
}

function VolSparkline({ history, thr }: { history: number[]; thr: number }) {
  if (!history || history.length < 2) return null
  const W = 56, H = 18
  const maxV = Math.max(thr * 1.2, ...history) || 1
  const toX = (i: number) => (i / (history.length - 1)) * W
  const toY = (v: number) => H - (v / maxV) * H
  const pts = history.map((v, i) => `${toX(i).toFixed(1)},${toY(v).toFixed(1)}`).join(' ')
  const thrY = toY(thr).toFixed(1)
  return (
    <svg width={W} height={H} style={{ display: 'block' }}>
      <line x1={0} y1={thrY} x2={W} y2={thrY} stroke="rgba(255,107,107,0.35)" strokeWidth={1} strokeDasharray="2 2" />
      <polyline points={pts} fill="none" stroke={C.gold} strokeWidth={1.2} strokeLinejoin="round" opacity={0.75} />
    </svg>
  )
}

function VolTable({ volRows }: { volRows: VolRow[] }) {
  const COL = '1.2fr 1fr 1fr 1fr 0.65fr 0.9fr'
  return (
    <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden' }}>
      <PanelHeader title="Risk Gatekeeper · Volatility Ceiling & Kelly Sizing" />
      <div style={{ padding: '6px 16px 16px' }}>
        <div style={{ display: 'grid', gridTemplateColumns: COL, gap: 8, padding: '10px 4px 8px', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.09em', color: C.textVeryFaint, fontWeight: 600 }}>
          <span>Asset</span>
          <span style={{ textAlign: 'right' }}>14d Vol</span>
          <span style={{ textAlign: 'right' }}>Ceiling</span>
          <span style={{ textAlign: 'right' }}>Kelly f*</span>
          <span style={{ textAlign: 'center' }}>30d Trend</span>
          <span style={{ textAlign: 'right' }}>Status</span>
        </div>
        {volRows.map((v) => {
          const ratio = v.vol / v.thr
          // Use live `blocked` flag from SSE when available; fall back to ratio comparison
          const isBreached = v.blocked ?? (v.vol > v.thr)
          let color = '#34d27b', label = 'OK'
          if (isBreached) { color = '#ff6b6b'; label = 'Breach' }
          else if (ratio > 0.88) { color = C.gold; label = 'Near' }
          // Show Half-Kelly when available, full Kelly otherwise
          const kellySizing = v.half_kelly ?? v.kelly
          const kellyLabel = v.half_kelly != null ? '½K' : 'f*'
          return (
            <div key={v.asset} style={{ display: 'grid', gridTemplateColumns: COL, gap: 8, padding: '9px 4px', borderTop: `1px solid rgba(255,255,255,0.05)`, alignItems: 'center' }}>
              <span style={{ fontFamily: FONT.mono, fontSize: 12.5, color: C.textHigh, fontWeight: 500 }}>{v.asset}</span>
              <span style={{ fontFamily: FONT.mono, fontSize: 12.5, color, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{v.vol.toFixed(1)}%</span>
              <span style={{ fontFamily: FONT.mono, fontSize: 12, color: C.textDim, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{v.thr.toFixed(1)}%</span>
              <span style={{ fontFamily: FONT.mono, fontSize: 12, color: '#c9b06a', textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                <span title={kellyLabel === '½K' ? 'Half-Kelly recommended sizing' : 'Full Kelly (informational)'}>{kellySizing.toFixed(2)}</span>
                {' '}<span style={{ fontSize: 9, color: C.textVeryFaint }}>{kellyLabel}</span>
              </span>
              <span style={{ display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
                {(v.vol_history?.length ?? 0) >= 5
                  ? <VolSparkline history={v.vol_history!} thr={v.thr} />
                  : <span style={{ fontSize: 9, color: C.textVeryFaint, fontStyle: 'italic' }}>—</span>}
              </span>
              <span style={{ textAlign: 'right' }}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 10, fontWeight: 600, color, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  <span style={{ width: 6, height: 6, borderRadius: '50%', background: color, display: 'inline-block' }} />
                  {label}
                </span>
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function KillSwitch({ openOrders, killArmed, onToggleKill, var95, autoHalt, autoHaltReason }: {
  openOrders: number | null
  killArmed: boolean
  onToggleKill: () => void
  var95?: number
  autoHalt?: boolean
  autoHaltReason?: string
}) {
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [confirmInput, setConfirmInput] = useState('')

  const killBg = killArmed ? `linear-gradient(180deg,${C.goldLight},${C.gold})` : 'transparent'
  const killText = killArmed ? C.bgInset : C.goldLight
  const killShadow = killArmed ? '0 4px 18px rgba(240,180,41,0.45)' : 'none'
  const canConfirm = confirmInput === 'HALT'

  function handleButtonClick() {
    if (killArmed) {
      onToggleKill() // disarming never requires confirmation
    } else {
      setConfirmInput('')
      setConfirmOpen(true)
    }
  }

  function handleConfirm() {
    if (!canConfirm) return
    setConfirmOpen(false)
    setConfirmInput('')
    onToggleKill()
  }

  function handleCancel() {
    setConfirmOpen(false)
    setConfirmInput('')
  }

  return (
    <>
      {/* Confirmation modal — only shown when arming */}
      {confirmOpen && (
        <div style={{
          position: 'fixed', inset: 0, zIndex: 9999,
          background: 'rgba(5,12,30,0.82)', backdropFilter: 'blur(3px)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <div style={{
            background: C.bgCard, border: `1px solid rgba(255,107,107,0.4)`,
            borderRadius: RADIUS.lg, padding: 28, width: 360,
            display: 'flex', flexDirection: 'column', gap: 16,
            boxShadow: '0 8px 40px rgba(0,0,0,0.6)',
          }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: '#ff6b6b', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
              Confirm System Halt
            </div>
            <div style={{ fontSize: 12.5, color: C.textMuted, lineHeight: 1.65 }}>
              The order router will refuse every new order until you resume. Orders already at the broker are not cancelled and positions are not closed: do that in Kite.
              Type <span style={{ fontFamily: FONT.mono, color: C.textHigh, fontWeight: 700 }}>HALT</span> to confirm.
            </div>
            <input
              autoFocus
              value={confirmInput}
              onChange={e => setConfirmInput(e.target.value.toUpperCase())}
              onKeyDown={e => { if (e.key === 'Enter') handleConfirm(); if (e.key === 'Escape') handleCancel() }}
              placeholder="Type HALT"
              style={{
                background: C.bgInset, border: `1px solid ${canConfirm ? '#ff6b6b' : 'rgba(255,255,255,0.1)'}`,
                borderRadius: RADIUS.md, padding: '10px 12px',
                color: C.textHigh, fontFamily: FONT.mono, fontSize: 14,
                outline: 'none', letterSpacing: '0.12em', transition: 'border-color 0.15s',
              }}
            />
            <div style={{ display: 'flex', gap: 10 }}>
              <button
                onClick={handleCancel}
                style={{
                  flex: 1, padding: '10px 0', borderRadius: RADIUS.md,
                  background: 'transparent', border: `1px solid ${C.border}`,
                  color: C.textMuted, fontWeight: 600, fontSize: 12,
                  cursor: 'pointer', fontFamily: FONT.sans,
                }}
              >
                Cancel
              </button>
              <button
                onClick={handleConfirm}
                disabled={!canConfirm}
                style={{
                  flex: 1, padding: '10px 0', borderRadius: RADIUS.md,
                  background: canConfirm ? '#c0392b' : 'rgba(255,107,107,0.15)',
                  border: 'none',
                  color: canConfirm ? '#fff' : 'rgba(255,255,255,0.25)',
                  fontWeight: 700, fontSize: 12,
                  cursor: canConfirm ? 'pointer' : 'default',
                  fontFamily: FONT.sans, transition: 'all 0.15s ease',
                }}
              >
                Halt System
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Kill switch card */}
      <div style={{ background: C.bgCard, border: `1px solid ${autoHalt ? 'rgba(255,107,107,0.5)' : C.border}`, borderRadius: 16, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <PanelHeader title="Kill Switch" />
        <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 14, flex: 1 }}>

          {/* Auto-halt banner — shown when circuit breaker fired */}
          {autoHalt && (
            <div style={{
              background: 'rgba(255,107,107,0.12)', border: '1px solid rgba(255,107,107,0.4)',
              borderRadius: RADIUS.md, padding: '10px 12px',
              display: 'flex', flexDirection: 'column', gap: 4,
            }}>
              <span style={{ fontSize: 11, fontWeight: 700, color: '#ff6b6b', textTransform: 'uppercase', letterSpacing: '0.07em' }}>
                Circuit Breaker Triggered
              </span>
              <span style={{ fontSize: 11, color: C.textMuted, lineHeight: 1.5 }}>
                {autoHaltReason || 'Intraday P&L exceeded auto-halt threshold.'}
              </span>
            </div>
          )}

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <span style={{ fontSize: 11, color: C.textSub }}>Open orders</span>
              <span style={{ fontFamily: FONT.mono, fontSize: 16, color: '#fff', fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
                {openOrders ?? '—'}
              </span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 3, textAlign: 'right' }}>
              <span style={{ fontSize: 11, color: C.textSub }}>VaR 95% 1-day</span>
              <span style={{ fontFamily: FONT.mono, fontSize: 16, color: var95 && var95 > 0 ? '#f59e0b' : C.textDim, fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
                {var95 && var95 > 0 ? `₹${var95.toLocaleString('en-IN', { maximumFractionDigits: 0 })}` : '—'}
              </span>
            </div>
          </div>
          <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: '12px 14px', fontSize: 11.5, color: C.textMuted, lineHeight: 1.5 }}>
            Refuses new orders until resumed. Does not cancel broker orders or close positions. Scheduled data jobs continue.
          </div>
          <button
            onClick={handleButtonClick}
            style={{
              marginTop: 'auto', width: '100%', padding: 14, borderRadius: RADIUS.lg,
              background: killBg, border: `1.5px solid ${C.gold}`,
              color: killText, fontWeight: 800, fontSize: 12.5, letterSpacing: '0.08em',
              cursor: 'pointer', textTransform: 'uppercase', transition: 'all 0.2s ease',
              boxShadow: killShadow, fontFamily: FONT.sans,
            }}
          >
            {killArmed ? 'System halted · click to resume' : 'Arm kill switch'}
          </button>
        </div>
      </div>
    </>
  )
}

export function RiskGatekeeper({ volRows, openOrders, killArmed, onToggleKill, var95, autoHalt, autoHaltReason, sectorConcentration, holdingsError }: Props) {
  const breachedSectors = (sectorConcentration ?? []).filter(s => s.breached)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      {holdingsError && (
        <div role="alert" style={{
          background: 'rgba(255,107,107,0.12)', border: '1px solid rgba(255,107,107,0.5)',
          borderRadius: RADIUS.md, padding: '10px 14px',
        }}>
          <div style={{ fontSize: 11, fontWeight: 700, color: C.red, textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 4 }}>
            Risk checks not running
          </div>
          <div style={{ fontSize: 11, color: C.textMuted, lineHeight: 1.55 }}>
            {holdingsError}. Import your Strategy B holdings to restore the volatility ceiling and circuit breaker.
          </div>
        </div>
      )}

      {/* Sector concentration warning (ACTION-038) */}
      {breachedSectors.length > 0 && (
        <div style={{
          background: 'rgba(255,107,107,0.08)', border: '1px solid rgba(255,107,107,0.3)',
          borderRadius: RADIUS.md, padding: '10px 14px',
          display: 'flex', alignItems: 'flex-start', gap: 10,
        }}>
          <span style={{ fontSize: 14 }}>⚠</span>
          <div>
            <div style={{ fontSize: 11, fontWeight: 700, color: C.red, textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 4 }}>
              Sector Concentration Breach
            </div>
            <div style={{ fontSize: 11, color: C.textMuted, lineHeight: 1.55 }}>
              {breachedSectors.map(s => `${s.sector} (${s.pct.toFixed(1)}%)`).join(', ')} exceeds 30% cap.
              Correlated sector risk not captured by per-stock vol ceiling.
            </div>
          </div>
        </div>
      )}

      <section style={{ display: 'grid', gridTemplateColumns: '1.7fr 1fr', gap: 18, alignItems: 'start' }}>
        <VolTable volRows={volRows} />
        <KillSwitch
          openOrders={openOrders}
          killArmed={killArmed}
          onToggleKill={onToggleKill}
          var95={var95}
          autoHalt={autoHalt}
          autoHaltReason={autoHaltReason}
        />
      </section>
    </div>
  )
}
