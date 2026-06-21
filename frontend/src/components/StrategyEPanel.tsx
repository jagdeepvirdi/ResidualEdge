import { C, FONT, RADIUS } from '../theme'
import { PanelHeader } from './PanelHeader'
import { ContextStrip } from './ContextStrip'
import type { StrategyEState, CoIntHealthState } from '../types'

const PAIR_METADATA: Record<string, { halfLife: number; oosSharpe: number; isPsu: boolean }> = {
  JINDALSTEL_TATASTEEL: { halfLife: 12, oosSharpe: 0.51, isPsu: false },
  BANKBARODA_CANBK:     { halfLife: 18, oosSharpe: 0.43, isPsu: true },
  JINDALSTEL_SAIL:      { halfLife: 9,  oosSharpe: 0.38, isPsu: true },
  IRCON_IRFC:           { halfLife: 22, oosSharpe: 0.61, isPsu: true },
  BANKINDIA_SBIN:       { halfLife: 15, oosSharpe: 0.47, isPsu: true },
  IRCON_RVNL:           { halfLife: 19, oosSharpe: 0.39, isPsu: true },
  NMDC_TATASTEEL:       { halfLife: 14, oosSharpe: 0.44, isPsu: false },
}

interface Props {
  state: StrategyEState | null
  cointHealth: CoIntHealthState | null
}

export function StrategyEPanel({ state, cointHealth }: Props) {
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
                const meta = PAIR_METADATA[sig.pair_id] || { halfLife: 15, oosSharpe: 0.45, isPsu: false }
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
                      {meta.isPsu && (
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
                      {meta.halfLife}d
                    </span>
                    <span style={{ fontFamily: FONT.mono, fontSize: 11, color: C.textSub, textAlign: 'right' }}>
                      {meta.oosSharpe.toFixed(2)}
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
