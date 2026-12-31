import { useCallback, useEffect, useState } from 'react'

type WorktreeItem = {
  path: string
  branch?: string
  head?: string
  is_main?: boolean
  dirty_files?: number
}

export function SidebarWorktreesSection() {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<WorktreeItem[]>([])
  const [creating, setCreating] = useState(false)
  const [newName, setNewName] = useState('')
  const [diffText, setDiffText] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      const res = await fetch('/api/worktrees')
      if (!res.ok) return
      const data = (await res.json()) as { worktrees?: WorktreeItem[] }
      setItems(Array.isArray(data.worktrees) ? data.worktrees : [])
      setError(null)
    } catch {
      // Non-fatal if not in a git repo or backend unavailable.
    }
  }, [])

  useEffect(() => {
    if (open) void refresh()
  }, [open, refresh])

  const handleCreate = async () => {
    const trimmed = newName.trim()
    if (!trimmed) return
    setCreating(true)
    setError(null)
    try {
      const res = await fetch('/api/worktrees', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: trimmed })
      })
      if (!res.ok) {
        const body = (await res.json().catch(() => ({}))) as { detail?: string }
        setError(body.detail || 'Failed to create worktree')
      } else {
        setNewName('')
        await refresh()
      }
    } finally {
      setCreating(false)
    }
  }

  const handleDiff = async (path: string) => {
    try {
      const res = await fetch(`/api/worktrees/diff?path=${encodeURIComponent(path)}`)
      if (!res.ok) return
      const data = (await res.json()) as { status?: string[]; diff_stat?: string }
      const lines = [...(data.status || []), data.diff_stat || ''].filter(Boolean)
      setDiffText(lines.length ? lines.join('\n') : 'Clean worktree (no uncommitted changes).')
    } catch {
      setDiffText('Unable to load diff.')
    }
  }

  const handleRemove = async (path: string) => {
    try {
      const res = await fetch(`/api/worktrees?path=${encodeURIComponent(path)}&delete_branch=true`, {
        method: 'DELETE'
      })
      if (res.ok) {
        setDiffText(null)
        await refresh()
      }
    } catch {
      // ignore
    }
  }

  return (
    <div className="mt-3 border-t border-border/40 pt-2.5">
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        className="flex w-full items-center justify-between px-2 py-1 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-[#C9A84C] hover:opacity-90"
      >
        <span>Worktrees</span>
        <span className="font-mono text-[0.65rem] text-muted-foreground">{open ? '−' : '+'}</span>
      </button>

      {open && (
        <div className="mt-1.5 space-y-1.5 px-2">
          <div className="flex gap-1">
            <input
              type="text"
              value={newName}
              onChange={e => setNewName(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter') void handleCreate()
              }}
              placeholder="new-branch-task"
              className="min-w-0 flex-1 rounded border border-[#C9A84C]/25 bg-[#080A0F] px-2 py-1 text-[0.72rem] text-[#F0F4FF] placeholder:text-[#8B9BB4]/60 focus:border-[#C9A84C] focus:outline-none"
            />
            <button
              type="button"
              disabled={creating || !newName.trim()}
              onClick={() => void handleCreate()}
              className="rounded bg-[#C9A84C] px-2 py-1 text-[0.7rem] font-semibold text-[#0A0800] disabled:opacity-40"
            >
              Add
            </button>
          </div>

          {error && <p className="text-[0.68rem] text-red-400">{error}</p>}

          {items.length === 0 ? (
            <p className="text-[0.7rem] text-muted-foreground">No git worktrees detected.</p>
          ) : (
            <ul className="space-y-1">
              {items.map(wt => (
                <li
                  key={wt.path}
                  className="flex items-center justify-between gap-1 rounded border border-border/40 bg-[#151B2E]/60 px-2 py-1 text-[0.7rem]"
                >
                  <div className="min-w-0 truncate">
                    <span className="font-mono text-[#F0F4FF]">{wt.branch || wt.head || 'detached'}</span>
                    {Boolean(wt.dirty_files) && (
                      <span className="ml-1.5 font-mono text-[0.62rem] text-[#C9A84C]">
                        • {wt.dirty_files}
                      </span>
                    )}
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <button
                      type="button"
                      onClick={() => void handleDiff(wt.path)}
                      className="rounded border border-border/50 px-1.5 py-0.5 text-[0.62rem] text-[#8B9BB4] hover:text-[#F0F4FF]"
                    >
                      Diff
                    </button>
                    {!wt.is_main && (
                      <button
                        type="button"
                        onClick={() => void handleRemove(wt.path)}
                        className="rounded border border-red-500/30 px-1.5 py-0.5 text-[0.62rem] text-red-400 hover:bg-red-500/10"
                      >
                        ×
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}

          {diffText && (
            <pre className="max-h-28 overflow-auto rounded border border-[#C9A84C]/25 bg-[#080A0F] p-1.5 font-mono text-[0.65rem] text-[#8B9BB4]">
              {diffText}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}
