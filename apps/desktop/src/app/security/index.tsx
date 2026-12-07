import type * as React from 'react'
import { useCallback, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Codicon } from '@/components/ui/codicon'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'
import { notify } from '@/store/notifications'

import { PAGE_INSET_X } from '../layout-constants'
import type { SetStatusbarItemGroup } from '../shell/statusbar-controls'

interface SecurityViewProps {
  setStatusbarItemGroup?: SetStatusbarItemGroup
}

const TRACKS = [
  { id: 'injection', label: 'Injection', icon: 'debug-alt', desc: 'SQL, command, path traversal, template injection' },
  {
    id: 'authn-authz',
    label: 'Auth',
    icon: 'lock',
    desc: 'Authentication bypass, insecure JWT, privilege escalation'
  },
  {
    id: 'sensitive-data',
    label: 'Sensitive data',
    icon: 'eye-closed',
    desc: 'Secrets in source, insecure storage, cleartext transmission'
  },
  {
    id: 'unsafe-ops',
    label: 'Unsafe ops',
    icon: 'warning',
    desc: 'Deserialization, eval/exec, unsafe reflection, SSRF'
  },
  { id: 'web-api', label: 'Web / API', icon: 'globe', desc: 'XSS, CSRF, open redirect, API key exposure, CORS' }
] as const

export function SecurityView({ setStatusbarItemGroup: _ }: SecurityViewProps) {
  const { t } = useI18n()
  const s = t.security
  const [scanning, setScanning] = useState(false)
  const [selectedTracks, setSelectedTracks] = useState<Set<string>>(new Set(TRACKS.map(tr => tr.id)))

  const toggleTrack = useCallback((id: string) => {
    setSelectedTracks(prev => {
      const next = new Set(prev)

      if (next.has(id)) {
        next.delete(id)
      } else {
        next.add(id)
      }

      return next
    })
  }, [])

  const startScan = useCallback(() => {
    if (selectedTracks.size === 0) {
      return
    }

    setScanning(true)
    notify(s.scanStarted)
    // The actual scan is invoked via the Hermes Security skill in chat.
    // This button opens a new session pre-seeded with the /security command.
    window.dispatchEvent(
      new CustomEvent('anthos:start-security-scan', {
        detail: { tracks: [...selectedTracks] }
      })
    )
    setScanning(false)
  }, [selectedTracks, s.scanStarted])

  return (
    <div className={cn('flex h-full flex-col gap-6 overflow-y-auto px-6 py-6', PAGE_INSET_X)}>
      <div className="flex flex-col gap-1">
        <h1 className="text-lg font-semibold">{s.title}</h1>
        <p className="text-sm text-(--ui-text-secondary)">{s.subtitle}</p>
      </div>

      <section className="flex flex-col gap-3">
        <h2 className="text-xs font-semibold uppercase tracking-widest text-(--ui-text-tertiary)">{s.tracksHeading}</h2>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {TRACKS.map(track => {
            const active = selectedTracks.has(track.id)

            return (
              <button
                className={cn(
                  'flex items-start gap-3 rounded-lg border p-3 text-left transition-colors',
                  active
                    ? 'border-(--ui-stroke-secondary) bg-(--ui-control-active-background)'
                    : 'border-(--ui-stroke-tertiary) bg-(--ui-surface-background) opacity-60 hover:opacity-100'
                )}
                key={track.id}
                onClick={() => toggleTrack(track.id)}
                type="button"
              >
                <Codicon
                  className={cn('mt-0.5 shrink-0', active ? 'text-foreground' : 'text-(--ui-text-tertiary)')}
                  name={track.icon}
                  size="1rem"
                />
                <div className="min-w-0">
                  <div className="text-sm font-medium">{track.label}</div>
                  <div className="mt-0.5 text-xs text-(--ui-text-secondary)">{track.desc}</div>
                </div>
              </button>
            )
          })}
        </div>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-xs font-semibold uppercase tracking-widest text-(--ui-text-tertiary)">{s.phasesHeading}</h2>
        <ol className="grid gap-2">
          {[s.phase1, s.phase2, s.phase3, s.phase4, s.phase5].map((label, i) => (
            <li className="flex items-center gap-3 text-sm" key={i}>
              <span className="grid size-5 shrink-0 place-items-center rounded-full bg-(--ui-control-active-background) text-[0.6875rem] font-semibold text-(--ui-text-secondary)">
                {i + 1}
              </span>
              <span>{label}</span>
            </li>
          ))}
        </ol>
      </section>

      <div className="flex items-center gap-3 pt-2">
        <Button disabled={scanning || selectedTracks.size === 0} onClick={startScan} size="sm">
          <Codicon className="mr-1.5" name="play" size="0.875rem" />
          {scanning ? s.scanning : s.startScan}
        </Button>
        <span className="text-xs text-(--ui-text-tertiary)">{s.startScanHint}</span>
      </div>

      <section className="flex flex-col gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-widest text-(--ui-text-tertiary)">{s.outputHeading}</h2>
        <div className="rounded-lg border border-(--ui-stroke-tertiary) bg-(--ui-surface-background) p-4 text-sm text-(--ui-text-secondary)">
          {s.outputHint}
        </div>
      </section>
    </div>
  )
}
