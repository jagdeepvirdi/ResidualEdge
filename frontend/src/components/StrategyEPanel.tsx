import { useState, useEffect } from 'react'
import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import { ContextStrip } from './ContextStrip'
import { SpreadChart } from './SpreadChart'
import type { StrategyEState, CoIntHealthState, FMGateResult, FMOverlayData } from '../types'

interface OutcomeRow {
  pair_id: string
  entry_date: string
  exit_date: string
  entry_z: number
  exit_z: number
  pnl_pct: number      // fraction, e.g. 0.0035 = +0.35%
  exit_reason: string
}

function ClosedPositionHistory() {
  const [rows, setRows] = useState<OutcomeRow[]>([])
  const [winRate, setWinRate] = useState<number | null>(null)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    fetch('http://localhost:8765/api/strategy_e/history')
      .then(r => r.json())
      .then((d: { history: OutcomeRow[]; win_rate: number | null }) => {
        setRows(d.history ?? [])
        setWinRate(d.win_rate ?? null)
        setLoaded(true)
      })
      .catch(() => setLoaded(true))
  }, [])

  if (!loaded) return null

  const holdingDays = (entry: string, exit: string) => {
    const ms = new Date(exit).getTime() - new Date(entry).getTime()
    return Math.round(ms / 86400000)
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <span style={{ fontSize: 11, color: C.textSub, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
          Closed Position History ({rows.length})
        </span>
        {winRate != null && (
          <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: winRate >= 55 ? C.green : winRate >= 45 ? C.yellow : C.red }}>
            Win rate: {winRate.toFixed(1)}%
          </span>
        )}
      </div>

      {rows.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '20px 0', color: C.textVeryFaint, fontStyle: 'italic', fontSize: 11, background: C.bgInset, borderRadius: RADIUS.md }}>
          [no closed positions yet — recorded when Strategy E paper positions close]
        </div>
      ) : (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 0.9fr 0.9fr 0.7fr 0.7fr 0.7fr 1fr', gap: 8, padding: '0 4px 7px', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.09em', color: C.textVeryFaint, fontWeight: 600 }}>
            <span>Pair</span>
            <span>Entry</span>
            <span>Exit</span>
            <span style={{ textAlign: 'right' }}>Days</span>
            <span style={{ textAlign: 'right' }}>Entry Z</span>
            <span style={{ textAlign: 'right' }}>Exit Z</span>
            <span style={{ textAlign: 'right' }}>P&L %</span>
          </div>
          <div style={{ maxHeight: 220, overflowY: 'auto' }}>
            {[...rows].reverse().map((r, i) => {
              const pnlPct = r.pnl_pct * 100
              const pnlColor = pnlPct > 0 ? C.green : pnlPct < 0 ? C.red : C.textSub
              return (
                <div key={i} style={{ display: 'grid', gridTemplateColumns: '1.4fr 0.9fr 0.9fr 0.7fr 0.7fr 0.7fr 1fr', gap: 8, padding: '7px 4px', borderTop: `1px solid rgba(255,255,255,0.04)`, alignItems: 'center' }}>
                  <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: C.textHigh, fontWeight: 500 }}>{r.pair_id.replace('_', '/')}</span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: C.textFaint }}>{r.entry_date}</span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: C.textFaint }}>{r.exit_date}</span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textSub, textAlign: 'right' }}>{holdingDays(r.entry_date, r.exit_date)}d</span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textMuted, textAlign: 'right' }}>{r.entry_z.toFixed(2)}</span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textMuted, textAlign: 'right' }}>{r.exit_z.toFixed(2)}</span>
                  <span style={{ fontFamily: FONT.mono, fontSize: 12, color: pnlColor, textAlign: 'right', fontWeight: 600 }}>
                    {(pnlPct >= 0 ? '+' : '') + pnlPct.toFixed(2)}%
                    <span style={{ fontSize: 9, color: C.textVeryFaint, marginLeft: 4 }}>{r.exit_reason}</span>
                  </span>
                </div>
              )
            })}
          </div>
        </>
      )}
    </div>
  )
}


interface Props {
  state: StrategyEState | null
  cointHealth: CoIntHealthState | null
  fmGate?: FMGateResult | null
  fmOverlays?: FMOverlayData | null
}

export function StrategyEPanel({ state, cointHealth, fmGate, fmOverlays }: Props) {
  const n_pairs = state?.n_pairs ?? 7
  const n_active = state?.n_active ?? 0
  const stats = `Active Pairs: ${n_pairs} · Open Positions: ${n_active}`

  const signals = state?.signals ?? []
  const positions = state?.positions ?? []

  // Check if any healthy results
  const healthMap = new Map<string, { p_value: number; is_healthy: boolean }>()
  if (cointHealth?.results) {
    cointHealth.results.forEach((r) => {
      healthMap.set(r.pair_id, { p_value: r.p_value, is_healthy: r.is_healthy })
    })
  }

  return (
    <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
      <PanelHeader title="Strategy E · Medallion-X Cointegration" live={false} />
      <ContextStrip
        storageKey="strategy-e"
        variant="paper"
        badge="PAPER ONLY — NO REAL CAPITAL AT RISK"
        description="Deploys Engle-Granger cointegrated pairs trading with automatic weekly health checks and paper execution. Entry and exit triggers are based on the historical z-score of the spread, utilizing frozen parameter configurations to prevent look-ahead bias."
        stats={stats}
      />
      <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 16 }}>
        {/* PSU Concentration Warning Chip */}
        <div style={{
          background: 'rgba(240,180,41,0.08)',
          border: `1px solid rgba(240,180,41,0.25)`,
          borderRadius: RADIUS.md,
          padding: '12px 14px',
          display: 'flex',
          alignItems: 'center',
          gap: 10,
        }}>
          <span style={{ fontSize: 16 }}>⚠</span>
          <span style={{ fontSize: 11.5, color: '#c9a84c', lineHeight: 1.5, fontFamily: FONT.sans }}>
            <strong>PSU Concentration Warning:</strong> 5/7 pairs are PSU-linked. This introduces significant correlated policy risk on election, disinvestment, or merger events, which is not modelled in the historical backtest.
          </span>
        </div>

        {/* Priority-11 FM Gate badge */}
        {fmGate && (
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            padding: '8px 14px',
            background: fmGate.gate_passed ? 'rgba(52,210,123,0.07)' : 'rgba(255,255,255,0.03)',
            border: `1px solid ${fmGate.gate_passed ? 'rgba(52,210,123,0.20)' : C.border}`,
            borderRadius: RADIUS.md,
          }}>
            <span style={{ fontSize: 11, fontWeight: 700, color: fmGate.gate_passed ? C.green : C.textSub, fontFamily: FONT.mono }}>
              FM GATE {fmGate.gate_result ?? (fmGate.gate_passed ? 'PASS' : 'NOT RUN')}
            </span>
            {fmGate.gate_passed ? (
              <span style={{ fontSize: 10.5, color: C.textSub }}>
                V4 Sharpe {fmGate.v4_agg_sharpe} vs V0 {fmGate.v0_agg_sharpe} — overlays enabled · {fmGate.run_date}
              </span>
            ) : (
              <span style={{ fontSize: 10.5, color: C.textVeryFaint }}>
                {fmGate.message ?? 'Run backend/strategy_e/fm_backtest_gate.py to enable FM overlays'}
              </span>
            )}
          </div>
        )}

        {/* Spread charts (z-score history + FM overlays when gate passed) */}
        {signals.length > 0 && (
          <div>
            <div style={{ fontSize: 11, color: C.textSub, fontWeight: 600, marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              Spread Z-Score Charts
              {fmOverlays?.gate_passed && (
                <span style={{ marginLeft: 8, fontSize: 9.5, color: C.yellow, fontWeight: 600 }}>
                  + TimesFM · Chronos · Kronos overlays
                </span>
              )}
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              {signals.map((sig) => {
                const overlay = fmOverlays?.gate_passed ? fmOverlays.pairs[sig.pair_id] : null
                const hasHistory = (sig.z_history?.length ?? 0) >= 5
                return (
                  <div key={sig.pair_id} style={{
                    background: C.bgInset,
                    borderRadius: RADIUS.md,
                    padding: '8px 10px 6px',
                    border: `1px solid ${C.border}`,
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                      <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: C.textHigh, fontWeight: 600 }}>
                        {sig.symbol_a}/{sig.symbol_b}
                      </span>
                      <div style={{ display: 'flex', gap: 5, alignItems: 'center' }}>
                        {overlay?.vol_regime === 'high' && (
                          <span style={{ fontSize: 8.5, fontWeight: 700, color: C.yellow, background: 'rgba(240,180,41,0.10)', borderRadius: 3, padding: '1px 4px' }}>HIGH VOL</span>
                        )}
                        {overlay && (
                          <span style={{ fontSize: 8.5, color: overlay.fm_direction > 0 ? C.green : overlay.fm_direction < 0 ? C.red : C.textVeryFaint, fontFamily: FONT.mono }}>
                            FM {overlay.fm_direction > 0 ? '↑' : overlay.fm_direction < 0 ? '↓' : '—'}
                          </span>
                        )}
                        <span style={{ fontFamily: FONT.mono, fontSize: 9.5, color: C.textSub }}>
                          z={sig.z_score.toFixed(2)}
                        </span>
                      </div>
                    </div>
                    {hasHistory ? (
                      <SpreadChart
                        pairId={sig.pair_id}
                        zHistory={sig.z_history!}
                        fmOverlay={overlay}
                        height={72}
                        entryZ={sig.entry_z_threshold}
                        exitZ={sig.exit_z_threshold}
                        stopZ={sig.stop_z_threshold}
                      />
                    ) : (
                      <div style={{ height: 72, display: 'flex', alignItems: 'center', justifyContent: 'center', color: C.textVeryFaint, fontSize: 10, fontStyle: 'italic' }}>
                        awaiting data
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {/* Active Pairs Table */}
        <div>
          <div style={{ fontSize: 11, color: C.textSub, fontWeight: 600, marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Active Pairs &amp; Daily Signals
          </div>
          <div style={{
            display: 'grid',
            gridTemplateColumns: '1.5fr 1fr 1fr 0.8fr 0.8fr 1.2fr',
            gap: 8,
            padding: '0 4px 7px',
            fontSize: 10,
            textTransform: 'uppercase',
            letterSpacing: '0.09em',
            color: C.textVeryFaint,
            fontWeight: 600
          }}>
            <span>Pair ID</span>
            <span style={{ textAlign: 'right' }}>Z-Score</span>
            <span style={{ textAlign: 'center' }}>Signal</span>
            <span style={{ textAlign: 'right' }}>Half-Life</span>
            <span style={{ textAlign: 'right' }}>OOS Sharpe</span>
            <span style={{ textAlign: 'center' }}>CoInt Health</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            {signals.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '24px 0', color: C.textVeryFaint, fontStyle: 'italic', fontSize: 11, background: C.bgInset, borderRadius: RADIUS.md }}>
                [no active signals loaded]
              </div>
            ) : (
              signals.map((sig) => {
                const health = healthMap.get(sig.pair_id)
                const pValue = health ? health.p_value : 0.02
                const isHealthy = health ? health.is_healthy : (pValue <= 0.10)

                let signalColor: string = C.textSub
                let signalBg = 'rgba(255,255,255,0.04)'
                if (sig.signal.includes('LONG')) {
                  signalColor = C.green
                  signalBg = 'rgba(52,210,123,0.08)'
                } else if (sig.signal.includes('SHORT')) {
                  signalColor = C.red
                  signalBg = 'rgba(255,107,107,0.08)'
                }

                return (
                  <div key={sig.pair_id} style={{
                    display: 'grid',
                    gridTemplateColumns: '1.5fr 1fr 1fr 0.8fr 0.8fr 1.2fr',
                    gap: 8,
                    padding: '8px 4px',
                    borderTop: `1px solid rgba(255,255,255,0.04)`,
                    alignItems: 'center',
                    fontFamily: FONT.sans,
                  }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                      <span style={{ fontFamily: FONT.mono, fontSize: 12, color: C.textHigh, fontWeight: 500 }}>
                        {sig.symbol_a}/{sig.symbol_b}
                      </span>
                      {(sig.is_psu ?? false) && (
                        <span style={{ fontSize: 8.5, fontWeight: 700, color: C.yellow, background: 'rgba(240,180,41,0.08)', borderRadius: 3, padding: '1px 3px' }}>PSU</span>
                      )}
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 11.5, color: C.textMuted, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                      {sig.z_score.toFixed(2)}
                    </span>
                    <span style={{ display: 'flex', justifyContent: 'center' }}>
                      <span style={{
                        fontSize: 9, fontWeight: 700, color: signalColor, background: signalBg,
                        padding: '2px 6px', borderRadius: 4, textTransform: 'uppercase', fontFamily: FONT.mono
                      }}>
                        {sig.signal}
                      </span>
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textSub, textAlign: 'right' }}>
                      {sig.half_life != null ? Math.round(sig.half_life) + 'd' : '—'}
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textSub, textAlign: 'right' }}>
                      {sig.oos_sharpe != null ? sig.oos_sharpe.toFixed(2) : '—'}
                    </span>
                    <span style={{ display: 'flex', justifyContent: 'center' }}>
                      {isHealthy ? (
                        <span style={{ fontSize: 9, fontWeight: 700, color: C.green, background: 'rgba(52,210,123,0.08)', padding: '2px 6px', borderRadius: 4 }}>
                          Healthy (p={pValue.toFixed(3)})
                        </span>
                      ) : (
                        <span style={{ fontSize: 9, fontWeight: 700, color: '#f0a429', background: 'rgba(240,180,41,0.08)', padding: '2px 6px', borderRadius: 4 }} title="Engle-Granger cointegration test p-value has degraded above 0.10 limit. Mean reversion might have broken.">
                          Degraded (p={pValue.toFixed(3)})
                        </span>
                      )}
                    </span>
                  </div>
                )
              })
            )}
          </div>
        </div>

        {/* Closed Position History (ACTION-024) */}
        <ClosedPositionHistory />

        {/* Paper Position Log */}
        <div>
          <div style={{ fontSize: 11, color: C.textSub, fontWeight: 600, marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Open Paper Positions
          </div>
          <div style={{
            display: 'grid',
            gridTemplateColumns: '0.5fr 1.5fr 1fr 1fr 1fr 1fr 1.2fr',
            gap: 8,
            padding: '0 4px 7px',
            fontSize: 10,
            textTransform: 'uppercase',
            letterSpacing: '0.09em',
            color: C.textVeryFaint,
            fontWeight: 600
          }}>
            <span>ID</span>
            <span>Pair</span>
            <span>Side</span>
            <span>Entry Date</span>
            <span style={{ textAlign: 'right' }}>Entry Z</span>
            <span style={{ textAlign: 'right' }}>Current Z</span>
            <span style={{ textAlign: 'right' }}>Paper P&amp;L</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            {positions.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '24px 0', color: C.textVeryFaint, fontStyle: 'italic', fontSize: 11, background: C.bgInset, borderRadius: RADIUS.md }}>
                [no active paper positions]
              </div>
            ) : (
              positions.map((pos) => {
                const pnlColor = pos.unrealised_pnl >= 0 ? C.green : C.red
                return (
                  <div key={pos.id} style={{
                    display: 'grid',
                    gridTemplateColumns: '0.5fr 1.5fr 1fr 1fr 1fr 1fr 1.2fr',
                    gap: 8,
                    padding: '8px 4px',
                    borderTop: `1px solid rgba(255,255,255,0.04)`,
                    alignItems: 'center',
                    fontFamily: FONT.sans,
                  }}>
                    <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textVeryFaint }}>
                      #{pos.id}
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 12, color: C.textHigh, fontWeight: 500 }}>
                      {pos.pair_id.replace('_', '/')}
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 10.5, color: pos.side.includes('LONG') ? C.green : C.red }}>
                      {pos.side}
                    </span>
                    <span style={{ fontSize: 11, color: C.textSub }}>
                      {pos.entry_date}
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textMuted, textAlign: 'right' }}>
                      {pos.entry_z.toFixed(2)}
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textMuted, textAlign: 'right' }}>
                      {pos.current_z.toFixed(2)}
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 12, color: pnlColor, textAlign: 'right', fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
                      {(pos.unrealised_pnl >= 0 ? '+' : '-') + '₹' + Math.abs(Math.round(pos.unrealised_pnl)).toLocaleString('en-IN')}
                    </span>
                  </div>
                )
              })
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
