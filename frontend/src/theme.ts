// Design tokens extracted from ResidualEdge.dc.html

export const C = {
  // Backgrounds
  bgRoot:    '#0b1f3a',
  bgCard:    '#0e2647',
  bgInset:   '#071630',
  bgHeader:  '#122d53',

  // Accent gold
  gold:      '#f0b429',
  goldLight: '#f7c75a',
  goldDark:  '#d99a16',

  // Text hierarchy
  textPrimary:   '#ffffff',
  textHigh:      '#dce6f5',
  textMid:       '#c4d2e6',
  textSub:       '#8ea3c2',
  textMuted:     '#9fb2cc',
  textDim:       '#7d93b2',
  textFaint:     '#6f87a8',
  textVeryFaint: '#5d7393',
  textLog:       '#46618a',

  // Status
  green:   '#34d27b',
  yellow:  '#f0b429',
  red:     '#ff6b6b',

  // Borders
  border:       'rgba(255,255,255,0.07)',
  borderLight:  'rgba(255,255,255,0.06)',
  borderBright: 'rgba(255,255,255,0.08)',

  // Accent borders (used in cards)
  borderGoldFaint: 'rgba(240,180,41,0.28)',
  borderGold:      'rgba(240,180,41,0.5)',
} as const

export const FONT = {
  sans: "Inter, system-ui, sans-serif",
  mono: "'JetBrains Mono', monospace",
} as const

export const RADIUS = {
  sm:  '8px',
  md:  '10px',
  lg:  '12px',
  xl:  '14px',
  xxl: '16px',
} as const
