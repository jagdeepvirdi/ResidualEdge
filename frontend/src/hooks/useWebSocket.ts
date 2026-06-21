import { useState, useEffect, useRef } from 'react'
import type { BacktestState, PipelineEvent, StrategyAState, StrategyBState } from '../types'

export type WsStatus = 'connected' | 'connecting' | 'disconnected'

export interface UseWebSocketReturn {
  status: WsStatus
  lastEvent: PipelineEvent | null
  lastStrategyAState: StrategyAState | null
  lastStrategyBState: StrategyBState | null
  lastBacktestState: BacktestState | null
}

const SSE_URL = 'http://localhost:8765/events'
const RECONNECT_DELAY_MS = 3000

export function useWebSocket(_url?: string): UseWebSocketReturn {
  const [status, setStatus] = useState<WsStatus>('connecting')
  const [lastEvent, setLastEvent] = useState<PipelineEvent | null>(null)
  const [lastStrategyAState, setLastStrategyAState] = useState<StrategyAState | null>(null)
  const [lastStrategyBState, setLastStrategyBState] = useState<StrategyBState | null>(null)
  const [lastBacktestState, setLastBacktestState] = useState<BacktestState | null>(null)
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

      // Unnamed events → pipeline stage updates (fires onmessage)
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
    }

    connect()

    return () => {
      active = false
      esRef.current?.close()
      if (retryRef.current) clearTimeout(retryRef.current)
    }
  }, [])

  return { status, lastEvent, lastStrategyAState, lastStrategyBState, lastBacktestState }
}
