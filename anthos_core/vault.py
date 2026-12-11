"""Reversible session privacy vault for outbound LLM requests and local tool restoration."""

from __future__ import annotations

import copy
from typing import Any

from anthos_guardrails import PIIVault


class SessionPrivacyVault:
    """Scrubs PII and secrets from outbound LLM payloads and restores them locally."""

    def __init__(self, *, enabled: bool = False, redact_secrets: bool = True, redact_pii: bool = True):
        self.enabled = enabled
        self._vault = PIIVault(redact_secrets=redact_secrets, redact_pii=redact_pii)

    def _scrub_content(self, content: Any) -> Any:
        if isinstance(content, str):
            return self._vault.scrub(content)
        if isinstance(content, list):
            out = []
            for item in content:
                if isinstance(item, dict) and item.get("type") in {"text", "input_text"} and isinstance(item.get("text"), str):
                    cloned = dict(item)
                    cloned["text"] = self._vault.scrub(item["text"])
                    out.append(cloned)
                else:
                    out.append(item)
            return out
        return content

    def scrub_api_kwargs(self, api_kwargs: dict[str, Any]) -> dict[str, Any]:
        """Return a shallow-cloned payload with user/tool messages scrubbed.

        System messages and tool definitions are left untouched so prompt-caching
        prefixes remain stable across turns.
        """
        if not self.enabled or not isinstance(api_kwargs, dict):
            return api_kwargs

        cloned = dict(api_kwargs)
        for key in ("messages", "input"):
            seq = cloned.get(key)
            if not isinstance(seq, list):
                continue
            new_seq = []
            for msg in seq:
                if not isinstance(msg, dict):
                    new_seq.append(msg)
                    continue
                role = msg.get("role")
                if role in {"user", "tool"}:
                    msg_copy = copy.copy(msg)
                    if "content" in msg_copy:
                        msg_copy["content"] = self._scrub_content(msg_copy["content"])
                    new_seq.append(msg_copy)
                else:
                    new_seq.append(msg)
            cloned[key] = new_seq
        return cloned

    def restore_tool_args(self, args: dict[str, Any]) -> dict[str, Any]:
        """Restore placeholders inside tool arguments before local execution."""
        if not self.enabled or self._vault.total_redacted == 0:
            return args
        restored = self._vault.restore_obj(args)
        return restored if isinstance(restored, dict) else args

    def restore_text(self, text: str) -> str:
        """Restore placeholders in assistant output locally."""
        if not self.enabled or not text or self._vault.total_redacted == 0:
            return text
        return self._vault.restore(text)

    @property
    def total_redacted(self) -> int:
        return self._vault.total_redacted

    def stats(self) -> dict[str, int]:
        return self._vault.stats()
