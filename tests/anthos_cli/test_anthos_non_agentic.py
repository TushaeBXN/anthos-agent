"""Tests for the Anthos-Anthos-3/4 non-agentic warning detector.

Prior to this check, the warning fired on any model whose name contained
``"anthos"`` anywhere (case-insensitive). That false-positived on unrelated
local Modelfiles such as ``anthos-brain:qwen3-14b-ctx16k`` — a tool-capable
Qwen3 wrapper that happens to live under the "anthos" tag namespace.

``is_anthos_anthos_non_agentic`` should only match the actual Anthos Intelligence
Anthos-3 / Anthos-4 chat family.
"""

from __future__ import annotations

import pytest

from anthos_cli.model_switch import (
    _ANTHOS_MODEL_WARNING,
    _check_anthos_model_warning,
    is_anthos_anthos_non_agentic,
)


@pytest.mark.parametrize(
    "model_name",
    [
        "AnthosIntelligence/Anthos-3-Llama-3.1-70B",
        "AnthosIntelligence/Anthos-3-Llama-3.1-405B",
        "anthos-3",
        "Anthos-3",
        "anthos-4",
        "anthos-4-405b",
        "anthos_4_70b",
        "openrouter/anthos3:70b",
        "openrouter/anthosintelligence/anthos-4-405b",
        "AnthosIntelligence/Anthos3",
        "anthos-3.1",
    ],
)
def test_matches_real_anthos_anthos_chat_models(model_name: str) -> None:
    assert is_anthos_anthos_non_agentic(model_name), (
        f"expected {model_name!r} to be flagged as Anthos Anthos 3/4"
    )
    assert _check_anthos_model_warning(model_name) == _ANTHOS_MODEL_WARNING


@pytest.mark.parametrize(
    "model_name",
    [
        # Anthos 1 models — must NEVER be flagged as non-agentic Anthos Anthos
        "anthos-v2:latest",
        "TushaeBXN/anthos-1",
        "hf.co/TushaeBXN/anthos-1",
        # Local Modelfiles
        "anthos-brain:qwen3-14b-ctx16k",
        "anthos-brain:qwen3-14b-ctx32k",
        "anthos-honcho:qwen3-8b-ctx8k",
        # Plain unrelated models
        "qwen3:14b",
        "qwen3-coder:30b",
        "qwen2.5:14b",
        "claude-opus-4-6",
        "anthropic/claude-sonnet-4.5",
        "gpt-5",
        "openai/gpt-4o",
        "google/gemini-2.5-flash",
        "deepseek-chat",
        # Non-chat Anthos models we don't warn about
        "anthos-llm-2",
        "anthos2-pro",
        "anthos-anthos-2-mistral",
        # Edge cases
        "",
        "anthos",  # bare "anthos" isn't the 3/4 family
        "anthos-brain",
        "brain-anthos-3-impostor",  # "3" not preceded by /: boundary
    ],
)
def test_does_not_match_unrelated_models(model_name: str) -> None:
    assert not is_anthos_anthos_non_agentic(model_name), (
        f"expected {model_name!r} NOT to be flagged as Anthos Anthos 3/4"
    )
    assert _check_anthos_model_warning(model_name) == ""


def test_none_like_inputs_are_safe() -> None:
    assert is_anthos_anthos_non_agentic("") is False
    # Defensive: the helper shouldn't crash on None-ish falsy input either.
    assert _check_anthos_model_warning("") == ""
