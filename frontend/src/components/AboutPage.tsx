import { C, FONT, RADIUS } from '../theme'

// ─── Strategy card data ──────────────────────────────────────────────────────

interface StrategyCard {
  id: string
  name: string
  typeBadge: string
  typeVariant: 'paper' | 'live' | 'research' | 'readonly' | 'advisory'
  capitalAtRisk: string
  method: string
  goodResult: string
  safetyNote: string
}

const BADGE_CFG = {
  paper:    { color: '#f0b429', bg: 'rgba(240,180,41,0.09)',  border: 'rgba(240,180,41,0.3)' },
  live:     { color: '#34d27b', bg: 'rgba(52,210,123,0.09)',  border: 'rgba(52,210,123,0.3)' },
  research: { color: '#f0b429', bg: 'rgba(240,180,41,0.06)',  border: 'rgba(240,180,41,0.22)' },
  readonly: { color: '#60a5fa', bg: 'rgba(96,165,250,0.09)',  border: 'rgba(96,165,250,0.3)' },
  advisory: { color: '#a78bfa', bg: 'rgba(167,139,250,0.09)', border: 'rgba(167,139,250,0.3)' },
}

const STRATEGIES: StrategyCard[] = [
  {
    id: 'A',
    name: 'Idiosyncratic Residual Engine',
    typeBadge: 'PAPER ONLY',
    typeVariant: 'paper',
    capitalAtRisk: '₹0 — paper trading only',
    method: 'Every NSE stock\'s return is decomposed into market beta (Nifty 50), sector beta, and an idiosyncratic residual. Strategy A strips the first two via successive OLS orthogonalization over a rolling 63-day window and z-scores the residuals. Long-short pairs are assembled from outlier stocks (|z| > 2σ) while keeping portfolio beta within ±0.15.',
    goodResult: 'Information Ratio > 0.5 (above 1.0 is strong) · Beta within ±0.15 consistently · Rolling 30-day Sharpe > 0.8',
    safetyNote: 'Code-enforced: zero broker API calls under any input. Integration test asserts this invariant on every CI run.',
  },
  {
    id: 'B',
    name: 'Saturated Capital Compounder',
    typeBadge: 'LIVE — CNC DELIVERY ONLY',
    typeVariant: 'live',
    capitalAtRisk: '₹25,000 seed + ₹10,000–₹20,000/mo top-ups — REAL MONEY',
    method: 'Elastic-Net regression scores every NSE stock on six features: dividend yield, dividend growth (OLS slope), log market cap, log ADTV, 1-year momentum, and 252-day volatility. Target variable is dividend consistency (paid in ≥4 of last 5 years). Top 15 by EN score receive capital, weighted proportionally and capped at 15% per stock. Monthly rebalance.',
    goodResult: 'Total return > Nifty 50 over 3-year rolling window · Dividend income growing year-over-year · Max drawdown < 20%',
    safetyNote: 'CNC delivery orders only. No margin, no derivatives, no intraday. Volatility Ceiling Trigger blocks allocation if 14-day rolling vol exceeds threshold.',
  },
  {
    id: 'C',
    name: 'JARVIS Intraday Backtester',
    typeBadge: 'RESEARCH ONLY — NO ORDERS EVER',
    typeVariant: 'research',
    capitalAtRisk: '₹0 — backtesting and research only',
    method: 'Optuna TPE sweep over VWAP pullback, EMA crossover, Opening Range Breakout, and range-fade entry signals on NSE 1-minute data (Upstox historical API). Walk-forward validated on rolling 6-week train / 3-week test folds. Full cost model (brokerage, STT, GST, slippage) applied. Output is a ranked leaderboard of candidate configs for human review — never an execution engine.',
    goodResult: 'Test-fold win_days_pct > 55% · Train-test gap < 10pp · Cost drag < 40% of gross P&L · Passes Monte Carlo robustness gate',
    safetyNote: 'No live order routing anywhere in this module tree. "Deploy config" buttons will never be added without a full safety review.',
  },
  {
    id: 'D',
    name: 'Brahma-AI Infrastructure Tracker',
    typeBadge: 'READ-ONLY ANALYTICS — NO ORDERS',
    typeVariant: 'readonly',
    capitalAtRisk: '₹0 — read-only analytics',
    method: 'Daily scrape of BSE/NSE corporate filings and regulatory PDFs. Claude API (structured JSON mode) extracts: datacenter_exposure, capacity_mw_announced, order_book_cr, bottleneck_category, confidence_score. Infrastructure Score = (Order Book Growth YoY × Capex Allocation) ÷ Trailing P/E. Anti-Hype filter flags "High Hype Risk" when AI mentions > 5 AND zero physical capex AND P/E > 80.',
    goodResult: 'High-confidence (≥0.7) signals confirmed by subsequent filing data · Anti-Hype wall correctly identifies narrative-only stocks',
    safetyNote: 'Read-only pipeline. No execution routing code belongs here. LLM extraction may hallucinate — always verify against primary filings.',
  },
  {
    id: 'E',
    name: 'Medallion-X Pairs Trading',
    typeBadge: 'PAPER ONLY',
    typeVariant: 'paper',
    capitalAtRisk: '₹0 — paper trading only',
    method: 'Engle-Granger two-step cointegration test across the NSE universe (weekly scan). Validated pairs must have p-value ≤ 0.05, OOS Sharpe ≥ 0.2, and half-life 5–60 days. Daily z-score signals trigger entry/exit thresholds on the spread (close_a − hedge_ratio × close_b). Full F&O cost model applied. Paper positions tracked in DB.',
    goodResult: 'OOS Sharpe ≥ 0.5 on active pairs · Max spread z-score recovery within 2× half-life · Paper P&L positive after costs',
    safetyNote: 'Module-level guard: STRATEGY_E_LIVE_ORDERS_ENABLED = False. Any broker endpoint call raises RuntimeError.',
  },
  {
    id: 'Brief',
    name: 'Daily Brief — AI Research Layer',
    typeBadge: 'ADVISORY — NOT WIRED TO EXECUTION',
    typeVariant: 'advisory',
    capitalAtRisk: '₹0 — advisory research only',
    method: 'Weekday pre-market AI-generated brief for every name in the active universe (Strategy B top-15 + Strategy E pairs + watchlist). Each brief includes bull case, bear case, risk flags, thesis status, and comparison to prior-day brief. Generated via Claude API (structured JSON) with a system prompt requiring stated assumptions and "not a trade recommendation" in every summary.',
    goodResult: 'Directional accuracy > 55% over 2-week rolling window · Thesis changes preceded by confirmed filing or price action',
    safetyNote: 'DB role is SELECT-only on execution tables. Research layer never reads from or writes to execution tables. Human rating system tracks accuracy.',
  },
]

// ─── Metrics glossary ────────────────────────────────────────────────────────

interface MetricDef {
  term: string
  definition: string
  benchmark: string
}

const METRICS: MetricDef[] = [
  {
    term: 'P&L (Profit & Loss)',
    definition: 'Unrealised gain or loss on current holdings, calculated as (current price − average buy price) × quantity. Unrealised means the position is still open; no cash has changed hands.',
    benchmark: 'Strategy A: any positive number is a good signal. Strategy B: target > Nifty 50 annual return over 3 years.',
  },
  {
    term: 'Beta (β)',
    definition: 'How much the portfolio moves for every 1% move in the Nifty 50. Beta = 0 means fully market-neutral. Beta = 1 means it tracks Nifty exactly. Beta = -0.5 means it moves opposite to Nifty at half the size.',
    benchmark: 'Strategy A target: −0.15 to +0.15. Outside this band = market exposure crept in.',
  },
  {
    term: 'Information Ratio (IR)',
    definition: 'Strategy return above the market benchmark, divided by the volatility of that excess return. Measures how consistently the strategy generates alpha — high IR means reliable, repeatable outperformance.',
    benchmark: '> 0.5 is acceptable · > 1.0 is strong · > 2.0 is exceptional (rare in practice).',
  },
  {
    term: 'Max Drawdown',
    definition: 'The largest peak-to-trough decline in portfolio value over the measurement period. If the portfolio peaked at ₹1,00,000 then fell to ₹80,000 before recovering, the max drawdown is 20%.',
    benchmark: '< 15% is conservative · < 25% is acceptable · > 35% indicates significant risk in the model.',
  },
  {
    term: 'Drawdown Duration (DD Duration)',
    definition: 'How many trading days elapsed from the peak drawdown point until the portfolio recovered to its previous peak. Long duration means the strategy got "stuck" in a losing period.',
    benchmark: '< 60 days is fast recovery · 60–180 days is typical · > 180 days suggests the model struggled to adapt.',
  },
  {
    term: 'Sharpe Ratio (30d)',
    definition: 'Portfolio return over the past 30 days divided by its volatility over the same period, annualized. Measures return per unit of risk. Uses a 0% risk-free rate since this compares strategies against each other.',
    benchmark: '> 1.0 is good · > 1.5 is strong · < 0.5 means insufficient return for the risk taken.',
  },
  {
    term: 'Alpha vs Nifty',
    definition: 'The portion of annual return that cannot be explained by Nifty 50 movements — "pure" strategy skill beyond just buying the index. Computed as the annualized daily intercept from a linear regression of strategy returns against Nifty returns.',
    benchmark: '> 2% annualized is meaningful · > 5% is strong · Negative alpha means the strategy underperforms a simple Nifty index fund after adjusting for market exposure.',
  },
  {
    term: 'Win Days %',
    definition: 'Percentage of trading days where the strategy\'s net P&L (after all costs) was positive. Used in Strategy C (JARVIS) to evaluate intraday configs. A strategy with 55% win days and reasonable R:R can be profitable.',
    benchmark: '> 52% is the minimum for a viable intraday strategy · > 58% is strong (after costs). Never compare gross win days — always use net P&L.',
  },
  {
    term: 'Cost Drag %',
    definition: 'What fraction of gross P&L is consumed by transaction costs (brokerage, STT, GST, exchange fees, slippage). High cost drag means a strategy that looks good on gross P&L is actually marginal after execution.',
    benchmark: '< 20% is healthy · 20–40% is marginal · > 40% means the strategy is barely viable — execution costs eat most of the edge.',
  },
  {
    term: 'EN Score (Elastic-Net Score)',
    definition: 'Strategy B\'s composite ranking score for each stock, output by the Elastic-Net model. Represents a weighted combination of dividend quality, yield, growth, market cap, volume, momentum, and volatility factors. Normalised to [0, 1] across the scored universe.',
    benchmark: 'No universal benchmark — use relative ranking. Top 15 stocks receive capital. Score > 0.6 is strong; < 0.3 is weak.',
  },
  {
    term: 'Infrastructure Score (Brahma-AI)',
    definition: 'Strategy D\'s ranking formula: (Order Book Growth YoY × Capex Allocation) ÷ Trailing P/E. Measures physical AI infrastructure exposure while penalising overvalued narrative stocks with no actual capacity expansion.',
    benchmark: 'Higher = better. Stocks with high score AND low P/E AND confirmed capex are the most credible AI infrastructure plays. Anti-Hype filter flags high-score stocks with AI mentions but zero physical capex.',
  },
]

// ─── Sub-components ──────────────────────────────────────────────────────────

function StrategyCardItem({ card }: { card: StrategyCard }) {
  const cfg = BADGE_CFG[card.typeVariant]
  return (
    <div style={{
      background: C.bgCard, border: `1px solid ${C.border}`,
      borderRadius: RADIUS.xl, overflow: 'hidden',
    }}>
      <div style={{
        background: C.bgHeader, padding: '12px 16px',
        display: 'flex', alignItems: 'center', gap: 12,
        borderBottom: `1px solid ${C.border}`,
      }}>
        <div style={{
          width: 30, height: 30, borderRadius: RADIUS.sm,
          background: 'rgba(240,180,41,0.12)', border: `1px solid rgba(240,180,41,0.3)`,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontFamily: FONT.mono, fontWeight: 800, fontSize: 13, color: C.gold, flexShrink: 0,
        }}>
          {card.id}
        </div>
        <div>
          <div style={{ fontSize: 13, fontWeight: 700, color: C.textHigh }}>{card.name}</div>
          <div style={{ fontSize: 10, color: C.textVeryFaint, marginTop: 1 }}>Strategy {card.id}</div>
        </div>
        <span style={{
          marginLeft: 'auto',
          fontSize: 9.5, fontWeight: 700, color: cfg.color,
          background: cfg.bg, border: `1px solid ${cfg.border}`,
          borderRadius: 999, padding: '3px 10px', letterSpacing: '0.06em', textTransform: 'uppercase',
          flexShrink: 0, whiteSpace: 'nowrap',
        }}>
          {card.typeBadge}
        </span>
      </div>

      <div style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div>
          <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textVeryFaint, fontWeight: 600, marginBottom: 5 }}>Capital at Risk</div>
          <div style={{ fontSize: 12, fontFamily: FONT.mono, color: card.typeVariant === 'live' ? '#ff9a9a' : C.textMuted }}>{card.capitalAtRisk}</div>
        </div>

        <div>
          <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textVeryFaint, fontWeight: 600, marginBottom: 5 }}>Method</div>
          <p style={{ margin: 0, fontSize: 11.5, color: C.textSub, lineHeight: 1.6 }}>{card.method}</p>
        </div>

        <div>
          <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em', color: C.textVeryFaint, fontWeight: 600, marginBottom: 5 }}>What a Good Result Looks Like</div>
          <p style={{ margin: 0, fontSize: 11, color: C.textSub, lineHeight: 1.6 }}>{card.goodResult}</p>
        </div>

        <div style={{
          padding: '7px 10px', borderRadius: RADIUS.sm,
          background: 'rgba(240,180,41,0.05)', border: `1px solid rgba(240,180,41,0.12)`,
          fontSize: 10.5, color: C.textVeryFaint, lineHeight: 1.5,
        }}>
          <span style={{ color: C.gold, fontWeight: 600 }}>Safety: </span>
          {card.safetyNote}
        </div>
      </div>
    </div>
  )
}

function MetricEntry({ m }: { m: MetricDef }) {
  return (
    <div style={{
      padding: '12px 14px', borderRadius: RADIUS.md,
      background: C.bgInset, border: `1px solid rgba(255,255,255,0.05)`,
    }}>
      <div style={{ fontSize: 12, fontWeight: 700, color: C.gold, marginBottom: 6, fontFamily: FONT.mono }}>{m.term}</div>
      <p style={{ margin: '0 0 8px', fontSize: 11.5, color: C.textSub, lineHeight: 1.6 }}>{m.definition}</p>
      <div style={{ fontSize: 10.5, color: C.textVeryFaint, lineHeight: 1.5 }}>
        <span style={{ color: C.textMuted, fontWeight: 600 }}>Benchmark: </span>{m.benchmark}
      </div>
    </div>
  )
}

// ─── Main component ──────────────────────────────────────────────────────────

export function AboutPage() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24, maxWidth: 1100 }}>

      {/* System header */}
      <div style={{
        background: C.bgCard, border: `1px solid ${C.border}`,
        borderRadius: RADIUS.xl, padding: '22px 24px',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 16 }}>
          <div style={{
            width: 44, height: 44, borderRadius: 12,
            background: `linear-gradient(180deg,#f7c75a,#d99a16)`,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            boxShadow: '0 4px 18px rgba(240,180,41,0.4)', flexShrink: 0,
          }}>
            <span style={{ fontWeight: 800, color: '#071630', fontSize: 22, letterSpacing: '-0.05em' }}>R</span>
          </div>
          <div>
            <div style={{ fontSize: 20, fontWeight: 800, color: '#fff', letterSpacing: '-0.03em' }}>Residual Edge</div>
            <div style={{ fontSize: 11, color: C.textVeryFaint, letterSpacing: '0.12em', textTransform: 'uppercase', marginTop: 2 }}>Quantitative Research & Portfolio Console</div>
          </div>
        </div>

        <p style={{ margin: '0 0 12px', fontSize: 13, color: C.textSub, lineHeight: 1.7 }}>
          Residual Edge is a personal quantitative research and live-capital compounding system for NSE/BSE Indian equities. It runs six strategy modules and one research layer, all sharing a single real-time dashboard. It is built for one informed investor to make data-driven decisions with a small amount of starting capital, compounded over years.
        </p>
        <p style={{ margin: 0, fontSize: 13, color: C.textSub, lineHeight: 1.7 }}>
          <strong style={{ color: C.textMuted }}>What it is not:</strong> a robo-advisor, a trade execution service, or a get-rich-quick system.{' '}
          <strong style={{ color: '#ff9a9a' }}>Only Strategy B deploys real money.</strong>{' '}
          Every other module is paper trading, backtesting, or read-only research.
        </p>

        {/* System map */}
        <div style={{ marginTop: 18, display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8 }}>
          {[
            { id: 'A', name: 'Idiosyncratic Residual', capital: '₹0 paper', color: '#f0b429' },
            { id: 'B', name: 'Capital Compounder', capital: '₹25,000+ live', color: '#34d27b' },
            { id: 'C', name: 'JARVIS Backtest', capital: '₹0 research', color: '#f0b429' },
            { id: 'D', name: 'Brahma-AI', capital: '₹0 analytics', color: '#60a5fa' },
            { id: 'E', name: 'Medallion-X Pairs', capital: '₹0 paper', color: '#f0b429' },
            { id: '—', name: 'Daily Brief', capital: '₹0 advisory', color: '#a78bfa' },
          ].map((s) => (
            <div key={s.id} style={{
              background: C.bgInset, borderRadius: RADIUS.sm, padding: '8px 12px',
              border: `1px solid rgba(255,255,255,0.05)`,
              display: 'flex', alignItems: 'center', gap: 10,
            }}>
              <span style={{ fontFamily: FONT.mono, fontWeight: 700, fontSize: 13, color: s.color, width: 18, flexShrink: 0 }}>{s.id}</span>
              <div>
                <div style={{ fontSize: 11, color: C.textMid, fontWeight: 500 }}>{s.name}</div>
                <div style={{ fontSize: 10, color: C.textVeryFaint, fontFamily: FONT.mono }}>{s.capital}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Strategy cards */}
      <div>
        <div style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textVeryFaint, fontWeight: 600, marginBottom: 14 }}>
          Strategy Reference Cards
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
          {STRATEGIES.map((card) => <StrategyCardItem key={card.id} card={card} />)}
        </div>
      </div>

      {/* Metrics glossary */}
      <div>
        <div style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.textVeryFaint, fontWeight: 600, marginBottom: 14 }}>
          Metrics Glossary
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
          {METRICS.map((m) => <MetricEntry key={m.term} m={m} />)}
        </div>
      </div>

      {/* Full disclaimer */}
      <div style={{
        background: C.bgCard, border: `1px solid ${C.border}`,
        borderRadius: RADIUS.xl, padding: '20px 22px',
      }}>
        <div style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.1em', color: C.gold, fontWeight: 600, marginBottom: 14 }}>
          Full Disclaimer
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {[
            {
              heading: 'Educational & Personal Research Use Only',
              text: 'Residual Edge is a personal quantitative research and portfolio monitoring system built for educational purposes and private use. Nothing produced by this system constitutes financial advice, investment advice, a securities recommendation, or a solicitation to buy or sell any financial instrument. This system is not a robo-advisor, not a SEBI-registered investment advisor, and not a portfolio management service.',
            },
            {
              heading: 'No Guarantee of Returns',
              text: 'All backtests, simulated returns, and hypothetical projections are based on historical data and mathematical models. Historical performance does not guarantee future results. Markets can and do behave in ways that no model anticipates. You can lose money.',
            },
            {
              heading: 'Your Responsibility',
              text: 'If you choose to invest in any security after using this system, that decision is entirely your own. You are responsible for verifying all data against current, authoritative sources; consulting a SEBI-registered investment advisor if you require professional guidance; understanding the tax implications of your trades (STCG, LTCG, STT, GST) under Indian law; and complying with all applicable regulations.',
            },
          ].map((s) => (
            <div key={s.heading}>
              <div style={{ fontSize: 11, fontWeight: 700, color: C.textMuted, marginBottom: 5 }}>{s.heading}</div>
              <p style={{ margin: 0, fontSize: 11.5, color: C.textSub, lineHeight: 1.65 }}>{s.text}</p>
            </div>
          ))}
          <p style={{ margin: 0, fontSize: 10.5, color: C.textVeryFaint, fontStyle: 'italic', borderTop: `1px solid ${C.border}`, paddingTop: 12 }}>
            Residual Edge is a personal project. It is not affiliated with, endorsed by, or connected to NSE, BSE, SEBI, Zerodha, Upstox, Anthropic, or any financial institution.
          </p>
        </div>
      </div>
    </div>
  )
}
