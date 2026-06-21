import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'

type BadgeVariant = 'paper' | 'live' | 'research' | 'readonly'

const BADGE_CFG: Record<BadgeVariant, { color: string; bg: string; border: string }> = {
  paper:    { color: '#f0b429', bg: 'rgba(240,180,41,0.08)',  border: 'rgba(240,180,41,0.3)' },
  live:     { color: '#34d27b', bg: 'rgba(52,210,123,0.08)',  border: 'rgba(52,210,123,0.3)' },
  research: { color: '#f0b429', bg: 'rgba(240,180,41,0.06)',  border: 'rgba(240,180,41,0.22)' },
  readonly: { color: '#60a5fa', bg: 'rgba(96,165,250,0.08)',  border: 'rgba(96,165,250,0.3)' },
}

interface Props {
  storageKey: string
  variant: BadgeVariant
  badge: string
  description: string
  stats?: string
  disclaimer?: string
}

export function ContextStrip({ storageKey, variant, badge, description, stats, disclaimer }: Props) {
  const lsKey = `ctx:${storageKey}`

  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try { return localStorage.getItem(lsKey) === '1' } catch { return false }
  })

  useEffect(() => {
    try { localStorage.setItem(lsKey, collapsed ? '1' : '0') } catch { /* ignore */ }
  }, [collapsed, lsKey])

  const cfg = BADGE_CFG[variant]

  return (
    <div style={{
      borderBottom: `1px solid ${C.border}`,
      background: 'rgba(7,22,48,0.5)',
      fontSize: 11,
      fontFamily: FONT.sans,
    }}>
      {/* Always-visible collapsed bar */}
      <div style={{
        display: 'flex', alignItems: 'center', gap: 10,
        padding: collapsed ? '6px 14px' : '8px 14px 4px',
      }}>
        <span style={{
          display: 'inline-flex', alignItems: 'center', gap: 5,
          padding: '2px 8px', borderRadius: 999,
          background: cfg.bg, border: `1px solid ${cfg.border}`,
          fontSize: 9.5, fontWeight: 700, color: cfg.color,
          letterSpacing: '0.07em', textTransform: 'uppercase', whiteSpace: 'nowrap', flexShrink: 0,
        }}>
          {variant === 'live' && (
            <span style={{
              width: 5, height: 5, borderRadius: '50%', background: cfg.color,
              display: 'inline-block', animation: 'pulse 1.4s infinite',
            }} />
          )}
          {badge}
        </span>

        {collapsed && stats && (
          <span style={{ color: C.textVeryFaint, fontFamily: FONT.mono, fontSize: 10, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', flex: 1 }}>
            {stats}
          </span>
        )}

        <button
          onClick={() => setCollapsed((p) => !p)}
          style={{
            marginLeft: 'auto', background: 'transparent', border: 'none', cursor: 'pointer',
            color: C.textVeryFaint, fontSize: 10, fontFamily: FONT.mono, padding: '2px 6px',
            borderRadius: RADIUS.sm, flexShrink: 0,
          }}
          title={collapsed ? 'Expand context' : 'Collapse context'}
        >
          {collapsed ? '▸ show' : '▾ hide'}
        </button>
      </div>

      {/* Expanded content */}
      {!collapsed && (
        <div style={{ padding: '0 14px 10px', display: 'flex', flexDirection: 'column', gap: 6 }}>
          <p style={{ margin: 0, color: C.textSub, lineHeight: 1.55, fontSize: 11 }}>{description}</p>
          {stats && (
            <span style={{ fontFamily: FONT.mono, fontSize: 10, color: C.textVeryFaint }}>
              {stats}
            </span>
          )}
          {disclaimer && (
            <div style={{
              marginTop: 4, padding: '5px 10px', borderRadius: RADIUS.sm,
              background: 'rgba(240,180,41,0.06)', border: `1px solid rgba(240,180,41,0.15)`,
              fontSize: 10.5, color: '#c9a84c', fontStyle: 'italic',
            }}>
              {disclaimer}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
