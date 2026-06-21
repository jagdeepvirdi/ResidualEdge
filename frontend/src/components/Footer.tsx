import { useState } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { DisclaimerModal } from './DisclaimerModal'

interface Props {
  clock: string
  uptimeSec: number
}

export function Footer({ clock, uptimeSec }: Props) {
  const h = Math.floor(uptimeSec / 3600)
  const m = Math.floor(uptimeSec / 60) % 60
  const uptimeStr = `${h}h ${String(m).padStart(2, '0')}m`
  const [disclaimerOpen, setDisclaimerOpen] = useState(false)

  return (
    <>
      {/* Persistent non-dismissible disclaimer bar */}
      <div style={{
        padding: '7px 18px',
        background: 'rgba(240,180,41,0.05)',
        border: `1px solid rgba(240,180,41,0.15)`,
        borderRadius: RADIUS.xl,
        fontFamily: FONT.sans,
        fontSize: 11,
        color: '#c9a84c',
        display: 'flex',
        alignItems: 'center',
        gap: 8,
      }}>
        <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#f0b429', display: 'inline-block', flexShrink: 0 }} />
        <span>
          For personal research and educational use only. Not financial advice.{' '}
          <button
            onClick={() => setDisclaimerOpen(true)}
            style={{
              background: 'none', border: 'none', cursor: 'pointer',
              color: C.gold, fontSize: 11, fontFamily: FONT.sans,
              textDecoration: 'underline', padding: 0,
            }}
          >
            See full disclaimer
          </button>
        </span>
      </div>

      {/* System info footer */}
      <footer style={{
        display: 'flex', alignItems: 'center', gap: 22, flexWrap: 'wrap',
        padding: '14px 18px',
        background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`,
        borderRadius: RADIUS.xl, fontFamily: FONT.mono, fontSize: 11, color: C.textVeryFaint,
      }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: C.gold, display: 'inline-block' }} />
          <span style={{ color: C.textSub }}>residual-edge</span> v2.4.1 · build a3f9c1
        </span>
        <span>access_token renewed: <span style={{ color: '#34d27b' }}>06:00:04 IST</span></span>
        <span>last cron sync: <span style={{ color: C.textMuted }}>09:00:11 IST</span></span>
        <span style={{ marginLeft: 'auto' }}>uptime <span style={{ color: C.textMuted }}>{uptimeStr}</span></span>
        <span>clock <span style={{ color: C.textMuted }}>{clock} IST</span></span>
      </footer>

      <DisclaimerModal open={disclaimerOpen} onClose={() => setDisclaimerOpen(false)} />
    </>
  )
}
