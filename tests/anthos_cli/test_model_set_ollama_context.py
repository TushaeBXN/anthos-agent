"""Choosing a local Ollama server gives it a usable context window."""

import pytest

from anthos_cli.web_server import _apply_main_model_assignment, _apply_ollama_context

OLLAMA = "http://127.0.0.1:11434/v1"


@pytest.mark.parametrize("server,expected", [("ollama", 65536), ("lm-studio", None)])
def test_context_is_set_only_for_ollama(monkeypatch, server, expected):
    monkeypatch.setattr(
        "agent.model_metadata.detect_local_server_type", lambda *a, **k: server
    )
    cfg = {}
    _apply_ollama_context(cfg, "custom", OLLAMA)
    assert cfg.get("ollama_num_ctx") == expected


def test_user_chosen_context_is_kept_on_the_same_server():
    cfg = {"provider": "custom", "base_url": OLLAMA, "ollama_num_ctx": 100000}
    cfg = _apply_main_model_assignment(cfg, "custom", "other-model", OLLAMA)
    _apply_ollama_context(cfg, "custom", OLLAMA)
    assert cfg["ollama_num_ctx"] == 100000


def test_context_is_dropped_when_leaving_the_server():
    cfg = {"provider": "custom", "base_url": OLLAMA, "ollama_num_ctx": 65536}
    cfg = _apply_main_model_assignment(cfg, "anthropic", "claude-haiku-4-5")
    assert "ollama_num_ctx" not in cfg
