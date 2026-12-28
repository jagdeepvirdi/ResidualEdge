import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import type { PipelineEvent, PipelineStatus } from '../types'

const STATUS_CFG: Record<PipelineStatus, { color: string; label: string; bar: string }> = {
  done:    { color: '#34d27b', label: 'done',    bar: '#34d27b' },
  running: { color: C.gold,   label: 'running', bar: C.gold },
  error:   { color: '#ff6b6b', label: 'error',   bar: '#ff6b6b' },
  idle:    { color: C.textVeryFaint, label: 'idle', bar: 'transparent' },
}

function StageIcon({ status }: { status: PipelineStatus }) {
  if (status === 'running') {
    return <span style={{ width: 13, height: 13, borderRadius: '50%', border: `2px solid rgba(240,180,41,0.25)`, borderTopColor: C.gold, animation: 'spin 0.7s linear infinite', display: 'inline-block', flexShrink: 0 }} />
  }
  if (status === 'done') {
    return <span style={{ width: 14, height: 14, borderRadius: '50%', background: 'rgba(52,210,123,0.16)', color: '#34d27b', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: 9, fontWeight: 700, flexShrink: 0 }}>✓</span>
  }
  if (status === 'error') {
    return <span style={{ width: 14, height: 14, borderRadius: '50%', background: 'rgba(255,107,107,0.16)', color: '#ff6b6b', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: 9, fontWeight: 700, flexShrink: 0 }}>✕</span>
  }
  return <span style={{ width: 11, height: 11, borderRadius: '50%', border: '2px solid #2a4a78', display: 'inline-block', flexShrink: 0 }} />
}

function StageChip({ ev }: { ev: PipelineEvent }) {
  const cfg = STATUS_CFG[ev.status]
  return (
    <div style={{ position: 'relative', flex: '1 1 150px', minWidth: 150, background: C.bgInset, border: `1px solid rgba(255,255,255,0.08)`, borderRadius: RADIUS.lg, padding: '14px 14px 12px', overflow: 'hidden' }}>
      <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: 2, background: cfg.bar }} />
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
        <StageIcon status={ev.status} />
        <span style={{ fontSize: 9, letterSpacing: '0.13em', textTransform: 'uppercase', color: cfg.color, fontWeight: 700 }}>{cfg.label}</span>
      </div>
      <div style={{ fontSize: 12.5, fontWeight: 600, color: C.textHigh, letterSpacing: '-0.01em', lineHeight: 1.25, minHeight: 31 }}>{ev.stage}</div>
      <div style={{ marginTop: 10, display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', fontFamily: FONT.mono }}>
        <span style={{ fontSize: 10.5, color: C.textSub, fontVariantNumeric: 'tabular-nums' }}>
          {ev.rows_processed > 0 ? ev.rows_processed.toLocaleString('en-IN') + ' rows' : '—'}
        </span>
        <span style={{ fontSize: 9.5, color: C.textVeryFaint }}>{ev.timestamp}</span>
      </div>
    </div>
  )
}

interface Props {
  stages: PipelineEvent[]
}

export function PipelineMonitor({ stages }: Props) {
  const doneCount = stages.filter((s) => s.status === 'done').length
  const pct = stages.length ? Math.round(doneCount / stages.length * 100) + '%' : null

  const right = (
    <span style={{ fontSize: 11, color: C.textSub, fontFamily: FONT.mono }}>
      {pct == null ? 'no pipeline run since this page opened' : `${pct} complete`}
    </span>
  )

  return (
    <section style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden' }}>
      <PanelHeader title="Data Pipeline Monitor" sub="cron · 09:00 IST daily" right={right} />
      <div style={{ padding: 16, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        {stages.map((ev) => <StageChip key={ev.stage} ev={ev} />)}
      </div>
    </section>
  )
}
