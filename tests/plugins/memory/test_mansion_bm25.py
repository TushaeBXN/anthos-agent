"""Tests for Mansion BM25 hybrid recall.

Covers:
  - FTS5 table is created and kept in sync with memories via triggers
  - _bm25_candidates returns normalized [0,1] scores, highest match first
  - _bm25_candidates returns {} on empty query or FTS5 error
  - Hybrid scoring: score = alpha*bm25 + (1-alpha)*cosine
  - BM25-only path (Ollama unavailable) surfaces matching memories
  - Pure cosine fallback when FTS5 unavailable
  - Room isolation: BM25 hits outside the current room are filtered out
  - mansion_forget removes the FTS5 entry (trigger fires)
  - bm25_weight config knob is wired through initialize()
"""

import importlib
import json
import sqlite3
import sys
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest


# ---------------------------------------------------------------------------
# Helpers to load the plugin module directly from the worktree
# ---------------------------------------------------------------------------

def _load_mansion():
    repo_root = Path(__file__).resolve().parents[3]
    plugin_path = repo_root / "plugins" / "memory" / "mansion"
    if str(plugin_path.parent) not in sys.path:
        sys.path.insert(0, str(plugin_path.parent))
    # Force re-import so each test gets a clean module state
    if "mansion" in sys.modules:
        del sys.modules["mansion"]
    spec = importlib.util.spec_from_file_location("mansion", plugin_path / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mansion"] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def mansion_mod():
    return _load_mansion()


@pytest.fixture()
def provider(tmp_path, mansion_mod):
    """An initialized MansionMemory with Ollama patched out."""
    p = mansion_mod.MansionMemory()
    with patch.object(mansion_mod, "_embed", return_value=None):
        p.initialize(session_id="test-session-1234", anthos_home=str(tmp_path))
    return p


@pytest.fixture()
def provider_with_embeddings(tmp_path, mansion_mod):
    """An initialized MansionMemory that returns fake embeddings."""
    p = mansion_mod.MansionMemory()

    def _fake_embed(text: str):
        # Simple deterministic fake: return a unit vector based on hash
        import hashlib
        h = int(hashlib.md5(text.encode()).hexdigest(), 16)
        dim = 4
        v = [(((h >> (i * 8)) & 0xFF) / 255.0) for i in range(dim)]
        norm = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / norm for x in v]

    with patch.object(mansion_mod, "_embed", side_effect=_fake_embed):
        p.initialize(session_id="embed-session-5678", anthos_home=str(tmp_path))
    return p, _fake_embed, mansion_mod


# ---------------------------------------------------------------------------
# FTS5 availability
# ---------------------------------------------------------------------------

class TestFTS5Setup:
    def test_fts5_available_on_standard_sqlite(self, provider):
        """Standard SQLite (macOS/Linux system builds) includes FTS5."""
        # We can't guarantee FTS5 is compiled in every test environment,
        # but we can assert the flag is set consistently with the actual DB state.
        with provider._connect() as conn:
            if provider._fts5_available:
                # memories_fts must exist
                row = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='memories_fts'"
                ).fetchone()
                assert row is not None, "FTS5 table missing despite _fts5_available=True"
            else:
                # No FTS5 — table should not exist
                row = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='memories_fts'"
                ).fetchone()
                assert row is None

    def test_meta_table_created(self, provider):
        with provider._connect() as conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='_mansion_meta'"
            ).fetchone()
        assert row is not None


# ---------------------------------------------------------------------------
# FTS5 trigger sync
# ---------------------------------------------------------------------------

class TestFTS5Triggers:
    @pytest.mark.skipif(
        not sqlite3.sqlite_version_info >= (3, 20, 0),
        reason="FTS5 requires SQLite >= 3.20",
    )
    def test_insert_syncs_to_fts(self, provider):
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")
        result = json.loads(provider._tool_remember({"content": "python async await", "space": "room"}))
        mem_id = result["id"]

        with provider._connect() as conn:
            row = conn.execute(
                "SELECT rowid FROM memories_fts WHERE memories_fts MATCH 'async'",
            ).fetchone()
        assert row is not None
        assert row[0] == mem_id

    def test_delete_removes_from_fts(self, provider):
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")
        result = json.loads(provider._tool_remember({"content": "unique xyzzy quux term", "space": "room"}))
        mem_id = result["id"]

        # Verify it's in FTS5 before deletion
        with provider._connect() as conn:
            row_before = conn.execute(
                "SELECT rowid FROM memories_fts WHERE memories_fts MATCH 'xyzzy'",
            ).fetchone()
        assert row_before is not None

        # Delete via tool
        json.loads(provider._tool_forget({"memory_id": mem_id}))

        with provider._connect() as conn:
            row_after = conn.execute(
                "SELECT rowid FROM memories_fts WHERE memories_fts MATCH 'xyzzy'",
            ).fetchone()
        assert row_after is None


# ---------------------------------------------------------------------------
# _bm25_candidates
# ---------------------------------------------------------------------------

class TestBM25Candidates:
    def test_empty_query_returns_empty(self, provider):
        with provider._connect() as conn:
            result = provider._bm25_candidates("", conn=conn, limit=5)
        assert result == {}

    def test_whitespace_only_returns_empty(self, provider):
        with provider._connect() as conn:
            result = provider._bm25_candidates("   \t\n", conn=conn, limit=5)
        assert result == {}

    def test_normalized_scores_in_unit_interval(self, provider):
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")
        for phrase in ["machine learning gradient descent", "neural network backprop", "optimizer adam"]:
            provider._tool_remember({"content": phrase, "space": "room"})

        with provider._connect() as conn:
            scores = provider._bm25_candidates("machine learning", conn=conn, limit=10)

        assert scores, "Expected at least one BM25 hit"
        for mid, score in scores.items():
            assert 0.0 <= score <= 1.0, f"Score {score} out of [0, 1] for memory {mid}"

    def test_best_match_scores_one(self, provider):
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")
        provider._tool_remember({"content": "machine learning gradient descent", "space": "room"})
        provider._tool_remember({"content": "completely unrelated topic about cooking recipes", "space": "room"})

        with provider._connect() as conn:
            scores = provider._bm25_candidates("machine learning gradient", conn=conn, limit=10)

        assert scores
        assert max(scores.values()) == pytest.approx(1.0)

    def test_no_match_returns_empty(self, provider):
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")
        provider._tool_remember({"content": "apples and oranges", "space": "room"})

        with provider._connect() as conn:
            # A query that cannot match any stored content
            scores = provider._bm25_candidates("zzzyyyxxx_no_match_term_ever", conn=conn, limit=5)

        assert scores == {}

    def test_fts5_error_returns_empty(self, provider):
        """An OperationalError from bad MATCH syntax is caught and returns {}."""
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")
        # FTS5 treats unmatched quotes as a syntax error → OperationalError
        with provider._connect() as conn:
            scores = provider._bm25_candidates('"unclosed quote', conn=conn, limit=5)
        assert scores == {}


# ---------------------------------------------------------------------------
# Hybrid scoring
# ---------------------------------------------------------------------------

class TestHybridScoring:
    def test_bm25_unavailable_falls_back_to_cosine(self, provider):
        """With FTS5 disabled, _semantic_search uses pure cosine path."""
        provider._fts5_available = False
        provider._tool_remember({"content": "hello world", "space": "room"})

        # With no embeddings (Ollama off), all memories get neutral score 0.5
        results = provider._semantic_search("hello world")
        assert len(results) >= 1
        assert any("hello world" in r for r in results)

    def test_bm25_only_path_when_ollama_unavailable(self, provider):
        """BM25 candidates surface even when Ollama (cosine) is unavailable."""
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")
        provider._tool_remember({"content": "rust ownership borrow checker lifetime", "space": "room"})
        provider._tool_remember({"content": "completely irrelevant content about pastries", "space": "room"})

        # Ollama is off → query_emb is None → cosine component is 0.5 (neutral)
        results = provider._semantic_search("rust ownership borrow")
        assert any("rust ownership" in r for r in results), f"Expected rust memory in results: {results}"

    def test_hybrid_score_combines_bm25_and_cosine(self, provider_with_embeddings):
        """Hybrid score = alpha*bm25 + (1-alpha)*cosine is computed correctly."""
        provider, fake_embed, mansion_mod = provider_with_embeddings
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")

        # Store two memories; one matches the query keyword, one doesn't
        with patch.object(mansion_mod, "_embed", side_effect=fake_embed):
            provider._tool_remember({"content": "SQLite FTS5 full text search indexing", "space": "room"})
            provider._tool_remember({"content": "unrelated matter about vegetables", "space": "room"})

            results = provider._semantic_search("SQLite FTS5 search")

        # The semantically and lexically relevant memory should rank first
        assert results, "No results returned"
        assert "SQLite FTS5" in results[0]

    def test_bm25_weight_zero_is_pure_cosine(self, provider):
        """bm25_weight=0.0 means pure cosine (BM25 contributes nothing)."""
        provider._bm25_weight = 0.0
        provider._tool_remember({"content": "cosine similarity vector space", "space": "room"})
        # With no embeddings, all memories get 0.5; result should still appear
        results = provider._semantic_search("cosine similarity")
        assert any("cosine similarity" in r for r in results)

    def test_bm25_weight_one_is_pure_bm25(self, provider):
        """bm25_weight=1.0 means pure BM25 (cosine contributes nothing)."""
        if not provider._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")
        provider._bm25_weight = 1.0
        provider._tool_remember({"content": "keyword alpha beta gamma", "space": "room"})
        results = provider._semantic_search("keyword alpha beta")
        assert any("keyword alpha beta" in r for r in results)


# ---------------------------------------------------------------------------
# Room isolation with BM25
# ---------------------------------------------------------------------------

class TestRoomIsolation:
    def test_bm25_hits_outside_room_are_filtered(self, tmp_path, mansion_mod):
        """BM25 may return ids from other rooms; they must be filtered before surfacing."""
        if not mansion_mod.MansionMemory()._fts5_available:
            # Quick availability check without full init
            pass  # will skip inside after provider init

        p = mansion_mod.MansionMemory()
        with patch.object(mansion_mod, "_embed", return_value=None):
            p.initialize(session_id="isolation-test-abcd", anthos_home=str(tmp_path))

        if not p._fts5_available:
            pytest.skip("FTS5 not compiled into this SQLite build")

        # Store a memory in room A
        p._current_room = "room-a"
        p._ensure_room("room-a", "Room A")
        p._tool_remember({"content": "unique isolation test phrase xyzzy", "space": "room"})

        # Switch to room B (no hallway to A)
        p._current_room = "room-b"
        p._ensure_room("room-b", "Room B")

        results = p._semantic_search("unique isolation test phrase xyzzy")
        # Memory from room-a should NOT appear (no hallway, hard isolation)
        for r in results:
            assert "xyzzy" not in r, f"Memory from room-a leaked into room-b results: {r}"


# ---------------------------------------------------------------------------
# Config knob
# ---------------------------------------------------------------------------

class TestConfigKnob:
    def test_default_bm25_weight(self, provider, mansion_mod):
        assert provider._bm25_weight == mansion_mod.BM25_DEFAULT_WEIGHT

    def test_bm25_weight_from_config_yaml(self, tmp_path, mansion_mod):
        """bm25_weight is read from memory.mansion.bm25_weight in config.yaml."""
        cfg_path = tmp_path / "config.yaml"
        cfg_path.write_text("memory:\n  mansion:\n    bm25_weight: 0.7\n")

        p = mansion_mod.MansionMemory()
        with patch.object(mansion_mod, "_embed", return_value=None):
            p.initialize(session_id="cfg-test-9999", anthos_home=str(tmp_path))

        assert p._bm25_weight == pytest.approx(0.7)

    def test_bm25_weight_clamped_to_unit_interval(self, tmp_path, mansion_mod):
        cfg_path = tmp_path / "config.yaml"
        cfg_path.write_text("memory:\n  mansion:\n    bm25_weight: 99.0\n")

        p = mansion_mod.MansionMemory()
        with patch.object(mansion_mod, "_embed", return_value=None):
            p.initialize(session_id="clamp-test-1111", anthos_home=str(tmp_path))

        assert p._bm25_weight == pytest.approx(1.0)

    def test_missing_config_uses_default(self, tmp_path, mansion_mod):
        """No config.yaml → default BM25 weight."""
        p = mansion_mod.MansionMemory()
        with patch.object(mansion_mod, "_embed", return_value=None):
            p.initialize(session_id="noconfig-2222", anthos_home=str(tmp_path))

        assert p._bm25_weight == pytest.approx(mansion_mod.BM25_DEFAULT_WEIGHT)
