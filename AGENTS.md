# Anthos Agent - Development Guide

Instructions for AI coding assistants and developers working on the anthos-agent codebase.

**Never give up on the right solution.**

> **Slim version** (≤30K chars) for small-context models. Full reference: `AGENTS-full.md` — set `context_file: AGENTS-full.md` in `~/.anthos/config.yaml` for large-context models.

## What Anthos Is

Anthos is a personal AI agent that runs the same agent core across a CLI, a
messaging gateway (Telegram, Discord, Slack, and ~20 other platforms), a TUI,
and an Electron desktop app. It learns across sessions (memory + skills),
delegates to subagents, runs scheduled jobs, and drives a real terminal and
browser. It is extended primarily through **plugins and skills**, not by
growing the core.

Two properties shape almost every design decision and are the lens for
reviewing any change:

- **Per-conversation prompt caching is sacred.** A long-lived conversation
  reuses a cached prefix every turn. Anything that mutates past context,
  swaps toolsets, or rebuilds the system prompt mid-conversation invalidates
  that cache and multiplies the user's cost. We do not do it (the one
  exception is context compression).
- **The core is a narrow waist; capability lives at the edges.** Every model
  tool we add is sent on every API call, so the bar for a new *core* tool is
  high. Most new capability should arrive as a CLI command + skill, a
  service-gated tool, or a plugin — not as core surface.

## Contribution Rubric

**Want:** bug fixes against real symptoms, new platform adapters/providers/models, refactors extracting god-files into modules, E2E-validated changes that preserve prompt caching and message role alternation.

**Don't want:** speculative hooks with no consumer, new `ANTHOS_*` env vars for non-secret config (use `config.yaml`), new core tools when terminal+file already do the job, outbound telemetry without opt-in, plugins that touch core files.

**Footprint Ladder** — choose the highest rung that solves the problem:
1. Extend existing code
2. CLI command + skill (zero model-tool footprint)
3. Service-gated tool (`check_fn`) — zero footprint when unused
4. Plugin in `~/.anthos/plugins/`
5. MCP server in the catalog
6. New core tool (last resort — ships on every API call)

**Before calling something a bug:** verify the premise against the actual code. Many "bugs" are intentional design. Run `git log -p -S "<symbol>"` to see original intent. A fix needs: reproduction on current `main` + the exact line where it manifests.

## Development Environment

```bash
# Prefer .venv; fall back to venv if that's what your checkout has.
source .venv/bin/activate   # or: source venv/bin/activate
```

`scripts/run_tests.sh` probes `.venv` first, then `venv`, then
`$HOME/.anthos/anthos-agent/venv` (for worktrees that share a venv with the
main checkout).

## Project Structure

File counts shift constantly — don't treat the tree below as exhaustive.
The canonical source is the filesystem. The notes call out the load-bearing
entry points you'll actually edit.

```
anthos-agent/
├── run_agent.py          # AIAgent class — core conversation loop (~12k LOC)
├── model_tools.py        # Tool orchestration, discover_builtin_tools(), handle_function_call()
├── toolsets.py           # Toolset definitions, _ANTHOS_CORE_TOOLS list
├── cli.py                # AnthosCLI class — interactive CLI orchestrator (~11k LOC)
├── anthos_state.py       # SessionDB — SQLite session store (FTS5 search)
├── anthos_constants.py   # get_anthos_home(), display_anthos_home() — profile-aware paths
├── anthos_logging.py     # setup_logging() — agent.log / errors.log / gateway.log (profile-aware)
├── batch_runner.py       # Parallel batch processing
├── agent/                # Agent internals (provider adapters, memory, caching, compression, etc.)
├── anthos_cli/           # CLI subcommands, setup wizard, plugins loader, skin engine
├── tools/                # Tool implementations — auto-discovered via tools/registry.py
│   └── environments/     # Terminal backends (local, docker, ssh, modal, daytona, singularity)
├── gateway/              # Messaging gateway — run.py + session.py + platforms/
│   ├── platforms/        # Adapter per platform (telegram, discord, slack, whatsapp,
│   │                     #   homeassistant, signal, matrix, mattermost, email, sms,
│   │                     #   dingtalk, wecom, weixin, feishu, qqbot, bluebubbles,
│   │                     #   yuanbao, webhook, api_server, ...). See ADDING_A_PLATFORM.md.
│   └── builtin_hooks/    # Extension point for always-registered gateway hooks (none shipped)
├── plugins/              # Plugin system (see "Plugins" section below)
│   ├── memory/           # Memory-provider plugins (honcho, mem0, supermemory, ...)
│   ├── context_engine/   # Context-engine plugins
│   ├── model-providers/  # Inference backend plugins (openrouter, anthropic, gmi, ...)
│   ├── kanban/           # Multi-agent board dispatcher + worker plugin
│   ├── anthos-achievements/  # Gamified achievement tracking
│   ├── observability/    # Metrics / traces / logs plugin
│   ├── image_gen/        # Image-generation providers
│   └── <others>/         # disk-cleanup, google_meet, platforms, spotify,
│                         #   strike-freedom-cockpit, ...
├── optional-skills/      # Heavier/niche skills shipped but NOT active by default
├── skills/               # Built-in skills bundled with the repo
├── ui-tui/               # Ink (React) terminal UI — `anthos --tui`
│   └── src/              # entry.tsx, app.tsx, gatewayClient.ts + app/components/hooks/lib
├── tui_gateway/          # Python JSON-RPC backend for the TUI
├── acp_adapter/          # ACP server (VS Code / Zed / JetBrains integration)
├── cron/                 # Scheduler — jobs.py, scheduler.py
├── scripts/              # run_tests.sh, release.py, auxiliary scripts
├── website/              # Docusaurus docs site
└── tests/                # Pytest suite (~17k tests across ~900 files as of May 2026)
```

**User config:** `~/.anthos/config.yaml` (settings), `~/.anthos/.env` (API keys only).
**Logs:** `~/.anthos/logs/` — `agent.log` (INFO+), `errors.log` (WARNING+),
`gateway.log` when running the gateway. Profile-aware via `get_anthos_home()`.
Browse with `anthos logs [--follow] [--level ...] [--session ...]`.

## TypeScript Style

- Prefer small nanostores over component state when state is shared, reused, or read by distant UI.
- Let each feature own its atoms. Chat state belongs near chat, shell state near shell, shared state in `src/store`.
- Components that render from an atom should use `useStore`. Non-rendering actions should read with `$atom.get()`.
- Do not pass state through three components when the leaf can subscribe to the atom.
- Keep persistence beside the atom that owns it.
- Keep route roots thin. They compose routes and shell; they should not become controllers.
- No monolithic hooks. A hook should own one narrow job.
- Prefer colocated action modules over hidden god hooks.
- If a callback is pure side effect, use the terse void form:
  `onState={st => void setGatewayState(st)}`.
- Async UI handlers should make intent explicit:
  `onClick={() => void save()}`.
- Prefer interfaces for public props and shared object shapes. Avoid `type X = { ... }` for object props.
- Extend React primitives for props: `React.ComponentProps<'button'>`, `React.ComponentProps<typeof Dialog>`, `Omit<...>`, `Pick<...>`.
- Table-driven beats condition ladders when mapping ids, routes, or views.
- `src/app` owns routes, pages, and page-specific components.
- `src/store` owns shared atoms.
- `src/lib` owns shared pure helpers.

## File Dependency Chain

```
tools/registry.py  (no deps — imported by all tool files)
       ↑
tools/*.py  (each calls registry.register() at import time)
       ↑
model_tools.py  (imports tools/registry + triggers tool discovery)
       ↑
run_agent.py, cli.py, batch_runner.py, environments/
```

---

## AIAgent Class (run_agent.py)

The real `AIAgent.__init__` takes ~60 parameters (credentials, routing, callbacks,
session context, budget, credential pool, etc.). The signature below is the
minimum subset you'll usually touch — read `run_agent.py` for the full list.

```python
class AIAgent:
    def __init__(self,
        base_url: str = None,
        api_key: str = None,
        provider: str = None,
        api_mode: str = None,              # "chat_completions" | "codex_responses" | ...
        model: str = "",                   # empty → resolved from config/provider later
        max_iterations: int = 90,          # tool-calling iterations (shared with subagents)
        enabled_toolsets: list = None,
        disabled_toolsets: list = None,
        quiet_mode: bool = False,
        save_trajectories: bool = False,
        platform: str = None,              # "cli", "telegram", etc.
        session_id: str = None,
        skip_context_files: bool = False,
        skip_memory: bool = False,
        credential_pool=None,
        # ... plus callbacks, thread/user/chat IDs, iteration_budget, fallback_model,
        # checkpoints config, prefill_messages, service_tier, reasoning_config, etc.
    ): ...

    def chat(self, message: str) -> str:
        """Simple interface — returns final response string."""

    def run_conversation(self, user_message: str, system_message: str = None,
                         conversation_history: list = None, task_id: str = None) -> dict:
        """Full interface — returns dict with final_response + messages."""
```

### Agent Loop

The core loop is inside `run_conversation()` — entirely synchronous, with
interrupt checks, budget tracking, and a one-turn grace call:

```python
while (api_call_count < self.max_iterations and self.iteration_budget.remaining > 0) \
        or self._budget_grace_call:
    if self._interrupt_requested: break
    response = client.chat.completions.create(model=model, messages=messages, tools=tool_schemas)
    if response.tool_calls:
        for tool_call in response.tool_calls:
            result = handle_function_call(tool_call.name, tool_call.args, task_id)
            messages.append(tool_result_message(result))
        api_call_count += 1
    else:
        return response.content
```

Messages follow OpenAI format: `{"role": "system/user/assistant/tool", ...}`.
Reasoning content is stored in `assistant_msg["reasoning"]`.

---

## CLI Architecture (cli.py)

**Rich** for banner/panels, **prompt_toolkit** for input with autocomplete. **KawaiiSpinner** (`agent/display.py`) — animated faces during API calls. **Skin engine** (`anthos_cli/skin_engine.py`) — initialized from `display.skin` at startup.

`process_command()` dispatches on canonical command name from the central registry in `anthos_cli/commands.py`. Skill slash commands inject as a **user message** (not system prompt) to preserve prompt caching.

**Adding a slash command:**
1. Add `CommandDef` to `COMMAND_REGISTRY` in `anthos_cli/commands.py` — all surfaces (CLI, gateway, Telegram, Slack, autocomplete, help) derive from this automatically.
2. Add handler in `AnthosCLI.process_command()` in `cli.py`.
3. If gateway-available, add handler in `gateway/run.py`.

`CommandDef` fields: `name`, `description`, `category` (`"Session"/"Configuration"/"Tools & Skills"/"Info"/"Exit"`), `aliases`, `args_hint`, `cli_only`, `gateway_only`, `gateway_config_gate`.

## TUI Architecture (ui-tui + tui_gateway)

Activated via `anthos --tui` or `ANTHOS_TUI=1`. TypeScript (Ink) owns the screen; Python owns sessions, tools, model calls, and slash command logic. Transport: newline-delimited JSON-RPC over stdio.

```
anthos --tui
  └─ Node (Ink)  ──stdio JSON-RPC──  Python (tui_gateway)
       └─ renders transcript, composer, prompts    └─ AIAgent + tools + sessions
```

**Dashboard** (`anthos dashboard` → `/chat`): embeds the real `anthos --tui` via `ptyprocess` PTY bridge — do NOT reimplement the transcript or composer in React. Sidebar widgets and status panels are fine as long as they complement rather than replace the TUI.

**Electron Desktop** (`apps/desktop/`): separate surface with its own composer/transcript talking to `tui_gateway` over JSON-RPC. Desktop slash palette curated in `apps/desktop/src/lib/desktop-slash-commands.ts` — `isDesktopSlashExtensionCommand` must flow into both suggestion and catalog-filter paths so skill commands surface. Route desktop bugs to `anthos-desktop-app-work` skill.

```bash
cd ui-tui && npm install   # first time
npm run dev    # watch mode    npm run build  # full build
npm test       # vitest        npm run lint   # eslint
```

---

## Adding New Tools

Before adding any tool, settle the footprint question first (see "The
Footprint Ladder" in the Contribution Rubric): most capabilities should NOT
be core tools. For custom or local-only tools, do **not** edit Anthos core.
Use the plugin route instead: create `~/.anthos/plugins/<name>/plugin.yaml`
and `~/.anthos/plugins/<name>/__init__.py`, then register tools with
`ctx.register_tool(...)`. Plugin toolsets are discovered automatically and can be
enabled or disabled without touching `tools/` or `toolsets.py`.

Use the built-in route below only when the user is explicitly contributing a new
core Anthos tool that should ship in the base system.

Built-in/core tools require changes in **2 files**:

**1. Create `tools/your_tool.py`:**
```python
import json, os
from tools.registry import registry

def check_requirements() -> bool:
    return bool(os.getenv("EXAMPLE_API_KEY"))

def example_tool(param: str, task_id: str = None) -> str:
    return json.dumps({"success": True, "data": "..."})

registry.register(
    name="example_tool",
    toolset="example",
    schema={"name": "example_tool", "description": "...", "parameters": {...}},
    handler=lambda args, **kw: example_tool(param=args.get("param", ""), task_id=kw.get("task_id")),
    check_fn=check_requirements,
    requires_env=["EXAMPLE_API_KEY"],
)
```

**2. Add to `toolsets.py`** — either `_ANTHOS_CORE_TOOLS` (all platforms) or a new toolset. **This step is required:** auto-discovery imports the tool and registers its schema, but the tool is only *exposed to an agent* if its name appears in a toolset. `_ANTHOS_CORE_TOOLS` is not dead code — it's the default bundle every platform's base toolset inherits from.

Auto-discovery: any `tools/*.py` file with a top-level `registry.register()` call is imported automatically — no manual import list to maintain. Wiring into a toolset is still a deliberate, manual step.

The registry handles schema collection, dispatch, availability checking, and error wrapping. All handlers MUST return a JSON string.

**Path references in tool schemas**: If the schema description mentions file paths (e.g. default output directories), use `display_anthos_home()` to make them profile-aware. The schema is generated at import time, which is after `_apply_profile_override()` sets `ANTHOS_HOME`.

**State files**: If a tool stores persistent state (caches, logs, checkpoints), use `get_anthos_home()` for the base directory — never `Path.home() / ".anthos"`. This ensures each profile gets its own state.

**Agent-level tools** (todo, memory): intercepted by `run_agent.py` before `handle_function_call()`. See `tools/todo_tool.py` for the pattern.

---

## Dependency Pinning Policy

All dependencies must have upper bounds to limit supply-chain attack surface.
This policy was established after the litellm compromise (PR #2796, #2810) and
reinforced after the Mini Shai-Hulud worm campaign (May 2026).

| Source type | Treatment | Example |
|---|---|---|
| PyPI package | `>=floor,<next_major` | `"httpx>=0.28.1,<1"` |
| Git URL | Commit SHA | `git+https://...@<40-char-sha>` |
| GitHub Actions | Commit SHA + comment | `uses: actions/checkout@<sha>  # v4` |
| CI-only pip | `==exact` | `pyyaml==6.0.2` |

**When adding a new dependency to `pyproject.toml`:**
1. Pin to `>=current_version,<next_major` for post-1.0 (e.g. `>=1.5.0,<2`).
2. For pre-1.0 packages, use `<0.(current_minor + 2)` (e.g. `>=0.29,<0.32`).
3. Never commit a bare `>=X.Y.Z` without a ceiling — CI and reviewers will reject it.
4. Run `uv lock` to regenerate `uv.lock` with hashes.

Reference: #2810 (bounds pass), #9801 (SHA pinning + audit CI).

---

## Adding Configuration

**`config.yaml`:** Add to `DEFAULT_CONFIG` in `anthos_cli/config.py`. Bump `_config_version` ONLY when renaming keys or changing structure — adding a new key doesn't require a bump.

Top-level sections: `model`, `agent`, `terminal`, `compression`, `display`, `stt`, `tts`, `memory`, `security`, `delegation`, `smart_model_routing`, `checkpoints`, `auxiliary`, `curator`, `skills`, `gateway`, `logging`, `cron`, `profiles`, `plugins`, `honcho`.

**`.env` (secrets only):** Add to `OPTIONAL_ENV_VARS` in `anthos_cli/config.py` with `description`, `prompt`, `url`, `password`, `category`. Non-secret settings belong in `config.yaml`.

**Three config loaders:**
| Loader | Used by |
|--------|---------|
| `load_cli_config()` | Interactive CLI (`cli.py`) |
| `load_config()` | `anthos tools`, `anthos setup`, most subcommands |
| Direct YAML load | Gateway runtime (`gateway/run.py`) |

Working directory: CLI uses `os.getcwd()`; messaging uses `terminal.cwd` from config.yaml (bridged to `TERMINAL_CWD` env var for child tools).

## Skin/Theme System

Data-driven CLI theming — no code changes needed to add a skin. Engine: `anthos_cli/skin_engine.py`. User skins drop into `~/.anthos/skins/<name>.yaml`.

Customizable: `colors.*` (banner, response box), `spinner.{waiting_faces, thinking_faces, thinking_verbs, wings}`, `tool_prefix`, `tool_emojis`, `branding.{agent_name, welcome, response_label, prompt_symbol}`.

Built-ins: `default`, `ares`, `mono`, `slate`. Add a new built-in in `_BUILTIN_SKINS` dict. Missing values inherit from `default` automatically.

Activate with `/skin <name>` or `display.skin: <name>` in config.yaml.

---

## Plugins

Three plugin surfaces:

**General plugins** (`anthos_cli/plugins.py`): `register(ctx)` function can add lifecycle hooks (`pre_tool_call`, `post_tool_call`, `pre_llm_call`, `post_llm_call`, `on_session_start`, `on_session_end`), new tools via `ctx.register_tool(...)`, and CLI subcommands via `ctx.register_cli_command(...)`. Discovered from `~/.anthos/plugins/`, `./.anthos/plugins/`, and pip entry points. **Plugins MUST NOT modify core files** — expand generic plugin surface instead.

**Memory-provider plugins** (`plugins/memory/<name>/`): implement `MemoryProvider` ABC from `agent/memory_provider.py`. **Closed set** — new backends must ship as standalone repos, not in-tree.

**Model-provider plugins** (`plugins/model-providers/<name>/`): call `providers.register_provider(ProviderProfile(...))` at module load. User plugins of the same name override bundled ones (last-writer-wins). Full authoring guide: `website/docs/developer-guide/model-provider-plugin.md`.

## Toolsets

All toolsets are defined in `toolsets.py` as a single `TOOLSETS` dict.
Each platform's adapter picks a base toolset (e.g. Telegram uses
`"messaging"`); `_ANTHOS_CORE_TOOLS` is the default bundle most
platforms inherit from.

Current toolset keys: `browser`, `clarify`, `code_execution`, `cronjob`,
`debugging`, `delegation`, `discord`, `discord_admin`, `feishu_doc`,
`feishu_drive`, `file`, `homeassistant`, `image_gen`, `kanban`, `memory`,
`messaging`, `moa`, `rl`, `safe`, `search`, `session_search`, `skills`,
`spotify`, `terminal`, `todo`, `tts`, `video`, `vision`, `web`, `yuanbao`.

Enable/disable per platform via `anthos tools` (the curses UI) or the
`tools.<platform>.enabled` / `tools.<platform>.disabled` lists in
`config.yaml`.

---

## Delegation (`delegate_task`)

`tools/delegate_tool.py` spawns a subagent with an isolated
context + terminal session. By default the parent waits for the
child's summary before continuing its own loop. With `background=true`,
Anthos returns a delegation id immediately and the result re-enters the
conversation later through the async-delegation completion queue.

Two shapes:

- **Single:** pass `goal` (+ optional `context`, `toolsets`).
- **Batch (parallel):** pass `tasks: [...]` — each gets its own subagent
  running concurrently. Concurrency is capped by
  `delegation.max_concurrent_children` (default 3).

Roles:

- `role="leaf"` (default) — focused worker. Cannot call `delegate_task`,
  `clarify`, `memory`, `send_message`, `execute_code`.
- `role="orchestrator"` — retains `delegate_task` so it can spawn its
  own workers. Gated by `delegation.orchestrator_enabled` (default true)
  and bounded by `delegation.max_spawn_depth` (default 2).

Key config knobs (under `delegation:` in `config.yaml`):
`max_concurrent_children`, `max_spawn_depth`, `child_timeout_seconds`,
`orchestrator_enabled`, `subagent_auto_approve`, `inherit_mcp_toolsets`,
`max_iterations`.

Durability rule: background `delegate_task` is detached from the current
turn but still process-local. For work that must survive process restart, use
`cronjob` or `terminal(background=True, notify_on_complete=True)` instead.

---

## Curator (skill lifecycle)

Background skill-maintenance system that tracks usage on agent-created
skills and auto-archives stale ones. Users never lose skills; archives
go to `~/.anthos/skills/.archive/` and are restorable.

- **Core:** `agent/curator.py` (review loop, auto-transitions, LLM review
  prompt) + `agent/curator_backup.py` (pre-run tar.gz snapshots).
- **CLI:** `anthos_cli/curator.py` wires `anthos curator <verb>` where
  verbs are: `status`, `run`, `pause`, `resume`, `pin`, `unpin`,
  `archive`, `restore`, `prune`, `backup`, `rollback`.
- **Telemetry:** `tools/skill_usage.py` owns the sidecar
  `~/.anthos/skills/.usage.json` — per-skill `use_count`, `view_count`,
  `patch_count`, `last_activity_at`, `state` (active / stale /
  archived), `pinned`.

Invariants:
- Curator only touches skills with `created_by: "agent"` provenance —
  bundled + hub-installed skills are off-limits.
- Never deletes; max destructive action is archive.
- Pinned skills are exempt from every auto-transition and from the
  LLM review pass.
- `skill_manage(action="delete")` refuses pinned skills; patch/edit/
  write_file/remove_file go through so the agent can keep improving
  pinned skills.

Config section (`curator:` in `config.yaml`):
`enabled`, `interval_hours`, `min_idle_hours`, `stale_after_days`,
`archive_after_days`, `backup.*`.

Full user-facing docs: `website/docs/user-guide/features/curator.md`.

---

## Cron (scheduled jobs)

`cron/jobs.py` (job store) + `cron/scheduler.py` (tick loop). Agents
schedule jobs via the `cronjob` tool; users via `anthos cron <verb>`
(`list`, `add`, `edit`, `pause`, `resume`, `run`, `remove`) or the
`/cron` slash command.

Supported schedule formats:
- Duration: `"30m"`, `"2h"`, `"1d"`
- "every" phrase: `"every 2h"`, `"every monday 9am"`
- 5-field cron expression: `"0 9 * * *"`
- ISO timestamp (one-shot): `"2026-06-01T09:00:00Z"`

Per-job fields include `skills` (load specific skills), `model` /
`provider` overrides, `script` (pre-run data-collection script whose
stdout is injected into the prompt; `no_agent=True` turns the script
into the entire job), `context_from` (chain job A's last output into
job B's prompt), `workdir` (run in a specific directory with its
`AGENTS.md`/`CLAUDE.md` loaded), and multi-platform delivery.

Hardening invariants:
- **3-minute hard interrupt** on cron sessions — runaway agent loops
  cannot monopolize the scheduler.
- Catchup window: half the job's period, clamped to 120s–2h.
- Grace window: 120s for one-shot jobs whose fire time was missed.
- File lock at `~/.anthos/cron/.tick.lock` prevents duplicate ticks
  across processes.
- Cron sessions pass `skip_memory=True` by default; memory providers
  intentionally do not run during cron.

Cron deliveries are **not** mirrored into the target gateway session —
they land in their own cron session with a header/footer frame so the
main conversation's message-role alternation stays intact.

---

## Kanban (multi-agent work queue)

Durable SQLite-backed board that lets multiple profiles / workers
collaborate on shared tasks. Users drive it via `anthos kanban <verb>`;
workers spawned by the dispatcher drive it via a dedicated `kanban_*`
toolset so their schema footprint is zero when they're not inside a
kanban task.

- **CLI:** `anthos_cli/kanban.py` wires `anthos kanban` with verbs
  `init`, `create`, `list` (alias `ls`), `show`, `assign`, `link`,
  `unlink`, `comment`, `complete`, `block`, `unblock`, `archive`,
  `tail`, plus less-commonly-used `watch`, `stats`, `runs`, `log`,
  `assignees`, `heartbeat`, `notify-*`, `dispatch`, `daemon`, `gc`.
- **Worker/orchestrator toolset:** `tools/kanban_tools.py` exposes
  `kanban_show`, `kanban_complete`, `kanban_block`, `kanban_heartbeat`,
  `kanban_comment`, `kanban_create`, `kanban_link`; profiles that
  explicitly enable the `kanban` toolset outside a dispatcher-spawned
  task also get `kanban_list` and `kanban_unblock` for board routing.
- **Dispatcher:** long-lived loop that (default every 60s) reclaims
  stale claims, promotes ready tasks, atomically claims, and spawns
  assigned profiles. Runs **inside the gateway** by default via
  `kanban.dispatch_in_gateway: true`.
- **Plugin assets:** `plugins/kanban/dashboard/` (web UI) +
  `plugins/kanban/systemd/` (`anthos-kanban-dispatcher.service` for
  standalone dispatcher deployment).

Isolation model:
- **Board** is the hard boundary — workers are spawned with
  `ANTHOS_KANBAN_BOARD` pinned in their env so they can't see other
  boards.
- **Tenant** is a soft namespace *within* a board — one specialist
  fleet can serve multiple businesses with workspace-path + memory-key
  isolation.
- After `kanban.failure_limit` consecutive non-success attempts on the
  same task (default: 2), the dispatcher auto-blocks it to prevent spin
  loops.

Full user-facing docs: `website/docs/user-guide/features/kanban.md`.

---

## Important Policies

### Prompt Caching Must Not Break

Anthos-Agent ensures caching remains valid throughout a conversation. **Do NOT implement changes that would:**
- Alter past context mid-conversation
- Change toolsets mid-conversation
- Reload memories or rebuild system prompts mid-conversation

Cache-breaking forces dramatically higher costs. The ONLY time we alter context is during context compression.

Slash commands that mutate system-prompt state (skills, tools, memory, etc.)
must be **cache-aware**: default to deferred invalidation (change takes
effect next session), with an opt-in `--now` flag for immediate
invalidation. See `/skills install --now` for the canonical pattern.

### Background Process Notifications (Gateway)

When `terminal(background=true, notify_on_complete=true)` is used, the gateway runs a watcher that
detects process completion and triggers a new agent turn. Control verbosity of background process
messages with `display.background_process_notifications`
in config.yaml (or `ANTHOS_BACKGROUND_NOTIFICATIONS` env var):

- `all` — running-output updates + final message (default)
- `result` — only the final completion message
- `error` — only the final message when exit code != 0
- `off` — no watcher messages at all

---

## Profiles: Multi-Instance Support

Multiple fully isolated instances, each with its own `ANTHOS_HOME` directory. `_apply_profile_override()` in `anthos_cli/main.py` sets `ANTHOS_HOME` before any imports.

**Rules for profile-safe code:**
- **Always use `get_anthos_home()`** from `anthos_constants` — never hardcode `~/.anthos` or `Path.home() / ".anthos"`. This was the source of 5 bugs in PR #3575.
- **User-facing messages:** use `display_anthos_home()` (shows `~/.anthos` or `~/.anthos/profiles/<name>`).
- **Tests that mock `Path.home()`** must also set `ANTHOS_HOME` env var.
- **Gateway adapters:** use `acquire_scoped_lock()` / `release_scoped_lock()` from `gateway.status` to prevent two profiles using the same credential.
- **Profile list operations** use `Path.home() / ".anthos" / "profiles"` (not `get_anthos_home() / "profiles"`) so `anthos -p coder profile list` sees all profiles.

## Known Pitfalls

- **Don't hardcode `~/.anthos` paths** — use `get_anthos_home()` / `display_anthos_home()` from `anthos_constants`. Hardcoding breaks profiles (PR #3575, 5 bugs).
- **Don't use `simple_term_menu`** for new menus — use `anthos_cli/curses_ui.py` (ghost-duplication bugs in tmux/iTerm2).
- **Don't use `\033[K` in spinner code** — leaks as `?[K` under prompt_toolkit. Use space-padding: `f"\r{line}{' ' * pad}"`.
- **`_last_resolved_tool_names` is process-global** — `_run_single_child()` saves/restores it; code reading it may see stale values during child agent runs.
- **Don't hardcode cross-tool references in schema descriptions** — tools from other toolsets may be unavailable; add cross-references dynamically in `model_tools.py`.
- **Gateway has TWO message guards** — commands that must reach the runner while the agent is blocked (approvals, `/stop`, `/approve`) must bypass BOTH `base.py` queuing AND `gateway/run.py` interception.
- **Squash merges from stale branches silently revert fixes** — ensure branches are up to date with `main` before squash-merging.
- **Dead code needs E2E validation before wiring in** — unused modules were unused for a reason.
- **Tests must not write to `~/.anthos/`** — the `_isolate_anthos_home` fixture redirects to a temp dir; profile tests must also mock `Path.home()`.

## Testing

**Always use `scripts/run_tests.sh`** — not `pytest` directly. The script enforces hermetic CI parity (credentials unset, `TZ=UTC`, `LANG=C.UTF-8`, `-n auto` xdist, subprocess isolation).

```bash
scripts/run_tests.sh                                   # full suite
scripts/run_tests.sh tests/gateway/                    # one directory
scripts/run_tests.sh tests/agent/test_foo.py::test_x   # one test
scripts/run_tests.sh --no-isolate tests/foo/           # faster, for debugging
```

Each test runs in a fresh spawned subprocess (`tests/_isolate_plugin.py`) — no state leakage between tests. Per-test overhead ~0.5–1s; xdist parallelism keeps wall time similar.

**Don't write change-detector tests** — no catalog snapshots, no version-literal asserts, no enumeration counts. Write invariant tests instead:

```python
# BAD — breaks every model release
assert "gemini-2.5-pro" in _PROVIDER_MODELS["gemini"]

# GOOD — asserts the relationship
assert len(_PROVIDER_MODELS["gemini"]) >= 1
assert raw["_config_version"] == DEFAULT_CONFIG["_config_version"]
```

