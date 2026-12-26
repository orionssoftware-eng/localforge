"""Backend Core Module: SQLite, stato applicazione, impostazioni e cronologia."""

import os
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException

import core.config as config
from core.security import decrypt_secret

DB_PATH = config.DB_PATH  # alias per compatibilità; le funzioni usano config.DB_PATH
SUPPORTED_LANGUAGES = config.SUPPORTED_LANGUAGES



def get_db_connection():
    db_dir = os.path.dirname(config.DB_PATH)
    if not os.path.exists(db_dir):
        os.makedirs(db_dir)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def setup_database():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY,
            project_path TEXT NOT NULL,
            user_id TEXT NOT NULL,
            consent_granted BOOLEAN DEFAULT 0
        )
    ''')

    # Migrazione: aggiunge la colonna 'name' ai DB esistenti
    columns = [row[1] for row in cursor.execute("PRAGMA table_info(projects)").fetchall()]
    if "name" not in columns:
        cursor.execute("ALTER TABLE projects ADD COLUMN name TEXT")
    cursor.execute("SELECT id, project_path FROM projects WHERE name IS NULL OR name = ''")
    for row in cursor.fetchall():
        derived_name = os.path.basename(os.path.normpath(row["project_path"])) or row["project_path"]
        cursor.execute("UPDATE projects SET name = ? WHERE id = ?", (derived_name, row["id"]))

    # Stato applicazione: versione mostrata nella prima pagina
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS app_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            version TEXT NOT NULL
        )
    ''')
    cursor.execute("INSERT OR IGNORE INTO app_state (id, version) VALUES (1, '1.0.0')")

    # Cronologia delle modifiche ai file/cartelle del progetto
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS file_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            path TEXT NOT NULL,
            new_path TEXT,
            source TEXT NOT NULL DEFAULT 'app',
            detail TEXT,
            before_content TEXT,
            snapshot_ref TEXT,
            created_at TEXT NOT NULL
        )
    ''')
    history_cols = [row[1] for row in cursor.execute("PRAGMA table_info(file_history)").fetchall()]
    if "before_content" not in history_cols:
        cursor.execute("ALTER TABLE file_history ADD COLUMN before_content TEXT")
    if "snapshot_ref" not in history_cols:
        cursor.execute("ALTER TABLE file_history ADD COLUMN snapshot_ref TEXT")
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_file_history_project ON file_history (project_id, id DESC)"
    )

    # Azioni dell'agente in attesa di approvazione esplicita dell'utente
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS pending_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            batch_id TEXT,
            tool TEXT NOT NULL,
            filename TEXT,
            arguments TEXT NOT NULL,
            diff TEXT,
            summary TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            resolved_at TEXT,
            result_message TEXT
        )
    ''')
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_pending_actions_project ON pending_actions (project_id, status, id)"
    )

    # Impostazioni applicazione (lingua, AI locale di default)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    ''')
    cursor.execute(
        "INSERT OR IGNORE INTO app_settings (key, value) VALUES ('language', 'en')"
    )
    cursor.execute(
        "INSERT OR IGNORE INTO app_settings (key, value) VALUES ('default_local_ai', '')"
    )

    # AI in cloud configurabili con endpoint e chiave API
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS cloud_ais (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            provider TEXT NOT NULL DEFAULT 'openai_compatible',
            base_url TEXT NOT NULL,
            model TEXT NOT NULL,
            api_key TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    # Storico dei benchmark di performance dei modelli (metriche + snapshot hardware)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS benchmark_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            engine TEXT NOT NULL,
            model TEXT NOT NULL,
            status TEXT NOT NULL,
            prompt TEXT,
            metrics_json TEXT,
            hardware_json TEXT,
            error TEXT,
            created_at TEXT NOT NULL
        )
    ''')
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_benchmark_runs_created ON benchmark_runs (id DESC)"
    )

    # Registro di audit delle esecuzioni nella sandbox CLI (P5)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sandbox_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            language TEXT,
            action TEXT NOT NULL,
            command_json TEXT NOT NULL,
            status TEXT NOT NULL,
            exit_code INTEGER,
            stdout TEXT,
            stderr TEXT,
            truncated INTEGER NOT NULL DEFAULT 0,
            duration_ms REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    ''')
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_sandbox_runs_project ON sandbox_runs (project_id, id DESC)"
    )

    # Plugin dichiarativi di terze parti (P6): nessun codice eseguibile caricato
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS plugins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plugin_id TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            version TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL,
            base_url TEXT NOT NULL,
            model TEXT NOT NULL,
            api_key TEXT NOT NULL DEFAULT '',
            capabilities_json TEXT NOT NULL DEFAULT '{}',
            timeout INTEGER NOT NULL DEFAULT 60,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    conn.commit()
    conn.close()


def _increment_version(version: str) -> str:
    """Incrementa la parte patch di una versione semver (es. 1.0.0 -> 1.0.1)."""
    parts = (version or "1.0.0").split(".")
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return f"{version}.1"
    while len(numbers) < 3:
        numbers.append(0)
    numbers[2] += 1
    return ".".join(str(n) for n in numbers[:3])


def get_version() -> str:
    conn = get_db_connection()
    row = conn.execute("SELECT version FROM app_state WHERE id = 1").fetchone()
    conn.close()
    return row["version"] if row is not None else "1.0.0"


def bump_version() -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    row = cursor.execute("SELECT version FROM app_state WHERE id = 1").fetchone()
    current = row["version"] if row is not None else "1.0.0"
    new_version = _increment_version(current)
    cursor.execute(
        "INSERT OR REPLACE INTO app_state (id, version) VALUES (1, ?)",
        (new_version,)
    )
    conn.commit()
    conn.close()
    return new_version


def _mask_api_key(api_key: str) -> str:
    key = api_key or ""
    if not key:
        return ""
    if len(key) <= 4:
        return "••••"
    if len(key) <= 8:
        return f"{key[:2]}••••{key[-2:]}"
    return f"{key[:4]}••••{key[-4:]}"


def _cloud_row_to_dict(row, include_secret: bool = False) -> dict:
    secret = decrypt_secret(row["api_key"])
    data = {
        "id": row["id"],
        "name": row["name"],
        "provider": row["provider"] or "openai_compatible",
        "base_url": row["base_url"],
        "model": row["model"],
        "enabled": bool(row["enabled"]),
        "has_api_key": bool(secret),
        "api_key_masked": _mask_api_key(secret),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_secret:
        data["api_key"] = secret
    return data


def get_app_settings() -> dict:
    conn = get_db_connection()
    try:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        values = {row["key"]: row["value"] for row in rows}
        cloud_rows = conn.execute(
            "SELECT id, name, provider, base_url, model, api_key, enabled, created_at, updated_at "
            "FROM cloud_ais ORDER BY id ASC"
        ).fetchall()
    finally:
        conn.close()
    language = values.get("language") or "en"
    if language not in SUPPORTED_LANGUAGES:
        language = "en"
    return {
        "language": language,
        "default_local_ai": values.get("default_local_ai") or "",
        "cloud_ais": [_cloud_row_to_dict(row) for row in cloud_rows],
    }


def _set_app_setting(key: str, value: str) -> None:
    conn = get_db_connection()
    try:
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        conn.commit()
    finally:
        conn.close()


def _normalize_base_url(value: str) -> str:
    url = (value or "").strip().rstrip("/")
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(
            status_code=400,
            detail="L'endpoint API deve iniziare con http:// o https://.",
        )
    return url


def _get_cloud_ai_record(cloud_id: int, include_secret: bool = True):
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT id, name, provider, base_url, model, api_key, enabled, created_at, updated_at "
            "FROM cloud_ais WHERE id = ?",
            (cloud_id,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="AI cloud non trovata.")
    return _cloud_row_to_dict(row, include_secret=include_secret)


def record_file_history(
    project_id: int,
    action: str,
    path: str = "",
    new_path: Optional[str] = None,
    source: str = "app",
    detail: str = "",
    before_content: Optional[str] = None,
    snapshot_ref: Optional[str] = None,
) -> None:
    """Registra un evento di modifica file/cartella con orario UTC (ISO 8601)."""
    if not project_id:
        return
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO file_history "
            "(project_id, action, path, new_path, source, detail, before_content, snapshot_ref, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                project_id,
                action,
                path or "",
                new_path,
                source or "app",
                detail or "",
                before_content,
                snapshot_ref,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        # Retention: limita la crescita del DB e rimuove gli snapshot orfani.
        total = cursor.execute(
            "SELECT COUNT(*) FROM file_history WHERE project_id = ?", (project_id,)
        ).fetchone()[0]
        orphan_snapshots = []
        if total > config.MAX_HISTORY_PER_PROJECT:
            stale = cursor.execute(
                "SELECT id, snapshot_ref FROM file_history WHERE project_id = ? "
                "ORDER BY id DESC LIMIT -1 OFFSET ?",
                (project_id, config.MAX_HISTORY_PER_PROJECT),
            ).fetchall()
            orphan_snapshots = [row["snapshot_ref"] for row in stale if row["snapshot_ref"]]
            cursor.executemany(
                "DELETE FROM file_history WHERE id = ?", [(row["id"],) for row in stale]
            )
        conn.commit()
        for snap_ref in orphan_snapshots:
            try:
                snap_path = os.path.realpath(snap_ref)
                snap_root = os.path.realpath(config.SNAPSHOTS_DIR)
                if os.path.commonpath([snap_root, snap_path]) == snap_root and os.path.isfile(snap_path):
                    os.remove(snap_path)
            except (OSError, ValueError):
                pass
    except Exception as e:
        print(f"Avviso: impossibile registrare la cronologia modifiche: {e}")
    finally:
        if conn is not None:
            conn.close()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
