"""API REST: progetti, consenso e ispezione percorsi."""

from __future__ import annotations

import os
import shutil
from typing import Optional

import core.config as config
from core.db import bump_version, get_db_connection
from fastapi import Body, HTTPException
from filesystem.paths import resolve_project_path_input
from pydantic import BaseModel

from api.app import app


class ProjectCreate(BaseModel):
    project_name: Optional[str] = None
    project_path: str
    user_id: str


class ConsentResponse(BaseModel):
    project_id: int
    consent_granted: bool


class ConsentRequest(BaseModel):
    user_id: Optional[str] = None


def _get_project_row(project_id: int):
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT id, name, project_path, user_id, consent_granted FROM projects WHERE id = ?",
            (project_id,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    return row


@app.get("/api/projects")
def list_projects():
    """Elenca tutti i progetti registrati con il relativo stato di consenso."""
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, name, project_path, user_id, consent_granted FROM projects ORDER BY id DESC"
    ).fetchall()
    conn.close()

    projects = []
    for row in rows:
        name = row["name"] or os.path.basename(os.path.normpath(row["project_path"])) or row["project_path"]
        projects.append({
            "id": row["id"],
            "name": name,
            "project_path": row["project_path"],
            "user_id": row["user_id"],
            "consent_granted": bool(row["consent_granted"]),
        })
    return {"projects": projects}


@app.post("/api/project/create")
def create_project(project: ProjectCreate = Body(...)):
    full_path = resolve_project_path_input(project.project_path)

    if os.path.exists(full_path):
        if not os.path.isdir(full_path):
            raise HTTPException(status_code=400, detail="Il percorso indicato esiste ma non è una cartella.")
    else:
        try:
            os.makedirs(full_path, exist_ok=True)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Impossibile creare la cartella progetto: {e}")

    project_name = (project.project_name or "").strip() or os.path.basename(os.path.normpath(full_path)) or full_path

    conn = get_db_connection()
    cursor = conn.cursor()
    existing_paths = cursor.execute("SELECT project_path FROM projects").fetchall()
    normalized_target = os.path.normcase(os.path.normpath(full_path))
    for row in existing_paths:
        if os.path.normcase(os.path.normpath(row["project_path"])) == normalized_target:
            conn.close()
            raise HTTPException(status_code=400, detail="Esiste già un progetto registrato su questa cartella.")

    cursor.execute(
        'INSERT INTO projects (name, project_path, user_id, consent_granted) VALUES (?, ?, ?, ?)',
        (project_name, full_path, project.user_id, 0)
    )
    conn.commit()
    project_id = cursor.lastrowid
    conn.close()

    return {
        "id": project_id,
        "name": project_name,
        "project_path": full_path,
        "status": "Project created",
        "consent_required": True,
        "consent_granted": False,
    }


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = None
    project_path: Optional[str] = None


class ProjectPathInspectRequest(BaseModel):
    project_path: str


@app.get("/api/project/{project_id}/settings")
def get_project_settings(project_id: int):
    """Restituisce nome e percorso correnti del progetto."""
    row = _get_project_row(project_id)
    return {
        "id": row["id"],
        "name": row["name"]
        or os.path.basename(os.path.normpath(row["project_path"]))
        or row["project_path"],
        "project_path": row["project_path"],
        "user_id": row["user_id"],
        "consent_granted": bool(row["consent_granted"]),
    }


@app.post("/api/project/{project_id}/inspect-path")
def inspect_project_path(project_id: int, payload: ProjectPathInspectRequest = Body(...)):
    """Analizza un percorso scelto dall'utente prima di aggiornare il progetto.

    Riporta se la cartella esiste, se contiene già file/cartelle e il contenuto
    dei file Markdown (.md/.markdown) trovati, utile per capire il progetto esistente.
    """
    _get_project_row(project_id)
    full_path = resolve_project_path_input(payload.project_path)

    result = {
        "project_id": project_id,
        "input_path": payload.project_path.strip(),
        "resolved_path": full_path,
        "exists": os.path.exists(full_path),
        "is_dir": False,
        "is_empty": True,
        "error": None,
        "entries": [],
        "entries_truncated": False,
        "file_count": 0,
        "folder_count": 0,
        "markdown_files": [],
        "markdown_truncated": False,
    }

    if not result["exists"]:
        return result

    if not os.path.isdir(full_path):
        result["error"] = "Il percorso indicato esiste ma non è una cartella."
        return result

    result["is_dir"] = True

    try:
        raw_entries = os.listdir(full_path)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Impossibile leggere la cartella: {e}")

    entries = []
    for item in raw_entries:
        try:
            item_path = os.path.join(full_path, item)
            entries.append(
                {
                    "name": item,
                    "type": "folder" if os.path.isdir(item_path) else "file",
                }
            )
        except OSError:
            continue
    entries.sort(key=lambda entry: (0 if entry["type"] == "folder" else 1, entry["name"].lower()))
    result["entries"] = entries[:config.PROJECT_INSPECT_MAX_ENTRIES]
    result["entries_truncated"] = len(entries) > config.PROJECT_INSPECT_MAX_ENTRIES
    result["is_empty"] = len(entries) == 0

    file_count = 0
    folder_count = 0
    md_candidates = []
    try:
        for root, dirs, files in os.walk(full_path):
            dirs[:] = sorted(
                d for d in dirs if not d.startswith(".") and d not in config.PROJECT_INSPECT_SKIP_DIRS
            )
            folder_count += len(dirs)
            for fname in sorted(files, key=str.lower):
                if fname.startswith("."):
                    continue
                full = os.path.join(root, fname)
                try:
                    if not os.path.isfile(full):
                        continue
                except OSError:
                    continue
                file_count += 1
                if fname.lower().endswith((".md", ".markdown")):
                    rel = os.path.relpath(full, full_path).replace("\\", "/")
                    depth = rel.count("/")
                    is_readme = fname.lower() in ("readme.md", "readme.markdown")
                    md_candidates.append(
                        (
                            0 if depth == 0 else 1,
                            0 if is_readme else 1,
                            rel.lower(),
                            rel,
                            full,
                        )
                    )
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Errore durante l'analisi del percorso: {e}")

    result["file_count"] = file_count
    result["folder_count"] = folder_count
    result["is_empty"] = file_count == 0 and folder_count == 0 and len(entries) == 0

    md_candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    result["markdown_truncated"] = len(md_candidates) > config.PROJECT_INSPECT_MAX_MD_FILES
    markdown_files = []
    for _, _, _, rel, full in md_candidates[:config.PROJECT_INSPECT_MAX_MD_FILES]:
        try:
            with open(full, encoding="utf-8", errors="replace") as fh:
                raw_text = fh.read(config.PROJECT_INSPECT_MAX_MD_CHARS + 1)
            truncated = len(raw_text) > config.PROJECT_INSPECT_MAX_MD_CHARS
            content = raw_text[:config.PROJECT_INSPECT_MAX_MD_CHARS]
            size = os.path.getsize(full)
        except OSError:
            continue
        markdown_files.append(
            {
                "path": rel,
                "size": size,
                "content": content,
                "truncated": truncated,
            }
        )
    result["markdown_files"] = markdown_files
    return result


@app.put("/api/project/{project_id}/settings")
def update_project_settings(project_id: int, payload: ProjectUpdateRequest = Body(...)):
    """Aggiorna nome e/o percorso del progetto.

    Se il nuovo percorso non esiste viene creato; se esiste già, i file presenti
    non vengono toccati (l'anteprima è fornita da /inspect-path).
    """
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT id, name, project_path, user_id, consent_granted FROM projects WHERE id = ?",
            (project_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Progetto non trovato")

        current_name = row["name"] or os.path.basename(os.path.normpath(row["project_path"])) or row["project_path"]
        if payload.name is None:
            new_name = current_name
        else:
            new_name = payload.name.strip()
            if not new_name:
                raise HTTPException(status_code=400, detail="Il nome del progetto non può essere vuoto.")

        current_path = row["project_path"]
        new_path = current_path
        path_changed = False

        if payload.project_path is not None:
            candidate = resolve_project_path_input(payload.project_path)
            if os.path.exists(candidate) and not os.path.isdir(candidate):
                raise HTTPException(
                    status_code=400, detail="Il percorso indicato esiste ma non è una cartella."
                )
            normalized_candidate = os.path.normcase(os.path.normpath(candidate))
            others = conn.execute(
                "SELECT id, project_path FROM projects WHERE id != ?", (project_id,)
            ).fetchall()
            for other in others:
                if os.path.normcase(os.path.normpath(other["project_path"])) == normalized_candidate:
                    raise HTTPException(
                        status_code=400,
                        detail="Esiste già un progetto registrato su questa cartella.",
                    )
            path_changed = normalized_candidate != os.path.normcase(os.path.normpath(current_path))
            if path_changed and not os.path.exists(candidate):
                try:
                    os.makedirs(candidate, exist_ok=True)
                except Exception as e:
                    raise HTTPException(
                        status_code=400, detail=f"Impossibile creare la cartella progetto: {e}"
                    )
            new_path = candidate

        if path_changed or new_name != current_name:
            conn.execute(
                "UPDATE projects SET name = ?, project_path = ? WHERE id = ?",
                (new_name, new_path, project_id),
            )
            conn.commit()
    finally:
        conn.close()

    return {
        "id": project_id,
        "name": new_name,
        "project_path": new_path,
        "user_id": row["user_id"],
        "consent_granted": bool(row["consent_granted"]),
        "path_changed": path_changed,
        "status": "Project updated",
        "message": "Progetto aggiornato.",
    }


@app.post("/api/project/{project_id}/consent")
def grant_consent(project_id: int, payload: Optional[ConsentRequest] = Body(default=None)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        'SELECT id, name, project_path, user_id FROM projects WHERE id = ?',
        (project_id,)
    )
    project = cursor.fetchone()

    if project is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Progetto non trovato")

    if (
        payload is not None
        and payload.user_id is not None
        and payload.user_id.strip() != (project["user_id"] or "").strip()
    ):
        conn.close()
        raise HTTPException(status_code=403, detail="Utente non autorizzato a concedere il consenso.")

    cursor.execute(
        'UPDATE projects SET consent_granted = 1 WHERE id = ?',
        (project_id,)
    )
    conn.commit()
    conn.close()

    # La versione applicazione avanza ad ogni consenso concesso
    new_version = bump_version()

    return {
        "status": "Consent granted",
        "consent_granted": True,
        "project_id": project_id,
        "version": new_version,
    }


@app.delete("/api/project/{project_id}")
def delete_project(project_id: int, delete_files: bool = False):
    """Rimuove il progetto dall'elenco.

    Se `delete_files=true` (consenso esplicito dell'utente), elimina anche
    definitivamente la cartella del progetto e tutti i file contenuti.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, project_path FROM projects WHERE id = ?", (project_id,))
    project = cursor.fetchone()
    if project is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Progetto non trovato")

    files_deleted = False
    folder_existed = False
    project_path = project["project_path"]

    if delete_files and project_path and os.path.exists(project_path):
        folder_existed = True
        real_path = os.path.realpath(project_path)

        # Sicurezza: non eliminare radici di disco/ filesystem o la home dell'utente
        _drive, tail = os.path.splitdrive(real_path)
        normalized_real = os.path.normcase(os.path.normpath(real_path))
        home_path = os.path.normcase(os.path.normpath(os.path.realpath(os.path.expanduser("~"))))
        if tail in ("", os.sep) or normalized_real == home_path:
            conn.close()
            raise HTTPException(
                status_code=400,
                detail="Eliminazione file rifiutata: la cartella progetto corrisponde a una radice di disco o alla cartella utente.",
            )

        # Sicurezza: non eliminare una cartella che contiene l'applicazione LocalForge
        app_dir = os.path.realpath(config._BACKEND_DIR)
        try:
            if os.path.normcase(os.path.commonpath([normalized_real, os.path.normcase(app_dir)])) == normalized_real:
                conn.close()
                raise HTTPException(
                    status_code=400,
                    detail="Eliminazione file rifiutata: la cartella progetto contiene l'applicazione LocalForge.",
                )
        except ValueError:
            pass

        try:
            if os.path.isdir(real_path) and not os.path.islink(real_path):
                shutil.rmtree(real_path)
                files_deleted = True
            else:
                conn.close()
                raise HTTPException(
                    status_code=400,
                    detail="La cartella progetto non è una directory eliminabile.",
                )
        except HTTPException:
            raise
        except Exception as e:
            conn.close()
            raise HTTPException(
                status_code=500,
                detail=f"Impossibile eliminare la cartella progetto: {e}",
            )

    cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    cursor.execute("DELETE FROM file_history WHERE project_id = ?", (project_id,))
    cursor.execute("DELETE FROM pending_actions WHERE project_id = ?", (project_id,))
    conn.commit()
    conn.close()

    # Rimuove gli snapshot delle cartelle eliminate appartenenti al progetto
    snapshot_dir = os.path.join(config.SNAPSHOTS_DIR, f"project_{project_id}")
    if os.path.isdir(snapshot_dir):
        shutil.rmtree(snapshot_dir, ignore_errors=True)

    if files_deleted:
        message = "Progetto rimosso dall'elenco e cartella eliminata definitivamente dal disco."
    elif delete_files and not folder_existed:
        message = "Progetto rimosso dall'elenco. La cartella progetto non esisteva più su disco."
    else:
        message = "Progetto rimosso dall'elenco. I file su disco non sono stati eliminati."

    return {
        "status": "Project deleted",
        "id": project_id,
        "name": project["name"],
        "files_deleted": files_deleted,
        "message": message,
    }


@app.get("/api/project/{project_id}/consent_status")
def get_consent_status(project_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        'SELECT consent_granted FROM projects WHERE id = ?',
        (project_id,)
    )
    project = cursor.fetchone()
    conn.close()
    
    if project is None:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    
    return {"project_id": project_id, "consent_granted": bool(project["consent_granted"])}
