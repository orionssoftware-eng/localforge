"""Agent Integration Module: provider AI cloud OpenAI-compatible."""

import json
import urllib.error
import urllib.request
from typing import Optional

from core.config import AGENT_MAX_ITERATIONS
from core.db import _get_cloud_ai_record, get_db_connection
from fastapi import HTTPException

from agents.tools import (
    _agent_error_result,
    _allowed_tools_for_request,
    _build_system_prompt,
    _execute_invocations,
    _extract_tool_invocations_from_text,
    _final_summary,
    _is_folder_only_request,
    _parse_tool_arguments,
    _tool_feedback_message,
    _tools_for_request,
    _try_parse_json,
    _with_pending_note,
)


def list_cloud_agents() -> list:
    """Trasforma le AI cloud abilitate in agenti selezionabili nella Chat."""
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, provider, base_url, model, api_key, enabled "
            "FROM cloud_ais WHERE enabled = 1 ORDER BY id ASC"
        ).fetchall()
    finally:
        conn.close()
    agents = []
    for row in rows:
        if not row["api_key"]:
            continue
        agents.append(
            {
                "engine": f"cloud:{row['id']}",
                "name": row["name"],
                "kind": "cloud",
                "available": True,
                "models": [{"id": row["model"], "label": row["model"]}],
                "error": None,
            }
        )
    return agents


def _cloud_chat_endpoint(cloud_ai: dict) -> str:
    base_url = (cloud_ai.get("base_url") or "").strip().rstrip("/")
    if base_url.endswith("/chat/completions"):
        return base_url
    return f"{base_url}/chat/completions"


def _cloud_chat(cloud_ai: dict, messages: list, model: str, tools=None, timeout: int = 300) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
    }
    if tools:
        payload["tools"] = tools
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cloud_ai.get('api_key') or ''}",
    }
    request = urllib.request.Request(
        _cloud_chat_endpoint(cloud_ai),
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices:
        raise ValueError(f"Risposta AI cloud senza contenuto: {data}")
    return choices[0].get("message") or {}


def call_cloud_agent(
    query: str,
    project_path: str,
    engine: str,
    model: Optional[str] = None,
    project_id: Optional[int] = None,
    approval_mode: bool = True,
) -> dict:
    """Chiama un'AI in cloud configurata (API compatibile OpenAI) con tool per il progetto."""
    engine_name = engine.strip().lower()
    try:
        cloud_id = int(engine_name.split(":", 1)[1])
    except (IndexError, ValueError):
        return _agent_error_result(
            f"Identificativo AI cloud non valido: '{engine}'.", engine_name, model
        )

    try:
        cloud_ai = _get_cloud_ai_record(cloud_id, include_secret=True)
    except HTTPException as e:
        return _agent_error_result(str(e.detail), engine_name, model)

    if not cloud_ai.get("enabled"):
        return _agent_error_result(
            f"L'AI cloud '{cloud_ai['name']}' è disattivata nelle impostazioni.",
            engine_name,
            model,
        )
    if not cloud_ai.get("api_key"):
        return _agent_error_result(
            f"Chiave API mancante per l'AI cloud '{cloud_ai['name']}'.",
            engine_name,
            model,
        )

    selected_model = (model or "").strip() or cloud_ai["model"]
    cloud_name = cloud_ai["name"]
    folder_only = _is_folder_only_request(query)
    system_prompt = _build_system_prompt(folder_only)
    request_tools = _tools_for_request(folder_only)
    allowed_tools = _allowed_tools_for_request(folder_only)

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": query},
    ]
    actions = []
    written_files = []
    tool_cache = {}
    pending_actions = []
    use_tools = True
    last_content = ""

    try:
        for _ in range(AGENT_MAX_ITERATIONS):
            try:
                message = _cloud_chat(
                    cloud_ai, messages, selected_model, request_tools if use_tools else None
                )
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                lower_body = body.lower()
                if use_tools and e.code in (400, 404, 422, 500) and any(
                    keyword in lower_body for keyword in ("tool", "function", "unsupported")
                ):
                    use_tools = False
                    continue
                return _agent_error_result(
                    f"Errore HTTP AI cloud '{cloud_name}' ({e.code}): "
                    f"{body if not body.startswith('{') else _try_parse_json(body)}",
                    engine_name,
                    selected_model,
                )

            content = (message.get("content") or "").strip()
            if not content:
                content = (message.get("reasoning_content") or "").strip()
            tool_calls = message.get("tool_calls") or []
            if content:
                last_content = content

            if tool_calls:
                invocations = []
                for tc in tool_calls:
                    fn = tc.get("function") or {}
                    name = str(fn.get("name") or tc.get("name") or "").strip()
                    args = _parse_tool_arguments(fn.get("arguments", tc.get("arguments")))
                    invocations.append((name, args))
                messages.append(
                    {
                        "role": "assistant",
                        "content": message.get("content") or "",
                        "tool_calls": tool_calls,
                    }
                )
                results, no_progress_count = _execute_invocations(
                    invocations,
                    project_path,
                    actions,
                    written_files,
                    tool_cache,
                    allowed_tools=allowed_tools,
                    project_id=project_id,
                    approval_mode=approval_mode,
                    pending_actions=pending_actions,
                )
                if no_progress_count == len(invocations):
                    break
                for index, (name, result) in enumerate(results):
                    tc = tool_calls[index] if index < len(tool_calls) else {}
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.get("id") or f"call_{index}",
                            "name": name,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
                continue

            invocations = _extract_tool_invocations_from_text(content)
            if invocations:
                messages.append({"role": "assistant", "content": content})
                results, no_progress_count = _execute_invocations(
                    invocations,
                    project_path,
                    actions,
                    written_files,
                    tool_cache,
                    allowed_tools=allowed_tools,
                    project_id=project_id,
                    approval_mode=approval_mode,
                    pending_actions=pending_actions,
                )
                if no_progress_count == len(invocations):
                    break
                messages.append(_tool_feedback_message(results))
                continue

            return {
                "response": _with_pending_note(content or "(risposta vuota)", pending_actions),
                "actions": actions,
                "pending_actions": pending_actions,
                "written_files": written_files,
                "engine": engine_name,
                "model": selected_model,
            }

        return {
            "response": _final_summary(written_files, actions, last_content),
            "actions": actions,
            "pending_actions": pending_actions,
            "written_files": written_files,
            "engine": engine_name,
            "model": selected_model,
        }
    except TimeoutError:
        return _agent_error_result(
            f"Timeout durante la risposta dell'AI cloud '{cloud_name}'.",
            engine_name,
            selected_model,
        )
    except urllib.error.URLError as e:
        return _agent_error_result(
            f"Errore di connessione all'AI cloud '{cloud_name}': {e.reason}.",
            engine_name,
            selected_model,
        )
    except ValueError as e:
        return _agent_error_result(
            f"Risposta AI cloud '{cloud_name}' non valida: {e}", engine_name, selected_model
        )
    except Exception as e:
        return _agent_error_result(
            f"Errore generico nell'interazione con l'AI cloud '{cloud_name}': {e}",
            engine_name,
            selected_model,
        )
