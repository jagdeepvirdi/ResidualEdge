import { useEffect, useRef } from 'react'
import { C, FONT } from '../theme'
import { PanelHeader } from './PanelHeader'
import type { LogEntry } from '../types'

const LVL_MAP: Record<string, { lvlColor: string; msgColor: string }> = {
  INFO:  { lvlColor: '#7d93b2', msgColor: C.textMuted },
  WARN:  { lvlColor: C.gold,   msgColor: '#e0c47e' },
  ERROR: { lvlColor: '#ff6b6b', msgColor: '#ffa3a3' },
}

interface Props {
  logs: LogEntry[]
}

export function LiveLogStream({ logs }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = containerRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [logs])

  const streamingBadge = (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 10, color: '#34d27b', fontFamily: FONT.mono, textTransform: 'uppercase', letterSpacing: '0.08em' }}>
      <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#34d27b', animation: 'blink 1s infinite', display: 'inline-block' }} />
      streaming
    </span>
  )

  return (
    <section style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden' }}>
      <PanelHeader title="Live Log Stream" sub="stdout · tail -f" right={streamingBadge} />
      <div
        ref={containerRef}
        style={{ background: C.bgInset, maxHeight: 262, overflowY: 'auto', padding: '12px 16px', fontFamily: FONT.mono, fontSize: 12, lineHeight: 1.85 }}
      >
        {logs.map((g) => {
          const lc = LVL_MAP[g.level] ?? LVL_MAP['INFO']
          return (
            <div key={g.id} style={{ display: 'flex', gap: 10, alignItems: 'baseline' }}>
              <span style={{ color: C.textLog, flexShrink: 0 }}>{g.t}</span>
              <span style={{ color: lc.lvlColor, flexShrink: 0, width: 46, fontWeight: 600 }}>{g.level}</span>
              <span style={{ color: lc.msgColor }}>{g.msg}</span>
            </div>
          )
        })}
      </div>
    </section>
  )
}
