import type React from 'react'
import { C, FONT } from '../theme'

interface PanelHeaderProps {
  title: string
  sub?: string
  right?: React.ReactNode
  live?: boolean
}

export function PanelHeader({ title, sub, right, live }: PanelHeaderProps) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 12,
      padding: '11px 16px',
      background: C.bgHeader,
      borderBottom: `1px solid ${C.border}`,
    }}>
      <div style={{ display: 'flex', gap: 7 }}>
        <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#1a3a66', display: 'inline-block' }} />
        <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#1a3a66', display: 'inline-block' }} />
        <span style={{ width: 10, height: 10, borderRadius: '50%', background: C.gold, boxShadow: `0 0 7px rgba(240,180,41,0.6)`, display: 'inline-block' }} />
      </div>
      <span style={{ fontSize: 12.5, color: C.textHigh, fontWeight: 600, letterSpacing: '-0.01em' }}>{title}</span>
      {sub && (
        <span style={{ fontSize: 11, color: C.textVeryFaint, fontFamily: FONT.mono }}>{sub}</span>
      )}
      {live && (
        <span style={{
          marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 6,
          fontSize: 10, color: C.gold, fontFamily: FONT.mono, textTransform: 'uppercase', letterSpacing: '0.08em',
        }}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: C.gold, animation: 'pulse 1.4s infinite', display: 'inline-block' }} />
          live
        </span>
      )}
      {right && <span style={{ marginLeft: live ? 0 : 'auto' }}>{right}</span>}
    </div>
  )
}
