import { authFetch } from './api'
import { useState, useEffect, useRef } from 'react'
import { C, FONT } from './theme'
import { INITIAL_STATE, LOG_POOL, nowStr } from './mockData'
import { useSSE } from './hooks/useSSE'
import { useClock } from './hooks/useClock'
import { TopNav } from './components/TopNav'
import type { NavTab } from './components/TopNav'
import { StatStrip } from './components/StatStrip'
import { StrategyAPanel } from './components/StrategyAPanel'
import { StrategyBPanel } from './components/StrategyBPanel'
import { PipelineMonitor } from './components/PipelineMonitor'
import { RiskGatekeeper } from './components/RiskGatekeeper'
import { LiveLogStream } from './components/LiveLogStream'
import { BacktestPanel } from './components/BacktestPanel'
import { PnlAttribution } from './components/PnlAttribution'
import { AboutPage } from './components/AboutPage'
import { ResearchPanel } from './components/ResearchPanel'
import { ConvictionPanel } from './components/ConvictionPanel'
import { MacroPanel } from './components/MacroPanel'
import { StrategyCPanel } from './components/StrategyCPanel'
import { StrategyDPanel } from './components/StrategyDPanel'
import { Footer } from './components/Footer'
import { ErrorBoundary } from './components/ErrorBoundary'
import { StrategyEPanel } from './components/StrategyEPanel'
import { StockIntelPanel } from './components/StockIntelPanel'
import { SchedulerStatusCard } from './components/SchedulerStatusCard'
import { PortfolioPanel } from './components/PortfolioPanel'
import { UniversePanel } from './components/UniversePanel'
import type {
  PipelineEvent, ScatterPoint, PairRow, Holding, DividendRow,
  BacktestState, LogEntry, VolRow, OvbFlag, StrategyEState, CoIntHealthState,
  FMGateResult, FMOverlayData,
} from './types'

// ---- Internal state slices (not exported — implementation detail of App) ----

interface TickState {
  pnl: number
  pnlPct: number
  beta: number
  signals: number
  uptimeSec: number
  stages: PipelineEvent[]
}

interface StrategyState {
  scatter: ScatterPoint[]
  pairs: PairRow[]
  holdings: Holding[]
  dividends: DividendRow[]
  capital: number
  backtest: BacktestState | null
  n_outliers: number
  n_symbols: number
  pnl_a: number
  pnl_b: number
  ovbFlags: OvbFlag[]
  // 2-D: Strategy B capital ledger fields
  seed_capital?: number | null
  topups_total?: number | null
  total_invested?: number | null
  idle_cash?: number | null
  unrealised_pnl?: number | null
  realised_pnl?: number | null
  dividend_income?: number | null
  total_return_pct?: number | null
  // 12-E: Nifty 50 level (ACTION-036)
  nifty_level?: number | null
  nifty_change_pct?: number | null
}

interface LogState {
  logs: LogEntry[]
}

interface MiscState {
  systemStatus: 'Live' | 'Paper' | 'Halted'
  killArmed: boolean
  openOrders: number
  runId: number
  volRows: VolRow[]
  var95: number
  autoHalt: boolean
  autoHaltReason: string
  holdingsError?: string
  sectorConcentration?: import('./types').SectorConcentrationRow[]
}

// -------------------------------------------------------------------------

const LID = { current: 10 }

export default function App() {
  const [tickState, setTickState] = useState<TickState>({
    pnl:       INITIAL_STATE.pnl,
    pnlPct:    INITIAL_STATE.pnlPct,
    beta:      INITIAL_STATE.beta,
    signals:   INITIAL_STATE.signals,
    uptimeSec: INITIAL_STATE.uptimeSec,
    stages:    INITIAL_STATE.stages,
  })

  const [strategyState, setStrategyState] = useState<StrategyState>({
    scatter:    INITIAL_STATE.scatter,
    pairs:      INITIAL_STATE.pairs,
    holdings:   INITIAL_STATE.holdings,
    dividends:  INITIAL_STATE.dividends,
    capital:    INITIAL_STATE.capital,
    backtest:   INITIAL_STATE.backtest,
    n_outliers: INITIAL_STATE.n_outliers,
    n_symbols:  INITIAL_STATE.n_symbols,
    pnl_a:      INITIAL_STATE.pnl_a,
    pnl_b:      INITIAL_STATE.pnl_b,
    ovbFlags:   INITIAL_STATE.ovbFlags,
  })

  const [logState, setLogState] = useState<LogState>({
    logs: INITIAL_STATE.logs,
  })

  const [miscState, setMiscState] = useState<MiscState>({
    systemStatus:   INITIAL_STATE.systemStatus,
    killArmed:      INITIAL_STATE.killArmed,
    openOrders:     INITIAL_STATE.openOrders,
    runId:          INITIAL_STATE.runId,
    volRows:        INITIAL_STATE.volRows,
    var95:          0,
    autoHalt:       false,
    autoHaltReason: '',
  })

  const [activeTab, setActiveTab] = useState<NavTab>('Overview')
  const clock = useClock()

  function handleTabChange(tab: NavTab) {
    setActiveTab(tab)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const { status: wsStatus, lastEvent, lastStrategyAState, lastStrategyBState, lastBacktestState, lastGatekeeperState, lastStrategyEState, lastCoIntHealthState, lastTickerStatus } = useSSE()

  const [strategyEState, setStrategyEState] = useState<StrategyEState | null>(null)
  const [cointHealthState, setCointHealthState] = useState<CoIntHealthState | null>(null)
  const [fmGateResult, setFmGateResult] = useState<FMGateResult | null>(null)
  const [fmOverlayData, setFmOverlayData] = useState<FMOverlayData | null>(null)
  const [stockIntelOpen, setStockIntelOpen] = useState(false)
  const [selectedStockSymbol, setSelectedStockSymbol] = useState<string | null>(null)
  const [thesisStatusMap, setThesisStatusMap] = useState<Record<string, string>>({})

  // Latched true once real backend data has arrived; prevents mock tick from overwriting
  const hasRealStrategyA = useRef(false)
  const hasRealStrategyB = useRef(false)
  const hasRealBacktest = useRef(false)
  // Drives the MOCK DATA / LIVE badge in StatStrip
  const [isLiveData, setIsLiveData] = useState(false)

  // Pipeline events → tickState.stages (updating existing or dynamically appending new stages)
  useEffect(() => {
    if (!lastEvent) return
    setIsLiveData(true)
    setTickState((prev) => {
      const exists = prev.stages.some((st) => st.stage === lastEvent.stage)
      let stages
      if (exists) {
        stages = prev.stages.map((st) =>
          st.stage === lastEvent.stage ? { ...st, ...lastEvent } : st
        )
      } else {
        stages = [...prev.stages, lastEvent]
      }
      return { ...prev, stages }
    })
  }, [lastEvent])

  // Strategy A SSE → strategyState (scatter/pairs/n_*) + tickState.beta
  useEffect(() => {
    if (!lastStrategyAState) return
    hasRealStrategyA.current = true
    setIsLiveData(true)
    setStrategyState((prev) => ({
      ...prev,
      scatter:    lastStrategyAState.scatter,
      pairs:      lastStrategyAState.pairs,
      n_outliers: lastStrategyAState.n_outliers,
      n_symbols:  lastStrategyAState.n_symbols,
    }))
    setTickState((prev) => ({ ...prev, beta: lastStrategyAState.beta }))
  }, [lastStrategyAState])

  // Strategy B SSE → strategyState (holdings/dividends/capital + 2-D ledger fields)
  useEffect(() => {
    if (!lastStrategyBState) return
    hasRealStrategyB.current = true
    setIsLiveData(true)
    setStrategyState((prev) => ({
      ...prev,
      holdings:       lastStrategyBState.holdings,
      dividends:      lastStrategyBState.dividends,
      capital:        lastStrategyBState.capital,
      seed_capital:   lastStrategyBState.seed_capital,
      topups_total:   lastStrategyBState.topups_total,
      total_invested: lastStrategyBState.total_invested,
      idle_cash:      lastStrategyBState.idle_cash,
      unrealised_pnl: lastStrategyBState.unrealised_pnl,
      realised_pnl:   lastStrategyBState.realised_pnl,
      dividend_income: lastStrategyBState.dividend_income,
      total_return_pct: lastStrategyBState.total_return_pct,
      pnl_b: lastStrategyBState.unrealised_pnl ?? prev.pnl_b,
    }))
  }, [lastStrategyBState])

  // Backtest SSE → strategyState.backtest
  useEffect(() => {
    if (!lastBacktestState) return
    hasRealBacktest.current = true
    setIsLiveData(true)
    setStrategyState((prev) => ({ ...prev, backtest: lastBacktestState }))
  }, [lastBacktestState])

  // Gatekeeper SSE → miscState (volRows + VaR + auto-halt circuit breaker state)
  useEffect(() => {
    if (!lastGatekeeperState) return
    setIsLiveData(true)
    setMiscState((prev) => ({
      ...prev,
      volRows: lastGatekeeperState.rows.map((r) => ({
        asset:      r.symbol,
        vol:        r.vol_14d,
        thr:        r.threshold,
        kelly:      r.kelly_f,
        half_kelly: r.half_kelly,
        blocked:    r.is_blocked,
      })),
      var95:                lastGatekeeperState.var_95_1d ?? prev.var95,
      holdingsError:        lastGatekeeperState.holdings_error,
      sectorConcentration:  lastGatekeeperState.sector_concentration ?? prev.sectorConcentration,
    }))
  }, [lastGatekeeperState])

  // Fetch OVB flags once on mount; replaces mock data when backend is available
  useEffect(() => {
    fetch('http://localhost:8765/ovb/latest')
      .then((r) => (r.ok ? r.json() : []))
      .then((data: OvbFlag[]) => {
        if (data.length > 0) {
          setStrategyState((prev) => ({ ...prev, ovbFlags: data }))
        }
      })
      .catch(() => {}) // silently keep mock flags if backend is down
  }, [])

  // Strategy E SSE -> strategyEState
  useEffect(() => {
    if (lastStrategyEState) {
      setIsLiveData(true)
      setStrategyEState(lastStrategyEState)
    }
  }, [lastStrategyEState])

  // CoInt Health SSE -> cointHealthState
  useEffect(() => {
    if (lastCoIntHealthState) {
      setIsLiveData(true)
      setCointHealthState(lastCoIntHealthState)
    }
  }, [lastCoIntHealthState])

  // Fetch initial Strategy E, CoInt Health, and FM overlay states on mount
  useEffect(() => {
    fetch('http://localhost:8765/api/strategy_e/latest')
      .then((r) => r.ok ? r.json() : null)
      .then((data) => { if (data) setStrategyEState(data) })
      .catch(() => {})

    fetch('http://localhost:8765/api/coint_health/latest')
      .then((r) => r.ok ? r.json() : null)
      .then((data) => { if (data) setCointHealthState(data) })
      .catch(() => {})

    // Priority 11: FM gate result + FM overlays (read-only, fetched once per session)
    fetch('http://localhost:8765/api/strategy_e/fm_gate')
      .then((r) => r.ok ? r.json() : null)
      .then((data) => { if (data) setFmGateResult(data) })
      .catch(() => {})

    fetch('http://localhost:8765/api/strategy_e/fm_overlays')
      .then((r) => r.ok ? r.json() : null)
      .then((data) => { if (data) setFmOverlayData(data) })
      .catch(() => {})
  }, [])

  function handleHoldingClick(symbol: string) {
    setSelectedStockSymbol(symbol)
    setStockIntelOpen(true)
  }

  // 1s tick: animate P&L, beta, pipeline stages (mock only until real data arrives)
  useEffect(() => {
    const id = setInterval(() => {
      setTickState((prev) => {
        const pnl = prev.pnl + Math.round((Math.random() - 0.45) * 2400)
        const pnlPct = +((pnl / 72100000) * 100).toFixed(2)
        const signals = prev.signals + (Math.random() < 0.25 ? 1 : 0)

        let beta = prev.beta
        if (!hasRealStrategyA.current) {
          beta = +(prev.beta + (Math.random() - 0.5) * 0.012).toFixed(3)
          beta = Math.max(-0.19, Math.min(0.19, beta))
        }

        const stages = prev.stages.map((st) => ({ ...st }))
        const running = stages.find((x) => x.status === 'running')
        if (running) {
          running.rows_processed = Math.min(382000, running.rows_processed + Math.floor(Math.random() * 3200))
          running.timestamp = nowStr()
          if (running.rows_processed >= 382000) {
            running.status = 'done'
            const idx = stages.indexOf(running)
            if (stages[idx + 1]) { stages[idx + 1].status = 'running'; stages[idx + 1].timestamp = nowStr() }
          }
        }

        return { ...prev, pnl, pnlPct, beta, signals, stages, uptimeSec: prev.uptimeSec + 1 }
      })

      // Mock-animate scatter + pnl_a only until real SSE snapshots arrive
      if (!hasRealStrategyA.current) {
        setStrategyState((prev) => ({
          ...prev,
          scatter: prev.scatter.map((p) => {
            let z = p.z + (Math.random() - 0.5) * 0.06
            z = Math.max(-3.4, Math.min(3.4, z))
            return { z }
          }),
          pnl_a: prev.pnl_a + Math.round((Math.random() - 0.48) * 1800),
        }))
      }
      if (!hasRealStrategyB.current) {
        setStrategyState((prev) => ({
          ...prev,
          pnl_b: prev.pnl_b + Math.round((Math.random() - 0.45) * 2200),
        }))
      }
    }, 1000)
    return () => clearInterval(id)
  }, [])

  // 2.3s tick: append log line to logState
  useEffect(() => {
    const id = setInterval(() => {
      const pick = LOG_POOL[Math.floor(Math.random() * LOG_POOL.length)]
      setLogState((prev) => {
        const logs = [...prev.logs, { id: LID.current++, t: nowStr(), level: pick[0], msg: pick[1] }]
        if (logs.length > 60) logs.shift()
        return { logs }
      })
    }, 2300)
    return () => clearInterval(id)
  }, [])

  // Fetch research brief thesis status on mount and refresh every 5 minutes
  useEffect(() => {
    async function fetchThesisStatus() {
      try {
        const res = await fetch('http://localhost:8765/research/briefs')
        if (!res.ok) return
        const data = await res.json() as Array<{ symbol: string; status: string }>
        const map: Record<string, string> = {}
        for (const item of data) {
          if (item.status === 'weakening' || item.status === 'broken') {
            map[item.symbol] = item.status
          }
        }
        setThesisStatusMap(map)
      } catch {
        // Research briefs endpoint is optional; silently skip if unavailable
      }
    }
    void fetchThesisStatus()
    const id = setInterval(() => { void fetchThesisStatus() }, 5 * 60 * 1000)
    return () => clearInterval(id)
  }, [])

  // Fetch Nifty 50 level on mount and every 5 min (ACTION-036)
  useEffect(() => {
    async function fetchNifty() {
      try {
        const res = await fetch('http://localhost:8765/api/market/nifty')
        if (!res.ok) return
        const d = await res.json() as { level: number | null; change_pct: number | null }
        setStrategyState((prev) => ({ ...prev, nifty_level: d.level, nifty_change_pct: d.change_pct }))
      } catch { /* optional; ignore if backend offline */ }
    }
    void fetchNifty()
    const id = setInterval(() => { void fetchNifty() }, 5 * 60 * 1000)
    return () => clearInterval(id)
  }, [])

  function toggleStatus() {
    setMiscState((prev) => {
      if (prev.killArmed) return prev
      return { ...prev, systemStatus: prev.systemStatus === 'Live' ? 'Paper' : 'Live' }
    })
  }

  // The server holds the halt state; the screen only reflects it
  function applyHalt(halt: { armed: boolean; source: string; reason: string }) {
    setMiscState((prev) => ({
      ...prev,
      killArmed:      halt.armed,
      systemStatus:   halt.armed ? 'Halted' : prev.systemStatus === 'Halted' ? 'Live' : prev.systemStatus,
      autoHalt:       halt.source === 'auto',
      autoHaltReason: halt.source === 'auto' ? halt.reason : '',
    }))
  }

  useEffect(() => {
    const sync = () =>
      fetch('http://localhost:8765/halt')
        .then((r) => (r.ok ? r.json() : null))
        .then((halt) => halt && applyHalt(halt))
        .catch(() => {}) // backend offline: keep what is on screen
    sync()
    const id = setInterval(sync, 15000)
    return () => clearInterval(id)
  }, [lastGatekeeperState])

  async function toggleKill() {
    try {
      const res = await authFetch('http://localhost:8765/halt', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ armed: !miscState.killArmed }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      applyHalt(await res.json())
    } catch {
      window.alert('Halt state NOT changed: the backend did not accept the request.')
    }
  }

  const t = activeTab

  return (
    <div style={{ minHeight: '100vh', background: C.bgRoot, color: C.textMid, fontFamily: FONT.sans, fontFeatureSettings: "'cv11'", paddingBottom: 0 }}>
      <TopNav
        wsStatus={wsStatus}
        tickerStatus={lastTickerStatus}
        systemStatus={miscState.systemStatus}
        activeTab={activeTab}
        onTabChange={handleTabChange}
        onToggleStatus={toggleStatus}
      />

      <div style={{ maxWidth: 1500, margin: '0 auto', padding: '22px 26px 60px', display: 'flex', flexDirection: 'column', gap: 18 }}>

        {/* StatStrip: live-trading KPIs — only on tabs where they're meaningful */}
        {(t === 'Overview' || t === 'Strategy A' || t === 'Strategy B' || t === 'Portfolio' || t === 'Risk' || t === 'Strategy E') && (
          <StatStrip
            pnl={tickState.pnl}
            pnlPct={tickState.pnlPct}
            beta={tickState.beta}
            capital={strategyState.capital}
            signals={tickState.signals}
            isLive={isLiveData}
            realised_pnl={strategyState.realised_pnl}
            unrealised_pnl={strategyState.unrealised_pnl}
            nifty_level={strategyState.nifty_level}
            nifty_change_pct={strategyState.nifty_change_pct}
          />
        )}

        {/* P&L Attribution — shown on Overview, Strategy A, Strategy B tabs */}
        {(t === 'Overview' || t === 'Strategy A' || t === 'Strategy B') && (
          <ErrorBoundary>
            <PnlAttribution
              pnl_a={strategyState.pnl_a}
              pnl_b={strategyState.pnl_b}
              capital_b={strategyState.capital}
            />
          </ErrorBoundary>
        )}

        {/* Portfolio tab */}
        {t === 'Portfolio' && (
          <ErrorBoundary>
            <PortfolioPanel
              holdings={strategyState.holdings}
              capital={strategyState.capital}
              unrealised_pnl={strategyState.unrealised_pnl}
              pnl_a={strategyState.pnl_a}
              pnl_b={strategyState.pnl_b}
              n_outliers={strategyState.n_outliers}
              n_symbols={strategyState.n_symbols}
              beta={tickState.beta}
              strategyEState={strategyEState}
              logs={logState.logs}
            />
          </ErrorBoundary>
        )}

        {/* Universe tab */}
        {t === 'Universe' && (
          <ErrorBoundary>
            <UniversePanel />
          </ErrorBoundary>
        )}

        {/* Overview: both strategy panels side-by-side */}
        {t === 'Overview' && (
          <>
            <section style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 18, alignItems: 'start' }}>
              <ErrorBoundary>
                <StrategyAPanel
                  scatter={strategyState.scatter} pairs={strategyState.pairs}
                  beta={tickState.beta} n_outliers={strategyState.n_outliers} n_symbols={strategyState.n_symbols}
                  ovbFlags={strategyState.ovbFlags}
                />
              </ErrorBoundary>
              <ErrorBoundary>
                <StrategyBPanel
                  holdings={strategyState.holdings} capital={strategyState.capital} dividends={strategyState.dividends}
                  seed_capital={strategyState.seed_capital} topups_total={strategyState.topups_total}
                  total_invested={strategyState.total_invested} idle_cash={strategyState.idle_cash}
                  unrealised_pnl={strategyState.unrealised_pnl} realised_pnl={strategyState.realised_pnl}
                  dividend_income={strategyState.dividend_income} total_return_pct={strategyState.total_return_pct}
                  ovbFlags={strategyState.ovbFlags}
                  thesisStatusMap={thesisStatusMap}
                  onHoldingClick={handleHoldingClick}
                />
              </ErrorBoundary>
            </section>

            <section style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 18, alignItems: 'start' }}>
              <ErrorBoundary>
                <ConvictionPanel />
              </ErrorBoundary>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
                <ErrorBoundary>
                  <MacroPanel />
                </ErrorBoundary>
                <ErrorBoundary>
                  <SchedulerStatusCard />
                </ErrorBoundary>
              </div>
            </section>
          </>
        )}

        {/* Strategy A tab: panel full-width */}
        {t === 'Strategy A' && (
          <ErrorBoundary>
            <StrategyAPanel
              scatter={strategyState.scatter} pairs={strategyState.pairs}
              beta={tickState.beta} n_outliers={strategyState.n_outliers} n_symbols={strategyState.n_symbols}
              ovbFlags={strategyState.ovbFlags}
            />
          </ErrorBoundary>
        )}

        {/* Strategy B tab: panel full-width */}
        {t === 'Strategy B' && (
          <ErrorBoundary>
            <StrategyBPanel
              holdings={strategyState.holdings} capital={strategyState.capital} dividends={strategyState.dividends}
              seed_capital={strategyState.seed_capital} topups_total={strategyState.topups_total}
              total_invested={strategyState.total_invested} idle_cash={strategyState.idle_cash}
              unrealised_pnl={strategyState.unrealised_pnl} realised_pnl={strategyState.realised_pnl}
              dividend_income={strategyState.dividend_income} total_return_pct={strategyState.total_return_pct}
              ovbFlags={strategyState.ovbFlags}
              thesisStatusMap={thesisStatusMap}
              onHoldingClick={handleHoldingClick}
            />
          </ErrorBoundary>
        )}

        {/* Strategy C tab */}
        {t === 'Strategy C' && (
          <ErrorBoundary>
            <StrategyCPanel />
          </ErrorBoundary>
        )}

        {/* Strategy D tab */}
        {t === 'Strategy D' && (
          <ErrorBoundary>
            <StrategyDPanel />
          </ErrorBoundary>
        )}

        {/* Strategy E tab */}
        {t === 'Strategy E' && (
          <ErrorBoundary>
            <StrategyEPanel
              state={strategyEState}
              cointHealth={cointHealthState}
              fmGate={fmGateResult}
              fmOverlays={fmOverlayData}
            />
          </ErrorBoundary>
        )}

        {/* About tab */}
        {t === 'About' && (
          <ErrorBoundary>
            <AboutPage />
          </ErrorBoundary>
        )}

        {/* Research tab */}
        {t === 'Research' && (
          <ErrorBoundary>
            <ResearchPanel />
          </ErrorBoundary>
        )}

        {/* Backtests tab */}
        {(t === 'Overview' || t === 'Backtests') && (
          <ErrorBoundary>
            <BacktestPanel data={strategyState.backtest} />
          </ErrorBoundary>
        )}

        {/* Pipeline monitor: Overview + Backtests + Risk */}
        {(t === 'Overview' || t === 'Backtests' || t === 'Risk') && (
          <PipelineMonitor stages={tickState.stages} runId={miscState.runId} />
        )}

        {/* Risk tab */}
        {(t === 'Overview' || t === 'Risk') && (
          <ErrorBoundary>
            <RiskGatekeeper
              volRows={miscState.volRows}
              openOrders={miscState.openOrders}
              killArmed={miscState.killArmed}
              onToggleKill={toggleKill}
              var95={miscState.var95}
              autoHalt={miscState.autoHalt}
              autoHaltReason={miscState.autoHaltReason}
              holdingsError={miscState.holdingsError}
              sectorConcentration={miscState.sectorConcentration}
            />
          </ErrorBoundary>
        )}

        {/* Logs tab */}
        {(t === 'Overview' || t === 'Logs') && (
          <LiveLogStream logs={logState.logs} />
        )}

        <Footer clock={clock} uptimeSec={tickState.uptimeSec} />
      </div>
      <StockIntelPanel open={stockIntelOpen} initialSymbol={selectedStockSymbol} onClose={() => setStockIntelOpen(false)} />
    </div>
  )
}
