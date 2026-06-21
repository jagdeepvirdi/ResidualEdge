import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'

interface JobStatus {
  id: string
  name: string
  next_run: string | null
  last_run: string
  trigger: string
}

interface SchedulerStatus {
  status: 'running' | 'stopped' | 'error'
  message?: string
  jobs: JobStatus[]
  logs: string[]
}

export function SchedulerStatusCard() {
  const [data, setData] = useState<SchedulerStatus | null>(null)
  const [loading, setLoading] = useState(false)
  const [expanded, setExpanded] = useState(false)

  async function fetchStatus() {
    setLoading(true)
    try {
      const response = await fetch('http://localhost:8765/api/scheduler/status')
      if (response.ok) {
        const json = await response.json()
        setData(json)
      }
    } catch (err) {
      console.error('Failed to fetch scheduler status', err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchStatus()
    const interval = setInterval(fetchStatus, 15000)
    return () => clearInterval(interval)
  }, [])

  const statusColor = data?.status === 'running' ? C.green : (data?.status === 'stopped' ? C.yellow : C.red)

  return (
    <div style={{
      background: C.bgCard,
      border: `1px solid ${C.border}`,
      borderRadius: RADIUS.lg,
      padding: 16,
      display: 'flex',
      flexDirection: 'column',
      gap: 12
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 11, fontWeight: 700, color: C.textSub, textTransform: 'uppercase', letterSpacing: '0.07em' }}>
            Background Task Scheduler
          </span>
          <span style={{
            display: 'inline-flex', alignItems: 'center', gap: 4,
            fontSize: 9, fontWeight: 700, padding: '2px 6px', borderRadius: 4,
            background: 'rgba(255,255,255,0.04)', border: `1px solid ${C.border}`,
            color: statusColor, textTransform: 'uppercase'
          }}>
            <span style={{ width: 5, height: 5, borderRadius: '50%', background: statusColor }} />
            {data?.status || 'connecting'}
          </span>
        </div>
        <button
          onClick={fetchStatus}
          disabled={loading}
          style={{
            background: 'transparent', border: 'none', cursor: 'pointer',
            color: C.textVeryFaint, fontSize: 11, fontFamily: FONT.mono
          }}
        >
          {loading ? 'loading...' : '⟳ refresh'}
        </button>
      </div>

      {data?.jobs && data.jobs.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, background: C.bgInset, borderRadius: RADIUS.md, padding: 10, border: `1px solid rgba(255,255,255,0.03)` }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr 1fr', gap: 8, fontSize: 8.5, textTransform: 'uppercase', letterSpacing: '0.05em', color: C.textVeryFaint, fontWeight: 600, paddingBottom: 4, borderBottom: `1px solid rgba(255,255,255,0.04)` }}>
            <span>Job Name</span><span>Last Run</span><span>Next Scheduled</span>
          </div>
          {data.jobs.map((job) => (
            <div key={job.id} style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr 1fr', gap: 8, fontSize: 10.5, fontFamily: FONT.mono, color: C.textMuted, padding: '4px 0', borderTop: `1px solid rgba(255,255,255,0.02)`, alignItems: 'center' }}>
              <span style={{ color: C.textHigh, fontWeight: 500 }}>{job.name}</span>
              <span style={{ color: job.last_run.includes('FAILED') ? C.red : (job.last_run.includes('Never') ? C.textVeryFaint : C.green) }}>
                {job.last_run.replace('SUCCESS at ', '').replace('FAILED at ', 'FAIL: ')}
              </span>
              <span style={{ color: C.textSub }}>{job.next_run || '—'}</span>
            </div>
          ))}
        </div>
      )}

      {/* Logs section */}
      <div>
        <button
          onClick={() => setExpanded(!expanded)}
          style={{
            width: '100%', background: C.bgInset, border: `1px solid ${C.border}`,
            borderRadius: RADIUS.sm, padding: '6px 12px', cursor: 'pointer',
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            color: C.textSub, fontSize: 11, fontFamily: FONT.sans
          }}
        >
          <span>Scheduler Log Activity</span>
          <span style={{ fontFamily: FONT.mono, fontSize: 10 }}>{expanded ? '▾ hide' : '▸ show logs'}</span>
        </button>

        {expanded && (
          <div style={{
            marginTop: 8, background: '#050d1a', border: `1px solid rgba(255,255,255,0.05)`,
            borderRadius: RADIUS.sm, padding: 10, maxHeight: 150, overflowY: 'auto'
          }}>
            {data?.logs && data.logs.length > 0 ? (
              <pre style={{
                margin: 0, padding: 0,
                fontFamily: FONT.mono, fontSize: 9.5, color: C.textLog,
                whiteSpace: 'pre-wrap', wordBreak: 'break-all', lineHeight: 1.4
              }}>
                {data.logs.join('\n')}
              </pre>
            ) : (
              <div style={{ color: C.textVeryFaint, fontSize: 10, fontStyle: 'italic', textAlign: 'center', padding: '10px 0' }}>
                No recent scheduler logs found.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
