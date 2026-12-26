"""Test del Plugin System dichiarativo (P6) senza dipendenze HTTP esterne."""

from __future__ import annotations

import io
import json
import os
import sys
from unittest import mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import main
from agents.dispatcher import call_local_agent
from agents.streaming import stream_agent_events
from plugins.manifest import PluginManifest, validate_plugin_url
from plugins.registry import get_plugin, list_plugin_agents, list_plugins, register_plugin
from plugins.runner import call_plugin_agent

pytestmark = pytest.mark.plugins


class _FakeResponse(io.BytesIO):
    def close(self):
        super().close()


def _json_response(payload: dict) -> _FakeResponse:
    return _FakeResponse(json.dumps(payload).encode("utf-8"))


def _register_sample_plugin(**overrides):
    data = {
        "name": "Custom Agent",
        "base_url": "http://127.0.0.1:9999/v1",
        "model": "custom-model",
        "api_key": "top-secret-key",
        "capabilities": ["stream"],
    }
    data.update(overrides)
    return register_plugin(PluginManifest.model_validate(data))


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:11434",
        "http://localhost:8080/v1",
        "https://api.example.com/v1",
        "http://192.168.1.10:8000/v1",
    ],
)
def test_valid_plugin_urls(url):
    assert validate_plugin_url(url).rstrip("/") == url.rstrip("/")


@pytest.mark.parametrize(
    "url",
    [
        "ftp://127.0.0.1/v1",
        "file:///etc/passwd",
        "http://api.example.com/v1",
        "http://169.254.169.254/latest/meta-data",
        "https://user:pass@example.com/v1",
        "https://example.com/v1?token=abc",
        "http://localhost:99999/v1",
    ],
)
def test_invalid_plugin_urls(url):
    with pytest.raises(ValueError):
        validate_plugin_url(url)


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "A", "base_url": "http://127.0.0.1/v1", "model": "m"},
        {"name": "Valid", "version": "abc", "base_url": "http://127.0.0.1/v1", "model": "m"},
        {"name": "Valid", "base_url": "http://127.0.0.1/v1", "model": ""},
        {"name": "Valid", "base_url": "http://127.0.0.1/v1", "model": "m", "capabilities": ["execute_code"]},
    ],
)
def test_invalid_manifests_rejected(payload):
    with pytest.raises(ValidationError):
        PluginManifest.model_validate(payload)


def test_registry_masks_secrets_and_enforces_uniqueness(backend_env):
    created = _register_sample_plugin()
    assert created["plugin_id"] == "custom-agent"
    assert created["has_api_key"] is True
    assert "api_key" not in created
    assert "top-secret-key" not in created["api_key_masked"]
    assert get_plugin("custom-agent", include_secret=True)["api_key"] == "top-secret-key"
    assert len(list_plugins()) == 1

    with pytest.raises(HTTPException) as exc:
        _register_sample_plugin()
    assert exc.value.status_code == 409


def test_registry_update_toggle_and_delete(backend_env, asgi_client):
    _register_sample_plugin()
    status, data = asgi_client.json(
        main.app,
        "PUT",
        "/api/plugins/custom-agent",
        {"name": "Custom Agent v2", "base_url": "http://127.0.0.1:9999/v1", "model": "new-model"},
    )
    assert status == 200
    assert data["plugin"]["model"] == "new-model"
    assert get_plugin("custom-agent", include_secret=True)["api_key"] == "top-secret-key"

    status, data = asgi_client.json(
        main.app, "POST", "/api/plugins/custom-agent/toggle", False
    )
    assert status == 200
    assert data["plugin"]["enabled"] is False
    assert list_plugin_agents() == []

    status, _ = asgi_client.json(main.app, "DELETE", "/api/plugins/custom-agent", {})
    assert status == 200
    with pytest.raises(HTTPException) as exc:
        get_plugin("custom-agent")
    assert exc.value.status_code == 404


def test_api_crud_health_and_discovery(backend_env, asgi_client):
    status, created = asgi_client.json(
        main.app,
        "POST",
        "/api/plugins",
        {
            "name": "Test Plugin",
            "base_url": "http://127.0.0.1:9999/v1",
            "model": "m1",
            "capabilities": ["stream"],
        },
    )
    assert status == 200
    pid = created["plugin"]["plugin_id"]

    status, agents = asgi_client.json(main.app, "GET", "/api/agents/models", None)
    assert status == 200
    assert f"plugin:{pid}" in [a["engine"] for a in agents["agents"]]

    status, health = asgi_client.json(main.app, "GET", f"/api/plugins/{pid}/health", None)
    assert status == 200
    assert health["plugin_id"] == pid
    assert isinstance(health["reachable"], bool)

    status, _ = asgi_client.json(
        main.app, "POST", "/api/plugins", {"name": "Bad", "base_url": "ftp://x", "model": "m"}
    )
    assert status == 400


def test_dispatcher_calls_openai_compatible_plugin(backend_env, project_with_consent):
    _, project_dir = project_with_consent
    _register_sample_plugin()
    response = _json_response(
        {"choices": [{"message": {"role": "assistant", "content": "Risposta dal plugin"}}]}
    )
    with mock.patch("urllib.request.urlopen", return_value=response) as urlopen:
        result = call_local_agent("Ciao", project_dir, engine="plugin:custom-agent")
    assert result["response"] == "Risposta dal plugin"
    assert result["engine"] == "plugin:custom-agent"
    assert result["model"] == "custom-model"
    assert urlopen.call_args.args[0].full_url.endswith("/chat/completions")


def test_ollama_compatible_plugin_uses_api_chat(backend_env, project_with_consent):
    _, project_dir = project_with_consent
    _register_sample_plugin(kind="ollama_compatible", base_url="http://127.0.0.1:11434")
    response = _json_response({"message": {"role": "assistant", "content": "Da Ollama plugin"}})
    with mock.patch("urllib.request.urlopen", return_value=response) as urlopen:
        result = call_plugin_agent("Ciao", project_dir, "plugin:custom-agent")
    assert result["response"] == "Da Ollama plugin"
    assert urlopen.call_args.args[0].full_url.endswith("/api/chat")


def test_plugin_streaming_emits_sse_events(backend_env):
    _register_sample_plugin()
    lines = [
        'data: {"choices": [{"delta": {"content": "Primo "}}]}',
        'data: {"choices": [{"delta": {"content": "chunk"}}]}',
        "data: [DONE]",
    ]
    response = _FakeResponse(("\n".join(lines) + "\n").encode("utf-8"))
    with mock.patch("urllib.request.urlopen", return_value=response):
        events = list(stream_agent_events("Ciao", engine="plugin:custom-agent"))
    assert events[0]["type"] == "meta"
    assert events[0]["engine"] == "plugin:custom-agent"
    assert [e.get("content") for e in events if e["type"] == "token"] == ["Primo ", "chunk"]
    assert events[-1]["type"] == "done"


def test_plugin_tools_require_approval(backend_env, project_with_consent):
    project_id, project_dir = project_with_consent
    _register_sample_plugin(capabilities=["tools"])
    tool_call = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "write_file",
                                "arguments": json.dumps({"filename": "created.txt", "content": "no"}),
                            },
                        }
                    ],
                }
            }
        ]
    }
    with mock.patch("urllib.request.urlopen", side_effect=lambda *args, **kwargs: _json_response(tool_call)):
        result = call_plugin_agent(
            "Crea created.txt", project_dir, "plugin:custom-agent",
            project_id=project_id, approval_mode=True,
        )
    assert len(result["pending_actions"]) == 1
    assert not os.path.exists(os.path.join(project_dir, "created.txt"))


def test_disabled_plugin_returns_error(backend_env, project_with_consent):
    _, project_dir = project_with_consent
    _register_sample_plugin(enabled=False)
    result = call_plugin_agent("Ciao", project_dir, "plugin:custom-agent")
    assert "disattivato" in result["response"].lower()
