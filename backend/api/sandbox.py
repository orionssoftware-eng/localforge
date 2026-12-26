"""API REST: sandbox CLI per compilazione, test ed esecuzione confinata (P5)."""

from __future__ import annotations

from typing import Optional

from fastapi import Body, Query
from filesystem.paths import check_consent_and_project
from pydantic import BaseModel, Field
from sandbox.policies import detect_project_languages, detect_toolchains
from sandbox.runner import get_sandbox_history, propose_sandbox_run

from api.app import app


class SandboxRunRequest(BaseModel):
    language: str = "python"
    action: str = "compile"
    file: Optional[str] = None
    command: Optional[list[str]] = None
    timeout: Optional[int] = Field(default=None, ge=1, le=120)


@app.get("/api/project/{project_id}/sandbox/toolchains")
def sandbox_toolchains(project_id: int):
    """Elenca i toolchain disponibili sul server (Python, Kotlin, Java, JS/TS, C/C++, Go, Rust)."""
    project_path = check_consent_and_project(project_id)
    return {"toolchains": detect_toolchains(project_path)}


@app.get("/api/project/{project_id}/sandbox/detect")
def sandbox_detect(project_id: int):
    """Rileva linguaggi e file di build presenti nel progetto."""
    project_path = check_consent_and_project(project_id)
    return detect_project_languages(project_path)


@app.post("/api/project/{project_id}/sandbox/run")
def sandbox_request_run(project_id: int, payload: SandboxRunRequest = Body(...)):
    """Prepara un'azione in attesa di approvazione; l'esecuzione avviene solo dopo conferma."""
    check_consent_and_project(project_id)
    return propose_sandbox_run(
        project_id,
        language=payload.language,
        action=payload.action,
        file=payload.file,
        command=payload.command,
        timeout=payload.timeout,
    )


@app.get("/api/project/{project_id}/sandbox/history")
def sandbox_history(project_id: int, limit: int = Query(default=50, ge=1, le=100)):
    """Restituisce lo storico delle esecuzioni sandbox del progetto."""
    check_consent_and_project(project_id)
    return {"runs": get_sandbox_history(project_id, limit=limit)}
