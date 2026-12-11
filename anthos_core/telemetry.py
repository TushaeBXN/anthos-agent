"""Structured Anthos runtime telemetry surfaced to TUI, web, and desktop."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AnthosTelemetry:
    """Tracks Anthos-specific runtime protection, recovery, and routing metrics."""

    privacy_vault_enabled: bool = False
    total_redacted: int = 0
    redacted_counts: dict[str, int] = field(default_factory=dict)
    recovery_nudges: int = 0
    routing_mode: str = "cloud"
    tool_budget_active: bool = False
    tools_sent: int = 0
    tools_total: int = 0
    capability_counts: dict[str, int] = field(
        default_factory=lambda: {"read": 0, "write": 0, "privileged": 0}
    )

    def record_capability(self, tier: str) -> None:
        self.capability_counts[tier] = self.capability_counts.get(tier, 0) + 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "privacy_vault_enabled": self.privacy_vault_enabled,
            "total_redacted": self.total_redacted,
            "redacted_counts": dict(self.redacted_counts),
            "recovery_nudges": self.recovery_nudges,
            "routing_mode": self.routing_mode,
            "tool_budget_active": self.tool_budget_active,
            "tools_sent": self.tools_sent,
            "tools_total": self.tools_total,
            "capability_counts": dict(self.capability_counts),
        }


def format_telemetry_badge(data: dict[str, Any] | None) -> str:
    """Format a compact status badge for terminal and web status bars."""
    if not isinstance(data, dict):
        return ""
    parts: list[str] = []
    routing = str(data.get("routing_mode") or "")
    if routing in {"local", "hybrid-escalated"}:
        parts.append("local" if routing == "local" else "hybrid↗")
    redacted = int(data.get("total_redacted") or 0)
    if data.get("privacy_vault_enabled") or redacted > 0:
        parts.append(f"vault:{redacted}" if redacted > 0 else "vault:on")
    nudges = int(data.get("recovery_nudges") or 0)
    if nudges > 0:
        parts.append(f"retry:{nudges}")
    if data.get("tool_budget_active"):
        sent = int(data.get("tools_sent") or 0)
        total = int(data.get("tools_total") or 0)
        if total > 0:
            parts.append(f"tools:{sent}/{total}")
    return f"⚕ {' '.join(parts)}" if parts else ""
