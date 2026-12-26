"""Agent Integration Module: streaming SSE per risposte testuali dei motori supportati.

Formato eventi SSE emesso dal backend (una riga `data: <JSON>` per evento):
- `{"type": "meta", "engine": ..., "model": ...}`
- `{"type": "token", "content": ...}`
- `{"type": "done", "metrics": {...}}`
- `{"type": "error", "error": ...}`

Nota: lo streaming è dedicato alle risposte testuali; il loop con tool calling e
approvazione delle azioni resta sull'endpoint sincrono `/api/project/{id}/chat`.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Callable, Generator, Optional

import core.config as config
from core.db import _get_cloud_ai_record
from fastapi import HTTPException

from agents.cloud import _cloud_chat, _cloud_chat_endpoint
from agents.magnitude import _magnitude_chat, _resolve_magnitude_model
from agents.ollama import _resolve_ollama_model


def sse_event(payload: dict) -> str:
    """Serializza un dizionario come frame SSE valido."""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _error_event(exc: Exception) -> dict:
    if isinstance(exc, urllib.error.HTTPError):
        body = exc.read().decode("utf-8", errors="replace")
        return {"type": "error", "error": f"Errore HTTP {exc.code}: {body}"}
    if isinstance(exc, urllib.error.URLError):
        return {"type": "error", "error": f"Errore di connessione: {exc.reason}"}
    return {"type": "error", "error": str(exc)}


def _decode_line(raw_line: bytes) -> str:
    return raw_line.decode("utf-8", errors="replace").strip()


def _parse_data_line(line: str) -> Optional[dict]:
    """Accetta sia NDJSON (Ollama) sia frame SSE `data: ...` (OpenAI-compatible)."""
    if not line or line.startswith(":"):
        return None
    if line.startswith("data:"):
        line = line[len("data:"):].strip()
    if not line or line == "[DONE]":
        return None
    try:
        data = json.loads(line)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _compute_tps(eval_count, eval_duration_ns) -> Optional[float]:
    try:
        count = float(eval_count)
        duration = float(eval_duration_ns)
        if count > 0 and duration > 0:
            return round(count / (duration / 1_000_000_000), 2)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return None


def iter_ollama_stream(
    messages: list, model: str, timeout: int = 300, max_tokens: Optional[int] = None
) -> Generator[dict]:
    """Consuma `/api/chat` di Ollama in streaming NDJSON ed emette eventi SSE strutturati."""
    options = {"temperature": 0}
    if max_tokens is not None:
        options["num_predict"] = max_tokens
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": options,
    }
    request = urllib.request.Request(
        config.OLLAMA_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    response = None
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
        final_metrics = {}
        for raw_line in response:
            line = _decode_line(raw_line)
            data = _parse_data_line(line)
            if data is None:
                continue
            message = data.get("message") or {}
            content = message.get("content") or ""
            if content:
                yield {"type": "token", "content": content}
            if data.get("done"):
                eval_count = data.get("eval_count")
                eval_duration = data.get("eval_duration")
                final_metrics = {
                    "total_duration_ns": data.get("total_duration"),
                    "load_duration_ns": data.get("load_duration"),
                    "prompt_eval_count": data.get("prompt_eval_count"),
                    "prompt_eval_duration_ns": data.get("prompt_eval_duration"),
                    "eval_count": eval_count,
                    "eval_duration_ns": eval_duration,
                    "tokens_per_second": _compute_tps(eval_count, eval_duration),
                }
                break
        yield {"type": "done", "metrics": final_metrics}
    except Exception as exc:
        yield _error_event(exc)
    finally:
        if response is not None:
            try:
                response.close()
            except Exception:
                pass


def _iter_openai_compat_stream(
    request: urllib.request.Request,
    timeout: int = 300,
    fallback: Optional[Callable[[], dict]] = None,
) -> Generator[dict]:
    """Consuma uno stream SSE OpenAI-compatible (`choices[].delta.content`).

    Se il provider rifiuta lo streaming e viene fornito `fallback`, esegue la
    chiamata non-streaming ed emette il risultato in un unico evento `token`.
    """
    response = None
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
        usage = {}
        for raw_line in response:
            line = _decode_line(raw_line)
            if not line:
                continue
            if line.startswith("data:"):
                payload_text = line[len("data:"):].strip()
                if payload_text == "[DONE]":
                    break
            else:
                payload_text = line
            data = _parse_data_line(payload_text)
            if data is None:
                continue
            if isinstance(data.get("usage"), dict):
                usage = data["usage"]
            choices = data.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or choices[0].get("message") or {}
            content = delta.get("content")
            if content:
                yield {"type": "token", "content": content}
        metrics = {}
        if usage:
            metrics = {
                "prompt_tokens": usage.get("prompt_tokens"),
                "eval_count": usage.get("completion_tokens"),
            }
        yield {"type": "done", "metrics": metrics}
    except urllib.error.HTTPError as exc:
        if _supports_stream_fallback(exc) and fallback is not None:
            try:
                message = fallback()
                content = message.get("content") or message.get("reasoning_content") or ""
                if content:
                    yield {"type": "token", "content": content}
                yield {"type": "done", "metrics": {"fallback": True}}
            except Exception as fallback_exc:
                yield _error_event(fallback_exc)
        else:
            yield _error_event(exc)
    except Exception as exc:
        yield _error_event(exc)
    finally:
        if response is not None:
            try:
                response.close()
            except Exception:
                pass


def _supports_stream_fallback(exc: Exception) -> bool:
    if not isinstance(exc, urllib.error.HTTPError) or exc.code not in (400, 404, 422, 500):
        return False
    body = exc.read().decode("utf-8", errors="replace").lower()
    return any(keyword in body for keyword in ("stream", "unsupported", "not supported"))


def iter_magnitude_stream(
    messages: list, model: str, timeout: int = 300, max_tokens: Optional[int] = None
) -> Generator[dict]:
    """Streaming verso l'API OpenAI-compatibile locale di Magnitude, con fallback non-streaming."""
    payload = {"model": model, "messages": messages, "stream": True}
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    request = urllib.request.Request(
        config.MAGNITUDE_INFERENCE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    yield from _iter_openai_compat_stream(
        request,
        timeout=timeout,
        fallback=lambda: _magnitude_chat(messages, model, timeout=timeout),
    )


def iter_cloud_stream(
    cloud_ai: dict, messages: list, model: str, timeout: int = 300, max_tokens: Optional[int] = None
) -> Generator[dict]:
    """Streaming verso un provider AI cloud OpenAI-compatible, con fallback non-streaming."""
    payload = {"model": model, "messages": messages, "stream": True}
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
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
    yield from _iter_openai_compat_stream(
        request,
        timeout=timeout,
        fallback=lambda: _cloud_chat(cloud_ai, messages, model, timeout=timeout),
    )


def _resolve_streaming_target(engine: str, model: Optional[str]) -> tuple:
    """Risolve motore e modello effettivi; restituisce (engine, model, error)."""
    engine_name = (engine or "ollama").strip().lower()
    if engine_name == "ollama":
        selected_model, error = _resolve_ollama_model(model)
        return engine_name, selected_model, error
    if engine_name == "magnitude":
        selected_model, error = _resolve_magnitude_model(model)
        return engine_name, selected_model, error
    if engine_name.startswith("cloud:"):
        try:
            cloud_id = int(engine_name.split(":", 1)[1])
        except (IndexError, ValueError):
            return engine_name, model, f"Identificativo AI cloud non valido: '{engine}'."
        try:
            cloud_ai = _get_cloud_ai_record(cloud_id, include_secret=True)
        except HTTPException as exc:
            return engine_name, model, str(exc.detail)
        if not cloud_ai.get("enabled"):
            return engine_name, model, f"L'AI cloud '{cloud_ai['name']}' è disattivata."
        if not cloud_ai.get("api_key"):
            return engine_name, model, f"Chiave API mancante per l'AI cloud '{cloud_ai['name']}'."
        return engine_name, (model or "").strip() or cloud_ai["model"], None
    if engine_name.startswith("plugin:"):
        from plugins.registry import get_plugin

        try:
            plugin = get_plugin(engine_name.split(":", 1)[1], include_secret=True)
        except HTTPException as exc:
            return engine_name, model, str(exc.detail)
        if not plugin["enabled"]:
            return engine_name, model, f"Il plugin '{plugin['name']}' è disattivato."
        return engine_name, (model or "").strip() or plugin["model"], None
    return (
        engine_name,
        model,
        f"Motore agente '{engine_name}' non supportato. Usa 'ollama', 'magnitude', un'AI cloud o un plugin configurato.",
    )


def stream_agent_events(
    full_query: str,
    engine: str = "ollama",
    model: Optional[str] = None,
    timeout: int = 300,
    max_tokens: Optional[int] = None,
) -> Generator[dict]:
    """Genera gli eventi di streaming per la query testuale sul motore selezionato."""
    started = time.perf_counter()
    engine_name, selected_model, error = _resolve_streaming_target(engine, model)
    if error:
        yield {"type": "error", "error": error}
        return

    messages = [{"role": "user", "content": full_query}]
    yield {"type": "meta", "engine": engine_name, "model": selected_model}

    if engine_name == "ollama":
        inner = iter_ollama_stream(
            messages, selected_model, timeout=timeout, max_tokens=max_tokens
        )
    elif engine_name == "magnitude":
        inner = iter_magnitude_stream(
            messages, selected_model, timeout=timeout, max_tokens=max_tokens
        )
    elif engine_name.startswith("plugin:"):
        from plugins.registry import get_plugin
        from plugins.runner import iter_plugin_stream

        plugin = get_plugin(engine_name.split(":", 1)[1], include_secret=True)
        inner = iter_plugin_stream(
            plugin, messages, selected_model, timeout=min(timeout, plugin["timeout"]), max_tokens=max_tokens
        )
    else:
        cloud_id = int(engine_name.split(":", 1)[1])
        cloud_ai = _get_cloud_ai_record(cloud_id, include_secret=True)
        inner = iter_cloud_stream(
            cloud_ai, messages, selected_model, timeout=timeout, max_tokens=max_tokens
        )

    first_token_ms = None
    token_count = 0
    metrics = {}
    done_emitted = False
    try:
        for event in inner:
            if event.get("type") == "token":
                if first_token_ms is None:
                    first_token_ms = round((time.perf_counter() - started) * 1000, 1)
                if event.get("content"):
                    token_count += 1
                yield event
            elif event.get("type") == "done":
                done_emitted = True
                metrics = dict(event.get("metrics") or {})
                metrics.setdefault("elapsed_ms", round((time.perf_counter() - started) * 1000, 1))
                if first_token_ms is not None:
                    metrics.setdefault("first_token_ms", first_token_ms)
                metrics.setdefault("chunks", token_count)
                yield {"type": "done", "metrics": metrics}
            else:
                yield event
    except Exception as exc:
        yield _error_event(exc)
    finally:
        if not done_emitted:
            elapsed = round((time.perf_counter() - started) * 1000, 1)
            fallback_metrics = {"elapsed_ms": elapsed, "chunks": token_count}
            if first_token_ms is not None:
                fallback_metrics["first_token_ms"] = first_token_ms
            yield {"type": "done", "metrics": fallback_metrics}
