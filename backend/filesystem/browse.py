"""Filesystem Module: navigazione web delle cartelle confinata a BROWSE_ROOT."""

import os

import core.config as config
from fastapi import HTTPException

from filesystem.paths import _validate_entry_name


def _to_rel(path: str) -> str:
    rel = os.path.relpath(path, os.path.realpath(config.BROWSE_ROOT))
    return "" if rel == "." else rel.replace("\\", "/")


def _normalize_browse_path(raw: str) -> str:
    """Accetta un percorso relativo alla radice o assoluto purché dentro BROWSE_ROOT."""
    text = (raw or "").strip()
    root = os.path.realpath(config.BROWSE_ROOT)
    if not text:
        return ""
    if os.path.isabs(text) or text.startswith(("/", "\\")):
        candidate = os.path.realpath(text)
        try:
            common = os.path.commonpath([root, candidate])
        except ValueError:
            raise HTTPException(status_code=400, detail="Percorso fuori dalla cartella consentita.")
        if os.path.normcase(common) != os.path.normcase(root):
            raise HTTPException(status_code=400, detail="Percorso fuori dalla cartella consentita.")
        return _to_rel(candidate)
    rel = text.replace("\\", "/").strip("/")
    parts = [part for part in rel.split("/") if part]
    if any(part in (".", "..") or ":" in part for part in parts):
        raise HTTPException(status_code=400, detail="Percorso non consentito.")
    return "/".join(parts)


def _resolve_browse_dir(raw_path: str) -> tuple:
    rel = _normalize_browse_path(raw_path)
    root = os.path.realpath(config.BROWSE_ROOT)
    candidate = os.path.realpath(os.path.join(root, rel)) if rel else root
    try:
        common = os.path.commonpath([root, candidate])
    except ValueError:
        raise HTTPException(status_code=400, detail="Percorso non consentito.")
    if os.path.normcase(common) != os.path.normcase(root):
        raise HTTPException(status_code=400, detail="Percorso non consentito.")
    if not os.path.isdir(candidate):
        raise HTTPException(status_code=404, detail="Cartella non trovata.")
    return rel, candidate


def list_browse_folders(raw_path: str = "") -> dict:
    """Elenca le sottocartelle navigabili dentro BROWSE_ROOT."""
    root = os.path.realpath(config.BROWSE_ROOT)
    if not os.path.isdir(root):
        try:
            os.makedirs(root, exist_ok=True)
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"Cartella radice non disponibile: {exc}")

    rel, current_abs = _resolve_browse_dir(raw_path)
    folders = []
    try:
        with os.scandir(current_abs) as iterator:
            items = list(iterator)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Impossibile leggere la cartella: {exc}")

    for item in items:
        if item.name.startswith("."):
            continue
        try:
            if item.is_dir(follow_symlinks=False):
                folders.append({"name": item.name, "path": _to_rel(item.path)})
        except OSError:
            continue
    folders.sort(key=lambda entry: entry["name"].lower())

    return {
        "root": config.BROWSE_ROOT,
        "current": rel,
        "current_absolute": current_abs,
        "parent": _to_rel(os.path.dirname(current_abs)) if rel else None,
        "folders": folders,
    }


def create_browse_folder(raw_path: str, name: str) -> dict:
    """Crea una sottocartella dentro BROWSE_ROOT e restituisce il nuovo stato di navigazione."""
    clean_name = _validate_entry_name(name)
    _rel, parent_abs = _resolve_browse_dir(raw_path)
    target = os.path.join(parent_abs, clean_name)
    if os.path.exists(target):
        raise HTTPException(status_code=400, detail=f"Esiste già una cartella o un file chiamato '{clean_name}'.")
    try:
        os.makedirs(target, exist_ok=False)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Impossibile creare la cartella: {exc}")
    result = list_browse_folders(_rel)
    result["created"] = _to_rel(target)
    return result
