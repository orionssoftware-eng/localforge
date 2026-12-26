"""LocalForge backend — composition root.

I moduli applicativi risiedono in:
- core/            Backend Core Module (config, DB, sicurezza)
- filesystem/      Filesystem Module (percorsi, CRUD, cronologia/snapshot)
- agents/          Agent Integration Module (tool, Ollama, Magnitude, Cloud)
- input_history/   Input & History Module (allegati, clipboard, pending actions)
- api/            _ENDPOINT REST (app + router)

Le importazioni qui sotto registrano le route sull'istanza `app` e mantengono
la compatibilità degli import da `main` per script e test esistenti.
"""

import os
import sys

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

import api.benchmark
import api.browse
import api.chat
import api.files
import api.plugins
import api.projects
import api.sandbox
import api.settings
import input_history.attachments
import input_history.clipboard
import input_history.pending_actions
from agents.dispatcher import call_local_agent
from agents.tools import execute_project_tool
from api.app import app
from core import config
from core.db import (
    _get_cloud_ai_record,
    _increment_version,
    _mask_api_key,
    _now_iso,
    _set_app_setting,
    bump_version,
    get_app_settings,
    get_db_connection,
    get_version,
    record_file_history,
    setup_database,
)
from filesystem.history import _create_folder_snapshot, _history_can_restore
from filesystem.paths import (
    check_consent_and_project,
    resolve_project_file,
    resolve_project_folder,
    resolve_project_path_input,
)

# Compatibilità con i riferimenti storici a `main.*`
_BACKEND_DIR = config._BACKEND_DIR
DB_PATH = config.DB_PATH
BASE_PROJECTS_DIR = config.BASE_PROJECTS_DIR
SNAPSHOTS_DIR = config.SNAPSHOTS_DIR
BROWSE_ROOT = config.BROWSE_ROOT
MAX_UPLOAD_BYTES = config.MAX_UPLOAD_BYTES
MAX_HISTORY_PER_PROJECT = config.MAX_HISTORY_PER_PROJECT
SUPPORTED_LANGUAGES = config.SUPPORTED_LANGUAGES
MAGNITUDE_INFERENCE_URL = config.MAGNITUDE_INFERENCE_URL
OLLAMA_CHAT_URL = config.OLLAMA_CHAT_URL
AGENT_MAX_ITERATIONS = config.AGENT_MAX_ITERATIONS
get_allowed_origins = config.get_allowed_origins

# Esegui la setup all'avvio (come nella versione precedente)
setup_database()
