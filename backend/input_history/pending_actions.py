"""Input & History Module: azioni dell'agente in attesa di approvazione."""

from __future__ import annotations

import asyncio
import json
import queue
import threading

from agents.streaming import sse_event
from agents.tools import execute_project_tool, list_pending_actions
from api.app import app
from core.db import _now_iso, get_db_connection
from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from filesystem.paths import check_consent_and_project
from sandbox.interactive import start_interactive_session


def _parse_arguments(row) -> dict:
    try:
        return json.loads(row["arguments"]) if row["arguments"] else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def _claim_pending_action(project_id: int, action_id: int, allowed_tools=None):
    """Passa un'azione da pending a running in modo atomico."""
    project_path = check_consent_and_project(project_id)
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT id, tool, filename, arguments, status FROM pending_actions "
            "WHERE id = ? AND project_id = ?",
            (action_id, project_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Azione in attesa non trovata.")
        if row["status"] != "pending":
            raise HTTPException(status_code=400, detail="Azione già gestita.")
        if allowed_tools is not None and row["tool"] not in allowed_tools:
            raise HTTPException(
                status_code=400,
                detail="Azione non eseguibile in modalità terminale.",
            )
        args = _parse_arguments(row)
        cursor = conn.execute(
            "UPDATE pending_actions SET status = 'running' "
            "WHERE id = ? AND project_id = ? AND status = 'pending'",
            (action_id, project_id),
        )
        if cursor.rowcount != 1:
            raise HTTPException(status_code=400, detail="Azione già gestita.")
        conn.commit()
    finally:
        conn.close()
    return project_path, row, args


def _finalize_pending_action(action_id: int, result: dict) -> str:
    new_status = "approved" if result.get("ok") else "failed"
    message = result.get("message") or ""
    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE pending_actions SET status = ?, resolved_at = ?, result_message = ? WHERE id = ?",
            (new_status, _now_iso(), message, action_id),
        )
        conn.commit()
    finally:
        conn.close()
    return new_status


@app.get("/api/project/{project_id}/pending_actions")
def get_pending_actions(project_id: int):
    """Elenca le azioni dell'agente in attesa di approvazione per il progetto."""
    check_consent_and_project(project_id)
    return {"pending_actions": list_pending_actions(project_id)}


@app.post("/api/project/{project_id}/pending_actions/{action_id}/approve")
def approve_pending_action(project_id: int, action_id: int):
    """Esegue un'azione proposta dall'agente dopo approvazione esplicita dell'utente."""
    project_path, row, args = _claim_pending_action(project_id, action_id)
    try:
        result = execute_project_tool(row["tool"], args, project_path, project_id=project_id)
    except Exception as exc:
        result = {
            "ok": False,
            "tool": row["tool"],
            "status": "failed",
            "message": str(exc),
        }
    new_status = _finalize_pending_action(action_id, result)
    return {
        "status": new_status,
        "action_id": action_id,
        "result": result,
    }


def _sandbox_stream_generator(
    project_id: int,
    action_id: int,
    tool: str,
    filename: str | None,
    args: dict,
    project_path: str,
):
    events: queue.Queue = queue.Queue()

    def worker():
        try:
            result = execute_project_tool(
                tool,
                args,
                project_path,
                project_id=project_id,
                on_output=lambda event: events.put(event),
            )
        except Exception as exc:
            result = {
                "ok": False,
                "tool": tool,
                "status": "failed",
                "message": str(exc),
            }
        try:
            _finalize_pending_action(action_id, result)
        except Exception as exc:
            result = {**result, "ok": False, "message": str(exc)}
        events.put({"type": "done", "result": result})

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()

    yield sse_event(
        {
            "type": "meta",
            "action_id": action_id,
            "tool": tool,
            "filename": filename,
            "arguments": args,
        }
    )

    while True:
        event = events.get()
        yield sse_event(event)
        if event.get("type") == "done":
            break


@app.post("/api/project/{project_id}/pending_actions/{action_id}/approve/stream")
def approve_pending_action_stream(project_id: int, action_id: int):
    """Approva ed esegue un'azione trasmettendo stdout/stderr in streaming SSE."""
    project_path, row, args = _claim_pending_action(project_id, action_id)
    return StreamingResponse(
        _sandbox_stream_generator(
            project_id,
            action_id,
            row["tool"],
            row["filename"],
            args,
            project_path,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffers": "no"},
    )


def _terminal_failure_result(tool: str, args: dict, message: str) -> dict:
    safe_args = args if isinstance(args, dict) else {}
    command = safe_args.get("command")
    return {
        "ok": False,
        "tool": tool,
        "status": "failed",
        "message": message,
        "error": message,
        "command": command if isinstance(command, list) else [],
        "language": safe_args.get("language"),
        "action": safe_args.get("action") or "custom",
        "exit_code": None,
        "stdout": "",
        "stderr": "",
        "truncated": False,
        "duration_ms": 0,
        "created_at": _now_iso(),
    }


async def _ws_send(websocket: WebSocket, payload: dict) -> bool:
    try:
        await websocket.send_json(payload)
        return True
    except Exception:
        return False


async def _ws_close(websocket: WebSocket, code: int = 1000) -> None:
    try:
        await websocket.close(code=code)
    except Exception:
        pass


@app.websocket("/api/project/{project_id}/pending_actions/{action_id}/terminal")
async def approve_pending_action_terminal(websocket: WebSocket, project_id: int, action_id: int):
    """Approva ed esegue un comando sandbox in un terminale interattivo bidirezionale."""
    await websocket.accept()
    try:
        project_path, row, args = _claim_pending_action(
            project_id,
            action_id,
            allowed_tools=("run_command",),
        )
    except HTTPException as exc:
        await _ws_send(websocket, {"type": "error", "error": exc.detail})
        await _ws_close(websocket, code=4400)
        return

    tool = row["tool"]
    loop = asyncio.get_running_loop()
    events: asyncio.Queue = asyncio.Queue()

    def on_event(event: dict) -> None:
        if loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(events.put_nowait, event)
        except RuntimeError:
            pass

    def on_complete(result: dict) -> None:
        try:
            _finalize_pending_action(action_id, result)
        except Exception as exc:
            result["ok"] = False
            result["status"] = "failed"
            result["message"] = str(exc)

    try:
        session = await asyncio.to_thread(
            start_interactive_session,
            project_id=project_id,
            action_id=action_id,
            tool=tool,
            filename=row["filename"],
            args=args,
            project_path=project_path,
            on_event=on_event,
            on_complete=on_complete,
        )
    except Exception as exc:
        result = _terminal_failure_result(tool, args, str(exc))
        try:
            _finalize_pending_action(action_id, result)
        except Exception:
            pass
        await _ws_send(websocket, {"type": "error", "error": str(exc)})
        await _ws_send(websocket, {"type": "done", "result": result})
        await _ws_close(websocket, code=1000)
        return

    meta = {
        "type": "meta",
        "session_id": session.session_id,
        "action_id": action_id,
        "tool": tool,
        "filename": row["filename"],
        "arguments": args,
        "command": session.command,
        "pty": session.pty_mode,
    }
    if not await _ws_send(websocket, meta):
        session.terminate()
        await asyncio.to_thread(session.wait)
        await _ws_close(websocket, code=1000)
        return

    done_sent = False

    async def sender() -> None:
        nonlocal done_sent
        while True:
            event = await events.get()
            if not await _ws_send(websocket, event):
                return
            if event.get("type") == "done":
                done_sent = True
                return

    async def receiver() -> None:
        while True:
            try:
                message = await websocket.receive()
            except WebSocketDisconnect:
                return
            except Exception:
                return
            if message.get("type") == "websocket.disconnect":
                return
            text = message.get("text")
            if not isinstance(text, str):
                continue
            try:
                payload = json.loads(text)
            except (TypeError, ValueError):
                await _ws_send(websocket, {"type": "error", "error": "Messaggio terminale non valido."})
                continue
            if not isinstance(payload, dict):
                continue
            kind = payload.get("type")
            if kind == "input":
                data = payload.get("data")
                if isinstance(data, str) and data:
                    try:
                        session.write(data)
                    except ValueError as exc:
                        await _ws_send(websocket, {"type": "error", "error": str(exc)})
            elif kind == "resize":
                session.resize(payload.get("cols"), payload.get("rows"))
            elif kind == "stop":
                session.terminate()

    sender_task = asyncio.create_task(sender())
    receiver_task = asyncio.create_task(receiver())
    try:
        await asyncio.wait({sender_task, receiver_task}, return_when=asyncio.FIRST_COMPLETED)
        if not done_sent and not session.finished:
            session.terminate()
        await asyncio.to_thread(session.wait)
    finally:
        for task in (sender_task, receiver_task):
            if not task.done():
                task.cancel()
        await asyncio.gather(sender_task, receiver_task, return_exceptions=True)
        if not session.finished:
            session.terminate()
            await asyncio.to_thread(session.wait)
        await _ws_close(websocket, code=1000)


@app.post("/api/project/{project_id}/pending_actions/{action_id}/reject")
def reject_pending_action(project_id: int, action_id: int):
    """Rifiuta un'azione proposta dall'agente senza eseguirla."""
    check_consent_and_project(project_id)
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT id, status FROM pending_actions WHERE id = ? AND project_id = ?",
            (action_id, project_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Azione in attesa non trovata.")
        if row["status"] != "pending":
            raise HTTPException(status_code=400, detail="Azione già gestita.")
        conn.execute(
            "UPDATE pending_actions SET status = 'rejected', resolved_at = ?, result_message = ? WHERE id = ?",
            (_now_iso(), "Azione rifiutata dall'utente.", action_id),
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "rejected", "action_id": action_id, "message": "Azione rifiutata."}
