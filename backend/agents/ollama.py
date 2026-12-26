"""Agent Integration Module: motore Ollama locale."""

import json
import subprocess
import urllib.error
import urllib.request
from typing import Optional

import core.config as config
from core.config import AGENT_MAX_ITERATIONS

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
    _with_pending_note,
)


def list_ollama_models() -> dict:
    """Elenca i modelli installati su Ollama tramite il comando `ollama list`."""
    try:
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            timeout=30
        )
    except FileNotFoundError:
        return {
            "engine": "ollama",
            "available": False,
            "models": [],
            "error": "Ollama non trovato nel PATH.",
        }
    except subprocess.TimeoutExpired:
        return {
            "engine": "ollama",
            "available": False,
            "models": [],
            "error": "Timeout durante l'elenco dei modelli Ollama.",
        }
    except Exception as e:
        return {
            "engine": "ollama",
            "available": False,
            "models": [],
            "error": f"Errore nell'esecuzione di 'ollama list': {e}",
        }

    if result.returncode != 0:
        err = (result.stderr or result.stdout).strip()
        return {
            "engine": "ollama",
            "available": False,
            "models": [],
            "error": err or "Errore sconosciuto da 'ollama list'.",
        }

    models = []
    lines = result.stdout.strip().splitlines()
    for line in lines[1:]:  # la prima riga è l'intestazione (NAME ID SIZE MODIFIED)
        parts = line.split()
        if parts:
            name = parts[0]
            models.append({"id": name, "label": name})

    return {
        "engine": "ollama",
        "available": True,
        "models": models,
        "error": None,
    }


def _resolve_ollama_model(model: Optional[str]):
    selected_model = (model or "").strip()
    if selected_model:
        return selected_model, None
    ollama_info = list_ollama_models()
    if not ollama_info["available"]:
        return None, f"Errore Ollama: {ollama_info['error']}"
    if not ollama_info["models"]:
        return None, "Errore: nessun modello Ollama installato. Esegui 'ollama pull <modello>'."
    return ollama_info["models"][0]["id"], None


def _ollama_chat(messages: list, model: str, tools=None, timeout: int = 300, stream: bool = False):
    payload = {
        "model": model,
        "messages": messages,
        "stream": stream,
        "options": {"temperature": 0},
    }
    if tools:
        payload["tools"] = tools
    request = urllib.request.Request(
        config.OLLAMA_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    if stream:
        # Ollama /api/chat restituisce NDJSON, non SSE: si delega al parser condiviso
        # che converte i chunk in frame SSE strutturati (token/done/error).
        from agents.streaming import iter_ollama_stream, sse_event

        return (sse_event(event) for event in iter_ollama_stream(messages, model, timeout=timeout))
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def call_ollama_agent(
    query: str,
    project_path: str,
    model: Optional[str] = None,
    project_id: Optional[int] = None,
    approval_mode: bool = True,
) -> dict:
    """Esegue il modello Ollama via API /api/chat con un loop di tool per scrivere file su disco."""
    selected_model, error = _resolve_ollama_model(model)
    if error:
        return _agent_error_result(error, "ollama", selected_model)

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
                data = _ollama_chat(messages, selected_model, request_tools if use_tools else None)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                if use_tools and e.code in (400, 422, 500) and "tool" in body.lower():
                    use_tools = False
                    continue
                return _agent_error_result(f"Errore HTTP Ollama ({e.code}): {body}", "ollama", selected_model)

            message = data.get("message") or {}
            content = (message.get("content") or "").strip()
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
                for name, result in results:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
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
                "engine": "ollama",
                "model": selected_model,
            }

        return {
            "response": _final_summary(written_files, actions, last_content),
            "actions": actions,
            "pending_actions": pending_actions,
            "written_files": written_files,
            "engine": "ollama",
            "model": selected_model,
        }
    except TimeoutError:
        return _agent_error_result(
            f"Timeout durante la risposta dell'agente locale Ollama ({selected_model}).",
            "ollama",
            selected_model,
        )
    except urllib.error.URLError as e:
        return _agent_error_result(
            f"Errore di connessione a Ollama: {e.reason}. Assicurati che il servizio Ollama sia avviato.",
            "ollama",
            selected_model,
        )
    except Exception as e:
        return _agent_error_result(
            f"Errore generico nell'interazione con Ollama: {e}", "ollama", selected_model
        )
