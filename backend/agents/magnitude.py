"""Agent Integration Module: motore Magnitude locale."""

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
    _try_parse_json,
    _with_pending_note,
)


def list_magnitude_models() -> dict:
    """Elenca i modelli installati su Magnitude tramite `magnitude models list --json`."""
    try:
        result = subprocess.run(
            ["magnitude", "models", "list", "--json"],
            capture_output=True,
            text=True,
            timeout=60
        )
    except FileNotFoundError:
        return {
            "engine": "magnitude",
            "available": False,
            "models": [],
            "error": "Magnitude non trovato nel PATH.",
        }
    except subprocess.TimeoutExpired:
        return {
            "engine": "magnitude",
            "available": False,
            "models": [],
            "error": "Timeout durante l'elenco dei modelli Magnitude.",
        }
    except Exception as e:
        return {
            "engine": "magnitude",
            "available": False,
            "models": [],
            "error": f"Errore nell'esecuzione di 'magnitude models list': {e}",
        }

    raw_output = result.stdout.strip()
    if result.returncode != 0:
        error_message = None
        for candidate in (raw_output, result.stderr.strip()):
            if candidate:
                try:
                    parsed_error = json.loads(candidate)
                    if isinstance(parsed_error, dict) and isinstance(parsed_error.get("error"), dict):
                        error_message = parsed_error["error"].get("message")
                        break
                except json.JSONDecodeError:
                    error_message = candidate
                    break
        return {
            "engine": "magnitude",
            "available": False,
            "models": [],
            "error": error_message or "Errore sconosciuto da 'magnitude models list'.",
        }

    try:
        data = json.loads(raw_output)
    except json.JSONDecodeError as e:
        return {
            "engine": "magnitude",
            "available": False,
            "models": [],
            "error": f"Risposta JSON non valida da Magnitude: {e}",
        }

    models = []
    for model in data.get("models", []):
        model_id = model.get("modelId")
        if not model_id:
            continue

        acquisition_state = model.get("acquisitionState") or {}
        if acquisition_state.get("_tag") not in (None, "Installed"):
            continue

        presentation = model.get("presentation") or {}
        display_name = presentation.get("displayName") or model_id
        variant_label = presentation.get("variantLabel")
        label = f"{display_name} ({variant_label})" if variant_label else display_name
        models.append({"id": model_id, "label": label})

    return {
        "engine": "magnitude",
        "available": True,
        "models": models,
        "error": None,
    }


def _resolve_magnitude_model(model: Optional[str]):
    selected_model = (model or "").strip()
    if selected_model:
        return selected_model, None
    magnitude_info = list_magnitude_models()
    if not magnitude_info["available"]:
        return None, f"Errore Magnitude: {magnitude_info['error']}"
    if not magnitude_info["models"]:
        return None, "Errore: nessun modello Magnitude installato."
    return magnitude_info["models"][0]["id"], None


def _magnitude_chat(messages: list, model: str, tools=None, timeout: int = 300) -> dict:
    payload = {"model": model, "messages": messages}
    if tools:
        payload["tools"] = tools
    request = urllib.request.Request(
        config.MAGNITUDE_INFERENCE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices:
        raise ValueError(f"Risposta Magnitude senza contenuto: {data}")
    return choices[0].get("message") or {}


def call_magnitude_agent(
    query: str,
    project_path: str,
    model: Optional[str] = None,
    project_id: Optional[int] = None,
    approval_mode: bool = True,
) -> dict:
    """Invia la query all'API locale OpenAI-compatibile di Magnitude con tool per scrivere file su disco."""
    selected_model, error = _resolve_magnitude_model(model)
    if error:
        return _agent_error_result(error, "magnitude", selected_model)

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
                message = _magnitude_chat(messages, selected_model, request_tools if use_tools else None)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                lower_body = body.lower()
                if use_tools and e.code in (400, 404, 422, 500) and any(
                    keyword in lower_body for keyword in ("tool", "function", "unsupported")
                ):
                    use_tools = False
                    continue
                return _agent_error_result(
                    f"Errore HTTP Magnitude ({e.code}): {body if not body.startswith('{') else _try_parse_json(body)}",
                    "magnitude",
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
                "engine": "magnitude",
                "model": selected_model,
            }

        return {
            "response": _final_summary(written_files, actions, last_content),
            "actions": actions,
            "pending_actions": pending_actions,
            "written_files": written_files,
            "engine": "magnitude",
            "model": selected_model,
        }
    except TimeoutError:
        return _agent_error_result(
            "Timeout durante la risposta dell'agente locale Magnitude.",
            "magnitude",
            selected_model,
        )
    except urllib.error.URLError as e:
        return _agent_error_result(
            f"Errore di connessione a Magnitude: {e.reason}. Assicurati che il servizio Magnitude sia avviato.",
            "magnitude",
            selected_model,
        )
    except ValueError as e:
        return _agent_error_result(f"Risposta Magnitude non valida: {e}", "magnitude", selected_model)
    except Exception as e:
        return _agent_error_result(
            f"Errore generico nell'interazione con Magnitude: {e}", "magnitude", selected_model
        )
