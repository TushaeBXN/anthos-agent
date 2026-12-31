import { type CSSProperties, useCallback, useEffect, useState } from 'react'

import introCopyJsonl from './intro-copy.jsonl?raw'

type IntroCopy = {
  headline: string
  body: string
}

type IntroCopyRecord = IntroCopy & {
  personality: string
}

export type IntroProps = {
  personality?: string
  seed?: number
}

const NEUTRAL_PERSONALITIES = new Set(['', 'default', 'none', 'neutral'])

const FALLBACK_COPY: IntroCopy[] = [
  {
    headline: 'What are we moving today?',
    body: "Send a bug, branch, plan, or rough idea. I'll inspect the repo and turn it into the next concrete step."
  },
  {
    headline: "What's on your mind?",
    body: "Bring the code, question, or stuck part. I'll read the room before making changes."
  },
  {
    headline: 'What should Anthos look at?',
    body: "Send the task, failing path, or half-formed plan. I'll help turn it into action."
  },
  {
    headline: 'Where should we start?',
    body: "Bring the problem, goal, or file. I'll inspect first and keep the next step concrete."
  },
  {
    headline: 'What needs attention?',
    body: "Send the context you have. I'll help sort it into a plan or a fix."
  }
]

function normalizeKey(value?: string): string {
  return (value || '').trim().toLowerCase()
}

function titleize(value: string): string {
  return value
    .split(/[-_\s]+/)
    .filter(Boolean)
    .map(part => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

function isIntroCopyRecord(value: unknown): value is IntroCopyRecord {
  if (!value || typeof value !== 'object') {
    return false
  }

  const record = value as Record<string, unknown>

  return (
    typeof record.personality === 'string' &&
    typeof record.headline === 'string' &&
    typeof record.body === 'string' &&
    Boolean(record.personality.trim()) &&
    Boolean(record.headline.trim()) &&
    Boolean(record.body.trim())
  )
}

function parseIntroCopy(raw: string): Record<string, IntroCopy[]> {
  const byPersonality: Record<string, IntroCopy[]> = {}

  for (const line of raw.split(/\r?\n/)) {
    const trimmed = line.trim()

    if (!trimmed) {
      continue
    }

    try {
      const parsed: unknown = JSON.parse(trimmed)

      if (!isIntroCopyRecord(parsed)) {
        continue
      }

      const key = normalizeKey(parsed.personality)
      byPersonality[key] ??= []
      byPersonality[key].push({
        headline: parsed.headline.trim(),
        body: parsed.body.trim()
      })
    } catch {
      // Bad generated copy should not break the whole desktop app.
    }
  }

  return byPersonality
}

const INTRO_COPY_BY_PERSONALITY = parseIntroCopy(introCopyJsonl)

function neutralCopy(): IntroCopy[] {
  return INTRO_COPY_BY_PERSONALITY.none || INTRO_COPY_BY_PERSONALITY.default || FALLBACK_COPY
}

function fallbackCopyForPersonality(personalityKey: string): IntroCopy[] {
  if (NEUTRAL_PERSONALITIES.has(personalityKey)) {
    return neutralCopy()
  }

  const label = titleize(personalityKey)

  return [
    {
      headline: `${label} mode is on. What should we work on?`,
      body: "Send the task, file, or rough idea. I'll use your configured voice and keep the work grounded in this repo."
    },
    {
      headline: `What does ${label} Anthos need to see?`,
      body: "Bring the context or the stuck part. I'll adapt to your configured personality."
    },
    {
      headline: `${label} mode is ready.`,
      body: "Send the problem, file, or idea. I'll follow the personality you've configured."
    },
    {
      headline: `What should ${label} Anthos tackle?`,
      body: "Drop the task here. I'll keep the work grounded in the repo."
    },
    {
      headline: 'Where should we begin?',
      body: `Give me the context and I'll answer in ${label} mode.`
    }
  ]
}

function pickCopy(copies: IntroCopy[], seed = 0): IntroCopy {
  return copies[Math.abs(seed) % copies.length] || FALLBACK_COPY[0]
}

const WORDMARK = 'ANTHOS AGENT'

function resolveCopy(personality?: string, seed?: number): IntroCopy {
  const personalityKey = normalizeKey(personality)

  const copies = NEUTRAL_PERSONALITIES.has(personalityKey)
    ? INTRO_COPY_BY_PERSONALITY[personalityKey] || neutralCopy()
    : INTRO_COPY_BY_PERSONALITY[personalityKey] || fallbackCopyForPersonality(personalityKey)

  return pickCopy(copies, seed)
}

type LocalStatus = {
  ollama_running: boolean
  has_anthos_model: boolean
  recommended_model: string
  configured: boolean
  pulling: boolean
  pull_status: string
}

export function Intro({ personality, seed }: IntroProps) {
  const [mountSeed] = useState(() => Math.floor(Math.random() * 100000))
  const [localStatus, setLocalStatus] = useState<LocalStatus | null>(null)
  const [busy, setBusy] = useState(false)
  const copy = resolveCopy(personality, mountSeed + (seed ?? 0))

  const refreshLocalStatus = useCallback(async () => {
    try {
      const res = await fetch('/api/local/status')
      if (res.ok) {
        setLocalStatus((await res.json()) as LocalStatus)
      }
    } catch {
      // Non-fatal: desktop works even if local status endpoint is unavailable.
    }
  }, [])

  useEffect(() => {
    void refreshLocalStatus()
  }, [refreshLocalStatus])

  useEffect(() => {
    if (!localStatus?.pulling) return
    const id = window.setInterval(() => void refreshLocalStatus(), 3000)
    return () => window.clearInterval(id)
  }, [localStatus?.pulling, refreshLocalStatus])

  const handleOneClickSetup = async (pull: boolean) => {
    setBusy(true)
    try {
      await fetch('/api/local/setup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pull })
      })
      await refreshLocalStatus()
    } finally {
      setBusy(false)
    }
  }

  const needsSetup =
    localStatus !== null &&
    (!localStatus.ollama_running || !localStatus.has_anthos_model || !localStatus.configured || localStatus.pulling)

  return (
    <div
      className="pointer-events-none flex w-full min-w-0 flex-col items-center justify-center px-0.5 py-6 text-center text-muted-foreground sm:px-6 lg:px-8"
      data-slot="aui_intro"
    >
      <div className="w-full min-w-0">
        <p
          aria-label={WORDMARK}
          className="fit-text mx-auto mb-1 w-[calc(100%-1rem)] font-['Barlow_Condensed'] font-bold uppercase leading-[0.9] tracking-[0.05em] text-midground mix-blend-plus-lighter dark:text-foreground/90"
          style={{ '--fit-min': '2.75rem' } as CSSProperties}
        >
          <span>
            <span>{WORDMARK}</span>
          </span>
          <span aria-hidden="true">{WORDMARK}</span>
        </p>

        <p className="m-0 text-center leading-normal tracking-tight">
          {copy.body}{' '}
          <svg
            viewBox="0 0 64 64"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            className="inline-block h-4 w-4 align-[-2px]"
            aria-hidden="true"
          >
            <defs>
              <linearGradient id="anthos-intro-gold" x1="32" y1="6" x2="32" y2="58" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stopColor="#E6CFA0" />
                <stop offset="55%" stopColor="#C9A84C" />
                <stop offset="100%" stopColor="#8A6E2F" />
              </linearGradient>
            </defs>
            <path d="M32 58V42C32 33 38 26 48 19" stroke="url(#anthos-intro-gold)" strokeWidth="4.2" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M41 18.5L49 18L48.5 26" stroke="url(#anthos-intro-gold)" strokeWidth="4.2" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M32 45C42 44 49 38 50 29" stroke="url(#anthos-intro-gold)" strokeWidth="4" strokeLinecap="round" />
            <path d="M32 41C25 32 25 20 32 10C37 16 39 22 38 27" stroke="url(#anthos-intro-gold)" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M31 43C20 42 14 34 15 21C21 21 26 24 29 29" stroke="url(#anthos-intro-gold)" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </p>

        {needsSetup && localStatus && (
          <div className="pointer-events-auto mx-auto mt-5 flex max-w-md flex-col items-center gap-2.5 rounded-lg border border-[#C9A84C]/30 bg-[#111520]/90 px-4 py-3 text-xs text-[#F0F4FF]">
            {!localStatus.ollama_running ? (
              <>
                <span className="text-[#8B9BB4]">
                  Local Ollama not detected on port 11434. Start Ollama to run Anthos 1.6 locally at $0/mo.
                </span>
                <button
                  type="button"
                  onClick={() => void refreshLocalStatus()}
                  className="rounded border border-[#C9A84C]/50 px-3 py-1 font-medium text-[#C9A84C] hover:bg-[#C9A84C]/10"
                >
                  Retry Detection
                </button>
              </>
            ) : localStatus.pulling ? (
              <span className="font-mono text-[#C9A84C]">{localStatus.pull_status || 'Pulling Anthos 1.6...'}</span>
            ) : !localStatus.has_anthos_model ? (
              <>
                <span className="text-[#8B9BB4]">
                  Ollama is ready. Install <strong className="text-[#F0F4FF]">Anthos 1.6 (8B VL)</strong> locally in one click.
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleOneClickSetup(true)}
                  className="rounded bg-[#C9A84C] px-3.5 py-1.5 font-semibold text-[#0A0800] hover:opacity-90 disabled:opacity-50"
                >
                  {busy ? 'Starting...' : 'Install Anthos 1.6 (8B VL)'}
                </button>
              </>
            ) : (
              <>
                <span className="text-[#8B9BB4]">
                  Apply fast local defaults (8K context, lean 13-tool stack) for your installed Anthos model.
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleOneClickSetup(false)}
                  className="rounded bg-[#C9A84C] px-3.5 py-1.5 font-semibold text-[#0A0800] hover:opacity-90 disabled:opacity-50"
                >
                  {busy ? 'Applying...' : 'Apply Local Defaults'}
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
