import { useCallback, useEffect, useState } from 'react'

type DocSummary = {
  id: string
  title: string
  signed: boolean
  signature_valid: boolean
  signer: string
}

export function SidebarDocumentsSection() {
  const [open, setOpen] = useState(false)
  const [docs, setDocs] = useState<DocSummary[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [signerName, setSignerName] = useState('')
  const [statusMsg, setStatusMsg] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      const res = await fetch('/api/documents')
      if (!res.ok) return
      const data = (await res.json()) as { documents?: DocSummary[] }
      setDocs(Array.isArray(data.documents) ? data.documents : [])
    } catch {
      // Non-fatal if backend unavailable.
    }
  }, [])

  useEffect(() => {
    if (open) void refresh()
  }, [open, refresh])

  const handleOpenDoc = async (id: string) => {
    const res = await fetch(`/api/documents/${encodeURIComponent(id)}`)
    if (!res.ok) return
    const data = (await res.json()) as { id: string; content: string; signed: boolean; signature_valid: boolean }
    setActiveId(data.id)
    setTitle(data.id)
    setContent(data.content)
    setStatusMsg(data.signed ? (data.signature_valid ? '✓ Signed & verified' : '✗ Modified after signing') : null)
  }

  const handleSave = async () => {
    const target = (activeId || title).trim()
    if (!target) return
    const res = await fetch('/api/documents', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: target, content })
    })
    if (res.ok) {
      const data = (await res.json()) as { id: string }
      setActiveId(data.id)
      setTitle(data.id)
      setStatusMsg('Saved')
      await refresh()
    }
  }

  const handleSign = async () => {
    const target = (activeId || title).trim()
    if (!target || !signerName.trim()) {
      setStatusMsg('Enter a document title and signer name first.')
      return
    }
    await handleSave()
    const res = await fetch(`/api/documents/${encodeURIComponent(target)}/sign`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ signer_name: signerName.trim() })
    })
    if (res.ok) {
      setStatusMsg(`✓ Signed by ${signerName.trim()}`)
      await refresh()
    }
  }

  const handleVerify = async (id: string) => {
    const res = await fetch(`/api/documents/${encodeURIComponent(id)}/verify`)
    if (!res.ok) return
    const data = (await res.json()) as { valid: boolean; reason: string }
    setStatusMsg(data.valid ? `✓ ${data.reason}` : `✗ ${data.reason}`)
  }

  return (
    <div className="mt-2 border-t border-border/40 pt-2">
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        className="flex w-full items-center justify-between px-2 py-1 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-[#C9A84C] hover:opacity-90"
      >
        <span>Documents &amp; Sign</span>
        <span className="font-mono text-[0.65rem] text-muted-foreground">{open ? '−' : '+'}</span>
      </button>

      {open && (
        <div className="mt-1.5 space-y-2 px-2 text-[0.7rem]">
          <input
            type="text"
            value={title}
            onChange={e => {
              setTitle(e.target.value)
              setActiveId(null)
            }}
            placeholder="document-title"
            className="w-full rounded border border-[#C9A84C]/25 bg-[#080A0F] px-2 py-1 text-[0.72rem] text-[#F0F4FF] placeholder:text-[#8B9BB4]/60 focus:border-[#C9A84C] focus:outline-none"
          />
          <textarea
            rows={3}
            value={content}
            onChange={e => setContent(e.target.value)}
            placeholder="Write or paste document content..."
            className="w-full rounded border border-[#C9A84C]/25 bg-[#080A0F] p-1.5 font-mono text-[0.68rem] text-[#F0F4FF] placeholder:text-[#8B9BB4]/60 focus:border-[#C9A84C] focus:outline-none"
          />
          <div className="flex gap-1">
            <input
              type="text"
              value={signerName}
              onChange={e => setSignerName(e.target.value)}
              placeholder="Signer name"
              className="min-w-0 flex-1 rounded border border-border/40 bg-[#080A0F] px-2 py-1 text-[0.7rem] text-[#F0F4FF] placeholder:text-[#8B9BB4]/60 focus:border-[#C9A84C] focus:outline-none"
            />
            <button
              type="button"
              onClick={() => void handleSave()}
              className="rounded border border-border/50 px-2 py-1 text-[0.66rem] text-[#F0F4FF] hover:border-[#C9A84C]/60"
            >
              Save
            </button>
            <button
              type="button"
              onClick={() => void handleSign()}
              className="rounded bg-[#C9A84C] px-2 py-1 text-[0.66rem] font-semibold text-[#0A0800]"
            >
              Sign
            </button>
          </div>

          {statusMsg && <p className="font-mono text-[0.65rem] text-[#C9A84C]">{statusMsg}</p>}

          {docs.length > 0 && (
            <ul className="space-y-1">
              {docs.map(doc => (
                <li
                  key={doc.id}
                  className="flex items-center justify-between gap-1 rounded border border-border/40 bg-[#151B2E]/60 px-2 py-1"
                >
                  <button
                    type="button"
                    onClick={() => void handleOpenDoc(doc.id)}
                    className="min-w-0 truncate text-left font-mono text-[0.68rem] text-[#F0F4FF] hover:text-[#C9A84C]"
                  >
                    {doc.id}
                    {doc.signed && (
                      <span className={`ml-1 text-[0.62rem] ${doc.signature_valid ? 'text-[#C9A84C]' : 'text-red-400'}`}>
                        {doc.signature_valid ? '✓' : '✗'}
                      </span>
                    )}
                  </button>
                  {doc.signed && (
                    <button
                      type="button"
                      onClick={() => void handleVerify(doc.id)}
                      className="shrink-0 rounded border border-border/50 px-1.5 py-0.5 text-[0.6rem] text-[#8B9BB4] hover:text-[#F0F4FF]"
                    >
                      Verify
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
