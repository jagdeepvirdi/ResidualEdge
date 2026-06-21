import { useState, useEffect } from 'react'

function fmt(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

export function useClock(): string {
  const [clock, setClock] = useState(() => fmt(new Date()))
  useEffect(() => {
    const id = setInterval(() => setClock(fmt(new Date())), 1000)
    return () => clearInterval(id)
  }, [])
  return clock
}
