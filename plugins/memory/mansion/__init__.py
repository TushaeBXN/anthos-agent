"""
Mansion — spatial memory provider for Anthos with hard room isolation.

Memories live in named *rooms* (agent-named from conversation context).
Each room has discrete spaces:

  room      — active working context for the current conversation
  drawer    — tagged subcategories within a room (e.g. "bugs", "decisions")
  closet    — cold storage; retrieved only on explicit recall
  garage    — procedural how-tos and step-by-step guides
  basement  — deep archive; seldom-recalled long-term facts
  man_cave  — private agent scratchpad; never surfaces in automatic prefetch

Cross-room connections called *hallways* let the agent opt-in to bridging two
rooms. Without a hallway, rooms are fully isolated — queries never cross
room boundaries.

Recall uses a hybrid BM25 + cosine strategy:
  score = alpha * bm25_normalized + (1 - alpha) * cosine
  alpha defaults to 0.3 (keyword-light, semantics-heavy).
  BM25 is implemented via SQLite FTS5 (zero extra deps).
  Falls back to pure cosine when FTS5 is unavailable or query is empty.

Storage:    SQLite at {anthos_home}/memory/mansion.db
Embeddings: nomic-embed-text via Ollama (http://localhost:11434).
            Degrades gracefully to keyword inclusion when Ollama is unavailable.
"""

from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request

from agent.memory_provider import MemoryProvider

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SPACES = ("room", "drawer", "closet", "garage", "basement", "man_cave")
# Spaces queried on every prefetch turn (fast path)
ACTIVE_SPACES = ("room", "drawer")
# Spaces included when the agent calls mansion_recall explicitly
RECALL_SPACES = ("room", "drawer", "closet", "garage", "basement")

OLLAMA_EMBED_URL = "http://localhost:11434/api/embed"
EMBED_MODEL = "nomic-embed-text"
TOP_K = 5
SIM_THRESHOLD = 0.35  # minimum cosine similarity to surface a memory

BM25_DEFAULT_WEIGHT = 0.3  # alpha: BM25 fraction in hybrid score (0=pure cosine, 1=pure BM25)
BM25_PRE_FILTER_K = 50     # FTS5 candidates fetched before cosine re-ranking

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id           TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    description  TEXT DEFAULT '',
    created_at   TEXT NOT NULL,
    last_accessed TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memories (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id       TEXT NOT NULL,
    space         TEXT NOT NULL,
    drawer_tag    TEXT,
    content       TEXT NOT NULL,
    embedding     TEXT,
    created_at    TEXT NOT NULL,
    relevance_hits INTEGER DEFAULT 0,
    FOREIGN KEY (room_id) REFERENCES rooms(id)
);

CREATE TABLE IF NOT EXISTS hallways (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    from_room     TEXT NOT NULL,
    to_room       TEXT NOT NULL,
    bidirectional INTEGER DEFAULT 1,
    created_at    TEXT NOT NULL,
    UNIQUE(from_room, to_room)
);

CREATE TABLE IF NOT EXISTS _mansion_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mem_room_space
    ON memories(room_id, space);
CREATE INDEX IF NOT EXISTS idx_hall_from
    ON hallways(from_room);
CREATE INDEX IF NOT EXISTS idx_hall_to
    ON hallways(to_room);
"""

# FTS5 schema is applied separately so a missing FTS5 module degrades gracefully.
_FTS5_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    content,
    content=memories,
    content_rowid=id
);

CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts(rowid, content) VALUES (new.id, new.content);
END;

CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, content)
        VALUES ('delete', old.id, old.content);
END;

CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE OF content ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, content)
        VALUES ('delete', old.id, old.content);
    INSERT INTO memories_fts(rowid, content) VALUES (new.id, new.content);
END;
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _slug(text: str) -> str:
    """Convert a display name to a stable, URL-safe room id."""
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = s.strip("-")
    return s[:48] or "room"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cosine_sim(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(x * x for x in b))
    if mag_a == 0.0 or mag_b == 0.0:
        return 0.0
    return dot / (mag_a * mag_b)


def _embed(text: str) -> Optional[List[float]]:
    """Request an embedding from Ollama. Returns None on any failure."""
    try:
        payload = json.dumps({"model": EMBED_MODEL, "input": text}).encode()
        req = urllib.request.Request(
            OLLAMA_EMBED_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
        embeddings = data.get("embeddings", [])
        if embeddings:
            return embeddings[0]
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class MansionMemory(MemoryProvider):
    """Spatial memory with hard room isolation and BM25+cosine hybrid recall."""

    def __init__(self) -> None:
        self._db_path: Optional[Path] = None
        self._session_id: str = ""
        self._current_room: Optional[str] = None
        self._prefetch_cache: str = ""
        self._bm25_weight: float = BM25_DEFAULT_WEIGHT
        self._fts5_available: bool = False

    # -- Identity ------------------------------------------------------------

    @property
    def name(self) -> str:
        return "mansion"

    def is_available(self) -> bool:
        return True  # fully self-contained; no external credentials needed

    # -- Lifecycle -----------------------------------------------------------

    def initialize(self, session_id: str, **kwargs) -> None:
        self._session_id = session_id
        anthos_home = kwargs.get("anthos_home", str(Path.home() / ".anthos"))

        # Config knob: memory.mansion.bm25_weight (0.0–1.0, default 0.3)
        self._bm25_weight = BM25_DEFAULT_WEIGHT
        try:
            import yaml  # pyyaml is a core anthos dep; safe to import
            cfg_path = Path(anthos_home) / "config.yaml"
            if cfg_path.exists():
                full_cfg = yaml.safe_load(cfg_path.read_text()) or {}
                w = (
                    full_cfg.get("memory", {})
                    .get("mansion", {})
                    .get("bm25_weight")
                )
                if w is not None:
                    self._bm25_weight = max(0.0, min(1.0, float(w)))
        except Exception:
            pass

        db_dir = Path(anthos_home) / "memory"
        db_dir.mkdir(parents=True, exist_ok=True)
        self._db_path = db_dir / "mansion.db"
        self._bootstrap_db()
        default_id = f"session-{session_id[:8]}"
        self._ensure_room(default_id, f"Session {session_id[:8]}")
        self._current_room = default_id

    def system_prompt_block(self) -> str:
        if not self._current_room:
            return ""
        display = self._room_display(self._current_room) or self._current_room
        return (
            f"**Mansion Memory** — current room: *{display}*.\n"
            "Spaces: room (active context), drawer (tagged), closet (cold), "
            "garage (how-tos), basement (archive), man_cave (scratchpad).\n"
            "Name rooms descriptively from the conversation topic or project. "
            "Use `mansion_navigate` to move to a named room (creates it if new)."
        )

    def prefetch(self, query: str, *, session_id: str = "") -> str:
        return self._prefetch_cache

    def queue_prefetch(self, query: str, *, session_id: str = "") -> None:
        t = threading.Thread(target=self._do_prefetch, args=(query,), daemon=True)
        t.start()

    def sync_turn(
        self,
        user_content: str,
        assistant_content: str,
        *,
        session_id: str = "",
        messages: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        if self._current_room:
            self.queue_prefetch(user_content)

    def on_session_end(self, messages: List[Dict[str, Any]]) -> None:
        if self._current_room:
            self._touch_room(self._current_room)

    def on_session_switch(
        self,
        new_session_id: str,
        *,
        reset: bool = False,
        **kwargs: Any,
    ) -> None:
        self._session_id = new_session_id
        self._prefetch_cache = ""
        if reset:
            default_id = f"session-{new_session_id[:8]}"
            self._ensure_room(default_id, f"Session {new_session_id[:8]}")
            self._current_room = default_id

    def backup_paths(self) -> List[str]:
        return [str(self._db_path)] if self._db_path else []

    def get_config_schema(self) -> List[Dict[str, Any]]:
        return []  # no external config needed

    # -- Tools ---------------------------------------------------------------

    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": "mansion_recall",
                "description": (
                    "Search the Mansion memory for relevant information. "
                    "Searches room + drawer spaces of the current room by default. "
                    "Optionally narrow to a specific space or drawer tag."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "What to search for.",
                        },
                        "space": {
                            "type": "string",
                            "enum": list(RECALL_SPACES),
                            "description": "Narrow to one space. Omit to search room + drawer.",
                        },
                        "drawer": {
                            "type": "string",
                            "description": "Filter by drawer tag (only meaningful with space='drawer').",
                        },
                        "top_k": {
                            "type": "integer",
                            "description": f"Max results to return (default {TOP_K}).",
                        },
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "mansion_remember",
                "description": (
                    "Save information to the Mansion under the current room.\n"
                    "• room      — active context (surfaced automatically on prefetch)\n"
                    "• drawer    — tagged subcategory; provide drawer_tag\n"
                    "• closet    — cold storage; not surfaced unless explicitly recalled\n"
                    "• garage    — procedural how-tos and guides\n"
                    "• basement  — deep archive for seldom-recalled long-term facts\n"
                    "• man_cave  — private scratchpad; never surfaces in automatic prefetch"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "content": {
                            "type": "string",
                            "description": "What to remember.",
                        },
                        "space": {
                            "type": "string",
                            "enum": list(SPACES),
                            "description": "Which space to store in.",
                        },
                        "drawer_tag": {
                            "type": "string",
                            "description": (
                                "Tag for drawer space (e.g. 'bugs', 'decisions', 'people', 'todos'). "
                                "Defaults to 'general' when space is 'drawer' and no tag provided."
                            ),
                        },
                    },
                    "required": ["content", "space"],
                },
            },
            {
                "name": "mansion_navigate",
                "description": (
                    "Move to a named room. Creates the room if it does not exist. "
                    "Optionally open a hallway to link this room to another room, "
                    "allowing memories to bridge across in recall."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "room": {
                            "type": "string",
                            "description": "Room display name (e.g. 'Anthos Dev', 'Recipe Ideas', 'Work Projects').",
                        },
                        "description": {
                            "type": "string",
                            "description": "Brief description of this room's purpose.",
                        },
                        "open_hallway_to": {
                            "type": "string",
                            "description": (
                                "Display name of another room to connect via a hallway. "
                                "Memories from that room will also appear in recall from here."
                            ),
                        },
                        "bidirectional": {
                            "type": "boolean",
                            "description": "Whether the hallway goes both ways (default true).",
                        },
                    },
                    "required": ["room"],
                },
            },
            {
                "name": "mansion_rooms",
                "description": "List all rooms in the Mansion and show which you are currently in.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
            {
                "name": "mansion_forget",
                "description": (
                    "Remove a memory from the Mansion by its ID. "
                    "The memory must be in your current room; navigate there first if needed."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "memory_id": {
                            "type": "integer",
                            "description": "Memory ID shown in mansion_recall results.",
                        },
                    },
                    "required": ["memory_id"],
                },
            },
        ]

    def handle_tool_call(self, tool_name: str, args: Dict[str, Any], **kwargs: Any) -> str:
        dispatch = {
            "mansion_recall": self._tool_recall,
            "mansion_remember": self._tool_remember,
            "mansion_navigate": self._tool_navigate,
            "mansion_rooms": self._tool_rooms,
            "mansion_forget": self._tool_forget,
        }
        handler = dispatch.get(tool_name)
        if not handler:
            return json.dumps({"error": f"Unknown tool: {tool_name}"})
        try:
            return handler(args)
        except Exception as exc:
            logger.exception("mansion tool %s failed", tool_name)
            return json.dumps({"error": str(exc)})

    # -- Tool implementations ------------------------------------------------

    def _tool_recall(self, args: Dict[str, Any]) -> str:
        query = args.get("query", "")
        space = args.get("space")
        drawer = args.get("drawer")
        top_k = int(args.get("top_k", TOP_K))
        spaces = [space] if space else list(ACTIVE_SPACES)
        lines = self._semantic_search(
            query, spaces=spaces, drawer_tag=drawer, limit=top_k
        )
        if not lines:
            return json.dumps({"results": [], "message": "Nothing found."})
        return json.dumps({"results": lines})

    def _tool_remember(self, args: Dict[str, Any]) -> str:
        content = args.get("content", "").strip()
        space = args.get("space", "room")
        drawer_tag = args.get("drawer_tag")
        if not content:
            return json.dumps({"error": "content is required"})
        if space not in SPACES:
            return json.dumps({"error": f"Invalid space '{space}'. Choose from: {', '.join(SPACES)}"})
        if space == "drawer" and not drawer_tag:
            drawer_tag = "general"
        emb = _embed(content)
        emb_json = json.dumps(emb) if emb else None
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO memories (room_id, space, drawer_tag, content, embedding, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (self._current_room, space, drawer_tag, content, emb_json, _now()),
            )
            mem_id = cur.lastrowid
        return json.dumps({
            "saved": True,
            "id": mem_id,
            "room": self._current_room,
            "space": space,
            "drawer": drawer_tag,
        })

    def _tool_navigate(self, args: Dict[str, Any]) -> str:
        display_name = args.get("room", "").strip()
        description = args.get("description", "")
        hallway_to = args.get("open_hallway_to")
        bidirectional = bool(args.get("bidirectional", True))
        if not display_name:
            return json.dumps({"error": "room name is required"})
        room_id = _slug(display_name)
        self._ensure_room(room_id, display_name, description)
        self._current_room = room_id
        self._touch_room(room_id)
        result: Dict[str, Any] = {
            "entered": room_id,
            "display_name": display_name,
        }
        if hallway_to:
            other_id = _slug(hallway_to)
            self._ensure_room(other_id, hallway_to)
            with self._connect() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO hallways (from_room, to_room, bidirectional, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (room_id, other_id, int(bidirectional), _now()),
                )
            result["hallway_opened"] = {
                "from": room_id,
                "to": other_id,
                "bidirectional": bidirectional,
            }
        return json.dumps(result)

    def _tool_rooms(self, args: Dict[str, Any]) -> str:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, display_name, description, last_accessed "
                "FROM rooms ORDER BY last_accessed DESC"
            ).fetchall()
            # Include hallway connections per room
            hallway_rows = conn.execute(
                "SELECT from_room, to_room, bidirectional FROM hallways"
            ).fetchall()
        hallway_map: Dict[str, List[str]] = {}
        for fr, to, bidi in hallway_rows:
            hallway_map.setdefault(fr, []).append(to)
            if bidi:
                hallway_map.setdefault(to, []).append(fr)
        rooms = []
        for rid, name, desc, accessed in rows:
            rooms.append({
                "id": rid,
                "name": name,
                "description": desc,
                "last_accessed": accessed,
                "current": rid == self._current_room,
                "hallways": hallway_map.get(rid, []),
            })
        return json.dumps({"current_room": self._current_room, "rooms": rooms})

    def _tool_forget(self, args: Dict[str, Any]) -> str:
        mem_id = args.get("memory_id")
        if mem_id is None:
            return json.dumps({"error": "memory_id is required"})
        with self._connect() as conn:
            row = conn.execute(
                "SELECT room_id FROM memories WHERE id = ?", (mem_id,)
            ).fetchone()
            if not row:
                return json.dumps({"error": "Memory not found."})
            # Hard isolation: only delete if the memory belongs to the current room
            if row[0] != self._current_room:
                return json.dumps({
                    "error": (
                        f"Memory {mem_id} is in room '{row[0]}', not your current room "
                        f"'{self._current_room}'. Navigate there first."
                    )
                })
            conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
        return json.dumps({"deleted": mem_id})

    # -- Internal helpers ----------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _bootstrap_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            # Apply FTS5 schema; degrade gracefully if the SQLite build lacks it
            try:
                conn.executescript(_FTS5_SCHEMA)
                self._fts5_available = True
            except sqlite3.OperationalError as exc:
                logger.debug("mansion: FTS5 unavailable (%s); falling back to pure cosine", exc)
                self._fts5_available = False

            if self._fts5_available:
                # One-time migration: rebuild FTS5 index from pre-existing memories rows
                migrated = conn.execute(
                    "SELECT value FROM _mansion_meta WHERE key = 'fts5_migrated'"
                ).fetchone()
                if not migrated:
                    try:
                        conn.execute("INSERT INTO memories_fts(memories_fts) VALUES('rebuild')")
                        conn.execute(
                            "INSERT OR REPLACE INTO _mansion_meta (key, value) "
                            "VALUES ('fts5_migrated', '1')"
                        )
                    except sqlite3.OperationalError as exc:
                        logger.debug("mansion: FTS5 rebuild failed (%s); disabling BM25", exc)
                        self._fts5_available = False

    def _ensure_room(self, room_id: str, display_name: str, description: str = "") -> None:
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM rooms WHERE id = ?", (room_id,)
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO rooms (id, display_name, description, created_at, last_accessed) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (room_id, display_name, description, _now(), _now()),
                )

    def _touch_room(self, room_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE rooms SET last_accessed = ? WHERE id = ?",
                (_now(), room_id),
            )

    def _room_display(self, room_id: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT display_name FROM rooms WHERE id = ?", (room_id,)
            ).fetchone()
        return row[0] if row else None

    def _do_prefetch(self, query: str) -> None:
        try:
            lines = self._semantic_search(query, spaces=list(ACTIVE_SPACES), limit=TOP_K)
            self._prefetch_cache = "\n".join(lines) if lines else ""
        except Exception as exc:
            logger.debug("mansion prefetch error: %s", exc)

    def _bm25_candidates(
        self,
        query: str,
        *,
        conn: sqlite3.Connection,
        limit: int,
    ) -> Dict[int, float]:
        """Return {memory_id: normalized_bm25_score} for top BM25 candidates.

        FTS5 bm25() is negative (lower = more relevant); we negate and normalize
        to [0, 1] so the best match scores 1.0. Returns {} on failure or no hits.
        """
        fts_query = query.strip()
        if not fts_query:
            return {}
        bm25_limit = max(limit * 10, BM25_PRE_FILTER_K)
        try:
            rows = conn.execute(
                "SELECT rowid, bm25(memories_fts) FROM memories_fts "
                "WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT ?",
                (fts_query, bm25_limit),
            ).fetchall()
        except sqlite3.OperationalError:
            return {}
        if not rows:
            return {}
        # Negate: FTS5 bm25 is negative; higher negated value = more relevant
        raw = {row[0]: -row[1] for row in rows}
        max_val = max(raw.values()) or 1.0
        return {mid: v / max_val for mid, v in raw.items()}

    def _semantic_search(
        self,
        query: str,
        *,
        room_id: Optional[str] = None,
        spaces: Optional[List[str]] = None,
        drawer_tag: Optional[str] = None,
        limit: int = TOP_K,
    ) -> List[str]:
        """Return formatted memory strings using BM25+cosine hybrid scoring.

        Pipeline:
          1. FTS5 BM25 pre-filter → top-N candidates (fast, keyword-based).
          2. Fetch those candidates from memories, filtered by room + space.
          3. Compute cosine similarity for each candidate (semantic).
          4. Combine: score = alpha*bm25 + (1-alpha)*cosine, sort, truncate.

        Falls back to pure cosine when FTS5 is unavailable or query is empty.
        """
        if not self._db_path:
            return []
        target_room = room_id or self._current_room
        if not target_room:
            return []
        spaces = spaces or list(ACTIVE_SPACES)
        query_emb = _embed(query)
        space_ph = ",".join("?" * len(spaces))

        with self._connect() as conn:
            # Collect rooms to search: current + connected via hallways
            search_rooms = [target_room]
            hall_rows = conn.execute(
                """
                SELECT to_room   FROM hallways WHERE from_room = ?
                UNION
                SELECT from_room FROM hallways WHERE to_room = ? AND bidirectional = 1
                """,
                (target_room, target_room),
            ).fetchall()
            for r in hall_rows:
                if r[0] not in search_rooms:
                    search_rooms.append(r[0])

            room_ph = ",".join("?" * len(search_rooms))

            # -- BM25 pre-filter -------------------------------------------------
            bm25_scores: Dict[int, float] = {}
            if self._fts5_available and query.strip():
                bm25_scores = self._bm25_candidates(query, conn=conn, limit=limit)

            # -- Candidate fetch -------------------------------------------------
            if bm25_scores:
                # Narrow fetch to BM25 hits that also match room + space filter
                id_ph = ",".join("?" * len(bm25_scores))
                params: list = list(bm25_scores.keys()) + search_rooms + list(spaces)
                sql = (
                    f"SELECT id, content, embedding, space, drawer_tag, room_id "
                    f"FROM memories "
                    f"WHERE id IN ({id_ph}) "
                    f"AND room_id IN ({room_ph}) "
                    f"AND space IN ({space_ph})"
                )
                if drawer_tag:
                    sql += " AND drawer_tag = ?"
                    params.append(drawer_tag)
                candidates = conn.execute(sql, params).fetchall()
            else:
                # Pure cosine path: fetch all matching memories from all search rooms
                all_rows: list = []
                for rid in search_rooms:
                    row_params: list = [rid] + list(spaces)
                    if drawer_tag:
                        rows = conn.execute(
                            f"SELECT id, content, embedding, space, drawer_tag, room_id "
                            f"FROM memories "
                            f"WHERE room_id = ? AND space IN ({space_ph}) AND drawer_tag = ?",
                            row_params + [drawer_tag],
                        ).fetchall()
                    else:
                        rows = conn.execute(
                            f"SELECT id, content, embedding, space, drawer_tag, room_id "
                            f"FROM memories "
                            f"WHERE room_id = ? AND space IN ({space_ph})",
                            row_params,
                        ).fetchall()
                    all_rows.extend(rows)
                candidates = all_rows

        if not candidates:
            return []

        # -- Scoring -------------------------------------------------------------
        scored = []
        for mem_id, content, emb_json, space, dtag, rid in candidates:
            # Cosine component
            if query_emb and emb_json:
                try:
                    emb = json.loads(emb_json)
                    cosine = _cosine_sim(query_emb, emb)
                except Exception:
                    cosine = 0.0
            elif not query_emb:
                # Ollama unavailable: neutral score so all BM25 hits surface
                cosine = 0.5
            else:
                cosine = 0.0

            bm25 = bm25_scores.get(mem_id, 0.0)

            if bm25_scores:
                score = self._bm25_weight * bm25 + (1.0 - self._bm25_weight) * cosine
            else:
                score = cosine

            # Apply threshold only on pure-cosine path; BM25 candidates are pre-vetted
            if bm25_scores or score >= SIM_THRESHOLD or not query_emb:
                scored.append((score, rid, mem_id, content, space, dtag))

        scored.sort(reverse=True)
        scored = scored[:limit]

        if not scored:
            return []

        # Bump hit counters in a background-safe way
        hit_ids = [row[2] for row in scored]
        try:
            with self._connect() as conn:
                conn.executemany(
                    "UPDATE memories SET relevance_hits = relevance_hits + 1 WHERE id = ?",
                    [(i,) for i in hit_ids],
                )
        except Exception:
            pass

        lines = []
        for score, rid, mem_id, content, space, dtag in scored:
            tag_str = f"[{dtag}]" if dtag else ""
            hall_str = f" (hallway: {rid})" if rid != target_room else ""
            lines.append(f"[id:{mem_id}][{space}{tag_str}{hall_str}] {content}")
        return lines
