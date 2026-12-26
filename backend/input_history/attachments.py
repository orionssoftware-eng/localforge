"""Input & History Module: upload di allegati testuali nel progetto."""

from __future__ import annotations

import os

import core.config as config
from api.app import app
from core.db import record_file_history
from fastapi import File, HTTPException, UploadFile
from filesystem.paths import _read_text_best_effort, check_consent_and_project, resolve_project_file


@app.post("/api/input/attach/{project_id}")
async def process_attachment(project_id: int, file: UploadFile = File(...)):
    """Gestisce l'upload di allegati intelligenti nel progetto."""
    project_path = check_consent_and_project(project_id)
    
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    if not filename:
        raise HTTPException(status_code=400, detail="Nome file allegato non valido.")
    full_path = resolve_project_file(project_path, filename)

    declared_size = file.headers.get("content-length") if file.headers else None
    if declared_size and declared_size.isdigit() and int(declared_size) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Allegato troppo grande (max {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB).",
        )

    chunks = []
    total_bytes = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > config.MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Allegato troppo grande (max {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB).",
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    if b"\x00" in content[:4096]:
        raise HTTPException(status_code=400, detail="Sono ammessi solo allegati di testo.")

    existed_before = os.path.isfile(full_path)
    previous_content = _read_text_best_effort(full_path) if existed_before else None

    try:
        # Salvataggio sicuro del file
        with open(full_path, 'wb') as buffer:
            buffer.write(content)

        record_file_history(
            project_id,
            "modified" if existed_before else "created",
            filename,
            source="upload",
            detail=f"Allegato caricato ({len(content)} byte).",
            before_content=previous_content if existed_before else None,
        )
        return {"status": "Success", "message": f"Allegato {filename} salvato con successo nel progetto."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore durante l'upload o il salvataggio: {e}")
