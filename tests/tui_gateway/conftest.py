"""Shared helpers for the tui_gateway tests."""

import pytest


@pytest.fixture()
def preload_plugins():
    """Load plugins before a test patches ``sys.modules``.

    Slash command dispatch discovers plugins, which imports every platform SDK
    (over 10,000 modules). ``patch.dict("sys.modules", ...)`` drops whatever
    was imported inside it, so without this each test paid that cost again.
    """
    from anthos_cli.plugins import discover_plugins

    discover_plugins()
