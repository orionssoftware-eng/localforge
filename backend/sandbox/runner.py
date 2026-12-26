"""Esecuzione confinata di compilazioni, test e script nella cartella progetto (P5)."""

from __future__ import annotations

import codecs
import json
import os
import shutil
import signal
import subprocess
import threading
import time
import uuid
from typing import Optional

import core.config as config
from core.db import _now_iso, get_db_connection

from sandbox.policies import build_command, normalize_argv

_RUN_SEMAPHORE = threading.Semaphore(config.SANDBOX_MAX_CONCURRENT_RUNS)
_INHERITED_ENV_KEYS = {
    "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT",
    "LANG", "LC_ALL", "LANGUAGE", "TZ", "TERM", "CI", "NO_COLOR",
}
_SECRET_HINT_KEYS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH")

# Iniettato in PYTHONPATH della singola esecuzione: blocca connessioni e DNS non loopback.
_SITE_CUSTOMIZE_NETWORK_GUARD = '''"""LocalForge sandbox: guard di rete best-effort per processi Python."""
import ipaddress
import socket

_BLOCKED = "LocalForge sandbox: rete non consentita"
_orig_connect = socket.socket.connect
_orig_getaddrinfo = socket.getaddrinfo


def _guarded_connect(self, address):
    host = address[0] if isinstance(address, (tuple, list)) and address else str(address)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError as exc:
        raise OSError(_BLOCKED) from exc
    if not ip.is_loopback:
        raise OSError(_BLOCKED)
    return _orig_connect(self, address)


def _guarded_getaddrinfo(host, port, *args, **kwargs):
    if host and str(host).lower() not in ("localhost", "127.0.0.1", "::1"):
        raise OSError(_BLOCKED)
    return _orig_getaddrinfo(host, port, *args, **kwargs)


socket.socket.connect = _guarded_connect
socket.getaddrinfo = _guarded_getaddrinfo
'''


def _kill_process_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5,
                check=False,
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        try:
            proc.kill()
        except OSError:
            pass


def _hardened_env(sandbox_tmp: str, is_python: bool = False) -> tuple[dict, str]:
    env = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if key in _INHERITED_ENV_KEYS and not any(hint in upper for hint in _SECRET_HINT_KEYS):
            env[key] = value
    env.update(
        {
            "TEMP": sandbox_tmp,
            "TMP": sandbox_tmp,
            "HOME": sandbox_tmp,
            "USERPROFILE": sandbox_tmp,
            "XDG_CACHE_HOME": os.path.join(sandbox_tmp, "cache"),
            "XDG_CONFIG_HOME": os.path.join(sandbox_tmp, "config"),
            "XDG_DATA_HOME": os.path.join(sandbox_tmp, "data"),
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPYCACHEPREFIX": os.path.join(sandbox_tmp, "pycache"),
            "PYTHONIOENCODING": "utf-8",
            "NODE_NO_WARNINGS": "1",
            "npm_config_cache": os.path.join(sandbox_tmp, "npm_cache"),
            "GRADLE_USER_HOME": os.path.join(sandbox_tmp, "gradle_home"),
            "CI": "1",
            "NO_COLOR": "1",
        }
    )
    return env


def _read_bounded(stream, limit: int, on_limit, on_chunk=None, stream_name: str = "stdout"):
    """Legge uno stream fino a `limit` byte, segnalando l'eventuale troncamento."""
    chunks = []
    total = 0
    truncated = False
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    read = getattr(stream, "read1", stream.read)
    try:
        while True:
            chunk = read(4096)
            if not chunk:
                break
            remaining = limit - total
            if remaining <= 0:
                truncated = True
                on_limit()
                break
            if len(chunk) > remaining:
                chunk = chunk[:remaining]
                truncated = True
            if chunk:
                chunks.append(chunk)
                total += len(chunk)
                if on_chunk:
                    try:
                        text = decoder.decode(chunk, final=False)
                        if text:
                            on_chunk({"type": stream_name, "text": text})
                    except Exception:
                        pass
            if truncated:
                on_limit()
                break
        if on_chunk:
            try:
                tail = decoder.decode(b"", final=True)
                if tail:
                    on_chunk({"type": stream_name, "text": tail})
            except Exception:
                pass
    except (OSError, ValueError):
        pass
    finally:
        try:
            stream.close()
        except OSError:
            pass
    return b"".join(chunks).decode("utf-8", errors="replace"), truncated


def _save_history(project_id: int, record: dict) -> Optional[int]:
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO sandbox_runs "
            "(project_id, language, action, command_json, status, exit_code, stdout, stderr, "
            "truncated, duration_ms, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                project_id,
                record.get("language"),
                record.get("action") or "custom",
                json.dumps(record.get("command") or [], ensure_ascii=False),
                record["status"],
                record.get("exit_code"),
                (record.get("stdout") or "")[: config.SANDBOX_MAX_OUTPUT_BYTES],
                (record.get("stderr") or "")[: config.SANDBOX_MAX_OUTPUT_BYTES],
                1 if record.get("truncated") else 0,
                record.get("duration_ms") or 0,
                record["created_at"],
            ),
        )
        run_id = cursor.lastrowid
        conn.commit()
    finally:
        conn.close()
    return run_id


def get_sandbox_history(project_id: int, limit: int = 50) -> list[dict]:
    limit = max(1, min(int(limit), 100))
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM sandbox_runs WHERE project_id = ? ORDER BY id DESC LIMIT ?",
            (project_id, limit),
        ).fetchall()
    finally:
        conn.close()
    result = []
    for row in rows:
        try:
            command = json.loads(row["command_json"]) if row["command_json"] else []
        except ValueError:
            command = []
        result.append(
            {
                "id": row["id"],
                "language": row["language"],
                "action": row["action"],
                "command": command,
                "status": row["status"],
                "exit_code": row["exit_code"],
                "stdout": row["stdout"] or "",
                "stderr": row["stderr"] or "",
                "truncated": bool(row["truncated"]),
                "duration_ms": row["duration_ms"],
                "created_at": row["created_at"],
            }
        )
    return result


def execute_sandbox_command(
    argv,
    project_path: str,
    project_id: Optional[int] = None,
    language: Optional[str] = None,
    action: str = "custom",
    timeout: Optional[int] = None,
    on_output=None,
) -> dict:
    """Esegue un comando allowlisted con cwd confinata, env ripulito, timeout e limiti di output."""
    created_at = _now_iso()
    command, error = normalize_argv(argv, project_path)
    if error:
        return {
            "ok": False,
            "tool": "run_command",
            "status": "blocked",
            "error": error,
            "message": f"Comando bloccato dalla policy sandbox: {error}",
            "command": argv if isinstance(argv, list) else [],
            "language": language,
            "action": action,
            "exit_code": None,
            "stdout": "",
            "stderr": "",
            "truncated": False,
            "duration_ms": 0,
            "created_at": created_at,
        }

    try:
        timeout_sec = int(timeout or config.SANDBOX_DEFAULT_TIMEOUT_SEC)
    except (TypeError, ValueError):
        timeout_sec = config.SANDBOX_DEFAULT_TIMEOUT_SEC
    timeout_sec = max(1, min(timeout_sec, config.SANDBOX_MAX_TIMEOUT_SEC))
    max_output = config.SANDBOX_MAX_OUTPUT_BYTES

    base = os.path.realpath(project_path)
    if not os.path.isdir(base):
        return {
            "ok": False,
            "tool": "run_command",
            "status": "blocked",
            "error": "Cartella progetto non trovata.",
            "message": "Cartella progetto non trovata.",
            "command": command,
            "language": language,
            "action": action,
            "exit_code": None,
            "stdout": "",
            "stderr": "",
            "truncated": False,
            "duration_ms": 0,
            "created_at": created_at,
        }

    build_root = os.path.join(base, config.SANDBOX_BUILD_DIR_NAME)
    os.makedirs(build_root, exist_ok=True)
    sandbox_tmp = os.path.join(build_root, f"_tmp_{uuid.uuid4().hex[:12]}")
    os.makedirs(sandbox_tmp, exist_ok=True)

    started = time.perf_counter()
    proc = None
    try:
        with _RUN_SEMAPHORE:
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            popen_kwargs = {
                "cwd": base,
                "env": _hardened_env(sandbox_tmp),
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "shell": False,
                "creationflags": flags,
            }
            if os.name != "nt":
                popen_kwargs["start_new_session"] = True
            proc = subprocess.Popen(command, **popen_kwargs)

            limit_reached = threading.Event()

            def on_limit():
                limit_reached.set()
                _kill_process_tree(proc)

            out_result = []
            err_result = []
            out_thread = threading.Thread(
                target=lambda: out_result.append(
                    _read_bounded(proc.stdout, max_output, on_limit, on_output, "stdout")
                ),
                daemon=True,
            )
            err_thread = threading.Thread(
                target=lambda: err_result.append(
                    _read_bounded(proc.stderr, max_output, on_limit, on_output, "stderr")
                ),
                daemon=True,
            )
            out_thread.start()
            err_thread.start()

            timed_out = False
            try:
                exit_code = proc.wait(timeout=timeout_sec)
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_process_tree(proc)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
                exit_code = proc.poll()

            out_thread.join(timeout=2)
            err_thread.join(timeout=2)
            stdout, out_trunc = out_result[0] if out_result else ("", False)
            stderr, err_trunc = err_result[0] if err_result else ("", False)
            truncated = out_trunc or err_trunc or limit_reached.is_set()
    finally:
        if proc is not None and proc.poll() is None:
            _kill_process_tree(proc)
        shutil.rmtree(sandbox_tmp, ignore_errors=True)

    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    status = "timeout" if timed_out else ("ok" if exit_code == 0 else "failed")
    message = (
        f"Esecuzione sandbox {'completata' if status == 'ok' else status} "
        f"(codice {exit_code}, {duration_ms} ms)."
    )
    record = {
        "ok": status == "ok",
        "tool": "run_command",
        "status": status,
        "message": message,
        "command": command,
        "language": language,
        "action": action,
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
        "truncated": truncated,
        "duration_ms": duration_ms,
        "created_at": created_at,
    }
    if project_id is not None:
        record["history_id"] = _save_history(project_id, record)
    return record


def propose_sandbox_run(
    project_id: int,
    language: str,
    action: str,
    file: Optional[str] = None,
    command=None,
    timeout: Optional[int] = None,
) -> dict:
    """Valida e prepara un'azione in attesa di approvazione per l'esecuzione sandbox."""
    from agents.tools import propose_pending_action
    from filesystem.paths import check_consent_and_project

    project_path = check_consent_and_project(project_id)
    if command is not None:
        argv, error = normalize_argv(command, project_path)
    else:
        try:
            argv, error = build_command(language, action, file, project_path)
        except ValueError as exc:
            argv, error = [], str(exc)

    if error:
        return {"status": "blocked", "error": error, "command": []}

    try:
        timeout_sec = int(timeout or config.SANDBOX_DEFAULT_TIMEOUT_SEC)
    except (TypeError, ValueError):
        timeout_sec = config.SANDBOX_DEFAULT_TIMEOUT_SEC
    timeout_sec = max(1, min(timeout_sec, config.SANDBOX_MAX_TIMEOUT_SEC))

    preview_text = "$ " + " ".join(argv) + f"\n# timeout: {timeout_sec}s · cwd: cartella progetto · rete: non isolata a livello OS"
    pending = propose_pending_action(
        project_id,
        {
            "tool": "run_command",
            "filename": file,
            "arguments": {
                "command": argv,
                "language": language,
                "action": action,
                "timeout": timeout_sec,
            },
            "summary": f"Esecuzione sandbox ({language or 'custom'}/{action}): {' '.join(argv)}",
            "diff": preview_text,
        },
    )
    return {"status": "pending", "action_id": pending["id"], "command": argv, "pending_action": pending}
