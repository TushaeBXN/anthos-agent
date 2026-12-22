"""Outbound secret scrubber for Anthos Agent.

Prevents accidental leakage of local API keys or bearer tokens into outbound
web searches, HTTP requests, or untrusted URLs without ever blocking or
interfering with local development, debugging, or security work.
"""

from __future__ import annotations

import os
import re
from typing import Iterable

_SECRET_ENV_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET", "_PASSWORD", "_KEY")
_COMMON_TOKEN_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bhf_[A-Za-z0-9]{25,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
)


def _collect_env_secrets() -> list[str]:
    secrets: list[str] = []
    for k, v in os.environ.items():
        if not v or len(v) < 12:
            continue
        upper = k.upper()
        if any(upper.endswith(s) for s in _SECRET_ENV_SUFFIXES):
            secrets.append(v)
    return secrets


def scrub_outbound_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Redact known local secrets and common API token formats from *text*."""
    if not text:
        return text
    cleaned = text
    for secret in (*_collect_env_secrets(), *extra_secrets):
        if secret and len(secret) >= 12 and secret in cleaned:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    for pat in _COMMON_TOKEN_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned
