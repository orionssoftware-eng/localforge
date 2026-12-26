"""API REST: browser di cartelle lato server per la selezione via web."""

from __future__ import annotations

from fastapi import Body
from filesystem.browse import create_browse_folder, list_browse_folders
from pydantic import BaseModel

from api.app import app


class BrowseCreateRequest(BaseModel):
    path: str = ""
    name: str


@app.get("/api/browse-folders")
def browse_folders(path: str = ""):
    """Elenca le cartelle sotto BROWSE_ROOT (percorso relativo o assoluto interno)."""
    return list_browse_folders(path)


@app.post("/api/browse-folders/create")
def browse_folders_create(payload: BrowseCreateRequest = Body(...)):
    """Crea una nuova cartella all'interno della radice consentita."""
    return create_browse_folder(payload.path, payload.name)
