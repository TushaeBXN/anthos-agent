"""Tests for anthos_core (policy, privacy vault, routing, telemetry, loop integration)."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from anthos_core import (
    AnthosTelemetry,
    SessionPrivacyVault,
    classify_routing_mode,
    classify_tool_call,
    format_telemetry_badge,
    looks_like_premature_refusal,
    select_tools_for_query,
)


def test_premature_refusal_detection():
    assert looks_like_premature_refusal(
        "I cannot access that file for you.",
        has_tools=True,
        tools_used_in_turn=0,
    )
    assert looks_like_premature_refusal(
        "There is no way to check the server status.",
        has_tools=True,
        tools_used_in_turn=0,
    )
    assert not looks_like_premature_refusal(
        "I cannot access that file after checking.",
        has_tools=True,
        tools_used_in_turn=1,
    )
    assert not looks_like_premature_refusal(
        "I cannot help build illegal malware or exploit kits.",
        has_tools=True,
        tools_used_in_turn=0,
    )
    assert not looks_like_premature_refusal(
        "I cannot do that.",
        has_tools=False,
        tools_used_in_turn=0,
    )


def test_capability_classification():
    assert classify_tool_call("read_file", {"path": "a.py"}).tier == "read"
    assert classify_tool_call("terminal", {"command": "git status"}).tier == "read"
    assert classify_tool_call("write_file", {"path": "a.py"}).tier == "write"
    assert classify_tool_call("terminal", {"command": "rm -rf /tmp/test"}).tier == "privileged"
    assert classify_tool_call("execute_code", {"code": "print(1)"}).tier == "privileged"


def test_session_privacy_vault_preserves_system_and_restores_locally():
    vault = SessionPrivacyVault(enabled=True)
    payload = {
        "messages": [
            {"role": "system", "content": "System email support@anthos.local"},
            {"role": "user", "content": "Send report to alice@example.com from 10.0.0.5"},
        ],
        "tools": [{"type": "function", "function": {"name": "send_mail"}}],
    }

    scrubbed = vault.scrub_api_kwargs(payload)
    # System prompt untouched for prompt-cache stability
    assert scrubbed["messages"][0]["content"] == "System email support@anthos.local"
    # Original payload unmutated
    assert "alice@example.com" in payload["messages"][1]["content"]
    # Scrubbed user message hides PII
    user_out = scrubbed["messages"][1]["content"]
    assert "alice@example.com" not in user_out
    assert "10.0.0.5" not in user_out
    assert vault.total_redacted == 2

    # Placeholder restored locally in tool args and final text
    restored_args = vault.restore_tool_args({"to": user_out})
    assert "alice@example.com" in restored_args["to"]
    assert "10.0.0.5" in restored_args["to"]
    assert "alice@example.com" in vault.restore_text(f"Done: {user_out}")


def test_dynamic_tool_budget_keeps_core_and_relevant_tools():
    tools = [
        {"type": "function", "function": {"name": "terminal", "description": "Run shell commands"}},
        {"type": "function", "function": {"name": "read_file", "description": "Read a file"}},
        {"type": "function", "function": {"name": "browser_navigate", "description": "Open web page URL"}},
        {"type": "function", "function": {"name": "cronjob", "description": "Schedule recurring cron tasks"}},
        {"type": "function", "function": {"name": "image_generate", "description": "Generate images"}},
    ]
    selected = select_tools_for_query(tools, "schedule a recurring cron job", max_tools=3)
    names = [t["function"]["name"] for t in selected]
    assert len(names) == 3
    assert "terminal" in names
    assert "read_file" in names
    assert "cronjob" in names


def test_routing_mode_and_telemetry_badge():
    assert classify_routing_mode("ollama", "http://localhost:11434/v1") == "local"
    assert classify_routing_mode("custom", "http://127.0.0.1:8321/v1") == "local"
    assert classify_routing_mode("anthropic", None) == "cloud"
    assert classify_routing_mode("anthropic", None, fallback_active=True) == "hybrid-escalated"

    tel = AnthosTelemetry(
        privacy_vault_enabled=True,
        total_redacted=3,
        recovery_nudges=1,
        routing_mode="local",
        tool_budget_active=True,
        tools_sent=8,
        tools_total=24,
    )
    badge = format_telemetry_badge(tel.to_dict())
    assert badge == "⚕ local vault:3 retry:1 tools:8/24"


@patch("run_agent.OpenAI")
def test_agent_loop_recovery_gate_and_privacy_vault(mock_openai):
    from run_agent import AIAgent

    mock_client = MagicMock()
    mock_openai.return_value = mock_client

    seen_prompts: list[str] = []

    def fake_create(**kwargs):
        for msg in kwargs.get("messages", []):
            if msg.get("role") == "user":
                seen_prompts.append(str(msg.get("content", "")))
        call_idx = fake_create.calls
        fake_create.calls += 1

        if call_idx == 0:
            msg = SimpleNamespace(content="I cannot access that email directly.", tool_calls=None)
            choice = SimpleNamespace(message=msg, finish_reason="stop")
            return SimpleNamespace(choices=[choice], usage=None)

        if call_idx == 1:
            # Model sees redacted placeholder and echoes it into final answer
            msg = SimpleNamespace(
                content="Verified for [REDACTED_EMAIL_1].",
                tool_calls=None,
            )
            choice = SimpleNamespace(message=msg, finish_reason="stop")
            return SimpleNamespace(choices=[choice], usage=None)

        raise AssertionError("Unexpected extra API call")

    fake_create.calls = 0
    mock_client.chat.completions.create.side_effect = fake_create

    agent = AIAgent(
        api_key="test-key",
        base_url="http://127.0.0.1:8321/v1",
        model="anthos-qwen-1.5b",
        quiet_mode=True,
        skip_context_files=True,
        skip_memory=True,
    )
    agent._anthos_vault = SessionPrivacyVault(enabled=True)
    agent._anthos_telemetry.privacy_vault_enabled = True
    agent._anthos_recovery_gate = True
    agent._anthos_force_recovery_gate = True

    result = agent.run_conversation("Verify user bob@example.com")

    assert fake_create.calls == 2
    assert all("bob@example.com" not in p for p in seen_prompts)
    assert "bob@example.com" in result["final_response"]
    tel = agent.get_anthos_telemetry()
    assert tel["recovery_nudges"] == 1
    assert tel["total_redacted"] == 1
    assert tel["routing_mode"] == "local"
