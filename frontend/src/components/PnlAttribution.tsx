import { C, FONT, RADIUS } from '../theme'

interface Props {
  pnl_a: number | null
  pnl_b: number | null
  capital_b: number | null
}

function fmtPnl(n: number | null): { str: string; color: string } {
  if (n == null) return { str: '—', color: C.textMuted }
  const sign = n >= 0 ? '+' : ''
  const abs = Math.abs(Math.round(n))
  const str = `${sign}₹${abs.toLocaleString('en-IN')}`
  const color = n > 0 ? '#34d27b' : n < 0 ? '#ff6b6b' : C.textMuted
  return { str, color }
}

function Column({
  label, type, badge, badgeColor, badgeBg, pnl, capital, method, positions, safetyNote,
}: {
  label: string
  type: string
  badge: string
  badgeColor: string
  badgeBg: string
  pnl: number | null
  capital: number | null
  method: string
  positions: string
  safetyNote: string
}) {
  const { str, color } = fmtPnl(pnl)
  return (
    <div style={{
      background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`,
      borderRadius: RADIUS.md, padding: '14px 16px',
      display: 'flex', flexDirection: 'column', gap: 10,
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, justifyContent: 'space-between' }}>
        <span style={{ fontSize: 12.5, fontWeight: 700, color: C.textHigh }}>{label}</span>
        <span style={{
          fontSize: 9.5, fontWeight: 700, color: badgeColor,
          background: badgeBg, border: `1px solid ${badgeColor}40`,
          borderRadius: 999, padding: '2px 8px', letterSpacing: '0.06em', textTransform: 'uppercase',
        }}>
          {badge}
        </span>
      </div>

      <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
        <span style={{ fontFamily: FONT.mono, fontSize: 22, fontWeight: 700, color, fontVariantNumeric: 'tabular-nums' }}>{str}</span>
        <span style={{ fontSize: 10.5, color: C.textVeryFaint }}>{type} P&L</span>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
          <span style={{ color: C.textSub }}>Capital deployed</span>
          <span style={{ fontFamily: FONT.mono, color: C.textMuted }}>{capital == null ? '—' : `₹${Math.round(capital).toLocaleString('en-IN')}`}</span>
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
          <span style={{ color: C.textSub }}>Method</span>
          <span style={{ fontFamily: FONT.mono, color: C.textMuted, textAlign: 'right', maxWidth: 160 }}>{method}</span>
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
          <span style={{ color: C.textSub }}>Active positions</span>
          <span style={{ fontFamily: FONT.mono, color: C.textMuted }}>{positions}</span>
        </div>
      </div>

      <div style={{
        padding: '5px 8px', borderRadius: RADIUS.sm,
        background: 'rgba(240,180,41,0.04)', border: `1px solid rgba(240,180,41,0.12)`,
        fontSize: 10, color: C.textVeryFaint, lineHeight: 1.5,
      }}>
        {safetyNote}
      </div>
    </div>
  )
}

export function PnlAttribution({ pnl_a, pnl_b, capital_b }: Props) {
  return (
    <div style={{
      background: C.bgCard, border: `1px solid ${C.border}`,
      borderRadius: RADIUS.xl, padding: '14px 16px',
    }}>
      <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textSub, fontWeight: 600, marginBottom: 12 }}>
        P&L Attribution — Strategy A vs Strategy B
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
        <Column
          label="Strategy A"
          type="Paper"
          badge="PAPER ONLY"
          badgeColor="#f0b429"
          badgeBg="rgba(240,180,41,0.08)"
          pnl={pnl_a}
          capital={0}
          method="Residual orthogonalization"
          positions="Long-short pairs"
          safetyNote="Strategy A P&L is simulated — no real trades were placed. These numbers represent what the model would have earned on paper."
        />
        <Column
          label="Strategy B"
          type="Live"
          badge="LIVE — CNC DELIVERY"
          badgeColor="#34d27b"
          badgeBg="rgba(52,210,123,0.08)"
          pnl={pnl_b}
          capital={capital_b}
          method="Elastic-Net dividend scoring"
          positions="Top-15 holdings"
          safetyNote="Strategy B deploys real capital. CNC delivery orders only — no margin, no derivatives. Capital is at risk."
        />
      </div>
    </div>
  )
}
