import { useState } from 'react'
import { C, FONT, RADIUS } from '../theme'

interface Props {
  term: string
  definition: string
  benchmark: string
}

export function MetricTooltip({ term, definition, benchmark }: Props) {
  const [show, setShow] = useState(false)

  return (
    <span
      style={{ position: 'relative', display: 'inline-flex', alignItems: 'center', marginLeft: 4 }}
      onMouseEnter={() => setShow(true)}
      onMouseLeave={() => setShow(false)}
    >
      <span style={{ cursor: 'help', color: C.textVeryFaint, fontSize: 10, userSelect: 'none', lineHeight: 1 }}>ⓘ</span>
      {show && (
        <span style={{
          position: 'absolute', zIndex: 200, bottom: 'calc(100% + 6px)', left: '50%', transform: 'translateX(-50%)',
          padding: '9px 11px', borderRadius: RADIUS.md,
          background: C.bgHeader, border: `1px solid ${C.border}`,
          boxShadow: '0 8px 32px rgba(0,0,0,0.55)',
          minWidth: 220, maxWidth: 300, pointerEvents: 'none',
          fontFamily: FONT.sans, textAlign: 'left', whiteSpace: 'normal',
        }}>
          <span style={{ display: 'block', fontWeight: 700, fontSize: 11, color: C.textHigh, marginBottom: 5 }}>{term}</span>
          <span style={{ display: 'block', fontSize: 11, color: C.textSub, lineHeight: 1.5, marginBottom: 6 }}>{definition}</span>
          <span style={{ display: 'block', fontSize: 10, color: C.gold, fontFamily: FONT.mono }}>Benchmark: {benchmark}</span>
        </span>
      )}
    </span>
  )
}
