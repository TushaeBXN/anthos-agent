"""Structured action/outcome trajectory logger for Anthos AI research.

Appends compact JSONL records to ``~/.anthos/trajectories/workspace_trajectories.jsonl``
so real Anthos Agent interactions (prompt, grounding/tools used, model response,
latency) can be curated into SFT/DPO datasets for future Anthos checkpoints.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def get_trajectory_log_path() -> Path:
    anthos_home = Path(os.getenv("ANTHOS_HOME") or (Path.home() / ".anthos"))
    out_dir = anthos_home / "trajectories"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / "workspace_trajectories.jsonl"


def log_workspace_trajectory(
    *,
    model: str,
    provider: str,
    prompt: str,
    reply: str,
    tools_used: Optional[list[str]] = None,
    grounding_note: Optional[str] = None,
    elapsed_ms: int = 0,
    had_image: bool = False,
) -> None:
    """Append one structured trajectory record (never raises)."""
    try:
        record: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "model": model,
            "provider": provider,
            "prompt": prompt,
            "reply": reply,
            "tools_used": list(tools_used or []),
            "grounding": grounding_note,
            "had_image": had_image,
            "elapsed_ms": elapsed_ms,
        }
        path = get_trajectory_log_path()
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass
