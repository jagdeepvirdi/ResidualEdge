import { authFetch } from './api'
import { Banner } from './components/Banner'
import { useState, useEffect } from 'react'
import { C, FONT } from './theme'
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
  beta: number | null
  stages: PipelineEvent[]
}

interface LastSessionPnl {
  pnl: number | null
  pct: number | null
  as_of: string | null
  missing: string[]
}

interface StrategyState {
  scatter: ScatterPoint[]
  pairs: PairRow[]
  holdings: Holding[]
  dividends: DividendRow[]
  capital: number | null
  backtest: BacktestState | null
  n_outliers: number
  n_symbols: number
  pnl_a: number | null
  pnl_b: number | null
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
  openOrders: number | null
  volRows: VolRow[]
  var95: number
  autoHalt: boolean
  autoHaltReason: string
  holdingsError?: string
  sectorConcentration?: import('./types').SectorConcentrationRow[]
}

// -------------------------------------------------------------------------

const LID = { current: 0 }
const STARTED_AT = Date.now()

export default function App() {
  // Nothing is seeded: every value stays empty until the backend supplies it
  const [tickState, setTickState] = useState<TickState>({ beta: null, stages: [] })

  const [strategyState, setStrategyState] = useState<StrategyState>({
    scatter: [], pairs: [], holdings: [], dividends: [], ovbFlags: [],
    capital: null, backtest: null, n_outliers: 0, n_symbols: 0,
    pnl_a: null, pnl_b: null,
  })

  const [logState, setLogState] = useState<LogState>({ logs: [] })

  const [miscState, setMiscState] = useState<MiscState>({
    systemStatus:   'Paper',
    killArmed:      false,
    openOrders:     null,
    volRows:        [],
    var95:          0,
    autoHalt:       false,
    autoHaltReason: '',
  })

  const [lastPnl, setLastPnl] = useState<LastSessionPnl | null>(null)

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

  // Drives the NO DATA / LIVE badge in StatStrip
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
    setLogState((prev) => ({
      logs: [...prev.logs, {
        id:    LID.current++,
        t:     new Date().toLocaleTimeString('en-GB'),
        level: (lastEvent.status === 'error' ? 'ERROR' : 'INFO') as LogEntry['level'],
        msg:   `${lastEvent.stage}: ${lastEvent.status}${lastEvent.message ? ` | ${lastEvent.message}` : ''}`,
      }].slice(-60),
    }))
  }, [lastEvent])

  // Strategy A SSE → strategyState (scatter/pairs/n_*) + tickState.beta
  useEffect(() => {
    if (!lastStrategyAState) return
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

  // Fetch OVB flags once on mount; shown when the backend has them
  useEffect(() => {
    fetch('http://localhost:8765/ovb/latest')
      .then((r) => (r.ok ? r.json() : []))
      .then((data: OvbFlag[]) => {
        if (data.length > 0) {
          setStrategyState((prev) => ({ ...prev, ovbFlags: data }))
        }
      })
      .catch(() => {}) // the offline banner covers this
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

  // Real P&L for the last stored session; refreshed when holdings change
  useEffect(() => {
    const load = () =>
      fetch('http://localhost:8765/api/portfolio/last_session_pnl')
        .then((r) => (r.ok ? r.json() : null))
        .then((data: LastSessionPnl | null) => setLastPnl(data))
        .catch(() => setLastPnl(null))
    load()
    const id = setInterval(load, 5 * 60 * 1000)
    return () => clearInterval(id)
  }, [lastStrategyBState])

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

  // The server holds the halt state; the screen only reflects it
  function applyHalt(halt: { armed: boolean; source: string; reason: string }) {
    setMiscState((prev) => ({
      ...prev,
      killArmed:      halt.armed,
      systemStatus:   halt.armed ? 'Halted' : 'Paper',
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
      />

      <div style={{ maxWidth: 1500, margin: '0 auto', padding: '22px 26px 60px', display: 'flex', flexDirection: 'column', gap: 18 }}>

        {wsStatus !== 'connected' && (
          <Banner tone="error" title="Backend offline">
            Nothing on this screen is updating. Anything still shown is the last value received.
          </Banner>
        )}

        {(t === 'Strategy C' || t === 'Strategy E' || t === 'Portfolio') && (
          <Banner tone="warn" title="Unverified results">
            Strategy C, D and E figures may come from sample files or unaudited backtests. Do not act on them.
          </Banner>
        )}

        {t === 'Strategy D' && (
          <Banner tone="warn" title="Demo data">
            The companies and figures on this tab are samples, not verified filings. Do not act on them.
          </Banner>
        )}

        {/* StatStrip: live-trading KPIs — only on tabs where they're meaningful */}
        {(t === 'Overview' || t === 'Strategy A' || t === 'Strategy B' || t === 'Portfolio' || t === 'Risk' || t === 'Strategy E') && (
          <StatStrip
            pnl={lastPnl?.pnl ?? null}
            pnlPct={lastPnl?.pct ?? null}
            pnlAsOf={lastPnl?.as_of ?? null}
            pnlMissing={lastPnl?.missing.length ?? 0}
            beta={tickState.beta}
            capital={strategyState.capital}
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
          <PipelineMonitor stages={tickState.stages} />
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

        <Footer clock={clock} uptimeSec={Math.floor((Date.now() - STARTED_AT) / 1000)} />
      </div>
      <StockIntelPanel open={stockIntelOpen} initialSymbol={selectedStockSymbol} onClose={() => setStockIntelOpen(false)} />
    </div>
  )
}
