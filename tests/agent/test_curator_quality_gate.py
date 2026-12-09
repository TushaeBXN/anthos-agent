"""Tests for the curator quality gate extension to apply_automatic_transitions.

Covers:
  - min_success_rate = 0 (default) → gate disabled, old behavior preserved
  - Quality gate blocks promotion when success rate is too low
  - Quality gate passes when rate is sufficient
  - min_outcome_samples not yet reached → gate skipped (not enough data)
  - Deadline overrides quality gate so a skill never stays probationary forever
  - get_promotion_gate_config parses new keys with safe defaults
"""

import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_row(
    name: str,
    *,
    state: str = "probationary",
    use_count: int = 5,
    success_count: int = 0,
    fail_count: int = 0,
    created_days_ago: int = 1,
    pinned: bool = False,
) -> dict:
    created = datetime.now(timezone.utc) - timedelta(days=created_days_ago)
    return {
        "name": name,
        "state": state,
        "use_count": use_count,
        "success_count": success_count,
        "fail_count": fail_count,
        "created_at": created.isoformat(),
        "last_activity_at": None,
        "created_by": "agent",
        "pinned": pinned,
        "_persisted": True,
    }


# ---------------------------------------------------------------------------
# get_promotion_gate_config
# ---------------------------------------------------------------------------

class TestGetPromotionGateConfig:
    def _call(self, cfg_overrides: dict):
        from agent.curator import get_promotion_gate_config
        # _load_config() returns cfg["curator"], so mock it directly
        curator_cfg = {"promotion_gate": cfg_overrides}
        with patch("agent.curator._load_config", return_value=curator_cfg):
            return get_promotion_gate_config()

    def test_defaults_when_empty(self):
        gate = self._call({})
        assert gate["min_uses"] == 3
        assert gate["max_probationary_days"] == 7
        assert gate["min_success_rate"] == 0.0
        assert gate["min_outcome_samples"] == 1

    def test_custom_min_success_rate(self):
        gate = self._call({"min_success_rate": 0.7})
        assert gate["min_success_rate"] == pytest.approx(0.7)

    def test_min_success_rate_clamped_above_1(self):
        gate = self._call({"min_success_rate": 1.5})
        assert gate["min_success_rate"] == pytest.approx(1.0)

    def test_min_success_rate_clamped_below_0(self):
        gate = self._call({"min_success_rate": -0.1})
        assert gate["min_success_rate"] == pytest.approx(0.0)

    def test_bad_type_falls_back_to_default(self):
        gate = self._call({"min_success_rate": "not-a-float"})
        assert gate["min_success_rate"] == 0.0

    def test_min_outcome_samples_minimum_1(self):
        gate = self._call({"min_outcome_samples": 0})
        assert gate["min_outcome_samples"] == 1

    def test_custom_min_outcome_samples(self):
        gate = self._call({"min_outcome_samples": 5})
        assert gate["min_outcome_samples"] == 5


# ---------------------------------------------------------------------------
# apply_automatic_transitions — quality gate integration
# ---------------------------------------------------------------------------

class TestQualityGate:
    """Integration tests for the probationary promotion gate in curator."""

    def _run(self, rows, gate_cfg=None):
        """Run apply_automatic_transitions with the given rows and gate config."""
        from agent.curator import apply_automatic_transitions, get_promotion_gate_config

        confirmed = []

        def _fake_confirm(name):
            confirmed.append(name)

        gate_cfg = gate_cfg or {}
        # _load_config() returns cfg["curator"], so mock it at that level
        curator_cfg = {"promotion_gate": {"min_uses": 3, **gate_cfg}}

        import tools.skill_usage as _u
        with (
            patch("agent.curator._load_config", return_value=curator_cfg),
            patch.object(_u, "agent_created_report", return_value=rows),
            patch.object(_u, "confirm_probationary", side_effect=_fake_confirm),
            patch.object(_u, "set_state"),
            patch.object(_u, "seed_record_if_missing"),
        ):
            counts = apply_automatic_transitions()

        return counts, confirmed

    def test_default_gate_promotes_on_frequency_alone(self):
        """With min_success_rate=0, a skill at use_count >= 3 promotes regardless of outcomes."""
        row = _make_row("skill-a", use_count=3, success_count=0, fail_count=0)
        counts, confirmed = self._run([row])
        assert "skill-a" in confirmed

    def test_quality_gate_blocks_low_success_rate(self):
        """min_success_rate=0.7: a skill with 1/3 (33%) success rate must not promote."""
        row = _make_row("skill-b", use_count=5, success_count=1, fail_count=2)
        counts, confirmed = self._run(
            [row],
            gate_cfg={"min_success_rate": 0.7, "min_outcome_samples": 1},
        )
        assert "skill-b" not in confirmed

    def test_quality_gate_allows_sufficient_rate(self):
        """min_success_rate=0.6: a skill with 3/4 (75%) success rate promotes."""
        row = _make_row("skill-c", use_count=5, success_count=3, fail_count=1)
        counts, confirmed = self._run(
            [row],
            gate_cfg={"min_success_rate": 0.6, "min_outcome_samples": 1},
        )
        assert "skill-c" in confirmed

    def test_quality_gate_skipped_below_min_samples(self):
        """When total outcomes < min_outcome_samples the quality gate is not applied."""
        # 1 success, 1 fail = 50% — would fail a 0.7 gate
        # But min_outcome_samples=5 means we don't have enough data yet → promote anyway
        row = _make_row("skill-d", use_count=5, success_count=1, fail_count=1)
        counts, confirmed = self._run(
            [row],
            gate_cfg={"min_success_rate": 0.7, "min_outcome_samples": 5},
        )
        assert "skill-d" in confirmed

    def test_deadline_overrides_quality_gate(self):
        """When max_probationary_days has passed, the skill promotes even with 0% success."""
        row = _make_row(
            "skill-e",
            use_count=5,
            success_count=0,
            fail_count=5,
            created_days_ago=10,  # older than default 7 days
        )
        counts, confirmed = self._run(
            [row],
            gate_cfg={
                "max_probationary_days": 7,
                "min_success_rate": 1.0,  # extreme gate
                "min_outcome_samples": 1,
            },
        )
        assert "skill-e" in confirmed

    def test_no_outcomes_recorded_quality_gate_skipped(self):
        """Zero outcomes → gate not applied (not enough samples)."""
        row = _make_row("skill-f", use_count=5, success_count=0, fail_count=0)
        counts, confirmed = self._run(
            [row],
            gate_cfg={"min_success_rate": 0.8, "min_outcome_samples": 1},
        )
        # 0 total samples < min_outcome_samples=1 → gate skipped → promotes
        assert "skill-f" in confirmed

    def test_exact_rate_boundary_passes(self):
        """A skill exactly at the threshold passes (>=, not >)."""
        row = _make_row("skill-g", use_count=5, success_count=7, fail_count=3)  # 70%
        counts, confirmed = self._run(
            [row],
            gate_cfg={"min_success_rate": 0.7, "min_outcome_samples": 1},
        )
        assert "skill-g" in confirmed

    def test_promoted_count_incremented(self):
        row = _make_row("skill-h", use_count=5, success_count=4, fail_count=1)
        counts, confirmed = self._run(
            [row],
            gate_cfg={"min_success_rate": 0.6, "min_outcome_samples": 1},
        )
        assert counts["promoted"] == 1

    def test_blocked_skill_not_in_promoted_count(self):
        row = _make_row("skill-i", use_count=5, success_count=1, fail_count=4)  # 20%
        counts, confirmed = self._run(
            [row],
            gate_cfg={"min_success_rate": 0.7, "min_outcome_samples": 1},
        )
        assert counts["promoted"] == 0
        assert "skill-i" not in confirmed
