import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import type { VolRow } from '../types'

interface Props {
  volRows: VolRow[]
  openOrders: number
  killArmed: boolean
  onToggleKill: () => void
}

function VolTable({ volRows }: { volRows: VolRow[] }) {
  const COL = '1.2fr 1fr 1fr 1fr 0.9fr'
  return (
    <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden' }}>
      <PanelHeader title="Risk Gatekeeper · Volatility Ceiling & Kelly Sizing" />
      <div style={{ padding: '6px 16px 16px' }}>
        <div style={{ display: 'grid', gridTemplateColumns: COL, gap: 8, padding: '10px 4px 8px', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.09em', color: C.textVeryFaint, fontWeight: 600 }}>
          <span>Asset</span>
          <span style={{ textAlign: 'right' }}>14d Vol</span>
          <span style={{ textAlign: 'right' }}>Ceiling</span>
          <span style={{ textAlign: 'right' }}>Kelly f*</span>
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

function KillSwitch({ openOrders, killArmed, onToggleKill }: { openOrders: number; killArmed: boolean; onToggleKill: () => void }) {
  const killBg = killArmed ? `linear-gradient(180deg,${C.goldLight},${C.gold})` : 'transparent'
  const killText = killArmed ? C.bgInset : C.goldLight
  const killShadow = killArmed ? '0 4px 18px rgba(240,180,41,0.45)' : 'none'

  return (
    <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
      <PanelHeader title="Kill Switch" />
      <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 14, flex: 1 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            <span style={{ fontSize: 11, color: C.textSub }}>Gross exposure</span>
            <span style={{ fontFamily: FONT.mono, fontSize: 16, color: '#fff', fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>1.92x</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 3, textAlign: 'right' }}>
            <span style={{ fontSize: 11, color: C.textSub }}>Open orders</span>
            <span style={{ fontFamily: FONT.mono, fontSize: 16, color: '#fff', fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
              {killArmed ? 0 : openOrders}
            </span>
          </div>
        </div>
        <div style={{ background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`, borderRadius: RADIUS.md, padding: '12px 14px', fontSize: 11.5, color: C.textMuted, lineHeight: 1.5 }}>
          Halts all routing, cancels working orders, and flattens both strategies. Renewal cron continues.
        </div>
        <button
          onClick={onToggleKill}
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
  )
}

export function RiskGatekeeper({ volRows, openOrders, killArmed, onToggleKill }: Props) {
  return (
    <section style={{ display: 'grid', gridTemplateColumns: '1.7fr 1fr', gap: 18, alignItems: 'start' }}>
      <VolTable volRows={volRows} />
      <KillSwitch openOrders={openOrders} killArmed={killArmed} onToggleKill={onToggleKill} />
    </section>
  )
}
