"""Filesystem Module: risoluzione e convalida sicura dei percorsi."""

import os
from typing import Optional

import core.config as config
from core.db import get_db_connection
from fastapi import HTTPException


def check_consent_and_project(project_id: int) -> str:
    """Verifica se il progetto esiste ed è stato concesso il consenso. Restituisce project_path o solleva 404/403."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        'SELECT project_path, consent_granted FROM projects WHERE id = ?',
        (project_id,)
    )
    project = cursor.fetchone()
    conn.close()
    
    if project is None:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    
    if not project["consent_granted"]:
        raise HTTPException(status_code=403, detail="Accesso negato. Richiesto consenso esplicito.")
        
    return project["project_path"]


def resolve_project_file(project_path: str, filename: str) -> str:
    """Risolve un file all'interno della cartella progetto impedendo path traversal."""
    if not filename or filename in (".", ".."):
        raise HTTPException(status_code=400, detail="Nome file non valido")

    base = os.path.realpath(project_path)
    candidate = os.path.realpath(os.path.join(base, filename))
    try:
        common = os.path.commonpath([base, candidate])
    except ValueError:
        raise HTTPException(status_code=400, detail="Percorso non consentito")

    if os.path.normcase(common) != os.path.normcase(base):
        raise HTTPException(status_code=400, detail="Percorso non consentito")
    return candidate


def resolve_project_folder(project_path: str, folder_rel: str = "") -> str:
    """Risolve una cartella esistente dentro il progetto (stringa vuota = radice)."""
    base = os.path.realpath(project_path)
    rel = _normalize_rel_filename(folder_rel or "")
    if not rel:
        return base
    candidate = resolve_project_file(project_path, rel)
    if not os.path.isdir(candidate):
        raise HTTPException(status_code=400, detail=f"Cartella non trovata: {rel}")
    return candidate


def resolve_project_path_input(raw_path: str) -> str:
    """Risolve il percorso inserito dall'utente (assoluto o relativo a BASE_PROJECTS_DIR)."""
    raw = (raw_path or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="Percorso della cartella progetto obbligatorio.")
    if os.path.isabs(raw):
        return os.path.abspath(os.path.expanduser(raw))
    return os.path.abspath(os.path.join(config.BASE_PROJECTS_DIR, raw))


def _validate_entry_name(name: str) -> str:
    cleaned = (name or "").strip()
    if (
        not cleaned
        or cleaned in (".", "..")
        or any(sep in cleaned for sep in ("/", "\\"))
        or ":" in cleaned
    ):
        raise HTTPException(
            status_code=400,
            detail="Nome non valido: inserisci un solo nome senza separatori di percorso.",
        )
    return cleaned


def _normalize_rel_filename(filename) -> str:
    if not isinstance(filename, str):
        return ""
    rel = filename.strip().replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return rel.rstrip("/")


def _read_text_best_effort(path: str) -> Optional[str]:
    """Legge un file di testo senza sollevare eccezioni (None se non leggibile)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return None
