"""API REST: registro e gestione dei plugin agenti di terze parti (P6)."""

from __future__ import annotations

from fastapi import Body, HTTPException
from plugins.manifest import PluginManifest
from plugins.registry import (
    delete_plugin,
    get_plugin,
    list_plugins,
    register_plugin,
    set_plugin_enabled,
    update_plugin,
)
from plugins.runner import probe_plugin
from pydantic import ValidationError

from api.app import app


def _parse_manifest(payload: dict) -> PluginManifest:
    try:
        return PluginManifest.model_validate(payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        location = ".".join(str(part) for part in first.get("loc", ()))
        raise HTTPException(status_code=400, detail=f"Manifest non valido ({location}): {first['msg']}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/plugins")
def get_plugins():
    """Elenca i plugin registrati (chiavi API mascherate)."""
    return {"plugins": list_plugins()}


@app.post("/api/plugins")
def create_plugin(payload: dict = Body(...)):
    """Registra un plugin dichiarativo validando il manifest e cifrando l'eventuale chiave."""
    return {"status": "Plugin registered", "plugin": register_plugin(_parse_manifest(payload))}


@app.put("/api/plugins/{plugin_id}")
def edit_plugin(plugin_id: str, payload: dict = Body(...)):
    """Aggiorna un plugin registrato; una chiave vuota mantiene quella esistente."""
    get_plugin(plugin_id)
    return {"status": "Plugin updated", "plugin": update_plugin(plugin_id, _parse_manifest(payload))}


@app.post("/api/plugins/{plugin_id}/toggle")
def toggle_plugin(plugin_id: str, enabled: bool = Body(...)):
    """Attiva o disattiva un plugin senza eliminarne la configurazione."""
    return {"status": "Plugin updated", "plugin": set_plugin_enabled(plugin_id, enabled)}


@app.delete("/api/plugins/{plugin_id}")
def remove_plugin(plugin_id: str):
    """Rimuove un plugin registrato."""
    return delete_plugin(plugin_id)


@app.get("/api/plugins/{plugin_id}/health")
def plugin_health(plugin_id: str):
    """Verifica la raggiungibilità dell'endpoint del plugin (ping minimale)."""
    return probe_plugin(plugin_id)
