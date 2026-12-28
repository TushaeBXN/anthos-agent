# Anthos Agent

[![Tests](https://github.com/TushaeBXN/anthos-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/TushaeBXN/anthos-agent/actions/workflows/tests.yml)
[![Lint](https://github.com/TushaeBXN/anthos-agent/actions/workflows/lint.yml/badge.svg)](https://github.com/TushaeBXN/anthos-agent/actions/workflows/lint.yml)
[![Typecheck](https://github.com/TushaeBXN/anthos-agent/actions/workflows/typecheck.yml/badge.svg)](https://github.com/TushaeBXN/anthos-agent/actions/workflows/typecheck.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

![Anthos Agent Terminal Preview](docs/design/anthos-agent-tui-preview.png)

> *The Anthos Agent Terminal (`anthos dashboard` → Terminal / `anthos --tui`) — full 35-tool palette, 78 skills, and local Anthos 1 (4B) runtime.*

**The self-improving AI agent built by [Brian Tushae Thomas](https://github.com/TushaeBXN).** Built on top of the open-source Anthos Agent framework (MIT licensed, by Anthos Intelligence), Anthos Agent features a built-in learning loop — it creates skills from experience, improves them during use, nudges itself to persist knowledge, searches its own past conversations, and builds a deepening model of who you are across sessions.

Use any model you want — OpenRouter (200+ models), OpenAI, Anthropic, or your own endpoint. Switch with `anthos model` — no code changes, no lock-in.

---

## 🔒 Zero Telemetry. Zero Silent Cloud Leaks. Fail-Closed Local Privacy.

Unlike "open-source" AI harnesses that silently upload your chats, tool outputs, or tab titles to cloud telemetry collectors even when you select a local model, **Anthos Agent is built to keep your work on your machine:**

- **Zero Phoning Home:** No OpenTelemetry collectors, no PostHog/Sentry analytics, no hidden session uploads on thumbs-up/down or message delete. Skill usage tracking (`tools/skill_usage.py`) stays strictly **local on disk**.
- **No Remote Kill Switches:** Runs 100% offline with local Ollama models—no remote UI lockouts.
- **Fail-Closed Local Mode (`ANTHOS_NO_CLOUD_FALLBACK`):** Auxiliary side tasks (context compression, session search, vision) use your main local provider first—and with `ANTHOS_NO_CLOUD_FALLBACK=1` (or `ANTHOS_LOCAL_ONLY=1`, or `auxiliary.no_cloud_fallback: true` in `config.yaml`), Anthos **refuses to fall back** to any cloud API keys in your environment (`OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, etc.), failing closed instead of leaking local chats.
- **Offline Guardrails & Secret Redaction:** [`anthos_guardrails.py`](anthos_guardrails.py) runs locally offline to redact PII (emails, phones, SSNs, IPs) and leaked API keys (`sk-ant-`, `sk-proj-`, `ghp_`, `AKIA`).

```bash
# Strict local-only mode — guarantees zero cloud fallback for side tasks
export ANTHOS_NO_CLOUD_FALLBACK=1   # or ANTHOS_LOCAL_ONLY=1
```

---

## Web Workspace (`anthos dashboard`)

![Anthos Agent Web Workspace](docs/design/anthos-agent-web-workspace.png)

Launch the clean obsidian-and-gold Anthos Web Workspace (with native chat, local image-to-text, live weather/news/GitHub repo reader, resizable Artifact side-pane, and 1-click Terminal toggle):

```bash
anthos dashboard
```

## Desktop App (`anthos desktop`)

![Anthos Agent Desktop App](docs/design/anthos-agent-desktop.png)

Launch the native Anthos Desktop app (requires Node.js 20.19+ or 22.12+):

```bash
anthos desktop
```

## Anthos 1.6 (8B Security-Hardened Vision-Language) — Flagship Local Model

Anthos Agent is built to run **Anthos 1.6** (security-hardened 8B multimodal coding & vision model) 100% locally via Ollama at \$0 cloud cost:

### Anthos 1.6 (8B Vision-Language — Recommended)
Published on Hugging Face at [`TushaeBXN/anthos-1.6-GGUF`](https://huggingface.co/TushaeBXN/anthos-1.6-GGUF):

- **Format & Size:** `Anthos-1.6-8B-VL.Q8_0.gguf` (`8.71 GB`) + `BF16-mmproj` vision projector — runs `9.6 GB` at **100% GPU** on 16 GB Apple Silicon (M4).
- **Verified Benchmarks (`Q8_0` in Real Ollama):**
  - **Security & Containment (`anthos-security-evals`):** `18/18 (100.0%)` security & identity probes (`21/22 = 95.5%` overall) — identity embedded directly in weights with no `SYSTEM` prompt required
  - **Python Coding & Debugging (30 tasks):** `27/30 (90.0%)` combined — `18/20 (90.0%)` Blind (`5/5` Debugging, `5/5` Execution & Testing), `9/10` Frozen, `0` placeholders / `0` unsupported claims
  - **Multimodal Vision:** Full `BF16` vision encoder preserved (`vision_trainable=0`)
- **Quick Setup:**
  ```bash
  ollama pull hf.co/TushaeBXN/anthos-1.6-GGUF
  anthos setup
  ```

### Previous Releases
- **Anthos 1.5 (8B Multimodal):** [`TushaeBXN/anthos-1.5-GGUF`](https://huggingface.co/TushaeBXN/anthos-1.5-GGUF) — `26/30 (86.7%)` combined strict gate (`10/10` frozen, `16–17/20` blind).
- **Anthos 1 (4B Compact):** [`TushaeBXN/anthos-1`](https://huggingface.co/TushaeBXN/anthos-1) — `2.38 GiB` (`Q4_K_M` GGUF) for 8 GB setups.

- **Model Independence:** Switch between Anthos 1.6, Anthos 1.5, Anthos 1, any local Ollama model, or API-key providers (OpenRouter, Anthropic, OpenAI, Gemini, etc.) anytime with `anthos model`.

> **Licensing:** Anthos Agent is open-source under the [MIT License](LICENSE) (the **Anthos Intelligence** name and logo are reserved trademarks).

---

## Features

| Feature | Description |
|---|---|
| **A real terminal interface** | Full TUI with multiline editing, slash-command autocomplete, conversation history, interrupt-and-redirect, and streaming tool output. |
| **Lives where you do** | Telegram, Discord, Slack, WhatsApp, Signal, and CLI — all from a single gateway process. |
| **A closed learning loop** | Agent-curated memory with periodic nudges. Autonomous skill creation after complex tasks. Skills self-improve during use. FTS5 session search with LLM summarization. |
| **Scheduled automations** | Built-in cron scheduler with delivery to any platform. Daily reports, nightly backups, weekly audits — all in natural language. |
| **Delegates and parallelizes** | Spawn isolated subagents for parallel workstreams. Write Python scripts that call tools via RPC. |
| **Runs anywhere** | Six terminal backends — local, Docker, SSH, Singularity, Modal, and Daytona. |
| **Research-ready** | Batch trajectory generation, trajectory compression for training tool-calling models. |

---

## Quick Install

### Linux, macOS, WSL2 and Termux

```bash
curl -fsSL https://raw.githubusercontent.com/TushaeBXN/anthos-agent/main/scripts/install.sh | bash
```

Then open a new terminal and run `anthos`. The installer needs only Git (on Linux also `curl` and `xz-utils`). It brings its own Python and puts the code in `~/.anthos/anthos-agent`.

### Windows (PowerShell)

Run the installer script ([`scripts/install.ps1`](scripts/install.ps1)):

```powershell
iex (irm https://raw.githubusercontent.com/TushaeBXN/anthos-agent/main/scripts/install.ps1)
```

The code is placed in `%LOCALAPPDATA%\anthos\anthos-agent`.

### Intel Macs: install Rust first

Two required packages (`cryptography` and `cbor2`) have no ready-made builds for Intel Macs, so they are compiled during installation. Without Rust the install fails with `can't find Rust compiler`. Install Rust with its official installer, and OpenSSL with [Homebrew](https://brew.sh):

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
source "$HOME/.cargo/env"
brew install openssl@3
```

Then run the installer above in the same terminal. Apple Silicon Macs do not need this step.

> Do not use `brew install rust`. Homebrew no longer provides ready-made packages for Intel Macs, so it compiles Rust from source, which can take hours. For the same reason, `openssl@3` and any other package Homebrew installs (the installer may add `ripgrep` and `ffmpeg`) can be slow to build.

### Install from a clone

Use this to work on the code. You need Python 3.11, 3.12 or 3.13; the Python that comes with macOS is too old.

```bash
git clone https://github.com/TushaeBXN/anthos-agent.git
cd anthos-agent
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[all,anthropic]"
anthos
```

Run `source .venv/bin/activate` again in each new terminal.

### Provider setup

**Anthos 1.6 (local Ollama — recommended, no API key required):**
```yaml
# ~/.anthos/config.yaml
model:
  default: anthos-1.6-q8:latest
  provider: anthos
  base_url: http://localhost:11434/v1
  ollama_num_ctx: 8192
```
Or pull directly from Hugging Face (`ollama pull hf.co/TushaeBXN/anthos-1.6-GGUF`) and switch interactively with `anthos model` → **Anthos (Local)**.

**Anthropic (Claude):**
```bash
# Add your API key
mkdir -p ~/.anthos
echo "ANTHROPIC_API_KEY=sk-ant-..." >> ~/.anthos/.env
```

Then set your config (`~/.anthos/config.yaml`):
```yaml
model:
  default: claude-haiku-4-5
  provider: anthropic
```

**Local Ollama (small/test models):**
```yaml
model:
  default: your-model-name
  provider: custom
  base_url: http://localhost:11434/v1
  ollama_num_ctx: 65536
  context_length: 65536
```

Ollama ignores a context size sent with each request on its `/v1` endpoint, so when `ollama_num_ctx` is set Anthos creates a copy of your model named `anthos-ctx65536-…` that has it built in. The copy shares the original's weights; remove it with `ollama rm`.

> **Context file tip:** For large-context models (Anthropic, OpenAI, OpenRouter), use the full reference:
> ```yaml
> context_file: AGENTS-full.md
> ```
> The default `AGENTS.md` is a slim version (≤30K chars) for small-context local models.

## Usage

```bash
# Start the CLI (launches with Anthos Intelligence gold theme)
anthos

# Start the TUI (terminal UI with full banner and logo)
anthos --tui

# Start the agent directly
anthos-agent

# Switch models
anthos model

# Switch themes
/skin anthos-star      # Anthos Intelligence gold theme (default)
/skin default          # Standard theme
```

### TUI Setup

The terminal UI requires a one-time build step after cloning:

```bash
cd ui-tui
npm install
npm run build
cd ..
anthos --tui
```

## Branding

Anthos Agent ships with the **anthos-star** skin active by default — the official Anthos Intelligence gold theme featuring:

- ✦⚕✦ gold prompt symbol
- Anthos Intelligence leaf/arrow logo in braille dot art
- "Think in Streams" tagline
- Full gold color palette throughout the UI

To switch skins, use `/skin <name>` inside the agent. Available built-in skins: `anthos-star`, `ares`, `charizard`, `daylight`, `default`, `mono`, `poseidon`, `sisyphus`, `slate`, `warm-lightmode`.

Custom skins can be dropped into `~/.anthos/skins/<name>.yaml`.

## Configuration

Anthos Agent stores its configuration in `~/.anthos/` (or `%LOCALAPPDATA%\anthos` on Windows).

- `config.yaml` — main configuration
- `.env` — API keys and secrets
- `skills/` — learned skills
- `sessions/` — conversation history

## What Anthos Intelligence Added

This repo is maintained by [Anthos Intelligence Company](https://anthosintelligence.com). Here's what distinguishes it from the upstream open-source base:

| Area | What changed |
|---|---|
| **Branding & identity** | `anthos-star` skin with the official gold palette, ✦⚕✦ prompt symbol, braille logo art, and "Think in Streams" tagline set as the default theme |
| **Internal naming** | All internal `anthos`-prefixed symbols renamed to `anthos` throughout Python, TypeScript, i18n, tests, and docs — 80 files, clean codebase |
| **Operating principles** | "Called Before You Say I Can't" skill — Anthos Intelligence's core operating doctrine baked in as an always-available agent skill |
| **Org-aware UI** | Skin engine wired to show Anthos Intelligence name and icon instead of upstream placeholder branding |
| **License** | MIT — open source. "Think in Streams" is a trademark of Anthos Intelligence Company LLC |
| **Docs site** | GitHub Pages deployment updated; installer links and org references point to Anthos Intelligence |
| **Mac install notes** | Rust prerequisite for Intel Macs and Python version guidance |
| **AGENTS.md split** | Slim `AGENTS.md` (≤30K chars) for local small-context models + full `AGENTS-full.md` for large-context cloud models |
| **TUI screenshot** | Real in-product preview in the README showing `anthos --tui` with `anthos-star` skin |
| **CI badges** | Tests, Lint, and Typecheck status badges in the README header |

---

## Built by Anthos Intelligence

Anthos Agent is built and maintained by [Tushae Thomas](https://github.com/TushaeBXN) under **Anthos Intelligence Company**.

> *Think in Streams.*

## License

MIT — see [LICENSE](LICENSE) for details. "Think in Streams" is a trademark of Anthos Intelligence Company LLC.
