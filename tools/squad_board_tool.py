"""Stateful Squad Communication Chat / Shared Board tool for Anthos Agent.

Allows the lead model and worker subagents to create a dedicated squad
communication chat, post proposals/updates/critiques, read the shared thread,
and record a final consensus decision persisted under ``~/.anthos/squads/``.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from tools.registry import registry

_SQUAD_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
_VALID_KINDS = ("update", "proposal", "critique", "question", "decision")


def _squads_dir() -> Path:
    anthos_home = os.environ.get("ANTHOS_HOME") or os.path.expanduser("~/.anthos")
    d = Path(anthos_home) / "squads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _squad_path(squad_id: str) -> Path:
    if not _SQUAD_ID_RE.match(squad_id):
        raise ValueError(f"Invalid squad_id: {squad_id!r}")
    return _squads_dir() / f"{squad_id}.json"


def list_squads() -> List[Dict[str, Any]]:
    """Return summary metadata for all saved squad communication chats."""
    items: List[Dict[str, Any]] = []
    for p in sorted(_squads_dir().glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            items.append(
                {
                    "id": data.get("id", p.stem),
                    "title": data.get("title", p.stem),
                    "goal": data.get("goal", ""),
                    "members": data.get("members", []),
                    "status": data.get("status", "active"),
                    "message_count": len(data.get("messages", [])),
                    "decision": data.get("decision"),
                    "created_at": data.get("created_at"),
                    "updated_at": data.get("updated_at"),
                }
            )
        except Exception:
            continue
    return items


def get_squad(squad_id: str) -> Optional[Dict[str, Any]]:
    """Load a full squad communication chat by ID."""
    p = _squad_path(squad_id)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def create_squad(
    title: str,
    goal: str = "",
    members: Optional[List[str]] = None,
    squad_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a new stateful squad communication chat."""
    clean_title = (title or "Anthos Squad").strip()
    sid = (squad_id or "").strip() or f"squad-{uuid.uuid4().hex[:8]}"
    p = _squad_path(sid)
    now = time.time()
    member_list = [str(m).strip() for m in (members or ["lead", "researcher", "reviewer"]) if str(m).strip()]
    board: Dict[str, Any] = {
        "id": sid,
        "title": clean_title,
        "goal": (goal or "").strip(),
        "members": member_list,
        "status": "active",
        "messages": [
            {
                "id": f"msg-{uuid.uuid4().hex[:8]}",
                "sender": "system",
                "kind": "update",
                "content": f"Squad chat '{clean_title}' created. Goal: {(goal or 'Collaborate to reach the best decision.').strip()}",
                "timestamp": now,
            }
        ],
        "decision": None,
        "created_at": now,
        "updated_at": now,
    }
    p.write_text(json.dumps(board, indent=2, ensure_ascii=False), encoding="utf-8")
    return board


def post_squad_message(
    squad_id: str,
    sender: str,
    content: str,
    kind: str = "update",
) -> Dict[str, Any]:
    """Append a message from an agent or user to the squad communication chat."""
    board = get_squad(squad_id)
    if board is None:
        raise FileNotFoundError(f"Squad '{squad_id}' not found")
    clean_content = (content or "").strip()
    if not clean_content:
        raise ValueError("Message content cannot be empty")
    clean_sender = (sender or "agent").strip()
    clean_kind = kind if kind in _VALID_KINDS else "update"
    now = time.time()
    msg = {
        "id": f"msg-{uuid.uuid4().hex[:8]}",
        "sender": clean_sender,
        "kind": clean_kind,
        "content": clean_content,
        "timestamp": now,
    }
    board.setdefault("messages", []).append(msg)
    if clean_sender not in board.get("members", []) and clean_sender != "system":
        board.setdefault("members", []).append(clean_sender)
    board["updated_at"] = now
    _squad_path(squad_id).write_text(json.dumps(board, indent=2, ensure_ascii=False), encoding="utf-8")
    return msg


def decide_squad(squad_id: str, decision: str, rationale: str = "", sender: str = "lead") -> Dict[str, Any]:
    """Record the final consensus decision for a squad communication chat."""
    board = get_squad(squad_id)
    if board is None:
        raise FileNotFoundError(f"Squad '{squad_id}' not found")
    clean_decision = (decision or "").strip()
    if not clean_decision:
        raise ValueError("Decision cannot be empty")
    now = time.time()
    board["decision"] = {
        "summary": clean_decision,
        "rationale": (rationale or "").strip(),
        "decided_by": (sender or "lead").strip(),
        "timestamp": now,
    }
    board["status"] = "decided"
    board.setdefault("messages", []).append(
        {
            "id": f"msg-{uuid.uuid4().hex[:8]}",
            "sender": (sender or "lead").strip(),
            "kind": "decision",
            "content": f"FINAL DECISION: {clean_decision}" + (f"\nRationale: {rationale.strip()}" if rationale.strip() else ""),
            "timestamp": now,
        }
    )
    board["updated_at"] = now
    _squad_path(squad_id).write_text(json.dumps(board, indent=2, ensure_ascii=False), encoding="utf-8")
    return board


def delete_squad(squad_id: str) -> bool:
    """Delete a squad communication chat by ID."""
    p = _squad_path(squad_id)
    if not p.exists():
        return False
    p.unlink()
    return True


SQUAD_CHAT_SCHEMA: Dict[str, Any] = {
    "name": "squad_chat",
    "description": (
        "Create and participate in a shared Anthos Squad communication chat so the lead agent "
        "and worker agents can share updates, propose options, critique each other, and record "
        "the best possible final decision."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["create", "post", "read", "decide", "list"],
                "description": "Action to perform on the squad communication chat.",
            },
            "squad_id": {
                "type": "string",
                "description": "Squad ID (required for post, read, decide; optional for create).",
            },
            "title": {
                "type": "string",
                "description": "Title of the squad communication chat (for create).",
            },
            "goal": {
                "type": "string",
                "description": "Shared goal or problem statement for the squad (for create).",
            },
            "members": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Agent roles participating in the squad (for create).",
            },
            "sender": {
                "type": "string",
                "description": "Role/name of the agent posting (e.g. lead, researcher, reviewer).",
            },
            "message": {
                "type": "string",
                "description": "Message content to post to the squad chat (for post).",
            },
            "kind": {
                "type": "string",
                "enum": ["update", "proposal", "critique", "question", "decision"],
                "description": "Message category (for post).",
            },
            "decision": {
                "type": "string",
                "description": "Final consensus decision summary (for decide).",
            },
            "rationale": {
                "type": "string",
                "description": "Reasoning behind the final decision (for decide).",
            },
        },
        "required": ["action"],
    },
}


def handle_squad_chat(args: Dict[str, Any], **kwargs: Any) -> str:
    action = str(args.get("action") or "").strip().lower()
    try:
        if action == "list":
            return json.dumps({"squads": list_squads()}, indent=2)
        if action == "create":
            board = create_squad(
                title=str(args.get("title") or "Anthos Squad"),
                goal=str(args.get("goal") or ""),
                members=args.get("members"),
                squad_id=args.get("squad_id"),
            )
            return json.dumps({"ok": True, "squad": board}, indent=2)
        if action == "read":
            sid = str(args.get("squad_id") or "").strip()
            board = get_squad(sid)
            if board is None:
                return json.dumps({"error": f"Squad '{sid}' not found"})
            return json.dumps(board, indent=2)
        if action == "post":
            sid = str(args.get("squad_id") or "").strip()
            msg = post_squad_message(
                squad_id=sid,
                sender=str(args.get("sender") or "lead"),
                content=str(args.get("message") or ""),
                kind=str(args.get("kind") or "update"),
            )
            return json.dumps({"ok": True, "message": msg}, indent=2)
        if action == "decide":
            sid = str(args.get("squad_id") or "").strip()
            board = decide_squad(
                squad_id=sid,
                decision=str(args.get("decision") or ""),
                rationale=str(args.get("rationale") or ""),
                sender=str(args.get("sender") or "lead"),
            )
            return json.dumps({"ok": True, "squad": board}, indent=2)
        return json.dumps({"error": f"Unknown action: {action!r}"})
    except Exception as exc:
        return json.dumps({"error": str(exc)})


registry.register(
    name="squad_chat",
    toolset="delegation",
    schema=SQUAD_CHAT_SCHEMA,
    handler=handle_squad_chat,
)
