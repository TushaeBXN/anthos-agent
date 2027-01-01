import { useCallback, useEffect, useState } from 'react'

import { DisclosureCaret } from '@/components/ui/disclosure-caret'

interface SquadSummary {
  id: string
  title: string
  goal: string
  members: string[]
  status: string
  message_count: number
}

interface SquadMessage {
  id: string
  sender: string
  kind: string
  content: string
  timestamp: number
}

interface SquadDetail extends SquadSummary {
  messages: SquadMessage[]
  decision: { summary: string; rationale: string; decided_by: string } | null
}

export function SidebarSquadSection() {
  const [open, setOpen] = useState(false)
  const [squads, setSquads] = useState<SquadSummary[]>([])
  const [activeSquad, setActiveSquad] = useState<SquadDetail | null>(null)
  const [newTitle, setNewTitle] = useState('')
  const [newGoal, setNewGoal] = useState('')
  const [replyText, setReplyText] = useState('')
  const [busy, setBusy] = useState(false)

  const refresh = useCallback(async () => {
    try {
      const res = await fetch('/api/squads')
      if (!res.ok) return
      const data = (await res.json()) as { squads?: SquadSummary[] }
      setSquads(data.squads || [])
    } catch {
      // Non-fatal while gateway initializes
    }
  }, [])

  const openSquad = useCallback(async (id: string) => {
    try {
      const res = await fetch(`/api/squads/${encodeURIComponent(id)}`)
      if (!res.ok) return
      const data = (await res.json()) as { squad?: SquadDetail }
      if (data.squad) setActiveSquad(data.squad)
    } catch {
      // Non-fatal
    }
  }, [])

  useEffect(() => {
    if (open) void refresh()
  }, [open, refresh])

  const handleCreate = async () => {
    if (!newTitle.trim()) return
    setBusy(true)
    try {
      const res = await fetch('/api/squads', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: newTitle.trim(), goal: newGoal.trim() })
      })
      if (res.ok) {
        const data = (await res.json()) as { squad?: SquadDetail }
        setNewTitle('')
        setNewGoal('')
        await refresh()
        if (data.squad) setActiveSquad(data.squad)
      }
    } finally {
      setBusy(false)
    }
  }

  const handlePost = async () => {
    if (!activeSquad || !replyText.trim()) return
    setBusy(true)
    try {
      const res = await fetch(`/api/squads/${encodeURIComponent(activeSquad.id)}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sender: 'user', content: replyText.trim(), kind: 'update' })
      })
      if (res.ok) {
        setReplyText('')
        await openSquad(activeSquad.id)
        await refresh()
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="shrink-0 px-2 py-1">
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        className="flex w-full items-center justify-between rounded px-1.5 py-1 text-left text-[11px] font-medium uppercase tracking-wider text-muted-foreground hover:bg-muted/40 hover:text-foreground"
      >
        <span className="flex items-center gap-1.5">
          <DisclosureCaret open={open} />
          <span>Squad Chat</span>
        </span>
        {squads.length > 0 && <span className="text-[10px] opacity-70">{squads.length}</span>}
      </button>

      {open && (
        <div className="mt-1.5 space-y-2 rounded-md border border-border/40 bg-background/40 p-2 text-xs">
          {!activeSquad ? (
            <>
              <div className="space-y-1">
                <input
                  type="text"
                  value={newTitle}
                  onChange={e => setNewTitle(e.target.value)}
                  placeholder="New squad chat title..."
                  className="w-full rounded border border-border/50 bg-background px-2 py-1 text-[11px] text-foreground outline-none focus:border-[#C9A84C]"
                />
                <input
                  type="text"
                  value={newGoal}
                  onChange={e => setNewGoal(e.target.value)}
                  placeholder="Shared goal (optional)"
                  className="w-full rounded border border-border/50 bg-background px-2 py-1 text-[11px] text-foreground outline-none focus:border-[#C9A84C]"
                />
                <button
                  type="button"
                  disabled={busy || !newTitle.trim()}
                  onClick={() => void handleCreate()}
                  className="w-full rounded bg-[#C9A84C] px-2 py-1 text-[11px] font-semibold text-[#0A0800] hover:opacity-90 disabled:opacity-50"
                >
                  Create Squad Chat
                </button>
              </div>

              {squads.length > 0 && (
                <div className="max-h-36 space-y-1 overflow-y-auto pt-1">
                  {squads.map(s => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => void openSquad(s.id)}
                      className="flex w-full items-center justify-between rounded px-2 py-1 text-left text-[11px] hover:bg-muted/50"
                    >
                      <span className="truncate font-medium text-foreground">{s.title}</span>
                      <span className="ml-2 shrink-0 text-[10px] text-muted-foreground">
                        {s.status === 'decided' ? 'Decided' : `${s.message_count} msgs`}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="truncate font-semibold text-foreground">{activeSquad.title}</span>
                <button
                  type="button"
                  onClick={() => setActiveSquad(null)}
                  className="text-[10px] text-muted-foreground hover:text-foreground"
                >
                  Back
                </button>
              </div>
              <div className="max-h-40 space-y-1.5 overflow-y-auto rounded bg-background/60 p-1.5">
                {activeSquad.messages.map(m => (
                  <div key={m.id} className="rounded bg-muted/30 px-2 py-1 text-[11px]">
                    <div className="flex items-center justify-between text-[10px] text-[#C9A84C]">
                      <span className="font-semibold">{m.sender}</span>
                      <span className="uppercase opacity-75">{m.kind}</span>
                    </div>
                    <p className="mt-0.5 whitespace-pre-wrap text-foreground/90">{m.content}</p>
                  </div>
                ))}
              </div>
              <div className="flex gap-1">
                <input
                  type="text"
                  value={replyText}
                  onChange={e => setReplyText(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === 'Enter') void handlePost()
                  }}
                  placeholder="Message the squad..."
                  className="min-w-0 flex-1 rounded border border-border/50 bg-background px-2 py-1 text-[11px] text-foreground outline-none focus:border-[#C9A84C]"
                />
                <button
                  type="button"
                  disabled={busy || !replyText.trim()}
                  onClick={() => void handlePost()}
                  className="rounded bg-[#C9A84C] px-2 py-1 text-[11px] font-semibold text-[#0A0800] hover:opacity-90 disabled:opacity-50"
                >
                  Send
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
