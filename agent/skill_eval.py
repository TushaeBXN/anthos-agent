"""Per-turn skill outcome tracking for the curator quality gate.

Thread-local tracker: bump_use() calls notify_skill_used() so each turn
accumulates the skills it touched. turn_finalizer calls record_outcomes()
at turn end to persist success/failure counts into skill_usage.json.

Sits below run_agent and model_tools in the import chain (no imports from
either). Import chain: skill_eval ← skill_usage ← curator.
"""

import threading
from typing import Set

_local = threading.local()


def notify_skill_used(name: str) -> None:
    """Record that *name* was touched in the current turn.

    Called from tools.skill_usage.bump_use; no-op when no turn is active.
    """
    skills: Set[str] | None = getattr(_local, "skills", None)
    if skills is not None:
        skills.add(name)


def activate_turn() -> None:
    """Open a new turn-tracking scope. Called at the start of finalize_turn."""
    _local.skills = set()


def get_turn_skills() -> Set[str]:
    """Return the skills touched in the current turn (may be empty)."""
    return set(getattr(_local, "skills", None) or set())


def clear_turn() -> None:
    """Close the current turn-tracking scope."""
    _local.skills = None


def record_outcomes(skills: Set[str], success: bool) -> None:
    """Persist a success/failure outcome for each skill in *skills*.

    Fail-open: errors in skill_usage are caught so a telemetry bug never
    propagates into the main response path.
    """
    if not skills:
        return
    try:
        from tools.skill_usage import record_outcome
        for name in skills:
            try:
                record_outcome(name, success)
            except Exception:
                pass
    except Exception:
        pass
