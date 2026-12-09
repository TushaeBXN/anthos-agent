"""Path guard — write-boundary enforcement for the RSI loop.

Prevents both the main agent and the curator fork from writing to core
framework files. The check runs in handle_function_call() before any
tool is dispatched, making it a true write boundary rather than a
post-hoc audit log.

No imports from run_agent or model_tools — this module sits below both
in the dependency chain so it can be imported without circularity.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, Mapping, Optional

logger = logging.getLogger(__name__)

# Patterns that indicate a terminal command is writing, not just reading.
# A terminal command is only checked when at least one of these is present.
_TERMINAL_WRITE_RE = re.compile(
    r"(?:"
    r">{1,2}"                    # redirect: > or >>
    r"|(?<!\w)tee(?!\w)"         # tee command
    r"|(?<!\w)truncate(?!\w)"    # truncate command
    r"|sed\s+-i"                 # in-place sed
    r"|awk\s+-i"                 # in-place awk
    r"|(?<!\w)dd(?!\w)"          # dd (disk dump)
    r"|open\([^)]*['\"]w['\"]"   # Python open(...,'w')
    r"|\.write\s*\("             # .write( method call
    r")",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Immutable path set
# ---------------------------------------------------------------------------

# Repo-relative path fragments. Any write-capable tool call whose arguments
# contain one of these strings (case-insensitive, forward-slash normalized)
# is blocked before execution. Keep the list narrow and intentional — the
# goal is protecting the RSI loop's own machinery, not general file access
# control (the approvals system handles that).
IMMUTABLE_PATHS: frozenset = frozenset({
    "agent/curator.py",
    "tools/skill_usage.py",
    "run_agent.py",
    "model_tools.py",
    "toolsets.py",
    "anthos_constants.py",
    "cli.py",
    "anthos_cli/config.py",
    "agent/memory_provider.py",
    "agent/path_guard.py",  # protect the guard itself
})

# Tools that can write or execute — checked at the loop boundary.
_WRITE_TOOLS = frozenset({
    "terminal",
    "write_file",
    "patch",
    "edit_file",
})


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def check_write(tool_name: str, args: Mapping[str, Any]) -> Optional[str]:
    """Return an error message string if this tool call targets an immutable
    path, or None to allow it through.

    Called once per tool dispatch from handle_function_call(), before the
    tool runs. Best-effort: on any internal exception returns None (fail open)
    so a guard bug never silently breaks unrelated tool calls.
    """
    try:
        if tool_name not in _WRITE_TOOLS:
            return None

        # For terminal, only check when the command contains a write indicator
        # (redirect, tee, sed -i, etc.). Read commands like `cat run_agent.py`
        # are legitimate and must not be blocked.
        if tool_name == "terminal":
            command = args.get("command", "") or ""
            if not isinstance(command, str) or not _TERMINAL_WRITE_RE.search(command):
                return None

        # Collect all string argument values that could be a path.
        candidates: list[str] = []
        for key in ("command", "path", "file_path", "script"):
            v = args.get(key)
            if isinstance(v, str) and v.strip():
                candidates.append(v)

        for candidate in candidates:
            normalized = candidate.lower().replace("\\", "/")
            for protected in IMMUTABLE_PATHS:
                if protected in normalized:
                    msg = (
                        f"Path guard: '{protected}' is an immutable framework file "
                        f"and cannot be modified via {tool_name}. "
                        "If you need to change core behavior, propose the change "
                        "as a code contribution instead."
                    )
                    logger.warning("path_guard: blocked %s targeting '%s'", tool_name, protected)
                    return msg
    except Exception as e:
        logger.debug("path_guard.check_write error (failing open): %s", e)
    return None


def check_write_json(tool_name: str, args: Mapping[str, Any]) -> Optional[str]:
    """Like check_write but returns a JSON error string ready to return from
    handle_function_call, or None to allow."""
    msg = check_write(tool_name, args)
    if msg is None:
        return None
    return json.dumps({"error": msg}, ensure_ascii=False)
