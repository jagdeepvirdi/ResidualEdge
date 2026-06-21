import { C, FONT, RADIUS } from '../theme'
import type { WsStatus } from '../hooks/useSSE'

type SystemStatus = 'Live' | 'Paper' | 'Halted'

const STATUS_CFG: Record<SystemStatus, { c: string; bg: string; ring: string }> = {
  Live:   { c: '#34d27b', bg: 'rgba(52,210,123,0.12)',  ring: 'rgba(52,210,123,0.35)' },
  Paper:  { c: '#f0b429', bg: 'rgba(240,180,41,0.12)', ring: 'rgba(240,180,41,0.35)' },
  Halted: { c: '#ff6b6b', bg: 'rgba(255,107,107,0.14)', ring: 'rgba(255,107,107,0.4)' },
}

export const NAV_TABS = ['Overview', 'Strategy A', 'Strategy B', 'Strategy C', 'Strategy D', 'Strategy E', 'Backtests', 'Risk', 'Research', 'Logs', 'About'] as const
export type NavTab = typeof NAV_TABS[number]

interface TopNavProps {
  wsStatus: WsStatus
  systemStatus: SystemStatus
  activeTab: NavTab
  onTabChange: (tab: NavTab) => void
  onToggleStatus: () => void
}

export function TopNav({ wsStatus, systemStatus, activeTab, onTabChange, onToggleStatus }: TopNavProps) {
  const sm = STATUS_CFG[systemStatus]

  const wsConnected = wsStatus === 'connected'
  const wsColor = wsConnected ? '#34d27b' : '#5d7393'
  const wsLabel = wsConnected ? 'connected' : wsStatus

  return (
    <header style={{
      position: 'sticky', top: 0, zIndex: 50,
      background: 'rgba(11,31,58,0.82)',
      backdropFilter: 'blur(16px)',
      WebkitBackdropFilter: 'blur(16px)',
      borderTop: `2px solid ${C.gold}`,
      borderBottom: `1px solid rgba(255,255,255,0.08)`,
    }}>
      <div style={{
        maxWidth: 1500, margin: '0 auto', padding: '0 26px',
        height: 62, display: 'flex', alignItems: 'center', gap: 26,
      }}>
        {/* Logo */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div style={{
            width: 34, height: 34, borderRadius: 9,
            background: `linear-gradient(180deg,${C.goldLight},${C.goldDark})`,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            boxShadow: '0 3px 14px rgba(240,180,41,0.4)',
          }}>
            <span style={{ fontWeight: 800, color: C.bgInset, fontSize: 18, letterSpacing: '-0.05em' }}>R</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.05 }}>
            <span style={{ fontWeight: 700, color: '#fff', fontSize: 15, letterSpacing: '-0.025em' }}>Residual Edge</span>
            <span style={{ fontSize: 9.5, color: C.textFaint, letterSpacing: '0.18em', textTransform: 'uppercase', fontWeight: 600 }}>
              Quant Ops Console
            </span>
          </div>
        </div>

        {/* Nav tabs */}
        <nav style={{ display: 'flex', gap: 2, marginLeft: 8 }}>
          {NAV_TABS.map((tab) => {
            const active = tab === activeTab
            return (
              <button
                key={tab}
                onClick={() => onTabChange(tab)}
                style={{
                  fontSize: 13, fontWeight: active ? 600 : 500,
                  color: active ? '#fff' : C.textSub,
                  padding: '7px 13px', borderRadius: RADIUS.sm,
                  background: active ? 'rgba(240,180,41,0.12)' : 'transparent',
                  boxShadow: active ? `inset 0 0 0 1px ${C.borderGoldFaint}` : 'none',
                  border: 'none', cursor: 'pointer', fontFamily: FONT.sans,
                  transition: 'color 0.15s, background 0.15s',
                }}
              >
                {tab}
              </button>
            )
          })}
        </nav>

        {/* Right: WS badge + status toggle */}
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 12 }}>
          {/* Kite WS badge */}
          <div style={{
            display: 'flex', alignItems: 'center', gap: 7,
            fontFamily: FONT.mono, fontSize: 11, color: C.textDim,
            padding: '6px 11px', borderRadius: RADIUS.sm,
            background: C.bgInset, border: `1px solid rgba(255,255,255,0.06)`,
          }}>
            <span style={{
              width: 7, height: 7, borderRadius: '50%',
              background: wsColor, boxShadow: `0 0 7px ${wsColor}`,
              display: 'inline-block',
              animation: wsConnected ? 'blink 1.4s infinite' : 'none',
            }} />
            <span>Kite WS</span>
            <span style={{ color: wsColor, fontWeight: 500 }}>{wsLabel}</span>
          </div>

          {/* System status toggle */}
          <button
            onClick={onToggleStatus}
            style={{
              display: 'flex', alignItems: 'center', gap: 8,
              padding: '6px 13px', borderRadius: 999,
              background: sm.bg, border: `1px solid ${sm.ring}`,
              cursor: 'pointer', fontFamily: FONT.sans,
            }}
          >
            <span style={{
              width: 8, height: 8, borderRadius: '50%',
              background: sm.c, boxShadow: `0 0 8px ${sm.c}`,
              display: 'inline-block', animation: 'pulse 1.8s ease-in-out infinite',
            }} />
            <span style={{ fontSize: 12, fontWeight: 700, color: sm.c, letterSpacing: '0.02em' }}>
              {systemStatus}
            </span>
          </button>
        </div>
      </div>
    </header>
  )
}
