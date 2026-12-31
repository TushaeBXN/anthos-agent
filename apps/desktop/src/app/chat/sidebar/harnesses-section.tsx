import { useCallback, useEffect, useState } from 'react'

type HarnessItem = {
  id: string
  label: string
  installed: boolean
  path: string
}

type SandboxItem = {
  id: string
  label: string
  available: boolean
  active: boolean
}

export function SidebarHarnessesSection() {
  const [open, setOpen] = useState(false)
  const [harnesses, setHarnesses] = useState<HarnessItem[]>([])
  const [sandboxes, setSandboxes] = useState<SandboxItem[]>([])
  const [saving, setSaving] = useState(false)

  const refresh = useCallback(async () => {
    try {
      const [hRes, sRes] = await Promise.all([fetch('/api/harnesses'), fetch('/api/sandboxes')])
      if (hRes.ok) {
        const hData = (await hRes.json()) as { harnesses?: HarnessItem[] }
        setHarnesses(Array.isArray(hData.harnesses) ? hData.harnesses : [])
      }
      if (sRes.ok) {
        const sData = (await sRes.json()) as { sandboxes?: SandboxItem[] }
        setSandboxes(Array.isArray(sData.sandboxes) ? sData.sandboxes : [])
      }
    } catch {
      // Non-fatal if backend unavailable.
    }
  }, [])

  useEffect(() => {
    if (open) void refresh()
  }, [open, refresh])

  const handleSelectSandbox = async (backend: string) => {
    setSaving(true)
    try {
      const res = await fetch('/api/sandboxes/select', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ backend })
      })
      if (res.ok) await refresh()
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mt-2 border-t border-border/40 pt-2">
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        className="flex w-full items-center justify-between px-2 py-1 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-[#C9A84C] hover:opacity-90"
      >
        <span>Harnesses &amp; Sandboxes</span>
        <span className="font-mono text-[0.65rem] text-muted-foreground">{open ? '−' : '+'}</span>
      </button>

      {open && (
        <div className="mt-1.5 space-y-2.5 px-2 text-[0.7rem]">
          <div>
            <p className="mb-1 font-mono text-[0.62rem] uppercase tracking-wider text-muted-foreground">Harnesses</p>
            <div className="flex flex-wrap gap-1">
              {harnesses.map(h => (
                <span
                  key={h.id}
                  title={h.installed ? h.path : 'Not installed'}
                  className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[0.64rem] ${
                    h.installed
                      ? 'border-[#C9A84C]/40 bg-[#151B2E] text-[#F0F4FF]'
                      : 'border-border/30 bg-transparent text-muted-foreground/50'
                  }`}
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${h.installed ? 'bg-[#C9A84C]' : 'bg-muted-foreground/40'}`} />
                  {h.label}
                </span>
              ))}
            </div>
          </div>

          <div>
            <p className="mb-1 font-mono text-[0.62rem] uppercase tracking-wider text-muted-foreground">Sandbox Backend</p>
            <div className="flex flex-wrap gap-1">
              {sandboxes.map(sb => (
                <button
                  key={sb.id}
                  type="button"
                  disabled={saving}
                  onClick={() => void handleSelectSandbox(sb.id)}
                  className={`rounded border px-1.5 py-0.5 font-mono text-[0.64rem] transition-colors ${
                    sb.active
                      ? 'border-[#C9A84C] bg-[#C9A84C] font-semibold text-[#0A0800]'
                      : 'border-border/40 bg-[#151B2E]/60 text-[#8B9BB4] hover:border-[#C9A84C]/50 hover:text-[#F0F4FF]'
                  }`}
                >
                  {sb.id}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
