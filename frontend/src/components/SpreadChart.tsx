/**
 * SpreadChart — pure-SVG z-score chart for Strategy E pairs.
 *
 * Shows the rolling z-score history for a pair, with optional FM overlays:
 *   TimesFM  — dashed gold forecast line (5-day ahead)
 *   Chronos-2 — grey uncertainty cone (P10 / P90 band)
 *   Kronos    — orange tint on the last bar when vol regime is HIGH
 *
 * Renders zero external dependencies.
 */
import { C, FONT } from '../theme'
import type { FMPairOverlay } from '../types'

interface Props {
  pairId: string
  zHistory: number[]           // last N rolling z-scores, oldest first
  entryZ?: number              // default 2.0
  exitZ?: number               // default 0.5
  stopZ?: number               // default 3.5
  fmOverlay?: FMPairOverlay | null
  height?: number              // SVG rendered height (px), default 80
}

const W      = 300   // viewBox width
const Y_MIN  = -4.0
const Y_MAX  = 4.0
const PAD_V  = 6     // vertical padding inside viewBox
const INNER  = 100 - PAD_V * 2
const FC_LEN = 5     // forecast bars

export function SpreadChart({
  pairId,
  zHistory,
  entryZ  = 2.0,
  exitZ   = 0.5,
  stopZ   = 3.5,
  fmOverlay,
  height  = 80,
}: Props) {
  const H = 100  // viewBox height

  const hist = zHistory.slice(-30)  // cap at 30 bars
  const N    = hist.length
  if (N < 2) return null

  const TOTAL_BARS = N + FC_LEN

  const yPx = (z: number) =>
    PAD_V + (INNER * (Y_MAX - Math.max(Y_MIN, Math.min(Y_MAX, z)))) / (Y_MAX - Y_MIN)

  const xPx = (i: number) => (i + 0.5) * (W / TOTAL_BARS)

  // ── Background zone rects ──────────────────────────────────────────────────
  const yEntry = yPx(entryZ)
  const yEntryNeg = yPx(-entryZ)
  const yStop  = yPx(stopZ)
  const yStopNeg = yPx(-stopZ)

  // ── History polyline path ──────────────────────────────────────────────────
  const histPts = hist
    .map((z, i) => `${xPx(i).toFixed(1)},${yPx(z).toFixed(1)}`)
    .join(' ')

  const lastZ = hist[hist.length - 1]
  const lineColor = lastZ > 0 ? C.green : C.red

  // ── Fill area from zero line to history line ───────────────────────────────
  const zeroY = yPx(0)
  const fillPts = [
    `${xPx(0).toFixed(1)},${zeroY.toFixed(1)}`,
    ...hist.map((z, i) => `${xPx(i).toFixed(1)},${yPx(z).toFixed(1)}`),
    `${xPx(N - 1).toFixed(1)},${zeroY.toFixed(1)}`,
  ].join(' ')

  // ── FM Overlays ────────────────────────────────────────────────────────────
  const fc      = fmOverlay?.z_forecast_5d ?? []
  const p10_arr = fmOverlay?.z_p10_5d ?? []
  const p90_arr = fmOverlay?.z_p90_5d ?? []
  const volHigh = fmOverlay?.vol_regime === 'high'

  const hasFc   = fc.length === FC_LEN && p10_arr.length === FC_LEN && p90_arr.length === FC_LEN

  // Chronos cone polygon points
  let conePts = ''
  if (hasFc) {
    const topEdge = p90_arr.map((z, i) => `${xPx(N + i).toFixed(1)},${yPx(z).toFixed(1)}`).join(' ')
    const botEdge = p10_arr
      .slice()
      .reverse()
      .map((z, i) => `${xPx(N + FC_LEN - 1 - i).toFixed(1)},${yPx(z).toFixed(1)}`)
      .join(' ')
    const anchor = `${xPx(N - 1).toFixed(1)},${yPx(lastZ).toFixed(1)}`
    conePts = `${anchor} ${topEdge} ${botEdge}`
  }

  // TimesFM dashed forecast polyline
  let fcPts = ''
  if (hasFc) {
    fcPts = [
      `${xPx(N - 1).toFixed(1)},${yPx(lastZ).toFixed(1)}`,
      ...fc.map((z, i) => `${xPx(N + i).toFixed(1)},${yPx(z).toFixed(1)}`),
    ].join(' ')
  }

  // Current z marker position
  const markerX = xPx(N - 1)
  const markerY = yPx(lastZ)

  // Divider between history and forecast zones
  const divX = xPx(N - 0.5).toFixed(1)

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="none"
      style={{ width: '100%', height, display: 'block' }}
      aria-label={`Z-score chart for ${pairId}`}
    >
      {/* Entry zone background tints */}
      <rect x={0} y={0} width={W} height={yStop} fill="rgba(255,107,107,0.06)" />
      <rect x={0} y={yEntry} width={W} height={yEntryNeg - yEntry} fill="transparent" />
      <rect x={0} y={yStopNeg} width={W} height={H - yStopNeg} fill="rgba(52,210,123,0.06)" />

      {/* Exit zone centre highlight */}
      <rect x={0} y={yPx(-exitZ)} width={W} height={yPx(exitZ) - yPx(-exitZ)} fill="rgba(100,149,237,0.03)" />

      {/* Kronos: high-vol tint on last history bar */}
      {volHigh && (
        <rect
          x={xPx(N - 1) - W / TOTAL_BARS / 2}
          y={0}
          width={W / TOTAL_BARS}
          height={H}
          fill="rgba(240,180,41,0.12)"
        />
      )}

      {/* Reference lines */}
      {[entryZ, -entryZ, exitZ, -exitZ].map((z) => (
        <line
          key={z}
          x1={0} y1={yPx(z)} x2={W} y2={yPx(z)}
          stroke={Math.abs(z) === entryZ ? 'rgba(255,255,255,0.12)' : 'rgba(255,255,255,0.06)'}
          strokeWidth={0.5}
          strokeDasharray="3,3"
        />
      ))}
      {/* Zero line */}
      <line x1={0} y1={zeroY} x2={W} y2={zeroY} stroke="rgba(255,255,255,0.18)" strokeWidth={0.6} />

      {/* History fill area */}
      <polygon points={fillPts} fill={lastZ > 0 ? 'rgba(52,210,123,0.08)' : 'rgba(255,107,107,0.08)'} />

      {/* Chronos-2 uncertainty cone */}
      {hasFc && (
        <polygon points={conePts} fill="rgba(180,180,200,0.18)" />
      )}

      {/* Forecast zone separator */}
      {hasFc && (
        <line
          x1={divX} y1={0} x2={divX} y2={H}
          stroke="rgba(255,255,255,0.08)"
          strokeWidth={0.5}
          strokeDasharray="2,2"
        />
      )}

      {/* TimesFM dashed forecast line */}
      {hasFc && (
        <polyline
          points={fcPts}
          fill="none"
          stroke={C.yellow}
          strokeWidth={1}
          strokeDasharray="3,2"
          strokeOpacity={0.85}
        />
      )}

      {/* History line */}
      <polyline
        points={histPts}
        fill="none"
        stroke={lineColor}
        strokeWidth={1.5}
        strokeOpacity={0.9}
        strokeLinejoin="round"
      />

      {/* Current z-score dot */}
      <circle cx={markerX} cy={markerY} r={2} fill={lineColor} />

      {/* Labels: entry/exit thresholds (right edge, tiny) */}
      <text
        x={W - 2} y={yEntry - 1}
        fontSize={6}
        fill="rgba(255,255,255,0.28)"
        textAnchor="end"
        fontFamily={FONT.mono}
      >
        {entryZ}
      </text>
      <text
        x={W - 2} y={yEntryNeg + 6}
        fontSize={6}
        fill="rgba(255,255,255,0.28)"
        textAnchor="end"
        fontFamily={FONT.mono}
      >
        -{entryZ}
      </text>

      {/* Current z-score label */}
      <text
        x={Math.min(markerX + 3, W - 20)}
        y={Math.max(markerY - 3, PAD_V + 5)}
        fontSize={7}
        fill={lineColor}
        fontFamily={FONT.mono}
        fontWeight="700"
      >
        {lastZ > 0 ? '+' : ''}{lastZ.toFixed(2)}
      </text>
    </svg>
  )
}
