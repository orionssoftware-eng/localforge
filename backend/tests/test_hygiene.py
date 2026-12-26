"""Test pytest-native di igiene, configurazione e invarianti (P4)."""

from __future__ import annotations

import compileall
import importlib
import io
import json
import os
import re
import sys
from unittest import mock

import pytest
from fastapi import HTTPException

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(TESTS_DIR)
ROOT_DIR = os.path.dirname(BACKEND_DIR)
for path in (BACKEND_DIR, TESTS_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

import main
from api.chat import _streaming_agent_response
from filesystem.paths import resolve_project_file

pytestmark = pytest.mark.hygiene


class _FakeResponse(io.BytesIO):
    def close(self):
        super().close()


@pytest.mark.parametrize(
    "module_name",
    [
        "main",
        "core.config",
        "core.db",
        "core.security",
        "filesystem.paths",
        "filesystem.operations",
        "filesystem.history",
        "filesystem.browse",
        "agents.tools",
        "agents.ollama",
        "agents.magnitude",
        "agents.cloud",
        "agents.dispatcher",
        "agents.streaming",
        "benchmark.hardware",
        "benchmark.runner",
        "sandbox.interactive",
        "input_history.attachments",
        "input_history.clipboard",
        "input_history.pending_actions",
        "api.app",
        "api.settings",
        "api.projects",
        "api.files",
        "api.browse",
        "api.chat",
        "api.benchmark",
        "api.plugins",
        "plugins.manifest",
        "plugins.registry",
        "plugins.runner",
    ],
)
def test_backend_modules_import_cleanly(module_name):
    assert importlib.import_module(module_name) is not None


def test_all_backend_sources_compile():
    # I file dentro projects/ e snapshots/ sono dati utente, non codice del backend.
    ignored = re.compile(r"(^|[/\\])(projects|snapshots|__pycache__)([/\\]|$)")
    assert compileall.compile_dir(BACKEND_DIR, quiet=1, rx=ignored)


def test_required_routes_are_registered():
    routes = {getattr(route, "path", "") for route in main.app.routes}
    required = {
        "/api/agents/models",
        "/api/settings",
        "/api/version",
        "/api/browse-folders",
        "/api/project/{project_id}/chat",
        "/api/project/{project_id}/chat/stream",
        "/api/benchmark/hardware",
        "/api/benchmark/run",
        "/api/benchmark/runs",
        "/api/project/{project_id}/sandbox/toolchains",
        "/api/project/{project_id}/sandbox/detect",
        "/api/project/{project_id}/sandbox/run",
        "/api/project/{project_id}/sandbox/history",
        "/api/project/{project_id}/pending_actions/{action_id}/terminal",
        "/api/plugins",
        "/api/plugins/{plugin_id}/health",
    }
    assert required.issubset(routes)


@pytest.mark.parametrize(
    ("language", "expected"),
    [("en", 200), ("it", 200), ("EN", 200), ("fr", 400)],
)
def test_settings_language_validation(backend_env, asgi_client, language, expected):
    status, _ = asgi_client.json(main.app, "PUT", "/api/settings", {"language": language})
    assert status == expected


@pytest.mark.parametrize("bad_path", ["../secret.txt", "..\\secret.txt", "sub/../../outside.txt"])
def test_resolve_project_file_blocks_traversal(project_with_consent, bad_path):
    _, project_dir = project_with_consent
    with pytest.raises(HTTPException) as exc:
        resolve_project_file(project_dir, bad_path)
    assert exc.value.status_code == 400


@pytest.mark.parametrize("bad_engine", ["unknown", "cloud:abc", "cloud:99999"])
def test_chat_stream_reports_unsupported_engine(project_with_consent, asgi_client, bad_engine):
    project_id, _ = project_with_consent
    status, payload = asgi_client.json(
        main.app,
        "POST",
        f"/api/project/{project_id}/chat/stream",
        {"query": "Ciao", "engine": bad_engine},
    )
    assert status == 200
    events = [
        json.loads(line[len("data: "):])
        for line in payload.decode("utf-8").splitlines()
        if line.startswith("data: ")
    ]
    assert len(events) == 1
    assert events[0]["type"] == "error"


def test_sse_frames_are_valid_json():
    ndjson = [
        {"message": {"content": "OK"}, "done": False},
        {"message": {"content": ""}, "done": True, "eval_count": 1, "eval_duration": 100_000_000},
    ]
    response = _FakeResponse(("\n".join(json.dumps(item) for item in ndjson) + "\n").encode("utf-8"))
    with mock.patch("agents.streaming._resolve_ollama_model", return_value=("demo", None)), mock.patch(
        "urllib.request.urlopen", return_value=response
    ):
        frames = list(_streaming_agent_response("Ciao", engine="ollama", model="demo"))

    assert frames
    assert all(frame.startswith("data: ") and frame.endswith("\n\n") for frame in frames)
    events = [json.loads(frame[len("data: "):-2]) for frame in frames]
    assert [event["type"] for event in events] == ["meta", "token", "done"]
    assert events[1]["content"] == "OK"


@pytest.mark.parametrize(("max_tokens", "expected"), [(15, 422), (16, 200), (512, 200), (513, 422)])
def test_benchmark_max_tokens_boundaries(backend_env, asgi_client, max_tokens, expected):
    events = [
        {"type": "meta", "engine": "ollama", "model": "demo"},
        {"type": "token", "content": "OK"},
        {"type": "done", "metrics": {"elapsed_ms": 100.0, "eval_count": 1}},
    ]
    with mock.patch("benchmark.runner.get_hardware_profile", return_value={}), mock.patch(
        "benchmark.runner.stream_agent_events", return_value=iter(events)
    ):
        status, _ = asgi_client.json(
            main.app,
            "POST",
            "/api/benchmark/run",
            {"engine": "ollama", "model": "demo", "max_tokens": max_tokens},
        )
    assert status == expected


def test_gitignore_covers_generated_artifacts():
    with open(os.path.join(ROOT_DIR, ".gitignore"), encoding="utf-8") as f:
        ignored = f.read()
    for pattern in ("*.pyc", ".pytest_cache/", ".ruff_cache/", "*.db", "backend/projects/"):
        assert pattern in ignored


def test_pytest_and_ruff_configs_exist():
    assert os.path.isfile(os.path.join(ROOT_DIR, "pytest.ini"))
    assert os.path.isfile(os.path.join(ROOT_DIR, "ruff.toml"))
