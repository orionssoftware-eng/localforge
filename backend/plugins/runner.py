"""Esecuzione e streaming di agenti forniti da plugin dichiarativi (P6)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Generator, Optional

import core.config as config
from agents.tools import (
    _agent_error_result,
    _build_system_prompt,
    _execute_invocations,
    _extract_tool_invocations_from_text,
    _is_folder_only_request,
    _parse_tool_arguments,
    _tool_feedback_message,
    _tools_for_request,
    _with_pending_note,
)

from plugins.registry import get_plugin


def _endpoint(plugin: dict) -> str:
    base = (plugin.get("base_url") or "").strip().rstrip("/")
    suffix = "/api/chat" if plugin.get("kind") == "ollama_compatible" else "/chat/completions"
    return base if base.endswith(suffix) else f"{base}{suffix}"


def _headers(plugin: dict) -> dict:
    headers = {"Content-Type": "application/json"}
    api_key = plugin.get("api_key") or ""
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _read_capped(response, limit: int = config.PLUGIN_MAX_RESPONSE_BYTES) -> dict:
    raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Risposta del plugin troppo grande.")
    return json.loads(raw.decode("utf-8"))


def _extract_message(data: dict, is_ollama: bool = False) -> dict:
    if is_ollama:
        return data.get("message") or {}
    choices = data.get("choices") or []
    if not choices:
        raise ValueError("Risposta del plugin senza contenuto.")
    return choices[0].get("message") or {}


def _request(plugin: dict, payload: dict, timeout: int):
    request = urllib.request.Request(
        _endpoint(plugin),
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers(plugin),
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return _read_capped(response)


def probe_plugin(plugin_id: str) -> dict:
    """Verifica la raggiungibilità dell'endpoint del plugin senza inviare prompt o chiavi in chiaro."""
    plugin = get_plugin(plugin_id, include_secret=True)
    payload = {"model": plugin["model"], "messages": [{"role": "user", "content": "ping"}], "stream": False}
    try:
        _request(plugin, payload, timeout=10)
        return {"plugin_id": plugin_id, "reachable": True, "error": None}
    except urllib.error.HTTPError as exc:
        return {"plugin_id": plugin_id, "reachable": False, "error": f"HTTP {exc.code}"}
    except (urllib.error.URLError, ValueError, TimeoutError) as exc:
        return {"plugin_id": plugin_id, "reachable": False, "error": str(exc)[:300]}


def call_plugin_agent(
    query: str,
    project_path: str,
    engine: str,
    model: Optional[str] = None,
    project_id: Optional[int] = None,
    approval_mode: bool = True,
) -> dict:
    """Chiama un agente plugin OpenAI/Ollama-compatible con tool opzionali e approvazione."""
    try:
        plugin_id = engine.split(":", 1)[1].strip()
    except IndexError:
        return _agent_error_result(f"Identificativo plugin non valido: '{engine}'.", engine, model)
    from fastapi import HTTPException

    try:
        plugin = get_plugin(plugin_id, include_secret=True)
    except HTTPException as exc:
        return _agent_error_result(str(exc.detail), engine, model)
    if not plugin["enabled"]:
        return _agent_error_result(f"Il plugin '{plugin['name']}' è disattivato.", engine, model)

    selected_model = (model or "").strip() or plugin["model"]
    timeout = plugin["timeout"]
    allows_tools = bool(plugin["capabilities"].get("tools"))
    folder_only = _is_folder_only_request(query)
    messages = []
    if allows_tools:
        messages.append({"role": "system", "content": _build_system_prompt(folder_only)})
    messages.append({"role": "user", "content": query})

    actions = []
    written_files = []
    pending_actions = []
    tool_cache = {}
    use_tools = allows_tools
    last_content = ""
    is_ollama = plugin["kind"] == "ollama_compatible"

    try:
        for _ in range(config.AGENT_MAX_ITERATIONS if allows_tools else 1):
            payload = {
                "model": selected_model,
                "messages": messages,
                "stream": False,
            }
            if use_tools:
                if is_ollama:
                    payload["tools"] = _tools_for_request(folder_only)
                else:
                    payload["tools"] = _tools_for_request(folder_only)
            try:
                data = _request(plugin, payload, timeout=timeout)
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
                if use_tools and exc.code in (400, 404, 422, 500) and any(
                    word in body.lower() for word in ("tool", "function", "unsupported")
                ):
                    use_tools = False
                    continue
                return _agent_error_result(
                    f"Errore HTTP plugin '{plugin['name']}' ({exc.code}): {body[:400]}",
                    engine, selected_model,
                )

            message = _extract_message(data, is_ollama=is_ollama)
            content = (message.get("content") or "").strip()
            if content:
                last_content = content
            tool_calls = message.get("tool_calls") or []

            if tool_calls:
                invocations = []
                for tc in tool_calls:
                    fn = tc.get("function") or {}
                    name = str(fn.get("name") or tc.get("name") or "").strip()
                    invocations.append((name, _parse_tool_arguments(fn.get("arguments", tc.get("arguments")))))
                messages.append(
                    {
                        "role": "assistant",
                        "content": message.get("content") or "",
                        "tool_calls": tool_calls,
                    }
                )
                results, no_progress = _execute_invocations(
                    invocations, project_path, actions, written_files, tool_cache,
                    allowed_tools=None, project_id=project_id, approval_mode=approval_mode,
                    pending_actions=pending_actions,
                )
                if no_progress == len(invocations):
                    break
                for name, result in results:
                    if is_ollama:
                        messages.append({"role": "tool", "tool_name": name, "content": json.dumps(result, ensure_ascii=False)})
                    else:
                        messages.append({"role": "tool", "content": json.dumps(result, ensure_ascii=False)})
                continue

            if use_tools and content:
                invocations = _extract_tool_invocations_from_text(content)
                if invocations:
                    messages.append({"role": "assistant", "content": content})
                    results, no_progress = _execute_invocations(
                        invocations, project_path, actions, written_files, tool_cache,
                        allowed_tools=None, project_id=project_id, approval_mode=approval_mode,
                        pending_actions=pending_actions,
                    )
                    if no_progress == len(invocations):
                        break
                    messages.append(_tool_feedback_message(results))
                    continue

            return {
                "response": _with_pending_note(content or "(risposta vuota)", pending_actions),
                "actions": actions,
                "pending_actions": pending_actions,
                "written_files": written_files,
                "engine": engine,
                "model": selected_model,
                "plugin_id": plugin_id,
            }

        return {
            "response": _with_pending_note(last_content or "(risposta vuota)", pending_actions),
            "actions": actions,
            "pending_actions": pending_actions,
            "written_files": written_files,
            "engine": engine,
            "model": selected_model,
            "plugin_id": plugin_id,
        }
    except urllib.error.URLError as exc:
        return _agent_error_result(f"Errore di connessione al plugin '{plugin['name']}': {exc.reason}", engine, selected_model)
    except (ValueError, TimeoutError) as exc:
        return _agent_error_result(f"Risposta non valida dal plugin '{plugin['name']}': {exc}", engine, selected_model)
    except Exception as exc:
        return _agent_error_result(f"Errore nel plugin '{plugin['name']}': {exc}", engine, selected_model)


def iter_plugin_stream(
    plugin: dict, messages: list, model: str, timeout: int = 300, max_tokens: Optional[int] = None
) -> Generator[dict]:
    """Streaming testuale da un plugin OpenAI-compatible o Ollama-compatible."""
    from agents.streaming import _compute_tps, _error_event, _parse_data_line

    payload = {"model": model, "messages": messages, "stream": True}
    if max_tokens is not None:
        payload["max_tokens" if plugin["kind"] != "ollama_compatible" else "num_predict"] = max_tokens
    if plugin["kind"] == "ollama_compatible":
        payload["options"] = {"temperature": 0}
        if max_tokens is not None:
            payload["options"]["num_predict"] = max_tokens
            payload.pop("num_predict", None)

    request = urllib.request.Request(
        _endpoint(plugin),
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers(plugin),
        method="POST",
    )
    response = None
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
        metrics = {}
        for raw_line in response:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line or line.startswith(":"):
                continue
            if line.startswith("data:"):
                data_text = line[len("data:"):].strip()
                if data_text == "[DONE]":
                    break
            else:
                data_text = line
            data = _parse_data_line(data_text)
            if data is None:
                continue
            if plugin["kind"] == "ollama_compatible":
                content = (data.get("message") or {}).get("content") or ""
                if content:
                    yield {"type": "token", "content": content}
                if data.get("done"):
                    eval_count = data.get("eval_count")
                    eval_duration = data.get("eval_duration")
                    metrics = {
                        "eval_count": eval_count,
                        "eval_duration_ns": eval_duration,
                        "total_duration_ns": data.get("total_duration"),
                        "tokens_per_second": _compute_tps(eval_count, eval_duration),
                    }
                    break
            else:
                choices = data.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    if delta.get("content"):
                        yield {"type": "token", "content": delta["content"]}
                if isinstance(data.get("usage"), dict):
                    metrics = {"eval_count": data["usage"].get("completion_tokens")}
        yield {"type": "done", "metrics": metrics}
    except Exception as exc:
        yield _error_event(exc)
    finally:
        if response is not None:
            try:
                response.close()
            except Exception:
                pass
