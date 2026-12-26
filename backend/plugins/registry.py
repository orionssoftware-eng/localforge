"""Registro persistente dei plugin dichiarativi (P6)."""

from __future__ import annotations

import json

from core.db import _mask_api_key, _now_iso, get_db_connection
from core.security import decrypt_secret, encrypt_secret
from fastapi import HTTPException

from plugins.manifest import PluginManifest


def _row_to_dict(row, include_secret: bool = False) -> dict:
    try:
        capabilities = json.loads(row["capabilities_json"]) if row["capabilities_json"] else {}
    except ValueError:
        capabilities = {}
    api_key = ""
    if include_secret:
        api_key = decrypt_secret(row["api_key"] or "")
    return {
        "plugin_id": row["plugin_id"],
        "name": row["name"],
        "version": row["version"],
        "description": row["description"] or "",
        "kind": row["kind"],
        "base_url": row["base_url"],
        "model": row["model"],
        "capabilities": capabilities,
        "timeout": row["timeout"],
        "enabled": bool(row["enabled"]),
        "has_api_key": bool(row["api_key"]),
        "api_key_masked": _mask_api_key(decrypt_secret(row["api_key"] or "")) if row["api_key"] else "",
        "api_key": api_key,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _public(record: dict) -> dict:
    return {key: value for key, value in record.items() if key != "api_key"}


def list_plugins(include_secret: bool = False) -> list[dict]:
    conn = get_db_connection()
    try:
        rows = conn.execute("SELECT * FROM plugins ORDER BY id ASC").fetchall()
    finally:
        conn.close()
    return [
        _row_to_dict(row, include_secret=include_secret) if include_secret else _public(_row_to_dict(row))
        for row in rows
    ]


def get_plugin(plugin_id: str, include_secret: bool = False) -> dict:
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM plugins WHERE plugin_id = ?", (plugin_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Plugin non trovato: '{plugin_id}'.")
    record = _row_to_dict(row, include_secret=include_secret)
    return record if include_secret else _public(record)


def register_plugin(manifest: PluginManifest) -> dict:
    record = manifest.to_record()
    now = _now_iso()
    conn = get_db_connection()
    try:
        try:
            conn.execute(
                "INSERT INTO plugins "
                "(plugin_id, name, version, description, kind, base_url, model, api_key, "
                "capabilities_json, timeout, enabled, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record["plugin_id"], record["name"], record["version"], record["description"],
                    record["kind"], record["base_url"], record["model"], record["api_key"],
                    record["capabilities_json"], record["timeout"], record["enabled"], now, now,
                ),
            )
        except Exception as exc:
            if "UNIQUE" in str(exc).upper():
                raise HTTPException(
                    status_code=409, detail=f"Plugin '{record['plugin_id']}' già registrato."
                ) from exc
            raise
        conn.commit()
    finally:
        conn.close()
    return get_plugin(record["plugin_id"])


def update_plugin(plugin_id: str, manifest: PluginManifest) -> dict:
    existing = get_plugin(plugin_id, include_secret=True)
    record = manifest.to_record()
    # Se la chiave non è fornita o è vuota, mantiene quella già salvata (cifrata).
    stored_key = existing["api_key"]
    if not manifest.api_key or not manifest.api_key.strip():
        record["api_key"] = encrypt_secret(stored_key)
    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE plugins SET name = ?, version = ?, description = ?, kind = ?, base_url = ?, "
            "model = ?, api_key = ?, capabilities_json = ?, timeout = ?, enabled = ?, updated_at = ? "
            "WHERE plugin_id = ?",
            (
                record["name"], record["version"], record["description"], record["kind"],
                record["base_url"], record["model"], record["api_key"], record["capabilities_json"],
                record["timeout"], record["enabled"], _now_iso(), plugin_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return get_plugin(plugin_id)


def set_plugin_enabled(plugin_id: str, enabled: bool) -> dict:
    get_plugin(plugin_id)
    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE plugins SET enabled = ?, updated_at = ? WHERE plugin_id = ?",
            (1 if enabled else 0, _now_iso(), plugin_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_plugin(plugin_id)


def delete_plugin(plugin_id: str) -> dict:
    get_plugin(plugin_id)
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM plugins WHERE plugin_id = ?", (plugin_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "Plugin deleted", "plugin_id": plugin_id}


def list_plugin_agents() -> list[dict]:
    """Espone i plugin attivi nel formato usato da `/api/agents/models`."""
    return [
        {
            "engine": f"plugin:{item['plugin_id']}",
            "name": f"{item['name']} (plugin v{item['version']})",
            "kind": "plugin",
            "available": True,
            "models": [{"id": item["model"], "label": f"{item['name']}: {item['model']}"}],
            "error": None,
        }
        for item in list_plugins()
        if item["enabled"]
    ]
