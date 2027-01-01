import { useState } from 'react'

type EmailDraft = {
  id: string
  to: string
  subject: string
  body: string
}

export function SidebarEmailDraftSection() {
  const [open, setOpen] = useState(false)
  const [to, setTo] = useState('')
  const [tone, setTone] = useState('professional')
  const [context, setContext] = useState('')
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState<EmailDraft | null>(null)
  const [error, setError] = useState<string | null>(null)

  const handleDraft = async () => {
    if (!context.trim()) return
    setBusy(true)
    setError(null)
    try {
      const res = await fetch('/api/email/draft', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ to: to.trim(), tone, context: context.trim() })
      })
      if (!res.ok) {
        const body = (await res.json().catch(() => ({}))) as { detail?: string }
        setError(body.detail || 'Failed to draft email')
      } else {
        const data = (await res.json()) as { draft?: EmailDraft }
        setDraft(data.draft || null)
      }
    } finally {
      setBusy(false)
    }
  }

  const mailtoHref = draft
    ? `mailto:${encodeURIComponent(draft.to || '')}?subject=${encodeURIComponent(draft.subject || '')}&body=${encodeURIComponent(draft.body || '')}`
    : '#'

  return (
    <div className="mt-2 border-t border-border/40 pt-2">
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        className="flex w-full items-center justify-between px-2 py-1 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-[#C9A84C] hover:opacity-90"
      >
        <span>Email Drafter</span>
        <span className="font-mono text-[0.65rem] text-muted-foreground">{open ? '−' : '+'}</span>
      </button>

      {open && (
        <div className="mt-1.5 space-y-1.5 px-2 text-[0.7rem]">
          <div className="flex gap-1">
            <input
              type="text"
              value={to}
              onChange={e => setTo(e.target.value)}
              placeholder="to@example.com"
              className="min-w-0 flex-1 rounded border border-[#C9A84C]/25 bg-[#080A0F] px-2 py-1 text-[0.7rem] text-[#F0F4FF] placeholder:text-[#8B9BB4]/60 focus:border-[#C9A84C] focus:outline-none"
            />
            <select
              value={tone}
              onChange={e => setTone(e.target.value)}
              className="rounded border border-border/40 bg-[#080A0F] px-1.5 py-1 text-[0.68rem] text-[#F0F4FF]"
            >
              <option value="professional">Pro</option>
              <option value="concise">Concise</option>
              <option value="friendly">Friendly</option>
              <option value="direct">Direct</option>
            </select>
          </div>

          <textarea
            rows={3}
            value={context}
            onChange={e => setContext(e.target.value)}
            placeholder="What should this email say?"
            className="w-full rounded border border-[#C9A84C]/25 bg-[#080A0F] p-1.5 text-[0.7rem] text-[#F0F4FF] placeholder:text-[#8B9BB4]/60 focus:border-[#C9A84C] focus:outline-none"
          />

          <button
            type="button"
            disabled={busy || !context.trim()}
            onClick={() => void handleDraft()}
            className="w-full rounded bg-[#C9A84C] py-1 text-[0.7rem] font-semibold text-[#0A0800] disabled:opacity-40"
          >
            {busy ? 'Drafting with Anthos...' : 'Draft Email'}
          </button>

          {error && <p className="text-[0.66rem] text-red-400">{error}</p>}

          {draft && (
            <div className="space-y-1 rounded border border-[#C9A84C]/25 bg-[#080A0F] p-2">
              {draft.subject && <p className="font-semibold text-[#F0F4FF]">{draft.subject}</p>}
              <pre className="max-h-32 overflow-auto whitespace-pre-wrap font-sans text-[0.68rem] text-[#8B9BB4]">
                {draft.body}
              </pre>
              <div className="flex gap-1 pt-1">
                <button
                  type="button"
                  onClick={() => void navigator.clipboard.writeText(`${draft.subject ? `Subject: ${draft.subject}\n\n` : ''}${draft.body}`)}
                  className="rounded border border-border/50 px-2 py-0.5 text-[0.64rem] text-[#F0F4FF] hover:border-[#C9A84C]"
                >
                  Copy
                </button>
                <a
                  href={mailtoHref}
                  className="rounded border border-[#C9A84C]/50 px-2 py-0.5 text-[0.64rem] text-[#C9A84C] hover:bg-[#C9A84C]/10"
                >
                  Open in Mail
                </a>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
