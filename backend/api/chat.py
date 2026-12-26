"""API REST: chat con agente in contesto progetto."""

from __future__ import annotations

import os
from typing import List, Optional

from agents.dispatcher import call_local_agent
from agents.streaming import sse_event, stream_agent_events
from fastapi import Body
from fastapi.responses import StreamingResponse
from filesystem.paths import check_consent_and_project, resolve_project_file

from api.app import app


def _build_full_query(query: str, file_filenames: List[str], project_path: str) -> str:
    """Integra il contenuto dei file allegati nel prompt inviato all'agente."""
    context_parts = []
    for filename in file_filenames:
        try:
            full_path = resolve_project_file(project_path, filename)
            if os.path.exists(full_path) and os.path.isfile(full_path):
                with open(full_path, encoding='utf-8') as f:
                    content = f.read()
                context_parts.append(f"--- File: {filename} ---\n{content}")
            else:
                context_parts.append(
                    f"--- File: {filename} ---\n(File non trovato o non leggibile nel percorso: {full_path})"
                )
        except Exception as e:
            context_parts.append(f"--- File: {filename} ---\n(Errore durante la lettura: {e})")

    context_string = "\n\n".join(context_parts)
    return f"Contesto allegato:\n{context_string}\n\n---\nQUERY UTENTE: {query}"


@app.post("/api/project/{project_id}/chat")
def chat_with_agent(
    project_id: int,
    query: str = Body(...),
    file_filenames: List[str] = Body(default=[]),
    engine: str = Body(default="ollama"),
    model: Optional[str] = Body(default=None),
):
    """Invia una query all'agente selezionato in contesto progetto, includendo allegati."""
    project_path = check_consent_and_project(project_id)
    full_query = _build_full_query(query, file_filenames, project_path)

    # L'agente può usare i tool (write_file/read_file/list_files/delete_file)
    # per leggere e scrivere realmente i file nella cartella del progetto.
    agent_result = call_local_agent(
        full_query, project_path, engine, model, project_id=project_id, approval_mode=True
    )

    return {
        "query": query,
        "response": agent_result["response"],
        "actions": agent_result.get("actions", []),
        "pending_actions": agent_result.get("pending_actions", []),
        "written_files": agent_result.get("written_files", []),
        "agent_source": "Local",
        "agent_engine": agent_result.get("engine", engine),
        "agent_model": agent_result.get("model", model),
        "context_files": file_filenames,
    }


def _streaming_agent_response(
    full_query: str, engine: str = "ollama", model: Optional[str] = None
):
    """Genera frame SSE dagli eventi di streaming del motore selezionato."""
    try:
        for event in stream_agent_events(full_query, engine=engine, model=model):
            yield sse_event(event)
    except Exception as exc:
        yield sse_event({"type": "error", "error": str(exc)})


@app.post("/api/project/{project_id}/chat/stream")
def chat_with_agent_stream(
    project_id: int,
    query: str = Body(...),
    file_filenames: List[str] = Body(default=[]),
    engine: str = Body(default="ollama"),
    model: Optional[str] = Body(default=None),
):
    """Versione streaming dell'endpoint chat: restituisce SSE (`text/event-stream`)
    con eventi `meta`, `token`, `done` e `error` man mano che il modello genera testo.
    Mantiene invariato l'endpoint /chat (sincrono, con tool calling e approvazioni)."""
    project_path = check_consent_and_project(project_id)
    full_query = _build_full_query(query, file_filenames, project_path)

    return StreamingResponse(
        _streaming_agent_response(full_query, engine=engine, model=model),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffers": "no"},
    )
