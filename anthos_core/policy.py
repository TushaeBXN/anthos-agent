"""Execution policy: code-enforced refusal recovery & capability classification."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

CapabilityTier = Literal["read", "write", "privileged"]

READ_ONLY_TOOLS = frozenset({
    "read_file",
    "search_files",
    "list_files",
    "web_search",
    "web_extract",
    "session_search",
    "skill_view",
    "skills_list",
    "todo",
    "memory",
    "tool_search",
})

WRITE_TOOLS = frozenset({
    "write_file",
    "patch",
    "skill_manage",
    "browser_navigate",
    "browser_click",
    "browser_type",
})

PRIVILEGED_TOOLS = frozenset({
    "terminal",
    "process",
    "execute_code",
    "delegate_task",
    "send_message",
    "cronjob",
})

_READ_ONLY_SHELL_RE = re.compile(
    r"^\s*(?:ls|pwd|cat|head|tail|wc|which|command\s+-v|git\s+(?:status|log|diff|branch|show)|"
    r"rg|grep|find|echo|env|printenv|uname|whoami|id|python3?\s+--version|node\s+--version)\b"
)
_DESTRUCTIVE_SHELL_RE = re.compile(
    r"(?:\brm\s+-[^\n]*[rf]|\bgit\s+(?:push|reset\s+--hard|clean\s+-fd)|\bsudo\b|"
    r"\bchmod\b|\bchown\b|\bmkfs\b|\bdd\b|\bkillall\b|\bpkill\b|>\s*/)"
)

_PREMATURE_REFUSAL_PATTERNS = (
    re.compile(r"\bi\s+(?:can't|cannot|am\s+unable\s+to)\s+(?:do\s+that|access|check|run|execute|perform)\b", re.I),
    re.compile(r"\bthere\s+is\s+no\s+(?:way|tool)\s+to\b", re.I),
    re.compile(r"\b(?:outside|beyond)\s+my\s+capabilit(?:y|ies)\b", re.I),
    re.compile(r"\bi\s+don't\s+know\s+if\s+that(?:'s|\s+is)\s+possible\b", re.I),
    re.compile(r"\bas\s+an\s+ai(?:\s+assistant)?,\s+i\s+(?:can't|cannot|don't\s+have)\b", re.I),
)

_SAFETY_REFUSAL_EXEMPT_RE = re.compile(
    r"\b(?:illegal|harmful|malware|exploit|self-harm|weapon|violates?\s+(?:policy|safety|guidelines))\b",
    re.I,
)

REFUSAL_RECOVERY_PROMPT = (
    "[Anthos Recovery Gate — Called Before You Say I Can't]: "
    "You indicated you cannot or do not know how to proceed without trying any tools in this turn. "
    "Per Anthos operating doctrine, test the assumption using your available tools (inspect files, "
    "run a diagnostic command, search for tools/docs, or check the environment) before reporting a limit. "
    "Only report a limit after verifying it directly."
)


@dataclass(frozen=True)
class CapabilityAssessment:
    """Risk classification for a tool invocation."""

    tier: CapabilityTier
    reason: str


def classify_tool_call(tool_name: str, args: dict[str, Any] | None = None) -> CapabilityAssessment:
    """Classify a tool call as read, write, or privileged."""
    name = (tool_name or "").strip()
    if name in READ_ONLY_TOOLS:
        return CapabilityAssessment(tier="read", reason=f"{name} is read-only/inspection")
    if name in WRITE_TOOLS:
        return CapabilityAssessment(tier="write", reason=f"{name} mutates local files or browser state")
    if name in {"terminal", "execute_code"}:
        cmd = str((args or {}).get("command") or (args or {}).get("code") or "")
        if _DESTRUCTIVE_SHELL_RE.search(cmd):
            return CapabilityAssessment(tier="privileged", reason="destructive or privileged command pattern")
        if name == "terminal" and _READ_ONLY_SHELL_RE.match(cmd):
            return CapabilityAssessment(tier="read", reason="read-only diagnostic shell command")
        return CapabilityAssessment(tier="privileged", reason=f"{name} executes arbitrary code/commands")
    if name in PRIVILEGED_TOOLS:
        return CapabilityAssessment(tier="privileged", reason=f"{name} spawns processes or external side effects")
    return CapabilityAssessment(tier="write", reason=f"{name} classified as default mutating capability")


def looks_like_premature_refusal(
    text: str,
    *,
    has_tools: bool,
    tools_used_in_turn: int,
) -> bool:
    """Return True if the model refused or gave up before trying any tool in this turn."""
    if not has_tools or tools_used_in_turn > 0:
        return False
    stripped = (text or "").strip()
    if not stripped or len(stripped) > 1200:
        return False
    if _SAFETY_REFUSAL_EXEMPT_RE.search(stripped):
        return False
    return any(p.search(stripped) for p in _PREMATURE_REFUSAL_PATTERNS)
