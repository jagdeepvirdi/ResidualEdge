import { C, FONT, RADIUS } from '../theme'

interface Props {
  open: boolean
  onClose: () => void
}

const SECTIONS = [
  {
    heading: 'Educational & Personal Research Use Only',
    body: `Residual Edge is a personal quantitative research and portfolio monitoring system built for educational purposes and private use. Nothing produced by this system — including stock scores, residual signals, pair z-scores, Brahma-AI infrastructure scores, daily research briefs, conviction ratings, buy/sell signals, hypothetical allocation tables, or projected returns — constitutes financial advice, investment advice, a securities recommendation, or a solicitation to buy or sell any financial instrument.\n\nThis system does not advise anyone to do anything. It is not a robo-advisor. It is not a SEBI-registered investment advisor. It is not a portfolio management service.`,
  },
  {
    heading: 'No Guarantee of Returns',
    body: `All backtests, simulated returns, and hypothetical projections are based on historical data. Historical performance does not guarantee future results. Markets can behave in ways no model anticipates. You can lose money.`,
  },
  {
    heading: 'Strategy-Specific Notes',
    items: [
      { label: 'Strategy A (Market-Neutral)', text: 'Paper trading only. No real capital is deployed. Simulated P&L is not real profit.' },
      { label: 'Strategy B (Long-Only Compounder)', text: 'Real capital is at risk. Elastic-Net model selects holdings based on historical dividend consistency — this is not a guarantee of future dividends or appreciation.' },
      { label: 'Strategy C (JARVIS Intraday)', text: 'Backtest research only. No live orders are ever placed. Backtest results are always optimistic due to look-ahead bias and execution slippage not fully captured in simulation.' },
      { label: 'Strategy D (Brahma-AI)', text: 'Read-only analytics. Infrastructure Score is a quantitative model output, not a buy recommendation. Corporate filing data may be incomplete, delayed, or misinterpreted by the LLM pipeline.' },
      { label: 'Strategy E (Medallion-X)', text: 'Paper trading only. Statistical cointegration is a historical property that can break down without warning.' },
      { label: 'Daily Brief', text: 'AI-generated research is only as good as its inputs. Always verify against primary sources before acting.' },
    ],
  },
  {
    heading: 'Your Responsibility',
    body: `If you choose to invest in any security after using this system, that decision is entirely your own. You are responsible for verifying all data against current, authoritative sources; consulting a SEBI-registered investment advisor if you require professional guidance; understanding the tax implications under Indian law; and complying with all applicable regulations.`,
  },
  {
    heading: 'Data Sources',
    body: `This system uses publicly available data (NSE/BSE filings, yfinance, Upstox historical API, public search results). Data may be delayed, incorrect, or unavailable. The system makes no warranty as to accuracy or completeness.`,
  },
]

export function DisclaimerModal({ open, onClose }: Props) {
  if (!open) return null

  return (
    <div
      style={{
        position: 'fixed', inset: 0, zIndex: 1000,
        background: 'rgba(7,22,48,0.88)', backdropFilter: 'blur(8px)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        padding: 24,
      }}
      onClick={onClose}
    >
      <div
        style={{
          background: C.bgCard, border: `1px solid ${C.borderGold}`,
          borderRadius: RADIUS.xxl, maxWidth: 660, width: '100%',
          maxHeight: '80vh', overflowY: 'auto',
          boxShadow: '0 24px 80px rgba(0,0,0,0.7)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div style={{
          padding: '16px 22px', borderBottom: `1px solid ${C.border}`,
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          background: C.bgHeader, borderRadius: `${RADIUS.xxl} ${RADIUS.xxl} 0 0`,
          position: 'sticky', top: 0, zIndex: 1,
        }}>
          <span style={{ fontFamily: FONT.sans, fontSize: 13, fontWeight: 700, color: C.textHigh }}>
            Full Disclaimer — Residual Edge
          </span>
          <button
            onClick={onClose}
            style={{
              background: 'rgba(255,255,255,0.07)', border: `1px solid ${C.border}`,
              borderRadius: RADIUS.sm, padding: '4px 10px', cursor: 'pointer',
              fontFamily: FONT.sans, fontSize: 11, color: C.textSub,
            }}
          >
            Close ✕
          </button>
        </div>

        {/* Content */}
        <div style={{ padding: '20px 22px 24px', display: 'flex', flexDirection: 'column', gap: 20 }}>
          {SECTIONS.map((sec) => (
            <div key={sec.heading}>
              <div style={{ fontSize: 12, fontWeight: 700, color: C.gold, marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                {sec.heading}
              </div>
              {sec.body && (
                <p style={{ fontSize: 12, color: C.textSub, lineHeight: 1.65, margin: 0, fontFamily: FONT.sans, whiteSpace: 'pre-line' }}>
                  {sec.body}
                </p>
              )}
              {sec.items && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {sec.items.map((item) => (
                    <div key={item.label} style={{ display: 'flex', gap: 8 }}>
                      <span style={{ fontSize: 11, fontWeight: 600, color: C.textMuted, fontFamily: FONT.mono, minWidth: 180, flexShrink: 0 }}>
                        {item.label}:
                      </span>
                      <span style={{ fontSize: 11, color: C.textSub, lineHeight: 1.5, fontFamily: FONT.sans }}>{item.text}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}

          <div style={{ borderTop: `1px solid ${C.border}`, paddingTop: 14, fontSize: 10.5, color: C.textVeryFaint, fontStyle: 'italic', fontFamily: FONT.sans }}>
            Residual Edge is a personal project. It is not affiliated with, endorsed by, or connected to NSE, BSE, SEBI, Zerodha, Upstox, Anthropic, or any financial institution.
          </div>
        </div>
      </div>
    </div>
  )
}
