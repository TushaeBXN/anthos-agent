"""Anthos model provider — Anthos 1 (v3.5f) via local Ollama or remote endpoint.

Supports three modes:
  - Local Ollama (default): runs the shipped Anthos 1 model (`anthos-v2:latest`,
    v3.5f Q4_K_M GGUF with native tool calling) via Ollama's OpenAI-compatible
    API at `http://localhost:11434/v1` (no API key required).
  - Custom / Remote endpoint: connects to any OpenAI-compatible endpoint via
    `ANTHOS_BASE_URL` or `ANTHOS_REMOTE_URL` (e.g. RunPod GPU or LAN Ollama).
  - Legacy `anthos-serve` (port 8321): set `ANTHOS_BASE_URL=http://localhost:8321/v1`
    or `ANTHOS_PORT=8321` with `ANTHOS_USE_SERVE=1`.

Environment variables:
  ANTHOS_BASE_URL     Explicit OpenAI-compatible base URL override.
  ANTHOS_REMOTE_URL   Remote (e.g. RunPod) OpenAI-compatible endpoint URL.
  OLLAMA_HOST         Ollama host override (used when no explicit Anthos URL is set).
  ANTHOS_API_KEY      Optional API key (not needed for local Ollama).
"""

import os
import logging

from providers import register_provider
from providers.base import ProviderProfile

log = logging.getLogger(__name__)


def _normalize_v1_url(url: str) -> str:
    cleaned = url.strip().rstrip("/")
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"http://{cleaned}"
    if not cleaned.endswith("/v1"):
        cleaned += "/v1"
    return cleaned


_explicit_url = (
    os.getenv("ANTHOS_BASE_URL", "").strip()
    or os.getenv("ANTHOS_REMOTE_URL", "").strip()
)
_ollama_host = os.getenv("OLLAMA_HOST", "").strip()

if _explicit_url:
    _base_url = _normalize_v1_url(_explicit_url)
    _mode = "remote"
    log.info("Anthos provider: custom/remote mode → %s", _base_url)
elif _ollama_host:
    _base_url = _normalize_v1_url(_ollama_host)
    _mode = "local-ollama"
else:
    _base_url = "http://localhost:11434/v1"
    _mode = "local-ollama"

anthos = ProviderProfile(
    name="anthos",
    aliases=("anthos-local", "anthos-ollama", "anthos-gpu"),
    display_name="Anthos AI (Anthos 1.5 / Local)",
    description=f"Anthos 1.5 (Q8_0 / Q6_K) & Anthos 1 by Brian Tushae Thomas — {_mode} ({_base_url})",
    env_vars=("ANTHOS_API_KEY", "ANTHOS_BASE_URL"),
    base_url=_base_url,
    auth_type="api_key",
    supports_health_check=True,
    supports_vision=True,
    fallback_models=(
        "anthos-1.5-bf16-dpo-q8:latest",
        "anthos-1.5-bf16-dpo-q6k:latest",
        "qwen3-vl:8b-instruct",
        "anthos-v2:latest",
        "hf.co/TushaeBXN/anthos-1",
    ),
    default_max_tokens=4096,
)

register_provider(anthos)
