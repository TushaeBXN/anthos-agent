import { useEffect, useState } from 'react'

const THINKING_VERBS = [
  'forging',
  'sizing the field',
  'hammering plans',
  'tempering steel',
  'plotting impact',
  'raising the shield',
  'synthesizing',
  'deliberating',
  'connecting the dots',
  'crafting response'
] as const

export function ThinkingTicker({ busy }: { busy: boolean }) {
  const [index, setIndex] = useState(0)

  useEffect(() => {
    if (!busy) {
      setIndex(0)
      return
    }

    const timer = window.setInterval(() => {
      setIndex(prev => (prev + 1) % THINKING_VERBS.length)
    }, 2400)

    return () => window.clearInterval(timer)
  }, [busy])

  if (!busy) {
    return null
  }

  return (
    <div
      aria-live="polite"
      className="pointer-events-none absolute -top-8 left-3 z-20 inline-flex items-center gap-1.5 rounded-full border border-[#C9A84C]/35 bg-[#111520]/90 px-2.5 py-1 text-[11px] font-medium text-[#E6CFA0] shadow-[0_0_12px_rgba(201,168,76,0.2)] backdrop-blur-sm"
      role="status"
    >
      <svg
        aria-hidden="true"
        className="size-3.5 shrink-0 animate-pulse"
        fill="none"
        viewBox="0 0 64 64"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <linearGradient id="anthos-think-gold" x1="32" x2="32" y1="6" y2="58" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#E6CFA0" />
            <stop offset="55%" stopColor="#C9A84C" />
            <stop offset="100%" stopColor="#8A6E2F" />
          </linearGradient>
        </defs>
        <path d="M32 58V42C32 33 38 26 48 19" stroke="url(#anthos-think-gold)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="5" />
        <path d="M41 18.5L49 18L48.5 26" stroke="url(#anthos-think-gold)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="5" />
        <path d="M32 45C42 44 49 38 50 29" stroke="url(#anthos-think-gold)" strokeLinecap="round" strokeWidth="4.8" />
        <path d="M32 41C25 32 25 20 32 10C37 16 39 22 38 27" stroke="url(#anthos-think-gold)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="4.8" />
        <path d="M31 43C20 42 14 34 15 21C21 21 26 24 29 29" stroke="url(#anthos-think-gold)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="4.8" />
      </svg>
      <span>Anthos is {THINKING_VERBS[index]}…</span>
    </div>
  )
}
