"""Configurazione e costanti condivise del backend LocalForge."""

import os

from core.security import get_allowed_origins

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Percorsi relativi alla cartella del backend
DB_PATH = os.path.join(_BACKEND_DIR, "project_metadata.db")
BASE_PROJECTS_DIR = os.path.join(_BACKEND_DIR, "projects")
SNAPSHOTS_DIR = os.path.join(_BACKEND_DIR, "snapshots")
# Radice del browser cartelle web (default: cartella progetti del backend)
BROWSE_ROOT = os.path.abspath(os.environ.get("LOCALFORGE_BROWSE_ROOT") or BASE_PROJECTS_DIR)

# Limiti di sicurezza configurabili via ambiente
MAX_UPLOAD_BYTES = int(os.environ.get("LOCALFORGE_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
MAX_HISTORY_PER_PROJECT = int(os.environ.get("LOCALFORGE_MAX_HISTORY_PER_PROJECT", "500"))

SUPPORTED_LANGUAGES = ("en", "it")

# Motoragent locali
MAGNITUDE_INFERENCE_URL = "http://127.0.0.1:10100/inference/v1/chat/completions"
OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
AGENT_MAX_ITERATIONS = 8

# Ispezione percorsi progetto
PROJECT_INSPECT_SKIP_DIRS = {
    "node_modules",
    "__pycache__",
    "venv",
    ".venv",
    "dist",
    "build",
    ".next",
    ".cache",
    ".git",
}
PROJECT_INSPECT_MAX_ENTRIES = 50
PROJECT_INSPECT_MAX_MD_FILES = 10
PROJECT_INSPECT_MAX_MD_CHARS = 6000

# Sandbox CLI (P5): limiti e allowlist dei comandi compilabili/eseguibili
SANDBOX_DEFAULT_TIMEOUT_SEC = 30
SANDBOX_MAX_TIMEOUT_SEC = 120
SANDBOX_MAX_OUTPUT_BYTES = 64 * 1024
SANDBOX_MAX_CONCURRENT_RUNS = 2
SANDBOX_BUILD_DIR_NAME = ".localforge_build"
SANDBOX_NETWORK_POLICY = os.environ.get("LOCALFORGE_SANDBOX_NETWORK_POLICY", "restricted").strip().lower()
SANDBOX_ALLOWED_COMMANDS = frozenset(
    {
        "python", "py", "pytest",
        "kotlinc", "kotlin", "java", "javac", "gradle", "gradlew", "gradlew.bat", "mvn",
        "node", "npm", "tsc",
        "gcc", "g++", "clang", "clang++", "make", "cmake",
        "go", "rustc", "cargo", "dotnet",
    }
)

# Plugin system (P6): manifest dichiarativi, nessun caricamento di codice arbitrario
PLUGIN_KINDS = ("openai_compatible", "ollama_compatible")
PLUGIN_CAPABILITIES = ("tools", "stream")
PLUGIN_DEFAULT_TIMEOUT_SEC = 60
PLUGIN_MAX_TIMEOUT_SEC = 180
PLUGIN_MAX_RESPONSE_BYTES = 1024 * 1024

__all__ = [
    "AGENT_MAX_ITERATIONS",
    "BASE_PROJECTS_DIR",
    "BROWSE_ROOT",
    "DB_PATH",
    "MAGNITUDE_INFERENCE_URL",
    "MAX_HISTORY_PER_PROJECT",
    "MAX_UPLOAD_BYTES",
    "OLLAMA_CHAT_URL",
    "PLUGIN_CAPABILITIES",
    "PLUGIN_DEFAULT_TIMEOUT_SEC",
    "PLUGIN_KINDS",
    "PLUGIN_MAX_RESPONSE_BYTES",
    "PLUGIN_MAX_TIMEOUT_SEC",
    "PROJECT_INSPECT_MAX_ENTRIES",
    "PROJECT_INSPECT_MAX_MD_CHARS",
    "PROJECT_INSPECT_MAX_MD_FILES",
    "PROJECT_INSPECT_SKIP_DIRS",
    "SANDBOX_ALLOWED_COMMANDS",
    "SANDBOX_BUILD_DIR_NAME",
    "SANDBOX_DEFAULT_TIMEOUT_SEC",
    "SANDBOX_MAX_CONCURRENT_RUNS",
    "SANDBOX_MAX_OUTPUT_BYTES",
    "SANDBOX_MAX_TIMEOUT_SEC",
    "SANDBOX_NETWORK_POLICY",
    "SNAPSHOTS_DIR",
    "SUPPORTED_LANGUAGES",
    "_BACKEND_DIR",
    "get_allowed_origins",
]
