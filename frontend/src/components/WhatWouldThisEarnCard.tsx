import { useState } from 'react'
import { C, FONT, RADIUS } from '../theme'

interface BestConfigStats {
  avg_daily_net_pnl: number    // ₹ per day after costs
  cost_drag_pct: number        // e.g. 18.4
  worst_day_pnl: number        // ₹ (negative)
  max_drawdown_pct: number     // fraction, e.g. -0.092
  net_win_days_pct: number     // e.g. 61.3
}

interface Props {
  stats: BestConfigStats
  strategyLabel?: string
}

function fmtInr(n: number, sign = false): string {
  const prefix = sign ? (n >= 0 ? '+₹' : '-₹') : '₹'
  return prefix + Math.abs(Math.round(n)).toLocaleString('en-IN')
}

function fmtPct(n: number): string {
  return (n >= 0 ? '+' : '') + n.toFixed(1) + '%'
}

export function WhatWouldThisEarnCard({ stats, strategyLabel = 'this config' }: Props) {
  const [capital, setCapital] = useState<number>(100000)

  const inputRaw = capital > 0 ? capital : 100000

  const scaleFactor = inputRaw / 100000
  const dailyNet = stats.avg_daily_net_pnl * scaleFactor
  const monthlyEst = dailyNet * 20
  const annualEst = dailyNet * 250
  const worstDay = stats.worst_day_pnl * scaleFactor
  const maxDD = inputRaw * stats.max_drawdown_pct

  return (
    <div style={{
      background: C.bgInset, border: `1px solid ${C.border}`,
      borderRadius: RADIUS.md, padding: '14px 16px',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
        <span style={{ fontSize: 12, fontWeight: 700, color: C.textHigh }}>What Would This Have Earned?</span>
        <span style={{
          fontSize: 9.5, color: '#f0b429', background: 'rgba(240,180,41,0.08)',
          border: '1px solid rgba(240,180,41,0.25)', borderRadius: 999,
          padding: '2px 8px', letterSpacing: '0.05em', textTransform: 'uppercase',
        }}>
          Historical Simulation
        </span>
      </div>

      {/* Capital input */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
        <label style={{ fontSize: 11, color: C.textSub, whiteSpace: 'nowrap' }}>Starting capital (₹)</label>
        <input
          type="number"
          min={10000}
          max={10000000}
          step={10000}
          value={capital}
          onChange={(e) => setCapital(Number(e.target.value))}
          style={{
            background: C.bgRoot, border: `1px solid ${C.border}`,
            borderRadius: RADIUS.sm, padding: '5px 10px',
            fontFamily: FONT.mono, fontSize: 12, color: C.textHigh,
            width: 140, outline: 'none',
          }}
        />
        <span style={{ fontSize: 10, color: C.textVeryFaint, fontFamily: FONT.mono }}>
          (scaled from ₹1,00,000 base)
        </span>
      </div>

      {/* Stats grid */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
        {[
          { label: 'Avg daily net P&L', value: fmtInr(dailyNet, true), color: dailyNet >= 0 ? '#34d27b' : '#ff6b6b' },
          { label: 'Cost drag', value: fmtPct(stats.cost_drag_pct), color: stats.cost_drag_pct > 40 ? '#ff6b6b' : '#f0b429' },
          { label: 'Projected monthly *', value: fmtInr(monthlyEst, true), color: monthlyEst >= 0 ? '#34d27b' : '#ff6b6b' },
          { label: 'Projected annual *', value: fmtInr(annualEst, true), color: annualEst >= 0 ? '#34d27b' : '#ff6b6b' },
          { label: 'Worst single day', value: fmtInr(worstDay, true), color: '#ff6b6b' },
          { label: 'Max drawdown', value: fmtInr(maxDD, true) + ` (${fmtPct(stats.max_drawdown_pct * 100)})`, color: '#ff6b6b' },
        ].map((row) => (
          <div key={row.label} style={{
            background: C.bgCard, borderRadius: RADIUS.sm, padding: '8px 10px',
            border: `1px solid rgba(255,255,255,0.04)`,
          }}>
            <div style={{ fontSize: 10, color: C.textVeryFaint, marginBottom: 4 }}>{row.label}</div>
            <div style={{ fontFamily: FONT.mono, fontSize: 13, fontWeight: 600, color: row.color, fontVariantNumeric: 'tabular-nums' }}>
              {row.value}
            </div>
          </div>
        ))}
      </div>

      <div style={{
        marginTop: 10, fontSize: 10, color: C.textVeryFaint, lineHeight: 1.5,
        borderTop: `1px solid rgba(255,255,255,0.05)`, paddingTop: 10,
        fontStyle: 'italic',
      }}>
        * Linear projection only. No compounding, no regime change, no execution risk. Based on {stats.net_win_days_pct.toFixed(1)}% win days for {strategyLabel}. Backtest results are always optimistic relative to live trading.
      </div>
    </div>
  )
}
