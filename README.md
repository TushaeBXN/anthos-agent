# Anthos Agent

[![Tests](https://github.com/TushaeBXN/anthos-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/TushaeBXN/anthos-agent/actions/workflows/tests.yml)
[![Lint](https://github.com/TushaeBXN/anthos-agent/actions/workflows/lint.yml/badge.svg)](https://github.com/TushaeBXN/anthos-agent/actions/workflows/lint.yml)
[![Typecheck](https://github.com/TushaeBXN/anthos-agent/actions/workflows/typecheck.yml/badge.svg)](https://github.com/TushaeBXN/anthos-agent/actions/workflows/typecheck.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Your private, \$0/month AI workspace — running 100% on your own computer.**  
Built by [Brian Tushae Thomas](https://github.com/TushaeBXN) for **Anthos Intelligence**.

Anthos Agent gives you a Desktop App, a Web Workspace, and a Terminal assistant powered by **[Anthos 1.6](https://huggingface.co/TushaeBXN/anthos-1.6-GGUF)** — our security-hardened local AI model that understands both text and images, remembers what you teach it, writes and signs documents, drafts emails, and helps you build software without sending your data to the cloud.

![Anthos Agent Desktop App](docs/design/anthos-agent-desktop.png)

---

## Get Started in 3 Simple Steps

No API keys. No monthly subscription. Everything runs locally on your machine.

### 1. Install Ollama (runs the AI model on your computer)
Download and open **[Ollama](https://ollama.com/download)** for macOS, Windows, or Linux.

### 2. Install Anthos Agent
Open your Terminal and run one command:

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/TushaeBXN/anthos-agent/main/scripts/install.sh | bash
```

**Windows (PowerShell):**
```powershell
iex (irm https://raw.githubusercontent.com/TushaeBXN/anthos-agent/main/scripts/install.ps1)
```

### 3. Open Anthos Desktop
```bash
anthos desktop
```
When Anthos opens, click **Install Anthos 1.6 (8B VL)** on the welcome screen — it automatically downloads **[Anthos 1.6](https://huggingface.co/TushaeBXN/anthos-1.6-GGUF)** and configures everything for you.

*(Prefer to download the model manually first? Run `ollama pull hf.co/TushaeBXN/anthos-1.6-GGUF`.)*

---

## What Anthos Agent Can Do

| Feature | What it does for you |
|---|---|
| **Desktop App (`anthos desktop`)** | Clean Obsidian & Gold native app with chat, vision (drop in screenshots/images), voice dictation, and 1-click local model setup. |
| **Web Workspace (`anthos dashboard`)** | Browser workspace with live chat, resizable artifact viewer, and a built-in terminal. |
| **Documents & Signing** | Write and save local Markdown documents, sign them with a tamper-evident SHA-256 cryptographic signature, and verify anytime that a document hasn't been altered. |
| **AI Email Drafter** | Tell Anthos what you want to say, pick a tone (*Pro, Concise, Friendly, Direct*), and get a ready-to-send draft with 1-click **Copy** or **Open in Mail**. |
| **Parallel Workspaces (Worktrees)** | Spin up isolated git branches right from the sidebar so coding tasks never collide, with inline diff previews. |
| **Multi-Harness & Sandboxes** | Auto-detects other installed coding CLIs (Claude Code, Codex, OpenCode, Aider) and lets you switch execution backends (`local`, `docker`, `ssh`, `modal`, `daytona`) in one click. |
| **Self-Improving Memory & Skills** | Remembers your preferences across chats and saves reusable workflows as skills automatically. |
| **Messaging & Schedules** | Connect Telegram, Discord, Slack, WhatsApp, or Signal, and schedule recurring tasks in plain English. |

---

## Powered by Anthos 1.6 (8B Vision-Language)

Published on Hugging Face at **[`TushaeBXN/anthos-1.6-GGUF`](https://huggingface.co/TushaeBXN/anthos-1.6-GGUF)**:

- **Runs 100% locally:** `8.71 GB` (`Q8_0` GGUF) + full `BF16` vision support — runs smoothly at **100% GPU** on 16 GB Apple Silicon Macs.
- **Security-hardened:** **18/18 (100%)** on independent prompt-injection, secret-leak, and identity-containment probes.
- **Strong at coding & debugging:** **27/30 (90.0%)** on execution-verified Python coding & debugging tasks (`18/20` blind, `0` placeholders).
- **Use any model anytime:** Anthos 1.6 is the built-in local default, and you can also connect any other Ollama model or optional API key (OpenRouter, Anthropic, OpenAI, Gemini) via `anthos model`.

---

## Privacy First — Zero Telemetry

- **Nothing phones home:** No cloud analytics, no hidden session uploads, no remote kill switches.
- **Fail-closed local mode:** Set `export ANTHOS_NO_CLOUD_FALLBACK=1` (or `ANTHOS_LOCAL_ONLY=1`) to guarantee Anthos never falls back to any cloud API keys in your environment.
- **Local secret redaction:** Automatically redacts PII and leaked API keys (`sk-ant-`, `sk-proj-`, `ghp_`, `AKIA`) offline before anything leaves your machine.

---

## More Views

| Web Workspace (`anthos dashboard`) | Terminal UI (`anthos --tui`) |
|---|---|
| ![Anthos Web Workspace](docs/design/anthos-agent-web-workspace.png) | ![Anthos Terminal Preview](docs/design/anthos-agent-tui-preview.png) |

---

## License

Open-source under the [MIT License](LICENSE). The **Anthos Intelligence** name and logo are reserved trademarks.
