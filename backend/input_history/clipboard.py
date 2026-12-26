"""Input & History Module: input da clipboard con contesto progetto."""

from __future__ import annotations

from agents.dispatcher import call_local_agent
from api.app import app
from fastapi import Body
from filesystem.paths import check_consent_and_project


@app.post("/api/input/clipboard/{project_id}")
def process_clipboard_input(project_id: int, clipboard_text: str = Body(...)):
    """Processa testo copiato dal frontend e lo invia all'agente in contesto progetto."""
    project_path = check_consent_and_project(project_id)
    
    # Invia il testo della clipboard all'agente (con accesso ai tool sui file del progetto)
    agent_result = call_local_agent(
        clipboard_text, project_path, project_id=project_id, approval_mode=True
    )
    
    return {
        "query": clipboard_text,
        "response": agent_result["response"],
        "actions": agent_result.get("actions", []),
        "pending_actions": agent_result.get("pending_actions", []),
        "written_files": agent_result.get("written_files", []),
        "input_source": "Clipboard",
    }
