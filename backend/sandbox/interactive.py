"""Sessioni terminale interattive per la sandbox (stdin/stdout bidirezionali)."""

from __future__ import annotations

import codecs
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from typing import Callable, Optional

import core.config as config
from core.db import _now_iso

from sandbox.policies import normalize_argv
from sandbox.runner import _RUN_SEMAPHORE, _hardened_env, _kill_process_tree, _save_history

try:
    from winpty import PtyProcess as _WinPtyProcess
except Exception:  # pragma: no cover - piattaforme senza pywinpty
    _WinPtyProcess = None

_READ_CHUNK = 4096
_MAX_INPUT_BYTES = 16 * 1024
_ANSI_OSC_RE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_ANSI_CSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_ANSI_ESC_RE = re.compile(r"\x1b[@-Z\\-_]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _sanitize_terminal_output(text: str) -> str:
    """Rende l'output PTY leggibile per risultato e cronologia (senza sequenze ANSI)."""
    if not text:
        return ""
    cleaned = _ANSI_OSC_RE.sub("", text)
    cleaned = _ANSI_CSI_RE.sub("", cleaned)
    cleaned = _ANSI_ESC_RE.sub("", cleaned)
    cleaned = cleaned.replace("\r\n", "\n")
    lines = []
    for line in cleaned.split("\n"):
        if "\r" in line:
            line = line.rsplit("\r", 1)[-1]
        lines.append(line)
    cleaned = "\n".join(lines)
    return _CONTROL_RE.sub("", cleaned)


class InteractiveSession:
    """Processo sandbox con terminale interattivo (PTY o pipe di fallback)."""

    def __init__(
        self,
        *,
        project_id: int,
        action_id: Optional[int],
        tool: str,
        filename: Optional[str],
        args: dict,
        project_path: str,
        command: list[str],
        language: Optional[str],
        action: str,
        timeout_sec: int,
        on_event: Optional[Callable[[dict], None]] = None,
        on_complete: Optional[Callable[[dict], None]] = None,
        use_pty: bool = True,
    ):
        self.session_id = uuid.uuid4().hex
        self.project_id = project_id
        self.action_id = action_id
        self.tool = tool
        self.filename = filename
        self.args = args
        self.project_path = project_path
        self.command = command
        self.language = language
        self.action = action
        self.timeout_sec = timeout_sec
        self.on_event = on_event
        self.on_complete = on_complete
        self.use_pty = use_pty

        self.pty_mode = "pipe"
        self._base_dir = os.path.realpath(project_path)
        self._sandbox_tmp = os.path.join(
            self._base_dir, config.SANDBOX_BUILD_DIR_NAME, f"_tmp_{uuid.uuid4().hex[:12]}"
        )
        self._proc: Optional[subprocess.Popen] = None
        self._pty_proc = None
        self._master_fd: Optional[int] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._monitor_thread: Optional[threading.Thread] = None
        self._write_lock = threading.Lock()
        self._output_lock = threading.Lock()
        self._stdout_parts: list[str] = []
        self._stderr_parts: list[str] = []
        self._output_bytes = 0
        self._max_output = config.SANDBOX_MAX_OUTPUT_BYTES
        self._truncated = False
        self._timed_out = False
        self._user_terminated = False
        self._closing = False
        self._finished_event = threading.Event()
        self._semaphore_acquired = False
        self._started_at = time.perf_counter()
        self._created_at = _now_iso()
        self._deadline = time.monotonic() + timeout_sec
        self._last_activity = time.monotonic()
        self._last_result: Optional[dict] = None

    @property
    def finished(self) -> bool:
        return self._finished_event.is_set()

    @property
    def last_result(self) -> Optional[dict]:
        return self._last_result

    def wait(self, timeout: Optional[float] = None) -> bool:
        """Attende la fine della sessione (e la finalizzazione di cronologia/azione)."""
        return self._finished_event.wait(timeout)

    def start(self) -> InteractiveSession:
        if not os.path.isdir(self._base_dir):
            raise RuntimeError("Cartella progetto non trovata.")
        if not _RUN_SEMAPHORE.acquire(blocking=False):
            raise RuntimeError("Troppi processi sandbox in esecuzione (massimo 2).")
        self._semaphore_acquired = True
        try:
            os.makedirs(self._sandbox_tmp, exist_ok=True)
            self._spawn()
        except Exception:
            self._cleanup()
            raise
        self._deadline = time.monotonic() + self.timeout_sec
        self._reader_thread = threading.Thread(
            target=self._reader_loop, name=f"sandbox-reader-{self.session_id[:8]}", daemon=True
        )
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop, name=f"sandbox-monitor-{self.session_id[:8]}", daemon=True
        )
        self._reader_thread.start()
        self._monitor_thread.start()
        return self

    def _spawn(self) -> None:
        env = _hardened_env(self._sandbox_tmp)
        env.update({"TERM": "xterm-256color", "COLORTERM": "truecolor"})
        if self.use_pty:
            if os.name == "nt":
                if _WinPtyProcess is not None:
                    try:
                        self._pty_proc = _WinPtyProcess.spawn(
                            self.command,
                            cwd=self._base_dir,
                            env=env,
                            dimensions=(24, 80),
                        )
                        self.pty_mode = "winpty"
                        return
                    except Exception:
                        self._pty_proc = None
            else:
                try:
                    self._spawn_posix_pty(env)
                    return
                except OSError:
                    self._master_fd = None
                    self._proc = None
        self._spawn_pipe(env)

    def _spawn_posix_pty(self, env: dict) -> None:
        import fcntl
        import pty
        import struct
        import termios

        master_fd, slave_fd = pty.openpty()
        try:
            winsize = struct.pack("HHHH", 24, 80, 0, 0)
            fcntl.ioctl(slave_fd, termios.TIOCSWINSZ, winsize)
            proc = subprocess.Popen(
                self.command,
                cwd=self._base_dir,
                env=env,
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                shell=False,
                close_fds=True,
                start_new_session=True,
            )
        except Exception:
            os.close(master_fd)
            raise
        finally:
            try:
                os.close(slave_fd)
            except OSError:
                pass
        self._master_fd = master_fd
        self._proc = proc
        self.pty_mode = "posix"

    def _spawn_pipe(self, env: dict) -> None:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        kwargs = {
            "cwd": self._base_dir,
            "env": env,
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "shell": False,
            "creationflags": flags,
        }
        if os.name != "nt":
            kwargs["start_new_session"] = True
        self._proc = subprocess.Popen(self.command, **kwargs)
        self.pty_mode = "pipe"

    def _emit(self, event: dict) -> None:
        if self.on_event is None:
            return
        try:
            self.on_event(event)
        except Exception:
            pass

    def _append_output(self, text: str, stream: str) -> None:
        if not text or self._closing:
            return
        kill_now = False
        stored = text
        with self._output_lock:
            remaining = self._max_output - self._output_bytes
            if remaining <= 0:
                if not self._truncated:
                    self._truncated = True
                    kill_now = True
                stored = ""
            else:
                raw = text.encode("utf-8", errors="replace")
                if len(raw) > remaining:
                    raw = raw[:remaining]
                    stored = raw.decode("utf-8", errors="replace")
                    self._truncated = True
                    kill_now = True
                else:
                    stored = text
                if raw:
                    self._output_bytes += len(raw)
                    if stream == "stderr":
                        self._stderr_parts.append(stored)
                    else:
                        self._stdout_parts.append(stored)
                else:
                    stored = ""
        if stored:
            self._last_activity = time.monotonic()
            self._emit({"type": "stdout" if stream == "stdout" else "stderr", "text": stored})
        if kill_now:
            self._last_activity = time.monotonic()
            self._kill_process()

    def _read_fd(self, fd: int) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while True:
            try:
                raw = os.read(fd, _READ_CHUNK)
            except OSError:
                break
            if not raw:
                break
            text = decoder.decode(raw, final=False)
            if text:
                self._append_output(text, "stdout")
        tail = decoder.decode(b"", final=True)
        if tail:
            self._append_output(tail, "stdout")

    def _read_pipe(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        read = getattr(proc.stdout, "read1", proc.stdout.read)
        try:
            while True:
                raw = read(_READ_CHUNK)
                if not raw:
                    break
                text = decoder.decode(raw, final=False)
                if text:
                    self._append_output(text, "stdout")
            tail = decoder.decode(b"", final=True)
            if tail:
                self._append_output(tail, "stdout")
        except (OSError, ValueError):
            pass

    def _read_winpty(self) -> None:
        while True:
            try:
                data = self._pty_proc.read(_READ_CHUNK)
            except (EOFError, OSError, ValueError, UnicodeError):
                break
            if not data:
                continue
            data = data.replace("0011Ignore", "")
            if data:
                self._append_output(data, "stdout")

    def _reader_loop(self) -> None:
        try:
            if self.pty_mode == "winpty":
                self._read_winpty()
            elif self.pty_mode == "posix" and self._master_fd is not None:
                self._read_fd(self._master_fd)
            else:
                self._read_pipe()
        except Exception:
            pass

    def write(self, data: str) -> None:
        """Invia input al processo (da chiamare solo dopo l'approvazione)."""
        if not isinstance(data, str) or not data:
            return
        if len(data.encode("utf-8")) > _MAX_INPUT_BYTES:
            raise ValueError("Input troppo lungo per la sessione terminale.")
        with self._write_lock:
            if self._finished_event.is_set() or self._closing:
                return
            self._last_activity = time.monotonic()
            if self.pty_mode == "winpty":
                try:
                    self._pty_proc.write(data)
                except (EOFError, OSError, ValueError):
                    pass
                return
            if self.pty_mode == "posix":
                if self._master_fd is None:
                    return
                raw = data.encode("utf-8")
                try:
                    while raw:
                        written = os.write(self._master_fd, raw)
                        if written <= 0:
                            break
                        raw = raw[written:]
                except OSError:
                    pass
                return
            proc = self._proc
            if proc is None or proc.stdin is None or proc.poll() is not None:
                return
            normalized = data.replace("\r\n", "\n").replace("\r", "\n")
            try:
                proc.stdin.write(normalized.encode("utf-8"))
                proc.stdin.flush()
            except (OSError, ValueError):
                return
            echo = data.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
            if echo:
                self._append_output(echo, "stdout")

    def resize(self, cols: int, rows: int) -> None:
        try:
            cols = max(2, min(int(cols), 500))
            rows = max(1, min(int(rows), 200))
        except (TypeError, ValueError):
            return
        if self._finished_event.is_set() or self._closing:
            return
        self._last_activity = time.monotonic()
        if self.pty_mode == "winpty":
            try:
                self._pty_proc.setwinsize(rows, cols)
            except Exception:
                pass
        elif self.pty_mode == "posix" and self._master_fd is not None:
            try:
                import fcntl
                import struct
                import termios

                fcntl.ioctl(
                    self._master_fd,
                    termios.TIOCSWINSZ,
                    struct.pack("HHHH", rows, cols, 0, 0),
                )
            except Exception:
                pass

    def terminate(self) -> None:
        """Interrompe la sessione e l'intero albero di processi."""
        if self._finished_event.is_set() or self._closing:
            return
        self._user_terminated = True
        self._kill_process()

    def _is_alive(self) -> bool:
        if self._pty_proc is not None:
            try:
                return bool(self._pty_proc.isalive())
            except Exception:
                return False
        if self._proc is not None:
            return self._proc.poll() is None
        return False

    def _get_exit_code(self) -> Optional[int]:
        if self._pty_proc is not None:
            try:
                status = self._pty_proc.exitstatus
                return int(status) if status is not None else None
            except Exception:
                return None
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.wait(timeout=1)
                return self._proc.returncode
            except Exception:
                return self._proc.poll()
        return None

    def _kill_process(self) -> None:
        if self._pty_proc is not None:
            pid = getattr(self._pty_proc, "pid", None)
            if os.name == "nt" and pid:
                try:
                    subprocess.run(
                        ["taskkill", "/T", "/F", "/PID", str(pid)],
                        capture_output=True,
                        timeout=5,
                        check=False,
                    )
                except (OSError, subprocess.SubprocessError):
                    pass
            try:
                self._pty_proc.terminate(force=True)
            except Exception:
                if pid and os.name == "nt":
                    try:
                        os.kill(pid, 9)
                    except OSError:
                        pass
            return
        if self._proc is not None:
            _kill_process_tree(self._proc)

    def _monitor_loop(self) -> None:
        exit_code = None
        try:
            while True:
                if not self._is_alive():
                    break
                if self._timed_out:
                    break
                if time.monotonic() >= self._deadline:
                    self._timed_out = True
                    self._kill_process()
                    break
                time.sleep(0.05)
            if self._timed_out or self._truncated or self._user_terminated:
                deadline = time.monotonic() + 3.0
                while self._is_alive() and time.monotonic() < deadline:
                    time.sleep(0.05)
                if self._is_alive():
                    self._kill_process()
                    time.sleep(0.05)
            if self._reader_thread is not None and self._reader_thread is not threading.current_thread():
                self._reader_thread.join(timeout=3.0)
            exit_code = self._get_exit_code()
        finally:
            self._finish(exit_code)

    def _finish(self, exit_code: Optional[int]) -> None:
        self._closing = True
        duration_ms = round((time.perf_counter() - self._started_at) * 1000, 1)
        if self._timed_out:
            status = "timeout"
        elif self._user_terminated:
            status = "failed"
        else:
            status = "ok" if exit_code == 0 else "failed"

        if self._timed_out:
            message = (
                f"Timeout sandbox: sessione terminata dopo {self.timeout_sec}s "
                f"(codice {exit_code}, {duration_ms} ms)."
            )
        elif self._user_terminated:
            message = (
                f"Sessione sandbox terminata dall'utente (codice {exit_code}, {duration_ms} ms)."
            )
        elif self._truncated:
            message = (
                f"Output sandbox troncato; esecuzione interrotta (codice {exit_code}, {duration_ms} ms)."
            )
        elif status == "ok":
            message = f"Esecuzione sandbox completata (codice {exit_code}, {duration_ms} ms)."
        else:
            message = f"Esecuzione sandbox failed (codice {exit_code}, {duration_ms} ms)."

        stdout = _sanitize_terminal_output("".join(self._stdout_parts))
        stderr = _sanitize_terminal_output("".join(self._stderr_parts))
        result = {
            "ok": status == "ok",
            "tool": "run_command",
            "status": status,
            "message": message,
            "command": self.command,
            "language": self.language,
            "action": self.action,
            "exit_code": exit_code,
            "stdout": stdout,
            "stderr": stderr,
            "truncated": bool(self._truncated),
            "duration_ms": duration_ms,
            "created_at": self._created_at,
            "session_id": self.session_id,
            "interactive": True,
        }
        if self.project_id is not None:
            try:
                result["history_id"] = _save_history(self.project_id, result)
            except Exception as exc:
                result["history_error"] = str(exc)
        self._cleanup()
        if self.on_complete is not None:
            try:
                self.on_complete(result)
            except Exception as exc:
                result = {**result, "ok": False, "message": str(exc)}
        self._last_result = result
        self._finished_event.set()
        self._emit({"type": "done", "result": result})

    def _cleanup(self) -> None:
        if self._pty_proc is not None:
            try:
                self._pty_proc.close(force=True)
            except Exception:
                pass
            self._pty_proc = None
        if self._master_fd is not None:
            try:
                os.close(self._master_fd)
            except OSError:
                pass
            self._master_fd = None
        if self._proc is not None:
            proc = self._proc
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
            if proc.poll() is None:
                _kill_process_tree(proc)
            self._proc = None
        shutil.rmtree(self._sandbox_tmp, ignore_errors=True)
        if self._semaphore_acquired:
            self._semaphore_acquired = False
            _RUN_SEMAPHORE.release()


def start_interactive_session(
    *,
    project_id: int,
    action_id: Optional[int],
    tool: str,
    filename: Optional[str],
    args: dict,
    project_path: str,
    on_event: Optional[Callable[[dict], None]] = None,
    on_complete: Optional[Callable[[dict], None]] = None,
    use_pty: bool = True,
) -> InteractiveSession:
    """Valida il comando e avvia una sessione terminale interattiva."""
    command, error = normalize_argv(args.get("command"), project_path)
    if error:
        raise ValueError(f"Comando bloccato dalla policy sandbox: {error}")
    try:
        timeout_sec = int(args.get("timeout") or config.SANDBOX_DEFAULT_TIMEOUT_SEC)
    except (TypeError, ValueError):
        timeout_sec = config.SANDBOX_DEFAULT_TIMEOUT_SEC
    timeout_sec = max(1, min(timeout_sec, config.SANDBOX_MAX_TIMEOUT_SEC))
    session = InteractiveSession(
        project_id=project_id,
        action_id=action_id,
        tool=tool,
        filename=filename,
        args=args if isinstance(args, dict) else {},
        project_path=project_path,
        command=command,
        language=args.get("language") if isinstance(args, dict) else None,
        action=(args.get("action") if isinstance(args, dict) else None) or "custom",
        timeout_sec=timeout_sec,
        on_event=on_event,
        on_complete=on_complete,
        use_pty=use_pty,
    )
    session.start()
    return session
