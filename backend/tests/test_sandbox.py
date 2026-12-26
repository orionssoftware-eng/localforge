"""Test della sandbox CLI multi-linguaggio (P5) senza dipendenze HTTP esterne."""

from __future__ import annotations

import json
import os
import sys
import time
import venv

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import main
from agents.tools import _execute_invocations, list_pending_actions
from sandbox.policies import (
    build_command,
    detect_project_languages,
    detect_toolchains,
    normalize_argv,
    resolve_python,
    validate_argv,
)
from sandbox.runner import execute_sandbox_command

pytestmark = pytest.mark.sandbox


@pytest.fixture
def sample_project(project_with_consent):
    project_id, project_dir = project_with_consent
    with open(os.path.join(project_dir, "hello.py"), "w", encoding="utf-8") as f:
        f.write('print("ciao sandbox")\n')
    with open(os.path.join(project_dir, "Main.kt"), "w", encoding="utf-8") as f:
        f.write("fun main() { println(\"ciao Kotlin\") }\n")
    return project_id, project_dir


@pytest.mark.parametrize(
    "argv",
    [
        ["python", "-m", "py_compile", "src/app.py"],
        ["kotlinc", "Main.kt", "-include-runtime", "-d", ".localforge_build/app.jar"],
        ["java", "-jar", ".localforge_build/app.jar"],
        ["node", "--check", "app.js"],
        ["npm", "test"],
        ["g++", "main.cpp", "-o", ".localforge_build/app.exe"],
    ],
)
def test_valid_argv_is_allowed(argv):
    cleaned, error = validate_argv(argv)
    assert error is None
    assert cleaned == argv


@pytest.mark.parametrize(
    "argv",
    [
        ["cmd", "/c", "dir"],
        ["bash", "-c", "ls"],
        ["python", "-c", "import os; print(1)"],
        ["python", "-m", "pip", "install", "evil"],
        ["node", "-e", "process.exit(1)"],
        ["npm", "install", "evil-package"],
        ["python", "C:/Windows/System32/cmd.exe"],
        ["python", "../secret.py"],
        ["python", "src/app.py; echo pwned"],
        ["python", "-m", "py_compile", "C:\\secret.py"],
    ],
)
def test_dangerous_argv_is_blocked(argv):
    _, error = validate_argv(argv)
    assert error


def test_absolute_executable_must_match_resolved_binary(tmp_path):
    rogue = str(tmp_path / "python.exe")
    _, error = validate_argv([rogue, "-V"])
    assert "non autorizzato" in error


@pytest.mark.parametrize(
    ("language", "action", "file", "expected_bin"),
    [
        ("python", "compile", "hello.py", "py_compile"),
        ("python", "run", "hello.py", "hello.py"),
        ("python", "test", None, "unittest"),
        ("kotlin", "compile", "Main.kt", "kotlinc"),
        ("kotlin", "run", None, "java"),
        ("javascript", "compile", "app.js", "node"),
        ("typescript", "compile", "app.ts", "tsc"),
        ("java", "compile", "Main.java", "javac"),
        ("cpp", "compile", "main.cpp", "g++"),
        ("go", "test", None, "go"),
        ("rust", "test", None, "cargo"),
    ],
)
def test_build_command_for_supported_languages(sample_project, language, action, file, expected_bin):
    _, project_dir = sample_project
    argv, error = build_command(language, action, file, project_dir)
    assert error is None
    assert expected_bin in " ".join(argv)


def test_build_command_rejects_traversal_and_missing_file(sample_project):
    _, project_dir = sample_project
    _, error = build_command("python", "compile", "../outside.py", project_dir)
    assert error
    _, error = build_command("kotlin", "compile", None, project_dir)
    assert error


def test_kotlin_test_requires_gradle_wrapper(sample_project):
    _, project_dir = sample_project
    _, error = build_command("kotlin", "test", None, project_dir)
    assert "gradlew" in error
    wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
    with open(os.path.join(project_dir, wrapper), "w", encoding="utf-8") as f:
        f.write("@echo off\n")
    argv, error = build_command("kotlin", "test", None, project_dir)
    assert error is None
    assert wrapper in argv


def test_toolchains_and_detection_endpoints(sample_project, asgi_client):
    project_id, _ = sample_project
    status, data = asgi_client.json(main.app, "GET", f"/api/project/{project_id}/sandbox/toolchains", None)
    assert status == 200
    assert "kotlin" in data["toolchains"]
    assert "python" in data["toolchains"]
    assert data["toolchains"]["python"]["available"] is True

    status, detected = asgi_client.json(main.app, "GET", f"/api/project/{project_id}/sandbox/detect", None)
    assert status == 200
    assert "hello.py" in detected["languages"]["python"]
    assert "Main.kt" in detected["languages"]["kotlin"]


def test_python_compile_and_run_in_sandbox(sample_project):
    _, project_dir = sample_project
    cmd, error = build_command("python", "compile", "hello.py", project_dir)
    assert error is None
    compiled = execute_sandbox_command(cmd, project_dir, action="compile", language="python")
    assert compiled["status"] == "ok", compiled["stderr"]
    assert not os.path.exists(os.path.join(project_dir, "__pycache__"))

    cmd, error = build_command("python", "run", "hello.py", project_dir)
    assert error is None
    run = execute_sandbox_command(cmd, project_dir, action="run", language="python")
    assert run["status"] == "ok"
    assert "ciao sandbox" in run["stdout"]


def test_sandbox_env_is_hardened_and_timeout_enforced(sample_project, monkeypatch):
    monkeypatch.setenv("LOCALFORGE_AUTH_TOKEN", "super-secret-token")
    _, project_dir = sample_project
    with open(os.path.join(project_dir, "env_check.py"), "w", encoding="utf-8") as f:
        f.write("import os, time\nprint('TOKEN=' + str(os.environ.get('LOCALFORGE_AUTH_TOKEN')))\ntime.sleep(5)\n")
    cmd, error = build_command("python", "run", "env_check.py", project_dir)
    assert error is None
    result = execute_sandbox_command(cmd, project_dir, timeout=1)
    assert result["status"] == "timeout"
    assert "TOKEN=None" in result["stdout"]


def test_sandbox_truncates_large_output(sample_project):
    _, project_dir = sample_project
    with open(os.path.join(project_dir, "noisy.py"), "w", encoding="utf-8") as f:
        f.write('print("A" * 200000)\n')
    cmd, error = build_command("python", "run", "noisy.py", project_dir)
    assert error is None
    result = execute_sandbox_command(cmd, project_dir)
    assert result["truncated"] is True
    assert len(result["stdout"]) <= 65536


def test_approval_workflow_executes_only_after_confirmation(sample_project, asgi_client):
    project_id, _ = sample_project
    status, proposal = asgi_client.json(
        main.app,
        "POST",
        f"/api/project/{project_id}/sandbox/run",
        {"language": "python", "action": "run", "file": "hello.py"},
    )
    assert status == 200
    assert proposal["status"] == "pending"
    assert len(list_pending_actions(project_id)) == 1

    status, approved = asgi_client.json(
        main.app,
        "POST",
        f"/api/project/{project_id}/pending_actions/{proposal['action_id']}/approve",
        {},
    )
    assert status == 200
    assert approved["result"]["ok"] is True
    assert "ciao sandbox" in approved["result"]["stdout"]

    status, history = asgi_client.json(main.app, "GET", f"/api/project/{project_id}/sandbox/history", None)
    assert status == 200
    assert len(history["runs"]) == 1
    assert history["runs"][0]["status"] == "ok"


def test_blocked_proposal_creates_no_pending_action(sample_project, asgi_client):
    project_id, _ = sample_project
    status, proposal = asgi_client.json(
        main.app,
        "POST",
        f"/api/project/{project_id}/sandbox/run",
        {"command": ["python", "-c", "print(1)"]},
    )
    assert status == 200
    assert proposal["status"] == "blocked"
    assert list_pending_actions(project_id) == []


def test_agent_run_command_is_approval_only(sample_project):
    project_id, project_dir = sample_project
    results, no_progress = _execute_invocations(
        [("run_command", {"command": ["python", "hello.py"], "language": "python"})],
        project_dir,
        [],
        [],
        {},
        project_id=project_id,
        approval_mode=True,
        pending_actions=[],
    )
    assert no_progress == 0
    assert results[0][1]["pending"] is True
    assert len(list_pending_actions(project_id)) == 1


def test_detect_toolchains_reports_kotlin_status():
    result = detect_toolchains()
    assert "kotlin" in result
    assert isinstance(result["kotlin"]["available"], bool)
    assert detect_project_languages(os.path.join(BACKEND_DIR, "tests"))["build_files"] == []


def _create_fake_project_venv(project_dir: str) -> str:
    env_dir = os.path.join(project_dir, ".venv")
    if os.name == "nt":
        bin_dir = os.path.join(env_dir, "Scripts")
        python_path = os.path.join(bin_dir, "python.exe")
    else:
        bin_dir = os.path.join(env_dir, "bin")
        python_path = os.path.join(bin_dir, "python")
    os.makedirs(bin_dir, exist_ok=True)
    with open(os.path.join(env_dir, "pyvenv.cfg"), "w", encoding="utf-8") as handle:
        handle.write("home = fake-python\n")
    with open(python_path, "w", encoding="utf-8") as handle:
        handle.write("")
    return python_path


def test_project_venv_python_is_preferred(sample_project):
    _, project_dir = sample_project
    fallback_toolchains = detect_toolchains(project_dir)
    assert fallback_toolchains["python"]["source"] == "localforge"
    assert os.path.normcase(resolve_python(project_dir)) == os.path.normcase(sys.executable)

    fake_python = _create_fake_project_venv(project_dir)
    assert os.path.normcase(resolve_python(project_dir)) == os.path.normcase(fake_python)

    argv, error = build_command("python", "run", "hello.py", project_dir)
    assert error is None
    assert os.path.normcase(argv[0]) == os.path.normcase(fake_python)

    normalized, error = normalize_argv(["python", "hello.py"], project_dir)
    assert error is None
    assert os.path.normcase(normalized[0]) == os.path.normcase(fake_python)

    _, error = validate_argv([fake_python, "-V"], project_dir)
    assert error is None
    _, error = validate_argv([fake_python, "-V"])
    assert error

    toolchains = detect_toolchains(project_dir)
    assert toolchains["python"]["source"] == "project"
    assert os.path.normcase(toolchains["python"]["binaries"]["python"]) == os.path.normcase(fake_python)


def test_project_venv_is_actually_used_for_execution(sample_project):
    _, project_dir = sample_project
    env_dir = os.path.join(project_dir, ".venv")
    try:
        venv.EnvBuilder(with_pip=False).create(env_dir)
    except Exception as exc:  # pragma: no cover - ambient Python without venv support
        pytest.skip(f"Impossibile creare un venv di test: {exc}")

    expected_python = (
        os.path.join(env_dir, "Scripts", "python.exe")
        if os.name == "nt"
        else os.path.join(env_dir, "bin", "python")
    )
    assert os.path.normcase(resolve_python(project_dir)) == os.path.normcase(expected_python)

    with open(os.path.join(project_dir, "prefix.py"), "w", encoding="utf-8") as handle:
        handle.write("import sys\nprint(sys.prefix)\n")

    cmd, error = build_command("python", "run", "prefix.py", project_dir)
    assert error is None
    result = execute_sandbox_command(cmd, project_dir, action="run", language="python")
    assert result["status"] == "ok", result["stderr"]
    assert os.path.normcase(os.path.realpath(result["stdout"].strip())) == os.path.normcase(
        os.path.realpath(env_dir)
    )


def test_sandbox_streams_output_while_process_is_running(sample_project):
    _, project_dir = sample_project
    with open(os.path.join(project_dir, "live.py"), "w", encoding="utf-8") as handle:
        handle.write(
            "import os, time\n"
            "print('ready', flush=True)\n"
            "deadline = time.time() + 5\n"
            "while not os.path.exists('ack.txt') and time.time() < deadline:\n"
            "    time.sleep(0.05)\n"
            "print('streamed' if os.path.exists('ack.txt') else 'no-stream', flush=True)\n"
        )

    cmd, error = build_command("python", "run", "live.py", project_dir)
    assert error is None
    ack_path = os.path.join(project_dir, "ack.txt")
    received = []

    def on_output(event):
        received.append(event)
        if event.get("type") == "stdout" and event.get("text") and not os.path.exists(ack_path):
            with open(ack_path, "w", encoding="utf-8") as handle:
                handle.write("ok")

    result = execute_sandbox_command(
        cmd,
        project_dir,
        action="run",
        language="python",
        on_output=on_output,
    )
    assert result["status"] == "ok", result["stderr"]
    assert "streamed" in result["stdout"]
    assert "no-stream" not in result["stdout"]
    assert any(event.get("type") == "stdout" for event in received)


def test_streaming_approval_emits_sse_and_saves_history(sample_project, asgi_client):
    project_id, project_dir = sample_project
    with open(os.path.join(project_dir, "stream.py"), "w", encoding="utf-8") as handle:
        handle.write(
            "import sys\n"
            "print('primo', flush=True)\n"
            "print('errore', file=sys.stderr, flush=True)\n"
        )

    status, proposal = asgi_client.json(
        main.app,
        "POST",
        f"/api/project/{project_id}/sandbox/run",
        {"language": "python", "action": "run", "file": "stream.py"},
    )
    assert status == 200
    assert proposal["status"] == "pending"

    status, body = asgi_client.request(
        main.app,
        "POST",
        f"/api/project/{project_id}/pending_actions/{proposal['action_id']}/approve/stream",
        {"host": "localhost:8000"},
    )
    assert status == 200
    text = body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else str(body)
    events = [
        json.loads(line[len("data:"):].strip())
        for line in text.splitlines()
        if line.startswith("data:")
    ]
    assert events[0]["type"] == "meta"
    assert events[-1]["type"] == "done"
    streamed_stdout = "".join(event["text"] for event in events if event["type"] == "stdout")
    streamed_stderr = "".join(event["text"] for event in events if event["type"] == "stderr")
    assert "primo" in streamed_stdout
    assert "errore" in streamed_stderr
    result = events[-1]["result"]
    assert result["ok"] is True
    assert "primo" in result["stdout"]
    assert "errore" in result["stderr"]

    status, history = asgi_client.json(
        main.app, "GET", f"/api/project/{project_id}/sandbox/history", None
    )
    assert status == 200
    assert history["runs"][0]["status"] == "ok"


def _terminal_url(project_id: int, action_id: int, query: str = "") -> str:
    base = f"ws://localhost:8000/api/project/{project_id}/pending_actions/{action_id}/terminal"
    return f"{base}?{query}" if query else base


def _ws_headers(**extra):
    headers = {"host": "localhost:8000", "origin": "http://localhost:8000"}
    headers.update(extra)
    return headers


def _propose_run(asgi_client, project_id, file_name, timeout=30):
    status, proposal = asgi_client.json(
        main.app,
        "POST",
        f"/api/project/{project_id}/sandbox/run",
        {"language": "python", "action": "run", "file": file_name, "timeout": timeout},
    )
    assert status == 200
    assert proposal["status"] == "pending"
    return proposal


def _pending_status(project_id, action_id):
    from core.db import get_db_connection

    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT status FROM pending_actions WHERE id = ? AND project_id = ?",
            (action_id, project_id),
        ).fetchone()
        return row["status"] if row else None
    finally:
        conn.close()


def _wait_for(predicate, timeout=10.0, interval=0.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    return None


def test_terminal_websocket_sends_input_and_streams_output(sample_project, asgi_client):
    project_id, project_dir = sample_project
    with open(os.path.join(project_dir, "greet.py"), "w", encoding="utf-8") as handle:
        handle.write("name = input('Nome: ')\nprint('Ciao ' + name, flush=True)\n")
    proposal = _propose_run(asgi_client, project_id, "greet.py")

    client = TestClient(main.app)
    stdout = ""
    done_event = None
    with client.websocket_connect(_terminal_url(project_id, proposal["action_id"]), headers=_ws_headers()) as ws:
        meta = ws.receive_json()
        assert meta["type"] == "meta"
        assert meta["tool"] == "run_command"
        assert meta["pty"] in ("winpty", "posix", "pipe")
        input_sent = False
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            event = ws.receive_json()
            if event["type"] == "stdout":
                stdout += event["text"]
                if not input_sent and "Nome:" in stdout:
                    ws.send_json({"type": "input", "data": "Mario\r"})
                    input_sent = True
            elif event["type"] == "done":
                done_event = event
                break
        assert input_sent, stdout
        assert done_event is not None
        result = done_event["result"]
        assert result["ok"] is True, result
        assert "Ciao Mario" in result["stdout"]
        assert "\x1b" not in result["stdout"]
        assert result["interactive"] is True
        assert isinstance(result["history_id"], int)

    assert _pending_status(project_id, proposal["action_id"]) == "approved"
    status, history = asgi_client.json(
        main.app, "GET", f"/api/project/{project_id}/sandbox/history", None
    )
    assert status == 200
    assert history["runs"][0]["status"] == "ok"
    assert "Ciao Mario" in history["runs"][0]["stdout"]


def test_terminal_websocket_stop_kills_session(sample_project, asgi_client):
    project_id, project_dir = sample_project
    with open(os.path.join(project_dir, "sleeper.py"), "w", encoding="utf-8") as handle:
        handle.write("import time\nprint('started', flush=True)\ntime.sleep(30)\n")
    proposal = _propose_run(asgi_client, project_id, "sleeper.py", timeout=30)

    client = TestClient(main.app)
    started = time.monotonic()
    done_event = None
    with client.websocket_connect(_terminal_url(project_id, proposal["action_id"]), headers=_ws_headers()) as ws:
        ws.receive_json()  # meta
        stdout = ""
        stop_sent = False
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            event = ws.receive_json()
            if event["type"] == "stdout":
                stdout += event["text"]
                if not stop_sent and "started" in stdout:
                    ws.send_json({"type": "stop"})
                    stop_sent = True
            elif event["type"] == "done":
                done_event = event
                break
        assert stop_sent, stdout
        assert done_event is not None
        result = done_event["result"]
        assert result["ok"] is False
        assert result["status"] == "failed"
    assert time.monotonic() - started < 10
    assert _pending_status(project_id, proposal["action_id"]) == "failed"


def test_terminal_websocket_timeout_and_disconnect_finalize(sample_project, asgi_client):
    project_id, project_dir = sample_project
    with open(os.path.join(project_dir, "slow.py"), "w", encoding="utf-8") as handle:
        handle.write("import time\nprint('slow-start', flush=True)\ntime.sleep(30)\n")
    proposal = _propose_run(asgi_client, project_id, "slow.py", timeout=1)

    client = TestClient(main.app)
    done_event = None
    with client.websocket_connect(_terminal_url(project_id, proposal["action_id"]), headers=_ws_headers()) as ws:
        ws.receive_json()  # meta
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            event = ws.receive_json()
            if event["type"] == "done":
                done_event = event
                break
        assert done_event is not None
        assert done_event["result"]["status"] == "timeout"
    assert _pending_status(project_id, proposal["action_id"]) == "failed"

    proposal2 = _propose_run(asgi_client, project_id, "slow.py", timeout=30)
    with client.websocket_connect(_terminal_url(project_id, proposal2["action_id"]), headers=_ws_headers()) as ws:
        ws.receive_json()  # meta
        stdout = ""
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            event = ws.receive_json()
            if event["type"] == "stdout":
                stdout += event["text"]
                if "slow-start" in stdout:
                    break
    finalized = _wait_for(
        lambda: _pending_status(project_id, proposal2["action_id"]) == "failed",
        timeout=10,
    )
    assert finalized


def test_terminal_websocket_runs_the_proposed_command(sample_project, asgi_client):
    project_id, _ = sample_project
    status, proposal = asgi_client.json(
        main.app,
        "POST",
        f"/api/project/{project_id}/sandbox/run",
        {"language": "python", "action": "compile", "file": "hello.py"},
    )
    assert status == 200
    assert proposal["status"] == "pending"

    client = TestClient(main.app)
    done = None
    with client.websocket_connect(
        _terminal_url(project_id, proposal["action_id"]),
        headers=_ws_headers(),
    ) as ws:
        meta = ws.receive_json()
        assert meta["type"] == "meta"
        assert meta["arguments"]["action"] == "compile"
        while True:
            event = ws.receive_json()
            if event["type"] == "done":
                done = event
                break
    assert done is not None
    assert done["result"]["ok"] is True
    assert done["result"]["action"] == "compile"
    assert done["result"]["command"] == proposal["command"]
    assert _pending_status(project_id, proposal["action_id"]) == "approved"


def test_terminal_websocket_security_and_claim_once(sample_project, asgi_client, monkeypatch):
    project_id, _ = sample_project
    proposal = _propose_run(asgi_client, project_id, "hello.py")
    client = TestClient(main.app)

    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
        _terminal_url(project_id, proposal["action_id"]),
        headers=_ws_headers(origin="https://evil.example"),
    ):
        pass

    monkeypatch.setenv("LOCALFORGE_AUTH_TOKEN", "segreto-ws")
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
        _terminal_url(project_id, proposal["action_id"]),
        headers=_ws_headers(),
    ):
        pass

    with client.websocket_connect(
        _terminal_url(project_id, proposal["action_id"], "token=segreto-ws"),
        headers=_ws_headers(),
    ) as ws:
        assert ws.receive_json()["type"] == "meta"
        done = None
        while True:
            event = ws.receive_json()
            if event["type"] == "done":
                done = event
                break
        assert done["result"]["ok"] is True
    monkeypatch.delenv("LOCALFORGE_AUTH_TOKEN", raising=False)

    with client.websocket_connect(
        _terminal_url(project_id, proposal["action_id"]),
        headers=_ws_headers(),
    ) as ws:
        error_event = ws.receive_json()
        assert error_event["type"] == "error"
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
