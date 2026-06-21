import { useState, useEffect, useRef } from 'react'
import type {
  BacktestState, GatekeeperState, PipelineEvent, StrategyAState,
  StrategyBState, StrategyEState, CoIntHealthState, ConvictionState,
  TickerStatusEvent
} from '../types'

export type WsStatus = 'connected' | 'connecting' | 'disconnected'

export interface UseSSEReturn {
  status: WsStatus
  lastEvent: PipelineEvent | null
  lastStrategyAState: StrategyAState | null
  lastStrategyBState: StrategyBState | null
  lastBacktestState: BacktestState | null
  lastGatekeeperState: GatekeeperState | null
  lastStrategyEState: StrategyEState | null
  lastCoIntHealthState: CoIntHealthState | null
  lastConvictionState: ConvictionState | null
  lastTickerStatus: TickerStatusEvent | null
}

const SSE_URL = 'http://localhost:8765/events'
const RECONNECT_DELAY_MS = 3000

export function useSSE(_url?: string): UseSSEReturn {
  const [status, setStatus] = useState<WsStatus>('connecting')
  const [lastEvent, setLastEvent] = useState<PipelineEvent | null>(null)
  const [lastStrategyAState, setLastStrategyAState] = useState<StrategyAState | null>(null)
  const [lastStrategyBState, setLastStrategyBState] = useState<StrategyBState | null>(null)
  const [lastBacktestState, setLastBacktestState] = useState<BacktestState | null>(null)
  const [lastGatekeeperState, setLastGatekeeperState] = useState<GatekeeperState | null>(null)
  const [lastStrategyEState, setLastStrategyEState] = useState<StrategyEState | null>(null)
  const [lastCoIntHealthState, setLastCoIntHealthState] = useState<CoIntHealthState | null>(null)
  const [lastConvictionState, setLastConvictionState] = useState<ConvictionState | null>(null)
  const [lastTickerStatus, setLastTickerStatus] = useState<TickerStatusEvent | null>(null)
  const esRef = useRef<EventSource | null>(null)
  const retryRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    let active = true

    function connect() {
      if (!active) return
      const es = new EventSource(SSE_URL)
      esRef.current = es

      es.onopen = () => {
        if (active) setStatus('connected')
      }

      es.onerror = () => {
        es.close()
        if (!active) return
        setStatus('disconnected')
        retryRef.current = setTimeout(connect, RECONNECT_DELAY_MS)
      }

      // Unnamed events → pipeline stage updates
      es.onmessage = (e: MessageEvent) => {
        if (!active) return
        try {
          setLastEvent(JSON.parse(e.data) as PipelineEvent)
        } catch {
          // ignore malformed frames
        }
      }

      // Named event "strategy_a" → live residual engine state
      es.addEventListener('strategy_a', (e: MessageEvent) => {
        if (!active) return
        try {
          setLastStrategyAState(JSON.parse(e.data) as StrategyAState)
        } catch {
          // ignore malformed frames
        }
      })

      // Named event "strategy_b" → live compounder holdings state
      es.addEventListener('strategy_b', (e: MessageEvent) => {
        if (!active) return
        try {
          setLastStrategyBState(JSON.parse(e.data) as StrategyBState)
        } catch {
          // ignore malformed frames
        }
      })

      // Named event "backtest" → 5Y simulation results
      es.addEventListener('backtest', (e: MessageEvent) => {
        if (!active) return
        try {
          setLastBacktestState(JSON.parse(e.data) as BacktestState)
        } catch {
          // ignore malformed frames
        }
      })

      // Named event "gatekeeper" → risk gatekeeper vol ceiling + Kelly results
      es.addEventListener('gatekeeper', (e: MessageEvent) => {
        if (!active) return
        try {
          setLastGatekeeperState(JSON.parse(e.data) as GatekeeperState)
        } catch {
          // ignore malformed frames
        }
      })

      // Named event "strategy_e" → Medallion-X paper positions and signals
      es.addEventListener('strategy_e', (e: MessageEvent) => {
        if (!active) return
        try {
          setLastStrategyEState(JSON.parse(e.data) as StrategyEState)
        } catch {
          // ignore malformed frames
        }
      })

      // Named event "coint_health" → cointegration health check status
      es.addEventListener('coint_health', (e: MessageEvent) => {
        if (!active) return
        try {
          setLastCoIntHealthState(JSON.parse(e.data) as CoIntHealthState)
        } catch {
          // ignore malformed frames
        }
      })

      // Named event "conviction" → consensus candidate list
      es.addEventListener('conviction', (e: MessageEvent) => {
        if (!active) return
        try {
          setLastConvictionState(JSON.parse(e.data) as ConvictionState)
        } catch {
          // ignore malformed frames
        }
      })

      // Named event "ticker_status" → KiteTicker WebSocket connection state
      es.addEventListener('ticker_status', (e: MessageEvent) => {
        if (!active) return
        try {
          setLastTickerStatus(JSON.parse(e.data) as TickerStatusEvent)
        } catch {
          // ignore malformed frames
        }
      })
    }

    connect()

    return () => {
      active = false
      esRef.current?.close()
      if (retryRef.current) clearTimeout(retryRef.current)
    }
  }, [])

  return {
    status, lastEvent, lastStrategyAState, lastStrategyBState, lastBacktestState, lastGatekeeperState,
    lastStrategyEState, lastCoIntHealthState, lastConvictionState, lastTickerStatus
  }
}
