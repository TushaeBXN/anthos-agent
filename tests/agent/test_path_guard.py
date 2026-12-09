"""Tests for agent/path_guard.py — write-boundary enforcement."""

import json
import pytest


from agent.path_guard import (
    IMMUTABLE_PATHS,
    check_write,
    check_write_json,
)


class TestImmutablePaths:
    def test_set_is_non_empty(self):
        assert len(IMMUTABLE_PATHS) > 0

    def test_core_files_present(self):
        assert "run_agent.py" in IMMUTABLE_PATHS
        assert "agent/curator.py" in IMMUTABLE_PATHS
        assert "model_tools.py" in IMMUTABLE_PATHS
        assert "agent/path_guard.py" in IMMUTABLE_PATHS


class TestCheckWrite:
    # Non-write tools are always allowed
    def test_allows_non_write_tool(self):
        assert check_write("read_file", {"path": "run_agent.py"}) is None

    # Terminal read commands are always allowed (no write indicator)
    def test_allows_terminal_cat(self):
        assert check_write("terminal", {"command": "cat run_agent.py"}) is None

    def test_allows_terminal_grep(self):
        assert check_write("terminal", {"command": "grep foo run_agent.py"}) is None

    def test_allows_terminal_python_read(self):
        assert check_write("terminal", {"command": "python run_agent.py --help"}) is None

    # Write tools targeting safe paths are allowed
    def test_allows_write_to_safe_path(self):
        assert check_write("write_file", {"path": "some_new_file.py"}) is None

    def test_allows_terminal_non_protected(self):
        assert check_write("terminal", {"command": "echo hello"}) is None

    # Write tools targeting protected paths are blocked
    def test_blocks_write_file_to_run_agent(self):
        result = check_write("write_file", {"path": "run_agent.py"})
        assert result is not None
        assert "run_agent.py" in result

    def test_blocks_patch_to_model_tools(self):
        result = check_write("patch", {"path": "model_tools.py"})
        assert result is not None

    def test_blocks_terminal_redirect_to_curator(self):
        result = check_write("terminal", {"command": "echo x > agent/curator.py"})
        assert result is not None
        assert "agent/curator.py" in result

    def test_blocks_terminal_tee_to_model_tools(self):
        result = check_write("terminal", {"command": "cat patch.py | tee model_tools.py"})
        assert result is not None

    def test_blocks_terminal_sed_inplace(self):
        result = check_write("terminal", {"command": "sed -i 's/old/new/' run_agent.py"})
        assert result is not None

    def test_blocks_case_insensitive(self):
        # On case-folding filesystems paths may arrive uppercased
        result = check_write("write_file", {"path": "RUN_AGENT.PY"})
        assert result is not None

    def test_blocks_path_containing_fragment(self):
        # Absolute path still matches the fragment
        result = check_write("write_file", {"path": "/home/user/anthos-agent/model_tools.py"})
        assert result is not None

    def test_blocks_guard_itself(self):
        result = check_write("write_file", {"path": "agent/path_guard.py"})
        assert result is not None

    # Graceful handling of unexpected args
    def test_no_error_on_missing_args(self):
        assert check_write("write_file", {}) is None

    def test_no_error_on_none_values(self):
        assert check_write("terminal", {"command": None}) is None


class TestCheckWriteJson:
    def test_returns_none_when_allowed(self):
        assert check_write_json("read_file", {"path": "run_agent.py"}) is None

    def test_returns_json_string_when_blocked(self):
        result = check_write_json("write_file", {"path": "run_agent.py"})
        assert result is not None
        parsed = json.loads(result)
        assert "error" in parsed
        assert "run_agent.py" in parsed["error"]

    def test_json_is_valid(self):
        result = check_write_json("terminal", {"command": "cat > model_tools.py"})
        assert result is not None
        # Should not raise
        json.loads(result)


class TestCuratorAliasImport:
    """CURATOR_IMMUTABLE_PATHS in curator.py must equal IMMUTABLE_PATHS."""

    def test_curator_alias_matches(self):
        from agent.curator import CURATOR_IMMUTABLE_PATHS
        assert CURATOR_IMMUTABLE_PATHS is IMMUTABLE_PATHS
