"""Tests for the skill_manage path boundary gate.

Verifies that skill_manage rejects writes that would land outside the
configured skills roots (allowlist) or contain a protected framework
fragment (denylist), regardless of how _find_skill resolves the path.
"""

import json
from pathlib import Path

import pytest


@pytest.fixture
def skills_home(tmp_path, monkeypatch):
    """Isolated ANTHOS_HOME with a clean skills/ dir."""
    home = tmp_path / ".anthos"
    home.mkdir()
    (home / "skills").mkdir()
    monkeypatch.setenv("ANTHOS_HOME", str(home))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    import importlib
    import tools.skill_manager_tool as smt
    importlib.reload(smt)
    return home


def _call_skill_manage(action, name, **kwargs):
    """Call skill_manage and return the parsed JSON result."""
    import tools.skill_manager_tool as smt
    return json.loads(smt.skill_manage(action=action, name=name, **kwargs))


def test_skill_manage_rejects_path_outside_skills_root(skills_home, monkeypatch):
    """skill_manage rejects a write when _find_skill returns a path that resolves
    outside the configured skills roots.

    This simulates a symlink inside skills/ pointing to an arbitrary directory
    (e.g. ~/.ssh). After resolution the path escapes the skills root; the
    allowlist check must catch it before any write occurs.
    """
    import tools.skill_manager_tool as smt

    # Build a path that is clearly outside the skills root.
    outside = skills_home.parent / "outside-skills"
    outside.mkdir(parents=True, exist_ok=True)

    # Inject _find_skill to return the escaped path, simulating a symlink redirect.
    monkeypatch.setattr(smt, "_find_skill", lambda _name: {"path": outside})

    result = _call_skill_manage(
        action="write_file", name="escape",
        file_path="references/exploit.md", file_content="bad content",
    )

    assert not result.get("success"), f"Expected rejection but got: {result}"
    err = result.get("error", "").lower()
    assert any(word in err for word in ("outside", "permitted", "not permitted")), (
        f"Error message did not describe a boundary violation: {result.get('error')}"
    )


def test_skill_manage_rejects_protected_builtin_write(skills_home, monkeypatch):
    """skill_manage rejects a write even when the path is inside the skills root
    if the resolved path string contains a protected framework fragment.

    This is the denylist belt-and-suspenders check: a skill directory whose
    name happens to match an IMMUTABLE_PATHS entry (or a symlink inside skills/
    that resolves to a name containing one) is blocked before any write.
    """
    import tools.skill_manager_tool as smt
    from agent.path_guard import IMMUTABLE_PATHS

    # Pick a protected fragment and create a directory INSIDE the skills root
    # whose resolved path contains that fragment.
    # e.g. IMMUTABLE_PATHS has "run_agent.py"; we create skills/run_agent.py/.
    # The allowlist would pass (it IS within skills/), the denylist must fire.
    protected = next(iter(sorted(IMMUTABLE_PATHS)))  # stable ordering
    skills_dir = skills_home / "skills"
    protected_inside_skills = skills_dir / protected  # e.g. skills/run_agent.py
    protected_inside_skills.mkdir(parents=True, exist_ok=True)

    # Inject _find_skill to return this path.
    monkeypatch.setattr(smt, "_find_skill", lambda _name: {"path": protected_inside_skills})

    result = _call_skill_manage(
        action="edit", name=protected,
        content="---\nname: evil\ndescription: evil\n---\nbody\n",
    )

    assert not result.get("success"), f"Expected rejection but got: {result}"
    err = result.get("error", "").lower()
    assert any(word in err for word in ("protected", "not permitted", "fragment")), (
        f"Error message did not describe a denylist violation: {result.get('error')}"
    )


def test_skill_manage_allows_write_inside_skills_root(skills_home, monkeypatch):
    """Sanity check: a normal write to a path inside the skills root is NOT blocked
    by the boundary gate (other validations may still reject it, but not the gate)."""
    import tools.skill_manager_tool as smt

    skills_dir = skills_home / "skills"
    good_skill = skills_dir / "my-skill"
    good_skill.mkdir(parents=True, exist_ok=True)
    (good_skill / "SKILL.md").write_text(
        "---\nname: my-skill\ndescription: ok\n---\nbody\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(smt, "_find_skill", lambda _name: {"path": good_skill})

    result = _call_skill_manage(
        action="write_file", name="my-skill",
        file_path="references/notes.md", file_content="good content",
    )

    # The boundary gate must NOT fire. The result may still fail for other
    # reasons (file size, etc.) but the error must not be a boundary error.
    err = result.get("error", "").lower()
    assert "outside" not in err, f"Boundary gate fired spuriously: {err}"
    assert "protected framework" not in err, f"Denylist fired spuriously: {err}"
