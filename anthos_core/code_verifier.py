"""Test-time Python code verification for Anthos Agent (Verification-First).

Extracts fenced ``python`` code blocks from a model's draft reply, checks syntax
(and executes ``unittest`` suites when present) in an isolated temp directory
with a strict timeout, and returns structured pass/error feedback so the caller
can run a single automatic self-repair pass before replying to the user.
"""

from __future__ import annotations

import py_compile
import re
import subprocess
import sys
import tempfile
from pathlib import Path

_PY_BLOCK_RE = re.compile(r"```python\s*\n([\s\S]*?)```", re.IGNORECASE)


def extract_python_blocks(text: str) -> list[str]:
    return [m.group(1).strip() for m in _PY_BLOCK_RE.finditer(text or "") if m.group(1).strip()]


def verify_python_reply(reply: str, timeout_sec: int = 6) -> tuple[bool, str, bool]:
    """Verify Python code blocks in *reply*.

    Returns ``(passed, error_output, had_python)``.
    - If *reply* contains no ``python`` block, returns ``(True, "", False)``.
    - Always checks syntax via ``py_compile``.
    - If ``unittest`` is present, runs ``python3 -m unittest`` in an isolated
      temp directory with *timeout_sec*.
    """
    blocks = extract_python_blocks(reply)
    if not blocks:
        return True, "", False

    combined = "\n\n".join(blocks)
    with tempfile.TemporaryDirectory(prefix="anthos_verify_") as tmp:
        tmp_path = Path(tmp)
        script = tmp_path / "solution.py"
        script.write_text(combined + "\n", encoding="utf-8")

        try:
            py_compile.compile(str(script), doraise=True)
        except py_compile.PyCompileError as exc:
            return False, str(exc), True

        if "unittest" in combined:
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "unittest", "discover", "-s", str(tmp_path), "-p", "solution.py"],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec,
                )
                if proc.returncode != 0:
                    err = (proc.stdout + "\n" + proc.stderr).strip()
                    return False, err[:800], True
            except subprocess.TimeoutExpired:
                return False, f"Unit tests timed out after {timeout_sec}s", True

    return True, "", True
