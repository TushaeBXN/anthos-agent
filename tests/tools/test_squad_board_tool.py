import json

from tools.squad_board_tool import handle_squad_chat


def test_squad_chat_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHOS_HOME", str(tmp_path))

    created = json.loads(
        handle_squad_chat(
            {
                "action": "create",
                "title": "Architecture Review",
                "goal": "Choose the fastest local storage format",
                "members": ["lead", "researcher", "reviewer"],
            }
        )
    )
    assert created["ok"] is True
    squad_id = created["squad"]["id"]

    posted = json.loads(
        handle_squad_chat(
            {
                "action": "post",
                "squad_id": squad_id,
                "sender": "researcher",
                "kind": "proposal",
                "message": "Use JSONL per squad for zero-dependency portability.",
            }
        )
    )
    assert posted["ok"] is True

    decided = json.loads(
        handle_squad_chat(
            {
                "action": "decide",
                "squad_id": squad_id,
                "sender": "lead",
                "decision": "Use JSON per squad under ~/.anthos/squads/",
                "rationale": "Simple, atomic, human-readable, and easy to sync.",
            }
        )
    )
    assert decided["ok"] is True
    assert decided["squad"]["status"] == "decided"
    assert len(decided["squad"]["messages"]) == 3

    listed = json.loads(handle_squad_chat({"action": "list"}))
    assert len(listed["squads"]) == 1
    assert listed["squads"][0]["id"] == squad_id
