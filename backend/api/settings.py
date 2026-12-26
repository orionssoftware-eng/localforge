"""API REST: impostazioni, versione e discovery dei modelli agenti."""

from __future__ import annotations

from typing import Optional

import core.config as config
from agents.cloud import list_cloud_agents
from agents.magnitude import list_magnitude_models
from agents.ollama import list_ollama_models
from core.db import (
    _get_cloud_ai_record,
    _normalize_base_url,
    _now_iso,
    _set_app_setting,
    get_app_settings,
    get_db_connection,
    get_version,
)
from core.security import encrypt_secret
from fastapi import Body, HTTPException
from plugins.registry import list_plugin_agents
from pydantic import BaseModel

from api.app import app


@app.get("/api/agents/models")
def get_agent_models():
    """Restituisce i modelli installati per ciascun motore agente supportato."""
    ollama = list_ollama_models()
    ollama["name"] = "Ollama"
    ollama["kind"] = "local"
    magnitude = list_magnitude_models()
    magnitude["name"] = "Magnitude"
    magnitude["kind"] = "local"
    return {"agents": [ollama, magnitude, *list_cloud_agents(), *list_plugin_agents()]}


class SettingsUpdateRequest(BaseModel):
    language: Optional[str] = None
    default_local_ai: Optional[str] = None


class CloudAICreateRequest(BaseModel):
    name: str
    provider: str = "openai_compatible"
    base_url: str
    model: str
    api_key: str
    enabled: bool = True


class CloudAIUpdateRequest(BaseModel):
    name: Optional[str] = None
    provider: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None
    api_key: Optional[str] = None
    enabled: Optional[bool] = None


@app.get("/api/settings")
def get_settings_endpoint():
    """Restituisce le impostazioni applicazione e le AI cloud configurate (chiavi mascherate)."""
    return get_app_settings()


@app.put("/api/settings")
def update_settings_endpoint(payload: SettingsUpdateRequest = Body(...)):
    """Aggiorna lingua e AI locale di default."""
    if payload.language is not None:
        language = payload.language.strip().lower()
        if language not in config.SUPPORTED_LANGUAGES:
            raise HTTPException(
                status_code=400,
                detail="Lingua non supportata. Valori ammessi: 'en', 'it'.",
            )
        _set_app_setting("language", language)
    if payload.default_local_ai is not None:
        default_ai = payload.default_local_ai.strip()
        if default_ai:
            if "::" not in default_ai:
                raise HTTPException(
                    status_code=400,
                    detail="Formato AI locale non valido: usa 'engine::model'.",
                )
            engine, model_name = default_ai.split("::", 1)
            if engine not in ("ollama", "magnitude") or not model_name.strip():
                raise HTTPException(
                    status_code=400,
                    detail="L'AI predefinita deve essere un modello locale Ollama o Magnitude.",
                )
        _set_app_setting("default_local_ai", default_ai)
    return get_app_settings()


@app.post("/api/settings/cloud-ais")
def create_cloud_ai(payload: CloudAICreateRequest = Body(...)):
    """Aggiunge una configurazione di AI in cloud con API."""
    name = payload.name.strip()
    model = payload.model.strip()
    api_key = payload.api_key.strip()
    provider = (payload.provider or "openai_compatible").strip() or "openai_compatible"
    if not name or not model or not api_key:
        raise HTTPException(
            status_code=400, detail="Nome, modello e chiave API sono obbligatori."
        )
    base_url = _normalize_base_url(payload.base_url)
    now = _now_iso()
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO cloud_ais (name, provider, base_url, model, api_key, enabled, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (name, provider, base_url, model, encrypt_secret(api_key), 1 if payload.enabled else 0, now, now),
        )
        cloud_id = cursor.lastrowid
        conn.commit()
    finally:
        conn.close()
    return {
        "status": "Cloud AI created",
        "cloud_ai": _get_cloud_ai_record(cloud_id, include_secret=False),
        "settings": get_app_settings(),
    }


@app.put("/api/settings/cloud-ais/{cloud_id}")
def update_cloud_ai(cloud_id: int, payload: CloudAIUpdateRequest = Body(...)):
    """Modifica una configurazione di AI cloud; se la chiave è vuota mantiene quella salvata."""
    existing = _get_cloud_ai_record(cloud_id, include_secret=True)
    name = existing["name"] if payload.name is None else payload.name.strip()
    model = existing["model"] if payload.model is None else payload.model.strip()
    provider = (
        existing["provider"]
        if payload.provider is None
        else ((payload.provider or "").strip() or "openai_compatible")
    )
    base_url = (
        existing["base_url"]
        if payload.base_url is None
        else _normalize_base_url(payload.base_url)
    )
    api_key = existing["api_key"]
    if payload.api_key is not None and payload.api_key.strip():
        api_key = payload.api_key.strip()
    enabled = existing["enabled"] if payload.enabled is None else bool(payload.enabled)
    if not name or not model or not api_key:
        raise HTTPException(
            status_code=400, detail="Nome, modello e chiave API sono obbligatori."
        )
    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE cloud_ais SET name = ?, provider = ?, base_url = ?, model = ?, "
            "api_key = ?, enabled = ?, updated_at = ? WHERE id = ?",
            (name, provider, base_url, model, encrypt_secret(api_key), 1 if enabled else 0, _now_iso(), cloud_id),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "status": "Cloud AI updated",
        "cloud_ai": _get_cloud_ai_record(cloud_id, include_secret=False),
        "settings": get_app_settings(),
    }


@app.delete("/api/settings/cloud-ais/{cloud_id}")
def delete_cloud_ai(cloud_id: int):
    """Rimuove una configurazione di AI cloud."""
    _get_cloud_ai_record(cloud_id, include_secret=False)
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM cloud_ais WHERE id = ?", (cloud_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "Cloud AI deleted", "id": cloud_id, "settings": get_app_settings()}


@app.get("/api/version")
def get_app_version():
    """Restituisce la versione applicazione letta dal DB."""
    return {"version": get_version()}
