import { useState } from 'react'

import { validateProviderCredential } from '@/anthos'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useI18n } from '@/i18n'
import { ChevronLeft, ChevronRight, Loader2 } from '@/lib/icons'
import { cn } from '@/lib/utils'

// Servers that run open-weight models and speak the OpenAI-compatible API.
export const OPEN_MODEL_RUNTIMES = [
  {
    id: 'ollama',
    name: 'Ollama',
    formats: 'GGUF',
    url: 'http://127.0.0.1:11434/v1',
    command: 'ollama pull hf.co/<user>/<repo>-GGUF:Q4_K_M'
  },
  {
    id: 'lmstudio',
    name: 'LM Studio',
    formats: 'GGUF · MLX',
    url: 'http://127.0.0.1:1234/v1',
    command: 'lms load <model> --context-length 65536 && lms server start'
  },
  {
    id: 'mlx',
    name: 'MLX server',
    formats: 'MLX · Apple Silicon',
    url: 'http://127.0.0.1:8080/v1',
    command: 'mlx_lm.server --model mlx-community/<model>'
  },
  {
    id: 'llamacpp',
    name: 'llama.cpp',
    formats: 'GGUF',
    url: 'http://127.0.0.1:8080/v1',
    command: 'llama-server -hf <user>/<repo>-GGUF -c 65536 --jinja'
  },
  { id: 'custom', name: 'Other server', formats: 'vLLM, SGLang, …', url: '', command: '' }
] as const

type Runtime = (typeof OPEN_MODEL_RUNTIMES)[number]

export function OpenModelsRow({ onClick }: { onClick: () => void }) {
  const { t } = useI18n()

  return (
    <button
      className="group flex w-full items-center justify-between gap-4 rounded-[8px] bg-primary/[0.06] px-3 py-2.5 text-left transition-colors hover:bg-primary/10"
      onClick={onClick}
      type="button"
    >
      <div className="min-w-0">
        <span className="text-[length:var(--conversation-text-font-size)] font-semibold">
          {t.onboarding.openModels.title}
        </span>
        <p className="mt-1 text-xs leading-5 text-muted-foreground">{t.onboarding.openModels.pitch}</p>
      </div>
      <ChevronRight className="size-4 shrink-0 text-primary transition group-hover:translate-x-0.5" />
    </button>
  )
}

export function OpenModelsForm({
  onBack,
  onConnect,
  onHuggingFace
}: {
  onBack?: () => void
  onConnect: (baseUrl: string, apiKey: string, model: string) => Promise<{ message?: string; ok: boolean }>
  onHuggingFace: () => void
}) {
  const { t } = useI18n()
  const copy = t.onboarding.openModels
  const [runtime, setRuntime] = useState<Runtime>(OPEN_MODEL_RUNTIMES[0])
  const [url, setUrl] = useState<string>(OPEN_MODEL_RUNTIMES[0].url)
  const [apiKey, setApiKey] = useState('')
  const [models, setModels] = useState<string[]>([])
  const [model, setModel] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<null | string>(null)

  // Anything that changes the server invalidates the list read from it.
  const reset = () => {
    setModels([])
    setModel('')
    setError(null)
  }

  const pick = (next: Runtime) => {
    setRuntime(next)
    setUrl(next.url)
    reset()
  }

  const findModels = async () => {
    const probe = await validateProviderCredential('OPENAI_BASE_URL', url.trim(), apiKey.trim())

    if (!probe.ok) {
      setError(probe.message || copy.unreachable)

      return
    }

    const found = probe.models ?? []
    setModels(found)
    setModel(found[0] ?? '')

    if (found.length === 0) {
      setError(copy.noModels)
    }
  }

  const connect = async () => {
    const result = await onConnect(url.trim(), apiKey.trim(), model)

    if (!result.ok) {
      setError(result.message ?? t.onboarding.couldNotSave)
    }
  }

  const submit = async () => {
    if (!url.trim() || busy) {
      return
    }

    setBusy(true)
    setError(null)

    try {
      await (model ? connect() : findModels())
    } catch {
      setError(copy.unreachable)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid gap-3">
      {onBack ? (
        <Button className="-mt-1 self-start font-medium" onClick={onBack} size="xs" type="button" variant="text">
          <ChevronLeft className="size-3" />
          {t.onboarding.backToSignIn}
        </Button>
      ) : null}

      <div className="grid gap-2 p-1 sm:grid-cols-3">
        {OPEN_MODEL_RUNTIMES.map(r => (
          <button
            aria-pressed={runtime.id === r.id}
            className={cn(
              'rounded-2xl border bg-background/60 p-3 text-left transition hover:bg-accent/50',
              runtime.id === r.id ? 'border-primary ring-2 ring-primary/20' : 'border-transparent'
            )}
            key={r.id}
            onClick={() => pick(r)}
            type="button"
          >
            <span className="block text-sm font-medium">{r.name}</span>
            <span className="mt-1 block text-xs text-muted-foreground">{r.formats}</span>
          </button>
        ))}
      </div>

      {runtime.command ? (
        <div className="grid gap-1">
          <p className="text-xs text-muted-foreground">{copy.startHint}</p>
          <code className="select-all rounded-md bg-muted/40 px-2 py-1.5 font-mono text-xs">{runtime.command}</code>
        </div>
      ) : null}

      <Input
        aria-label={copy.serverUrl}
        autoComplete="off"
        className="font-mono"
        onChange={e => {
          setUrl(e.target.value)
          reset()
        }}
        onKeyDown={e => e.key === 'Enter' && void submit()}
        placeholder="http://127.0.0.1:8000/v1"
        value={url}
      />
      {runtime.id === 'custom' ? (
        <Input
          autoComplete="off"
          className="font-mono"
          onChange={e => {
            setApiKey(e.target.value)
            reset()
          }}
          placeholder={t.onboarding.localApiKeyPlaceholder}
          type="password"
          value={apiKey}
        />
      ) : null}

      {models.length > 0 ? (
        <select
          aria-label={copy.model}
          className="w-full rounded-md border border-border bg-background px-2 py-1.5 font-mono text-xs"
          onChange={e => setModel(e.target.value)}
          value={model}
        >
          {models.map(m => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      ) : null}
      {error ? <p className="text-xs text-destructive">{error}</p> : null}

      <div className="flex items-center justify-between gap-3">
        <Button className="-ml-2 font-medium" onClick={onHuggingFace} size="xs" type="button" variant="text">
          {copy.hosted}
        </Button>
        <Button disabled={!url.trim() || busy} onClick={() => void submit()}>
          {busy ? <Loader2 className="animate-spin" /> : null}
          {model ? t.common.connect : copy.findModels}
        </Button>
      </div>
    </div>
  )
}
