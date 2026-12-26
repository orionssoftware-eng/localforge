"""Policy di sicurezza e profili dei toolchain per la sandbox CLI (P5).

Nessun argomento passa mai attraverso una shell: sono sempre liste `argv`
convalidate contro un'allowlist ristretta e confinate alla cartella progetto.
"""

from __future__ import annotations

import os
import re
import shutil
import sys

import core.config as config

ACTIONS = ("compile", "run", "test")

_SHELL_META_RE = re.compile(r"[;&|`$<>\r\n\x00]")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_DANGEROUS_PY_MODULES = frozenset({"py_compile", "compileall", "unittest", "pytest"})
_NPM_ALLOWED_SUBCOMMANDS = frozenset({"test", "run", "start", "build"})

LANGUAGE_PROFILES = {
    "python": {
        "label": "Python",
        "extensions": [".py"],
        "binaries": ["python"],
        "commands": {
            "compile": ["{python}", "-m", "py_compile", "{file}"],
            "run": ["{python}", "{file}"],
            "test": ["{python}", "-m", "unittest", "discover", "-s", "."],
        },
        "requires_file": {"compile": True, "run": True, "test": False},
        "build_files": ["pyproject.toml", "requirements.txt", "setup.py", "pytest.ini"],
    },
    "kotlin": {
        "label": "Kotlin",
        "extensions": [".kt", ".kts"],
        "binaries": ["kotlinc", "kotlin", "java", "gradlew"],
        "commands": {
            "compile": ["kotlinc", "{file}", "-include-runtime", "-d", "{build}/app.jar"],
            "run": ["java", "-jar", "{build}/app.jar"],
            "test": ["{gradlew}", "test"],
        },
        "requires_file": {"compile": True, "run": False, "test": False},
        "build_files": ["build.gradle", "build.gradle.kts", "settings.gradle.kts", "gradlew", "gradlew.bat", "pom.xml"],
    },
    "java": {
        "label": "Java",
        "extensions": [".java"],
        "binaries": ["javac", "java", "gradlew", "mvn"],
        "commands": {
            "compile": ["javac", "-d", "{build}/classes", "{file}"],
            "run": ["{gradlew}", "run"],
            "test": ["{gradlew}", "test"],
        },
        "requires_file": {"compile": True, "run": False, "test": False},
        "build_files": ["pom.xml", "build.gradle", "gradlew", "gradlew.bat"],
    },
    "javascript": {
        "label": "JavaScript",
        "extensions": [".js", ".mjs", ".cjs"],
        "binaries": ["node", "npm"],
        "commands": {
            "compile": ["node", "--check", "{file}"],
            "run": ["node", "{file}"],
            "test": ["npm", "test"],
        },
        "requires_file": {"compile": True, "run": True, "test": False},
        "build_files": ["package.json"],
    },
    "typescript": {
        "label": "TypeScript",
        "extensions": [".ts", ".tsx"],
        "binaries": ["tsc", "node"],
        "commands": {
            "compile": ["tsc", "--noEmit", "{file}"],
            "run": ["node", "{file}"],
            "test": ["npm", "test"],
        },
        "requires_file": {"compile": True, "run": True, "test": False},
        "build_files": ["tsconfig.json", "package.json"],
    },
    "cpp": {
        "label": "C/C++",
        "extensions": [".cpp", ".cc", ".cxx", ".c"],
        "binaries": ["g++", "gcc"],
        "commands": {
            "compile": ["g++", "{file}", "-o", "{build}/app.exe"],
            "run": ["{build}/app.exe"],
            "test": ["make", "test"],
        },
        "requires_file": {"compile": True, "run": False, "test": False},
        "build_files": ["Makefile", "CMakeLists.txt"],
    },
    "go": {
        "label": "Go",
        "extensions": [".go"],
        "binaries": ["go"],
        "commands": {
            "compile": ["go", "build", "-o", "{build}/app", "{file}"],
            "run": ["go", "run", "{file}"],
            "test": ["go", "test", "./..."],
        },
        "requires_file": {"compile": True, "run": True, "test": False},
        "build_files": ["go.mod"],
    },
    "rust": {
        "label": "Rust",
        "extensions": [".rs"],
        "binaries": ["rustc", "cargo"],
        "commands": {
            "compile": ["rustc", "{file}", "-o", "{build}/app.exe"],
            "run": ["cargo", "run"],
            "test": ["cargo", "test"],
        },
        "requires_file": {"compile": True, "run": False, "test": False},
        "build_files": ["Cargo.toml"],
    },
}

_EXT_TO_LANGUAGE = {
    ext: language
    for language, profile in LANGUAGE_PROFILES.items()
    for ext in profile["extensions"]
}


def _base_name(executable: str) -> str:
    return os.path.splitext(os.path.basename(str(executable or "")))[0].lower()


def _is_safe_argument(arg: str) -> bool:
    if _SHELL_META_RE.search(arg):
        return False
    if _DRIVE_RE.match(arg) or arg.startswith(("/", "\\", "~")):
        return False
    parts = [part for part in re.split(r"[/\\]", arg) if part]
    if ".." in parts:
        return False
    return not (":/" in arg or ":\\" in arg)


def _check_interpreter_flags(argv: list[str]) -> str | None:
    base = _base_name(argv[0])
    if base == "python" or base == "py":
        for index, arg in enumerate(argv[1:], start=1):
            if arg in ("-c", "--command"):
                return "Esecuzione di codice inline (-c) non consentita nella sandbox."
            if arg in ("-m", "--module"):
                module = argv[index + 1] if index + 1 < len(argv) else ""
                if module not in _DANGEROUS_PY_MODULES:
                    return f"Modulo Python non consentito: '{module}'."
    if base == "node":
        for arg in argv[1:]:
            if arg in ("-e", "--eval", "-p", "--print"):
                return "Esecuzione di codice inline di Node non consentita nella sandbox."
    if base == "npm":
        subcommand = argv[1] if len(argv) > 1 else ""
        if subcommand not in _NPM_ALLOWED_SUBCOMMANDS:
            return f"Comando npm non consentito: '{subcommand}'."
    return None


def _project_venv_python(project_path: str | None) -> str | None:
    """Ritorna l'interprete Python di un venv locale al progetto, se valido."""
    if not project_path:
        return None
    try:
        base = os.path.abspath(project_path)
    except (OSError, TypeError):
        return None
    if not os.path.isdir(base):
        return None
    for env_name in (".venv", "venv"):
        env_dir = os.path.join(base, env_name)
        if not os.path.isfile(os.path.join(env_dir, "pyvenv.cfg")):
            continue
        if os.name == "nt":
            candidate = os.path.join(env_dir, "Scripts", "python.exe")
        else:
            candidate = os.path.join(env_dir, "bin", "python")
        if not os.path.isfile(candidate):
            continue
        if os.name != "nt":
            target_name = os.path.basename(os.path.realpath(candidate)).lower()
            if not target_name.startswith("python"):
                continue
        return os.path.abspath(candidate)
    return None


def resolve_python(project_path: str | None = None) -> str | None:
    """Usa il venv del progetto se esiste; altrimenti il venv/backend Python."""
    project_python = _project_venv_python(project_path)
    if project_python:
        return project_python
    return sys.executable or shutil.which("python")


def _allowed_executable_paths(executable_base: str, project_path: str | None) -> set[str]:
    candidates = []
    if executable_base in {"python", _base_name(sys.executable)}:
        candidates.extend([sys.executable, resolve_python(project_path)])
    else:
        resolved = resolve_binary(executable_base, project_path)
        if resolved:
            candidates.append(resolved)
    allowed: set[str] = set()
    for candidate in candidates:
        if not candidate:
            continue
        allowed.add(os.path.normcase(os.path.abspath(candidate)))
        allowed.add(os.path.normcase(os.path.realpath(candidate)))
    return allowed


def validate_argv(argv, project_path: str | None = None) -> tuple[list[str], str | None]:
    """Convalida un argv contro l'allowlist e le regole anti path-traversal."""
    if not isinstance(argv, (list, tuple)) or not argv:
        return [], "Comando assente o non valido (attesa lista di argomenti)."
    if len(argv) > 32:
        return [], "Comando troppo lungo (massimo 32 argomenti)."
    if not all(isinstance(item, str) for item in argv):
        return [], "Tutti gli argomenti devono essere stringhe."
    cleaned = [item.strip() for item in argv]
    if any(not item for item in cleaned):
        return [], "Argomenti vuoti non consentiti."
    if sum(len(item) for item in cleaned) > 4000:
        return [], "Comando troppo lungo (massimo 4000 caratteri)."

    executable_base = _base_name(cleaned[0])
    python_base = _base_name(sys.executable)
    allowed = set(config.SANDBOX_ALLOWED_COMMANDS) | {python_base}
    if executable_base not in allowed:
        return [], f"Eseguibile non consentito dalla policy sandbox: '{cleaned[0]}'."

    # L'eseguibile (argv[0]) può essere un percorso assoluto solo se coincide con
    # un interprete/binario autorizzato (incluso il venv del progetto).
    executable = cleaned[0]
    if _SHELL_META_RE.search(executable):
        return [], f"Eseguibile non consentito nella sandbox: '{executable}'."
    if os.path.isabs(executable) or "/" in executable or "\\" in executable:
        allowed_paths = _allowed_executable_paths(executable_base, project_path)
        executable_paths = {
            os.path.normcase(os.path.abspath(executable)),
            os.path.normcase(os.path.realpath(executable)),
        }
        if not allowed_paths or not (executable_paths & allowed_paths):
            return [], f"Percorso eseguibile non autorizzato: '{executable}'."

    for item in cleaned[1:]:
        if not _is_safe_argument(item):
            return [], f"Argomento non consentito nella sandbox: '{item}'."

    flag_error = _check_interpreter_flags(cleaned)
    if flag_error:
        return [], flag_error
    return cleaned, None


def normalize_argv(argv, project_path: str | None = None) -> tuple[list[str], str | None]:
    """Valida e sostituisce 'python' con l'interprete del progetto/LocalForge."""
    cleaned, error = validate_argv(argv, project_path)
    if error:
        return [], error
    executable = cleaned[0]
    if (
        _base_name(executable) in {"python", "py"}
        and not os.path.isabs(executable)
        and "/" not in executable
        and "\\" not in executable
    ):
        resolved = resolve_python(project_path)
        if not resolved:
            return [], "Interprete Python non disponibile."
        cleaned = [resolved, *cleaned[1:]]
        cleaned, error = validate_argv(cleaned, project_path)
        if error:
            return [], error
    return cleaned, None


def resolve_binary(name: str, project_path: str | None = None) -> str | None:
    """Risolve un binario con shutil.which (venv progetto per Python se presente)."""
    if name == "python":
        return resolve_python(project_path)
    if name == "gradlew":
        return shutil.which("gradlew.bat" if os.name == "nt" else "gradlew")
    return shutil.which(name)


def detect_toolchains(project_path: str | None = None) -> dict:
    """Rileva i toolchain installati restituendo disponibilità e percorso."""
    result = {}
    project_python = _project_venv_python(project_path)
    for language, profile in LANGUAGE_PROFILES.items():
        binaries = {}
        for name in profile["binaries"]:
            location = resolve_binary(name, project_path)
            binaries[name] = location
        info = {
            "label": profile["label"],
            "extensions": list(profile["extensions"]),
            "available": any(binaries.values()),
            "binaries": binaries,
        }
        if language == "python":
            info["source"] = "project" if project_python else "localforge"
        result[language] = info
    return result


def detect_project_languages(project_path: str) -> dict:
    """Rileva estensioni e file di build presenti nel progetto."""
    found = {}
    build_files = []
    for root, dirs, files in os.walk(project_path):
        dirs[:] = [
            d for d in dirs
            if d not in config.PROJECT_INSPECT_SKIP_DIRS and d != config.SANDBOX_BUILD_DIR_NAME
        ]
        for filename in files:
            ext = os.path.splitext(filename)[1].lower()
            language = _EXT_TO_LANGUAGE.get(ext)
            if language:
                found.setdefault(language, []).append(os.path.relpath(os.path.join(root, filename), project_path))
            if filename in {
                "gradlew", "gradlew.bat", "pom.xml", "package.json", "tsconfig.json",
                "pyproject.toml", "requirements.txt", "Makefile", "CMakeLists.txt",
                "go.mod", "Cargo.toml", "build.gradle", "build.gradle.kts",
            }:
                build_files.append(os.path.relpath(os.path.join(root, filename), project_path))
    for language in found:
        found[language].sort()
    return {"languages": found, "build_files": sorted(build_files)}


def build_command(language: str, action: str, file: str | None, project_path: str) -> tuple[list[str], str | None]:
    """Costruisce un argv sicuro dai profili lingua/azione; ritorna (argv, errore)."""
    language = (language or "").strip().lower()
    action = (action or "").strip().lower()
    profile = LANGUAGE_PROFILES.get(language)
    if not profile:
        return [], f"Lingua non supportata: '{language}'."
    if action not in ACTIONS:
        return [], f"Azione non supportata: '{action}'. Usa compile, run o test."

    template = profile["commands"][action]
    needs_file = profile["requires_file"][action]
    if needs_file and not file:
        return [], f"L'azione '{action}' per {profile['label']} richiede un file del progetto."

    build_dir = config.SANDBOX_BUILD_DIR_NAME
    argv = []
    for token in template:
        if token == "{python}":
            resolved = resolve_python(project_path)
            if not resolved:
                return [], "Interprete Python non disponibile."
            argv.append(resolved)
        elif token == "{gradlew}":
            wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
            if not os.path.isfile(os.path.join(project_path, wrapper)):
                return [], f"Wrapper '{wrapper}' non trovato nella radice del progetto."
            argv.append(wrapper)
        elif token == "{file}":
            if not file:
                return [], "File non specificato."
            try:
                argv.append(_validate_relative_path(file, project_path))
            except ValueError as exc:
                return [], str(exc)
        elif token == "{build}":
            argv.append(build_dir)
        else:
            argv.append(token)

    return validate_argv(argv, project_path)


def _validate_relative_path(rel_path: str, project_path: str) -> str:
    from fastapi import HTTPException
    from filesystem.paths import resolve_project_file

    cleaned = str(rel_path or "").strip().replace("\\", "/")
    if not cleaned or _DRIVE_RE.match(cleaned) or cleaned.startswith("/"):
        raise ValueError(f"Percorso relativo non valido: '{rel_path}'.")
    try:
        full = resolve_project_file(project_path, cleaned)
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    return os.path.relpath(full, os.path.realpath(project_path)).replace("\\", "/")
