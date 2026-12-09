"""Tests for agent.skill_eval — per-turn skill outcome tracking."""

import json
import threading
from pathlib import Path
from unittest.mock import patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fresh_module():
    """Reload skill_eval with a clean thread-local state."""
    import importlib
    import agent.skill_eval as m
    importlib.reload(m)
    return m


# ---------------------------------------------------------------------------
# Thread-local tracker
# ---------------------------------------------------------------------------

class TestThreadLocal:
    def test_notify_before_activate_is_noop(self):
        m = _fresh_module()
        m.clear_turn()  # ensure clean state
        m.notify_skill_used("foo")
        assert m.get_turn_skills() == set()

    def test_activate_then_notify(self):
        m = _fresh_module()
        m.activate_turn()
        m.notify_skill_used("alpha")
        m.notify_skill_used("beta")
        m.notify_skill_used("alpha")  # duplicate — set deduplicates
        assert m.get_turn_skills() == {"alpha", "beta"}

    def test_clear_resets_tracker(self):
        m = _fresh_module()
        m.activate_turn()
        m.notify_skill_used("x")
        m.clear_turn()
        assert m.get_turn_skills() == set()

    def test_tracker_is_thread_isolated(self):
        import agent.skill_eval as m
        m.activate_turn()
        m.notify_skill_used("main_skill")

        results = {}

        def _worker():
            # Different thread — should see empty tracker
            results["before"] = m.get_turn_skills()
            m.activate_turn()
            m.notify_skill_used("worker_skill")
            results["after"] = m.get_turn_skills()

        t = threading.Thread(target=_worker)
        t.start()
        t.join()

        assert results["before"] == set()
        assert results["after"] == {"worker_skill"}
        # Main thread still has its own tracker
        assert "main_skill" in m.get_turn_skills()


# ---------------------------------------------------------------------------
# record_outcomes
# ---------------------------------------------------------------------------

class TestRecordOutcomes:
    def test_empty_skills_is_noop(self, tmp_path):
        import agent.skill_eval as m
        # Should not raise or write anything
        m.record_outcomes(set(), success=True)

    def test_success_recorded(self, tmp_path):
        usage_path = tmp_path / "skills" / ".usage.json"
        usage_path.parent.mkdir(parents=True)

        import agent.skill_eval as m
        import tools.skill_usage as su

        with patch.object(su, "_usage_file", return_value=usage_path):
            m.record_outcomes({"my-skill"}, success=True)
            data = json.loads(usage_path.read_text())

        assert data["my-skill"]["success_count"] == 1
        assert data["my-skill"]["fail_count"] == 0
        assert data["my-skill"]["last_outcome_at"] is not None

    def test_failure_recorded(self, tmp_path):
        usage_path = tmp_path / "skills" / ".usage.json"
        usage_path.parent.mkdir(parents=True)

        import agent.skill_eval as m
        import tools.skill_usage as su

        with patch.object(su, "_usage_file", return_value=usage_path):
            m.record_outcomes({"bad-skill"}, success=False)
            data = json.loads(usage_path.read_text())

        assert data["bad-skill"]["success_count"] == 0
        assert data["bad-skill"]["fail_count"] == 1

    def test_multiple_skills_all_recorded(self, tmp_path):
        usage_path = tmp_path / "skills" / ".usage.json"
        usage_path.parent.mkdir(parents=True)

        import agent.skill_eval as m
        import tools.skill_usage as su

        with patch.object(su, "_usage_file", return_value=usage_path):
            m.record_outcomes({"skill-a", "skill-b", "skill-c"}, success=True)
            data = json.loads(usage_path.read_text())

        for name in ("skill-a", "skill-b", "skill-c"):
            assert data[name]["success_count"] == 1

    def test_accumulated_across_calls(self, tmp_path):
        usage_path = tmp_path / "skills" / ".usage.json"
        usage_path.parent.mkdir(parents=True)

        import agent.skill_eval as m
        import tools.skill_usage as su

        with patch.object(su, "_usage_file", return_value=usage_path):
            m.record_outcomes({"x"}, success=True)
            m.record_outcomes({"x"}, success=True)
            m.record_outcomes({"x"}, success=False)
            data = json.loads(usage_path.read_text())

        assert data["x"]["success_count"] == 2
        assert data["x"]["fail_count"] == 1

    def test_import_error_does_not_raise(self):
        import agent.skill_eval as m
        with patch.dict("sys.modules", {"tools.skill_usage": None}):
            # Should not propagate the ImportError
            m.record_outcomes({"some-skill"}, success=True)


# ---------------------------------------------------------------------------
# _is_successful_turn (via turn_finalizer)
# ---------------------------------------------------------------------------

class TestIsSuccessfulTurn:
    def setup_method(self):
        from agent.turn_finalizer import _is_successful_turn
        self.fn = _is_successful_turn

    def test_text_response_is_success(self):
        assert self.fn(False, False, "text_response(finish_reason=stop)") is True

    def test_partial_stream_recovery_is_success(self):
        assert self.fn(False, False, "partial_stream_recovery") is True

    def test_interrupted_is_failure(self):
        assert self.fn(True, False, "text_response(finish_reason=stop)") is False

    def test_failed_is_failure(self):
        assert self.fn(False, True, "text_response(finish_reason=stop)") is False

    def test_budget_exhausted_is_failure(self):
        assert self.fn(False, False, "budget_exhausted") is False

    def test_max_iterations_is_failure(self):
        assert self.fn(False, False, "max_iterations_reached(90/90)") is False

    def test_guardrail_halt_is_failure(self):
        assert self.fn(False, False, "guardrail_halt") is False

    def test_unknown_reason_is_not_success(self):
        assert self.fn(False, False, "unknown") is False
