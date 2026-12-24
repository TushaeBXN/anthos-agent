"""Centralized Anthos Portal request tags.

Every Anthos request that hits the Anthos Portal — main agent loop, auxiliary
client (compression / titles / vision / web_extract / session_search / etc.),
and any future code path — must carry the same product-attribution tags so
Anthos can attribute usage to Anthos Agent and bucket it by client release.

Tag shape (sent in OpenAI-compatible ``extra_body['tags']``):

    [
        "product=anthos-agent",
        "client=anthos-client-v<__version__>",
    ]

The version is sourced live from ``anthos_cli.__version__`` so it auto-aligns
to whatever release is installed; the release script
(``scripts/release.py``) regex-bumps that single string, and every Portal
request picks up the new tag on the next process start.

Why one helper instead of inlining the literal at each site:
* Four call sites (main loop profile, aux client, run_agent compression
  fallback, web_tools fallback) used to drift apart — see PR #24194 which
  only got the aux site, leaving the main loop sending a different tag set.
* Tests should assert the same tag list everywhere; centralizing makes that
  assertion a one-liner against this module.

Do NOT pre-compute these as module-level constants in the consumers. The
version can change at runtime (editable installs, hot-reload tooling), and
``anthos_cli.__version__`` is the canonical source of truth.
"""

from __future__ import annotations

from typing import List


def _anthos_version() -> str:
    """Return the current Anthos release version, e.g. ``"0.13.0"``.

    Falls back to ``"unknown"`` if ``anthos_cli`` cannot be imported (should
    never happen in a real install — guarded for defensive testing).
    """
    try:
        from anthos_cli import __version__
        return __version__
    except Exception:
        return "unknown"


def anthos_client_tag() -> str:
    """Return the ``client=...`` tag for Anthos Portal requests.

    Format: ``client=anthos-client-v<MAJOR>.<MINOR>.<PATCH>``.
    """
    return f"client=anthos-client-v{_anthos_version()}"


def anthos_portal_tags() -> List[str]:
    """Return the canonical list of Anthos Portal product tags.

    Always returns a fresh list so callers can mutate it freely
    (e.g. ``merged_extra.setdefault("tags", []).extend(anthos_portal_tags())``).
    """
    return ["product=anthos-agent", anthos_client_tag()]
