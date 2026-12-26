"""Fixture pytest condivise per isolare DB, cartelle e client ASGI."""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from types import SimpleNamespace

import pytest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(TESTS_DIR)
for path in (BACKEND_DIR, TESTS_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

import core.config as config
import main
from helpers import asgi_request, json_request


@pytest.fixture
def backend_env():
    """Isola DB, snapshot e cartella progetti in una directory temporanea."""
    with tempfile.TemporaryDirectory() as tmp:
        old = (config.DB_PATH, config.SNAPSHOTS_DIR, config.BASE_PROJECTS_DIR)
        config.DB_PATH = os.path.join(tmp, "test.db")
        config.SNAPSHOTS_DIR = os.path.join(tmp, "snapshots")
        config.BASE_PROJECTS_DIR = os.path.join(tmp, "projects")
        os.makedirs(config.BASE_PROJECTS_DIR, exist_ok=True)
        main.setup_database()
        yield SimpleNamespace(
            tmp=tmp,
            db_path=config.DB_PATH,
            project_root=config.BASE_PROJECTS_DIR,
        )
        config.DB_PATH, config.SNAPSHOTS_DIR, config.BASE_PROJECTS_DIR = old


@pytest.fixture
def project_with_consent(backend_env):
    """Crea un progetto con consenso concesso e un file di prova; restituisce (id, path)."""
    project_dir = os.path.join(backend_env.project_root, "demo")
    os.makedirs(project_dir, exist_ok=True)
    with open(os.path.join(project_dir, "note.md"), "w", encoding="utf-8") as f:
        f.write("Contenuto riservato di prova")
    conn = sqlite3.connect(backend_env.db_path)
    cursor = conn.execute(
        "INSERT INTO projects (name, project_path, user_id, consent_granted) VALUES (?, ?, ?, 1)",
        ("Demo", project_dir, "owner"),
    )
    project_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return project_id, project_dir


@pytest.fixture
def asgi_client():
    """Wrapper leggero sulle helper ASGI del progetto."""
    return SimpleNamespace(request=asgi_request, json=json_request)
