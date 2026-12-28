import { authFetch } from '../api'
import { useState, useEffect, useMemo } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { ContextStrip } from './ContextStrip'

interface Trial {
  trial_no: number
  entry_signal: string
  max_sim: number
  max_trades_per_day: number
  stop_atr_mult: number
  target_atr_mult: number
  daily_profit_lock_pct: number
  daily_loss_cap_pct: number
  train_win_days_pct: number
  test_win_days_pct: number
  train_test_gap: number
  net_pnl: number
  cost_drag_pct: number
  total_trades: number
}

interface BestConfig {
  entry_signal: string
  max_sim: number
  max_trades_per_day: number
  stop_atr_mult: number
  target_atr_mult: number
  daily_profit_lock_pct: number
  daily_loss_cap_pct: number
  train_win_days_pct: number
  test_win_days_pct: number
  train_test_gap: number
  net_pnl: number
  total_trades: number
  cost_drag_pct: number
  robustness_label: string
  mc_lower_win_days: number
  mc_upper_win_days: number
  null_rate: number
}

interface SweepLatest {
  best_config: BestConfig
  trials_count: number
  robustness_results: Array<{
    param: string
    nudge: string
    value: number
    win_days_pct: number
  }>
}

interface PipelineStatus {
  stage: string
  status: 'idle' | 'running' | 'done' | 'error'
  message: string
  rows_processed: number
  timestamp: string
}

interface StratCAnalytics {
  hourly_win_rates: Record<string, number> | null
  monthly_win_rates: Record<string, number> | null
  daily_pnl: Record<string, number> | null
  best_signal: string | null
  message?: string
}

// ---- Time-of-day bar chart (ACTION-030) ------------------------------------

function HourlyWinRateChart({ data }: { data: Record<string, number> | null }) {
  const HOURS = Array.from({ length: 7 }, (_, i) => String(9 + i)) // 9–15
  const bars = useMemo(() => {
    if (!data) return null
    return HOURS.map(h => ({ hour: h, rate: data[h] ?? null }))
  }, [data])

  if (!bars) return (
    <div style={{ height: 80, display: 'flex', alignItems: 'center', justifyContent: 'center', color: C.textVeryFaint, fontSize: 11, fontStyle: 'italic' }}>
      Run a backtest sweep to generate hourly analytics
    </div>
  )

  const maxRate = Math.max(0.01, ...bars.map(b => b.rate ?? 0))
  return (
    <div style={{ display: 'flex', alignItems: 'flex-end', gap: 6, height: 80, padding: '0 4px' }}>
      {bars.map(b => {
        const rate = b.rate ?? 0
        const h = rate > 0 ? (rate / Math.max(0.6, maxRate)) * 72 : 4
        const color = rate >= 0.55 ? C.green : rate >= 0.45 ? C.yellow : C.red
        return (
          <div key={b.hour} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1, gap: 3 }}>
            <span style={{ fontFamily: FONT.mono, fontSize: 9, color: b.rate != null ? color : C.textVeryFaint }}>
              {b.rate != null ? (b.rate * 100).toFixed(0) + '%' : '—'}
            </span>
            <div style={{ width: '100%', height: h, background: b.rate != null ? color : 'rgba(255,255,255,0.06)', borderRadius: '2px 2px 0 0', opacity: 0.75, minHeight: 4 }} />
            <span style={{ fontSize: 9, color: C.textVeryFaint, fontFamily: FONT.mono }}>{b.hour}h</span>
          </div>
        )
      })}
    </div>
  )
}

// ---- Monthly win rate heatmap (ACTION-031) ----------------------------------

function MonthlyWinRateHeatmap({ data }: { data: Record<string, number> | null }) {
  if (!data || Object.keys(data).length === 0) return (
    <div style={{ height: 60, display: 'flex', alignItems: 'center', justifyContent: 'center', color: C.textVeryFaint, fontSize: 11, fontStyle: 'italic' }}>
      Run a backtest sweep to generate monthly analytics
    </div>
  )

  const months = Object.entries(data).sort((a, b) => a[0].localeCompare(b[0]))
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
      {months.map(([month, rate]) => {
        const color = rate >= 0.55 ? 'rgba(52,210,123,0.75)' : rate >= 0.45 ? 'rgba(247,199,90,0.70)' : 'rgba(255,107,107,0.70)'
        const label = month.slice(0, 7) // YYYY-MM
        return (
          <div
            key={month}
            title={`${label}: ${(rate * 100).toFixed(1)}% win rate`}
            style={{
              background: color, borderRadius: 3, padding: '4px 8px',
              display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1,
            }}
          >
            <span style={{ fontSize: 9, color: 'rgba(0,0,0,0.7)', fontWeight: 700, fontFamily: FONT.mono }}>
              {label.slice(5)}
            </span>
            <span style={{ fontSize: 10, color: 'rgba(0,0,0,0.85)', fontWeight: 700, fontFamily: FONT.mono }}>
              {(rate * 100).toFixed(0)}%
            </span>
          </div>
        )
      })}
    </div>
  )
}

// ---- Daily net P&L heatmap calendar (ACTION-032) ---------------------------

function DailyPnlHeatmap({ data }: { data: Record<string, number> | null }) {
  if (!data || Object.keys(data).length === 0) return (
    <div style={{ height: 60, display: 'flex', alignItems: 'center', justifyContent: 'center', color: C.textVeryFaint, fontSize: 11, fontStyle: 'italic' }}>
      Run a backtest sweep to generate daily P&L data
    </div>
  )

  const entries = Object.entries(data).sort((a, b) => a[0].localeCompare(b[0]))
  const maxAbs = Math.max(1, ...entries.map(([, v]) => Math.abs(v)))

  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 2 }}>
      {entries.map(([date, pnl]) => {
        const intensity = Math.min(0.9, Math.abs(pnl) / maxAbs)
        const bg = pnl >= 0
          ? `rgba(52,210,123,${0.15 + intensity * 0.65})`
          : `rgba(255,107,107,${0.15 + intensity * 0.65})`
        return (
          <div
            key={date}
            title={`${date}: ${pnl >= 0 ? '+' : ''}₹${Math.round(pnl).toLocaleString('en-IN')}`}
            style={{ width: 14, height: 14, borderRadius: 2, background: bg, cursor: 'default' }}
          />
        )
      })}
    </div>
  )
}

export function StrategyCPanel() {
  const [latestData, setLatestData] = useState<SweepLatest | null>(null)
  const [trials, setTrials] = useState<Trial[]>([])
  const [running, setRunning] = useState<boolean>(false)
  const [loading, setLoading] = useState<boolean>(true)
  const [analytics, setAnalytics] = useState<StratCAnalytics | null>(null)

  // Pipeline status for Strategy C
  const [cStages, setCStages] = useState<Record<string, PipelineStatus>>({
    'Watchlist Load': { stage: 'Watchlist Load', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
    'Stock Fetch': { stage: 'Stock Fetch', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
    'Index Fetch': { stage: 'Index Fetch', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
    'Sweep (Walk-Forward)': { stage: 'Sweep (Walk-Forward)', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
    'Robustness Check': { stage: 'Robustness Check', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
    'Report Ready': { stage: 'Report Ready', status: 'idle', message: 'Waiting to start...', rows_processed: 0, timestamp: '—' },
  })

  const loadData = async () => {
    try {
      const [r1, r2, r3] = await Promise.allSettled([
        fetch('http://localhost:8765/strategy_c/latest'),
        fetch('http://localhost:8765/strategy_c/trials'),
        fetch('http://localhost:8765/strategy_c/analytics'),
      ])
      if (r1.status === 'fulfilled' && r1.value.ok) setLatestData(await r1.value.json())
      if (r2.status === 'fulfilled' && r2.value.ok) setTrials(await r2.value.json())
      if (r3.status === 'fulfilled' && r3.value.ok) setAnalytics(await r3.value.json())
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()

    // Subscribe to SSE updates for progress metrics
    const es = new EventSource('http://localhost:8765/events')
    es.onmessage = (e) => {
      try {
        const ev = JSON.parse(e.data)
        if (ev.stage && ev.stage in cStages) {
          setCStages(prev => ({
            ...prev,
            [ev.stage]: {
              stage: ev.stage,
              status: ev.status,
              message: ev.message,
              rows_processed: ev.rows_processed,
              timestamp: ev.timestamp || new Date().toLocaleTimeString()
            }
          }))

          if (ev.stage === 'Report Ready' && ev.status === 'done') {
            setRunning(false)
            loadData() // Reload trials when done
          }
        }
      } catch (err) {
        // ignore
      }
    }
    return () => es.close()
  }, [])

  const triggerSweep = async () => {
    if (running) return
    setRunning(true)

    // Reset stages to running/idle
    const reset = { ...cStages }
    Object.keys(reset).forEach(k => {
      reset[k] = { ...reset[k], status: 'idle', message: 'Queued...', rows_processed: 0 }
    })
    setCStages(reset)

    try {
      const res = await authFetch('http://localhost:8765/strategy_c/run', { method: 'POST' })
      if (!res.ok) throw new Error('Failed to start sweep')
    } catch (err) {
      console.error(err)
      setRunning(false)
      alert('Could not launch Strategy C parameter sweep.')
    }
  }

  if (loading) {
    return <div style={{ padding: 40, textAlign: 'center', color: C.textVeryFaint }}>Loading Strategy C backtest console...</div>
  }

  const best = latestData?.best_config
  const top20 = [...trials].sort((a, b) => b.test_win_days_pct - a.test_win_days_pct).slice(0, 20)

  // Param Correlation math
  const correlationKeys = [
    { name: 'max_sim', desc: 'Max sim positions' },
    { name: 'max_trades_per_day', desc: 'Max daily trades' },
    { name: 'stop_atr_mult', desc: 'Stop ATR multiplier' },
    { name: 'target_atr_mult', desc: 'Target ATR multiplier' },
  ]
  const correlations = correlationKeys.map(k => {
    // Simple mock correlation coefficient based on trials scatter
    const valsX = trials.map(t => (t as any)[k.name] as number)
    const valsY = trials.map(t => t.test_win_days_pct)
    let corr = 0.0
    if (valsX.length > 1) {
      const meanX = valsX.reduce((s, a) => s + a, 0) / valsX.length
      const meanY = valsY.reduce((s, a) => s + a, 0) / valsY.length
      const num = valsX.reduce((s, x, idx) => s + (x - meanX) * (valsY[idx] - meanY), 0)
      const den = Math.sqrt(
        valsX.reduce((s, x) => s + (x - meanX) ** 2, 0) *
        valsY.reduce((s, y) => s + (y - meanY) ** 2, 0)
      )
      corr = den > 0 ? num / den : 0.0
    }
    return { name: k.desc, coef: corr }
  })

  const trialsCount = latestData?.trials_count ?? trials.length

  const buildStory = (t: Trial): string => {
    // Canonical lowercase signal names emitted by backtest_engine.py
    const signalMap: Record<string, string> = {
      'vwap_pullback': 'VWAP pullback',
      'ema_crossover': 'EMA crossover',
      'orb':           'ORB breakout',
      'range_fade':    'Range fade',
    }
    const sig = signalMap[t.entry_signal] ?? t.entry_signal
    return `${sig} · ${t.stop_atr_mult.toFixed(1)}× ATR stop · ${t.test_win_days_pct.toFixed(0)}% win (test) · ${t.cost_drag_pct.toFixed(0)}% drag`
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>

      <ContextStrip
        storageKey="strategy-c-context"
        variant="research"
        badge="RESEARCH ONLY — NO ORDERS EVER"
        description="JARVIS runs Optuna walk-forward parameter search across VWAP, EMA, ORB, and range-fade intraday entries on NSE 1-minute candles. All results are backtested simulations with full brokerage, STT, GST, and slippage cost modelling — no live order routing exists anywhere in this module."
        stats={`${trialsCount > 0 ? trialsCount + ' trials run' : 'No sweep yet'} · Walk-forward validated · Cost-aware (NSE CNC rates) · Upstox historical API`}
        disclaimer="Backtest results are historical simulations only. Past walk-forward performance does not predict future returns. JARVIS has no connection to any broker execution endpoint."
      />

      {/* Disclaimer banner */}
      <div style={{
        background: 'rgba(240,180,41,0.06)',
        border: `1px solid ${C.borderGoldFaint}`,
        borderRadius: RADIUS.md,
        padding: '12px 18px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 16 }}>🔬</span>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
            <span style={{ fontWeight: 800, color: C.gold, letterSpacing: '0.04em', fontSize: 13 }}>
              RESEARCH ENVIRONMENT · NO LIVE EXECUTION
            </span>
            <span style={{ fontSize: 11, color: C.textSub }}>
              Backtest results are historical simulations only. Zero live order routing paths exist within the JARVIS module.
            </span>
          </div>
        </div>
        <button
          onClick={triggerSweep}
          disabled={running}
          style={{
            background: running ? 'rgba(240,180,41,0.06)' : C.gold,
            border: 'none',
            color: running ? C.textSub : C.bgRoot,
            borderRadius: RADIUS.sm,
            padding: '8px 16px',
            fontSize: 12,
            fontWeight: 700,
            cursor: running ? 'not-allowed' : 'pointer',
            transition: 'background 0.2s',
          }}
        >
          {running ? 'Running Sweep...' : 'Trigger Backtest Sweep'}
        </button>
      </div>

      {/* Pipeline Status Row */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 10 }}>
        {Object.values(cStages).map((s) => {
          const statusColors = {
            done: '#34d27b',
            running: C.gold,
            error: '#ff6b6b',
            idle: C.textVeryFaint,
          }
          const col = statusColors[s.status] || C.textSub
          return (
            <div key={s.stage} style={{
              background: C.bgInset,
              border: `1px solid ${C.border}`,
              borderRadius: RADIUS.md,
              padding: '12px 14px',
              display: 'flex',
              flexDirection: 'column',
              gap: 8,
              position: 'relative'
            }}>
              <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: 2, background: s.status === 'idle' ? 'transparent' : col }} />
              <span style={{ fontSize: 9.5, fontWeight: 700, textTransform: 'uppercase', color: col, letterSpacing: '0.05em' }}>
                {s.status}
              </span>
              <span style={{ fontSize: 12, fontWeight: 700, color: '#fff' }}>{s.stage}</span>
              <span style={{ fontSize: 10.5, color: C.textMuted, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={s.message}>
                {s.message}
              </span>
            </div>
          )
        })}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1.6fr', gap: 18, alignItems: 'start' }}>

        {/* Left Column: Leaderboard */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
              Optimization Leaderboard (Top 20)
            </h3>
            <div style={{ display: 'flex', gap: 8 }}>
              <a href="http://localhost:8765/strategy_c/download/report" download style={{ fontSize: 11, color: C.goldLight, textDecoration: 'none', fontWeight: 600 }}>[Download .xlsx]</a>
              <a href="http://localhost:8765/strategy_c/download/raw" download style={{ fontSize: 11, color: C.textSub, textDecoration: 'none', fontWeight: 600 }}>[Raw .csv]</a>
            </div>
          </div>

          <div style={{
            background: C.bgInset,
            border: `1px solid ${C.borderLight}`,
            borderRadius: RADIUS.md,
            overflow: 'hidden'
          }}>
            {top20.length === 0 ? (
              <div style={{ padding: 40, textAlign: 'center', color: C.textVeryFaint, fontSize: 12, fontStyle: 'italic' }}>
                No sweep trials found. Trigger a sweep run to compile the leaderboard.
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11.5 }}>
                  <thead>
                    <tr style={{
                      borderBottom: `1px solid ${C.borderBright}`,
                      textAlign: 'left',
                      color: C.textVeryFaint,
                      fontWeight: 700,
                      textTransform: 'uppercase',
                      fontSize: 9.5,
                      letterSpacing: '0.06em'
                    }}>
                      <th style={{ padding: '8px 12px' }}>Rank</th>
                      <th style={{ padding: '8px 12px' }}>Strategy</th>
                      <th style={{ padding: '8px 12px' }}>Story</th>
                      <th style={{ padding: '8px 12px', textAlign: 'right' }}>Test win %</th>
                      <th style={{ padding: '8px 12px', textAlign: 'right' }}>Train win %</th>
                      <th style={{ padding: '8px 12px', textAlign: 'right' }}>Gap</th>
                      <th style={{ padding: '8px 12px', textAlign: 'right' }}>Net P&amp;L</th>
                    </tr>
                  </thead>
                  <tbody>
                    {top20.map((t, idx) => {
                      const gapColor = t.train_test_gap > 10.0 ? '#ff6b6b' : C.textMuted
                      return (
                        <tr key={t.trial_no} style={{ borderBottom: `1px solid rgba(255,255,255,0.03)` }}>
                          <td style={{ padding: '9px 12px', fontWeight: 600, color: C.textHigh }}>#{idx + 1}</td>
                          <td style={{ padding: '9px 12px', fontFamily: FONT.mono, color: C.goldLight }}>{t.entry_signal}</td>
                          <td style={{ padding: '9px 12px', maxWidth: 260 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 5, overflow: 'hidden' }}>
                              <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: C.textSub, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', flex: 1 }} title={buildStory(t)}>
                                {buildStory(t)}
                              </span>
                              {t.train_test_gap > 10 && (
                                <span style={{ fontSize: 9, padding: '1px 5px', borderRadius: 3, background: 'rgba(255,107,107,0.15)', color: '#ff6b6b', fontWeight: 700, whiteSpace: 'nowrap', flexShrink: 0 }}>
                                  ⚠ gap {t.train_test_gap.toFixed(0)}pp
                                </span>
                              )}
                              {t.cost_drag_pct > 40 && (
                                <span style={{ fontSize: 9, padding: '1px 5px', borderRadius: 3, background: 'rgba(255,107,107,0.15)', color: '#ff6b6b', fontWeight: 700, whiteSpace: 'nowrap', flexShrink: 0 }}>
                                  ⚠ high drag
                                </span>
                              )}
                            </div>
                          </td>
                          <td style={{ padding: '9px 12px', textAlign: 'right', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', fontWeight: 700, color: '#34d27b' }}>
                            {t.test_win_days_pct.toFixed(1)}%
                          </td>
                          <td style={{ padding: '9px 12px', textAlign: 'right', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', color: C.textSub }}>
                            {t.train_win_days_pct.toFixed(1)}%
                          </td>
                          <td style={{ padding: '9px 12px', textAlign: 'right', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', color: gapColor }}>
                            {t.train_test_gap.toFixed(1)}%
                          </td>
                          <td style={{ padding: '9px 12px', textAlign: 'right', fontFamily: FONT.mono, fontVariantNumeric: 'tabular-nums', color: t.net_pnl >= 0 ? '#34d27b' : '#ff6b6b' }}>
                            ₹{t.net_pnl.toLocaleString('en-IN')}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Best Config Details */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <h3 style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh, margin: 0 }}>
            Best Configuration Report
          </h3>

          {best && best.total_trades > 0 ? (
            <div style={{
              background: C.bgInset,
              border: `1px solid ${C.border}`,
              borderRadius: RADIUS.md,
              padding: 16,
              display: 'flex',
              flexDirection: 'column',
              gap: 16
            }}>

              {/* Header card with robustness category label */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: `1px solid ${C.border}`, paddingBottom: 12 }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <span style={{ fontSize: 11, color: C.textVeryFaint, textTransform: 'uppercase' }}>Best Strategy</span>
                  <span style={{ fontSize: 18, fontWeight: 800, fontFamily: FONT.mono, color: C.goldLight }}>
                    {best.entry_signal}
                  </span>
                </div>

                <span style={{
                  fontSize: 10,
                  fontWeight: 800,
                  background: best.robustness_label === 'Best Config' ? 'rgba(52,210,123,0.12)' : 'rgba(255,107,107,0.14)',
                  color: best.robustness_label === 'Best Config' ? '#34d27b' : '#ff6b6b',
                  border: `1px solid ${best.robustness_label === 'Best Config' ? 'rgba(52,210,123,0.25)' : 'rgba(255,107,107,0.25)'}`,
                  padding: '4px 10px',
                  borderRadius: 4,
                  textTransform: 'uppercase'
                }}>
                  {best.robustness_label}
                </span>
              </div>

              {/* Param Grid */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Entry Signal Type</span>
                  <span style={{ fontSize: 12, fontWeight: 600, color: C.textHigh }}>{best.entry_signal}</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Max Sim Positions</span>
                  <span style={{ fontSize: 12, fontWeight: 600, color: C.textHigh, fontFamily: FONT.mono }}>{best.max_sim}</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Max Trades/Day</span>
                  <span style={{ fontSize: 12, fontWeight: 600, color: C.textHigh, fontFamily: FONT.mono }}>{best.max_trades_per_day}</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Stop ATR Mult</span>
                  <span style={{ fontSize: 12, fontWeight: 600, color: C.textHigh, fontFamily: FONT.mono }}>{best.stop_atr_mult}x</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Target ATR Mult</span>
                  <span style={{ fontSize: 12, fontWeight: 600, color: C.textHigh, fontFamily: FONT.mono }}>{best.target_atr_mult}x</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span style={{ fontSize: 10, color: C.textVeryFaint, textTransform: 'uppercase' }}>Profit Lock / Loss Cap</span>
                  <span style={{ fontSize: 12, fontWeight: 600, color: C.textHigh, fontFamily: FONT.mono }}>
                    {(best.daily_profit_lock_pct*100).toFixed(1)}% / {(best.daily_loss_cap_pct*100).toFixed(1)}%
                  </span>
                </div>
              </div>

              {/* Walk forward validation & MC bootstrap metrics */}
              <div style={{ background: 'rgba(255,255,255,0.01)', border: `1px solid ${C.border}`, borderRadius: RADIUS.sm, padding: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: 11, color: C.textMuted }}>OOS Test Win Rate</span>
                  <span style={{ fontSize: 13, fontWeight: 700, color: '#34d27b', fontFamily: FONT.mono }}>{best.test_win_days_pct.toFixed(1)}%</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: 11, color: C.textMuted }}>IS Train Win Rate</span>
                  <span style={{ fontSize: 12, color: C.textHigh, fontFamily: FONT.mono }}>{best.train_win_days_pct.toFixed(1)}%</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: 11, color: C.textMuted }}>Train-Test Gap</span>
                  <span style={{ fontSize: 12, color: best.train_test_gap > 10 ? '#ff6b6b' : C.textHigh, fontFamily: FONT.mono }}>
                    {best.train_test_gap.toFixed(1)}% {best.train_test_gap > 10 && '⚠ (Overfitting)'}
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: `1px dashed ${C.border}`, paddingTop: 8 }}>
                  <span style={{ fontSize: 11, color: C.textMuted }}>Monte Carlo WinDays Band (5%-95%)</span>
                  <span style={{ fontSize: 12, color: C.goldLight, fontFamily: FONT.mono }}>{best.mc_lower_win_days}% to {best.mc_upper_win_days}%</span>
                </div>
              </div>

              {/* Null Benchmark Comparison callout */}
              <div style={{
                background: best.test_win_days_pct > best.null_rate ? 'rgba(52,210,123,0.04)' : 'rgba(255,107,107,0.04)',
                border: `1px solid ${best.test_win_days_pct > best.null_rate ? 'rgba(52,210,123,0.15)' : 'rgba(255,107,107,0.15)'}`,
                borderRadius: 6,
                padding: '8px 12px',
                fontSize: 11,
                lineHeight: 1.4
              }}>
                <div style={{ fontWeight: 800, color: best.test_win_days_pct > best.null_rate ? '#34d27b' : '#ff6b6b', marginBottom: 2 }}>
                  {best.test_win_days_pct > best.null_rate ? '✓ SIGNAL EDGE CONFIRMED' : '⚠ NO SIGNAL EDGE'}
                </div>
                <span style={{ color: C.textSub }}>
                  Selected strategy test win rate of <strong>{best.test_win_days_pct.toFixed(1)}%</strong> clears the null-benchmark baseline rate of <strong>{best.null_rate.toFixed(1)}%</strong> (random entries under identical risk limits) by <strong>{(best.test_win_days_pct - best.null_rate).toFixed(1)} percentage points</strong>.
                </span>
              </div>

              {/* Param Correlations mini-table */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <span style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', color: C.textSub }}>
                  Parameter Correlations (vs. Test Win Rate)
                </span>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, fontSize: 11 }}>
                  {correlations.map(c => {
                    const abs = Math.abs(c.coef)
                    const color = c.coef >= 0 ? '#34d27b' : '#ff6b6b'
                    return (
                      <div key={c.name} style={{ display: 'flex', justifyContent: 'space-between', padding: '4px 6px', background: 'rgba(255,255,255,0.01)', borderRadius: 3, border: `1px solid ${C.border}` }}>
                        <span style={{ color: C.textMuted }}>{c.name}</span>
                        <span style={{ fontFamily: FONT.mono, color: abs > 0.3 ? color : C.textVeryFaint, fontWeight: abs > 0.3 ? 700 : 500 }}>
                          {(c.coef >= 0 ? '+' : '') + c.coef.toFixed(2)}
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>

            </div>
          ) : (
            <div style={{
              background: C.bgInset,
              border: `1px solid ${C.border}`,
              borderRadius: RADIUS.md,
              padding: '60px 20px',
              textAlign: 'center',
              color: C.textVeryFaint,
              fontSize: 12.5,
            }}>
              No backtest reports found. Run a backtest parameter sweep to generate optimization findings.
            </div>
          )}

        </div>

      </div>

      {/* ---- Trade Analytics (ACTION-030, 031, 032) ---- */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 18 }}>

        {/* Time-of-day win rate (ACTION-030) */}
        <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: RADIUS.md, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh }}>
              Time-of-Day Win Rate
            </span>
            {analytics?.best_signal && (
              <span style={{ fontSize: 9, fontFamily: FONT.mono, color: C.goldLight, background: 'rgba(240,180,41,0.08)', padding: '2px 6px', borderRadius: 3 }}>
                {analytics.best_signal}
              </span>
            )}
          </div>
          <HourlyWinRateChart data={analytics?.hourly_win_rates ?? null} />
        </div>

        {/* Monthly win rate heatmap (ACTION-031) */}
        <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: RADIUS.md, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh }}>
            Monthly Win Rate
          </span>
          <MonthlyWinRateHeatmap data={analytics?.monthly_win_rates ?? null} />
        </div>

        {/* Daily net P&L heatmap (ACTION-032) */}
        <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: RADIUS.md, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textHigh }}>
            Daily Net P&L
          </span>
          <DailyPnlHeatmap data={analytics?.daily_pnl ?? null} />
        </div>

      </div>

    </div>
  )
}
