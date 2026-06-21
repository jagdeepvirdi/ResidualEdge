import { Component, type ErrorInfo, type ReactNode } from 'react'
import { C, FONT, RADIUS } from '../theme'

interface Props {
  children: ReactNode
  fallback?: ReactNode
}

interface State {
  hasError: boolean
  error: Error | null
}

function DefaultFallback({ error }: { error: Error | null }) {
  return (
    <div style={{
      background: C.bgCard,
      borderRadius: RADIUS.lg,
      border: `1px solid rgba(239,68,68,0.35)`,
      padding: '18px 22px',
      display: 'flex',
      flexDirection: 'column',
      gap: 6,
    }}>
      <span style={{ fontSize: 13, fontWeight: 600, color: '#ef4444' }}>Panel error</span>
      <span style={{ fontSize: 11, fontFamily: FONT.mono, color: C.textDim, wordBreak: 'break-all' }}>
        {error?.message ?? 'Unknown render error'}
      </span>
    </div>
  )
}

export class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props)
    this.state = { hasError: false, error: null }
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[ErrorBoundary]', error, info.componentStack)
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback ?? <DefaultFallback error={this.state.error} />
    }
    return this.props.children
  }
}
