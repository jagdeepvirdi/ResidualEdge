import type { ReactNode } from 'react'

export function Banner({ tone, title, children }: { tone: 'warn' | 'error'; title: string; children: ReactNode }) {
  const color = tone === 'error' ? '#ff6b6b' : '#f7c75a'
  return (
    <div role="alert" style={{ border: `1px solid ${color}`, borderRadius: 10, padding: '12px 16px', background: 'rgba(0,0,0,0.25)', fontSize: 13 }}>
      <strong style={{ color, textTransform: 'uppercase', letterSpacing: '0.08em', marginRight: 12 }}>{title}</strong>
      {children}
    </div>
  )
}
