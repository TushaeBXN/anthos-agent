"""An explicit ollama_num_ctx must reach Ollama through a model variant."""

import httpx
import pytest

from agent import model_metadata


class _FakeOllama:
    def __init__(self, parameters="", create_status=200):
        self.parameters = parameters
        self.create_status = create_status
        self.created = []

    def handle(self, request):
        import json

        body = json.loads(request.content)
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"parameters": self.parameters})
        assert request.url.path == "/api/create"
        self.created.append(body)
        return httpx.Response(self.create_status, json={})


@pytest.fixture()
def ollama(monkeypatch):
    server = _FakeOllama()
    real_client = httpx.Client

    def client(**kwargs):
        return real_client(transport=httpx.MockTransport(server.handle), **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    monkeypatch.setattr(
        model_metadata, "detect_local_server_type", lambda *a, **k: "ollama"
    )
    return server


def _ensure(model="hf.co/Some/Model:Q4_K_M", num_ctx=65536):
    return model_metadata.ensure_ollama_context_model(
        model, "http://localhost:11434/v1", num_ctx
    )


def test_creates_variant_with_requested_context(ollama):
    name = _ensure()

    assert name == "anthos-ctx65536-hf.co-some-model-q4_k_m"
    assert ollama.created == [
        {
            "model": name,
            "from": "hf.co/Some/Model:Q4_K_M",
            "parameters": {"num_ctx": 65536},
            "stream": False,
        }
    ]


def test_keeps_model_that_already_asks_for_enough(ollama):
    ollama.parameters = "temperature 0.7\nnum_ctx 131072"

    assert _ensure() == "hf.co/Some/Model:Q4_K_M"
    assert ollama.created == []


def test_keeps_model_when_creation_fails(ollama):
    ollama.create_status = 500

    assert _ensure() == "hf.co/Some/Model:Q4_K_M"


def test_leaves_other_servers_alone(ollama, monkeypatch):
    monkeypatch.setattr(
        model_metadata, "detect_local_server_type", lambda *a, **k: "vllm"
    )

    assert _ensure() == "hf.co/Some/Model:Q4_K_M"
    assert ollama.created == []
