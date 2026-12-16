"""Local-first hybrid routing and dynamic tool-schema budgeting."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

CORE_PINNED_TOOLS = frozenset({
    "terminal",
    "read_file",
    "write_file",
    "patch",
    "search_files",
    "memory",
    "skill_view",
})

_WORD_RE = re.compile(r"[a-z0-9_]{3,}")
_LOCAL_PROVIDERS = frozenset({"anthos", "anthos-local", "anthos-ollama", "ollama", "lmstudio", "vllm", "llama.cpp", "anthos-serve"})


@dataclass(frozen=True)
class ToolBudgetConfig:
    """Controls dynamic tool-schema trimming for small-context or local models."""

    enabled: bool = False
    max_tools: int = 12
    small_context_threshold: int = 32768


def _tool_name_and_text(tool_def: dict[str, Any]) -> tuple[str, str]:
    fn = tool_def.get("function") if isinstance(tool_def.get("function"), dict) else tool_def
    name = str(fn.get("name") or "")
    desc = str(fn.get("description") or "")
    return name, f"{name.replace('_', ' ')} {desc}".lower()


def select_tools_for_query(
    tools: list[dict[str, Any]],
    query: str,
    *,
    max_tools: int = 12,
    pinned: frozenset[str] = CORE_PINNED_TOOLS,
) -> list[dict[str, Any]]:
    """Select pinned core tools plus top-scoring query-relevant tools up to *max_tools*."""
    if not tools or max_tools <= 0 or len(tools) <= max_tools:
        return list(tools)

    query_tokens = set(_WORD_RE.findall((query or "").lower()))
    selected: list[dict[str, Any]] = []
    candidates: list[tuple[int, int, dict[str, Any]]] = []

    for idx, tool_def in enumerate(tools):
        name, text = _tool_name_and_text(tool_def)
        if name in pinned:
            selected.append(tool_def)
            continue
        score = 0
        if query_tokens:
            tool_tokens = set(_WORD_RE.findall(text))
            score = len(query_tokens & tool_tokens)
            if name and name.lower() in (query or "").lower():
                score += 5
        candidates.append((score, -idx, tool_def))

    if len(selected) >= max_tools:
        return selected[:max_tools]

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    remaining = max_tools - len(selected)
    selected.extend(item[2] for item in candidates[:remaining])
    return selected


def classify_routing_mode(
    provider: str | None,
    base_url: str | None,
    *,
    fallback_active: bool = False,
) -> str:
    """Classify the active inference path as local, hybrid-escalated, or cloud."""
    prov = (provider or "").strip().lower()
    url = (base_url or "").strip().lower()
    is_local = (
        prov in _LOCAL_PROVIDERS
        or "localhost" in url
        or "127.0.0.1" in url
        or ":8321" in url
        or ":11434" in url
    )
    if fallback_active:
        return "hybrid-escalated"
    return "local" if is_local else "cloud"
