"""Agent Integration Module: schema tool, parser e loop di esecuzione confinato."""

import difflib
import json
import os
import re
from typing import Optional

from core.db import _now_iso, get_db_connection, record_file_history
from fastapi import HTTPException
from filesystem.paths import _normalize_rel_filename, _read_text_best_effort, resolve_project_file

PROJECT_TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Crea o sovrascrive un FILE di testo nella cartella del progetto su disco. Non usare questo tool per creare una cartella: se l'utente chiede una cartella usa create_folder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Percorso relativo del file nella cartella progetto, es. 'src/app.py' o 'README.md'",
                    },
                    "content": {
                        "type": "string",
                        "description": "Contenuto completo del file (testo UTF-8)",
                    },
                },
                "required": ["filename", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Legge il contenuto di un file di testo nella cartella del progetto.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Percorso relativo del file nella cartella progetto",
                    },
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_folder",
            "description": "Crea una cartella (directory) nella cartella del progetto, anche annidata (es. 'src/components'). Non crea file: usalo quando l'utente chiede una cartella/directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "folder": {
                        "type": "string",
                        "description": "Percorso relativo della cartella da creare, es. 'docs' o 'src/components'",
                    },
                },
                "required": ["folder"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "Elenca file e cartelle presenti nella cartella del progetto (percorsi relativi).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": "Elimina un file dalla cartella del progetto.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Percorso relativo del file da eliminare",
                    },
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Propone un comando di compilazione/test/esecuzione nella sandbox del progetto (Python, Kotlin, JavaScript/TypeScript, Java, C/C++, Go, Rust). Richiede sempre approvazione esplicita dell'utente; usa un argv allowlisted, mai una stringa di shell.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Lista argv allowlisted, es. ['python', '-m', 'py_compile', 'src/app.py'] oppure ['kotlinc', 'Main.kt', '-include-runtime', '-d', '.localforge_build/app.jar']",
                    },
                    "language": {
                        "type": "string",
                        "description": "Lingua opzionale: python, kotlin, java, javascript, typescript, cpp, go, rust",
                    },
                    "action": {
                        "type": "string",
                        "description": "Azione opzionale: compile, run, test o custom",
                    },
                },
                "required": ["command"],
            },
        },
    },
]


AGENT_SYSTEM_PROMPT = """Sei LocalForge Agent, un agente di sviluppo che lavora direttamente sulla cartella del progetto su disco.

Hai a disposizione questi tool:
- write_file(filename, content): crea o sovrascrive un FILE di testo (creando, se servono, le cartelle intermedie del percorso).
- create_folder(folder): crea una CARTELLA/DIRECTORY (anche annidata) senza creare alcun file.
- read_file(filename): legge un file esistente.
- list_files(): elenca file e cartelle del progetto.
- delete_file(filename): elimina un file.
- run_command(command, language?, action?): propone un comando allowlisted di compilazione/test/esecuzione nella sandbox del progetto (sempre soggetto ad approvazione esplicita).

DISTINZIONE FONDAMENTALE tra cartella e file:
- Se l'utente chiede una CARTELLA / DIRECTORY / FOLDER (es. "crea la cartella src", "crea una cartella docs", "crea la cartella src/components") DEVI usare create_folder con il percorso della cartella. NON usare write_file e NON creare file segnaposto come .gitkeep, index.txt o simili dentro la cartella, a meno che l'utente non chieda esplicitamente anche un file.
- Se l'utente chiede un FILE (es. "crea index.html", "crea il file README.md", "crea src/app.py con...") DEVI usare write_file. write_file crea automaticamente le cartelle intermedie necessarie: non serve chiamare create_folder prima.
- Se l'utente chiede sia una cartella sia uno o più file, usa create_folder per la cartella e write_file per ogni file richiesto.

Regole:
1. I percorsi sono SEMPRE relativi alla radice della cartella progetto (es. "index.html", "src/app.py", "docs/api"). Non usare percorsi assoluti e non uscire dalla cartella progetto.
2. Per creare o modificare file DEVI eseguire write_file con il contenuto COMPLETO del file. Non limitarti a mostrare il codice nella risposta.
3. Per creare cartelle DEVI eseguire create_folder. Non rispondere di aver creato una cartella se non hai chiamato create_folder.
4. Se non puoi usare il tool nativo, rispondi con UN SOLO oggetto JSON e nient'altro, nel formato:
   {"tool": "write_file", "arguments": {"filename": "esempio.txt", "content": "contenuto completo"}}
   oppure, per una cartella:
   {"tool": "create_folder", "arguments": {"folder": "src/components"}}
5. Dopo il risultato del tool puoi richiedere altri tool. Quando hai finito, rispondi in testo normale spiegando brevemente cosa hai creato/modificato.
6. Non dire di aver creato un file o una cartella se il tool non è stato eseguito con successo.
7. Esegui ogni operazione UNA SOLA VOLTA: dopo che write_file o create_folder hanno risposto con successo, NON ripetere la stessa chiamata. Se hai già fatto ciò che era richiesto, rispondi subito con il testo finale.
8. Se l'utente chiede solo una cartella, NON creare file al suo interno e NON aggiungere altre cartelle non richieste: crea esattamente la cartella (o le cartelle) domandata.
9. Per compilare, eseguire o testare il codice usa run_command con un array argv (mai stringhe di shell): l'esecuzione avviene solo dopo approvazione esplicita dell'utente."""


KNOWN_TOOL_NAMES = {
    "write_file", "read_file", "list_files", "delete_file", "create_folder", "run_command",
}


TOOL_ALIASES = {
    "create_dir": "create_folder",
    "createdir": "create_folder",
    "mkdir": "create_folder",
    "make_dir": "create_folder",
    "make_directory": "create_folder",
    "create_directory": "create_folder",
    "createfolder": "create_folder",
}


SIDE_EFFECT_TOOLS = ("write_file", "delete_file", "create_folder", "run_command")


FOLDER_REQUEST_RE = re.compile(
    r"\b(cartell\w*|sottocartell\w*|folder\w*|director\w*|dir|mkdir)\b",
    re.IGNORECASE,
)


FILE_REQUEST_RE = re.compile(
    r"\b(file|files|documento|documenti|readme|script|sorgent\w*|codice|contenut\w*)\b"
    r"|\b[\w-]+\.(?:txt|md|py|js|jsx|ts|tsx|html|htm|css|scss|json|yml|yaml|xml|ini|cfg|conf|sh|bat|ps1|java|kt|c|cpp|h|hpp|go|rs|php|sql|env|gitignore|toml)\b",
    re.IGNORECASE,
)


NEGATED_FILE_RE = re.compile(
    r"\b(?:non|senza|no)\s+(?:(?:creare|crea|generare|genera|scrivere|scrivi|aggiungere|aggiungi)\s+)?(?:nessun\s+|alcun\s+|eventuali\s+)?file\w*",
    re.IGNORECASE,
)


def _canonical_tool_name(name) -> str:
    cleaned = str(name or "").strip()
    if not cleaned:
        return ""
    return TOOL_ALIASES.get(cleaned.lower(), cleaned)


def _is_folder_only_request(query: str) -> bool:
    """Rileva se l'utente sta chiedendo solo la creazione di cartelle/cartelle senza file."""
    text = query or ""
    if not FOLDER_REQUEST_RE.search(text):
        return False
    # Ignora frasi negate tipo "non creare file" / "senza file"
    cleaned = NEGATED_FILE_RE.sub(" ", text)
    return not FILE_REQUEST_RE.search(cleaned)


def _build_system_prompt(folder_only: bool) -> str:
    if not folder_only:
        return AGENT_SYSTEM_PROMPT
    return (
        AGENT_SYSTEM_PROMPT
        + "\n\nNOTA IMPORTANTE PER QUESTA RICHIESTA: l'utente ha chiesto SOLO cartelle. "
        "È VIETATO creare file (niente README.md, .gitkeep, index.txt o altri file): "
        "il tool write_file non è disponibile. Usa esclusivamente create_folder per creare esattamente la/e cartella/e richiesta/e, "
        "senza aggiungere altre cartelle non domandate."
    )


def _tools_for_request(folder_only: bool) -> list:
    if not folder_only:
        return PROJECT_TOOLS_SCHEMA
    return [
        tool
        for tool in PROJECT_TOOLS_SCHEMA
        if tool["function"]["name"] in ("create_folder", "list_files", "read_file")
    ]


def _allowed_tools_for_request(folder_only: bool) -> set:
    if folder_only:
        return {"create_folder", "list_files", "read_file"}
    return set(KNOWN_TOOL_NAMES)


def _extract_tool_path(args: dict, tool_name: str = "") -> str:
    """Estrae il percorso dagli argomenti, accettando i nomi usati dai modelli."""
    if tool_name == "create_folder":
        value = (
            args.get("folder")
            or args.get("foldername")
            or args.get("folder_name")
            or args.get("dir")
            or args.get("directory")
            or args.get("path")
            or args.get("filename")
            or args.get("file")
            or args.get("name")
            or ""
        )
    else:
        value = (
            args.get("filename")
            or args.get("path")
            or args.get("file")
            or args.get("name")
            or ""
        )
    return _normalize_rel_filename(value)


def _parse_tool_arguments(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _normalize_tool_invocation_object(obj) -> list:
    """Estrae invocazioni (name, args) da forme JSON diverse (tool/name/function/tool_calls)."""
    calls = []
    if isinstance(obj, list):
        for item in obj:
            calls.extend(_normalize_tool_invocation_object(item))
        return calls
    if not isinstance(obj, dict):
        return calls

    tool_calls = obj.get("tool_calls")
    if isinstance(tool_calls, list):
        for tc in tool_calls:
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function") if isinstance(tc.get("function"), dict) else None
            if fn:
                calls.extend(
                    _normalize_tool_invocation_object(
                        {"name": fn.get("name"), "arguments": fn.get("arguments")}
                    )
                )
            else:
                calls.extend(_normalize_tool_invocation_object(tc))
        return calls

    fn = obj.get("function")
    if isinstance(fn, dict) and fn.get("name"):
        name = _canonical_tool_name(fn.get("name"))
        if name in KNOWN_TOOL_NAMES:
            args = _parse_tool_arguments(fn.get("arguments"))
            for key, value in obj.items():
                if key not in ("function", "id", "type", "name", "arguments"):
                    args.setdefault(key, value)
            calls.append((name, args))
        return calls

    name = _canonical_tool_name(obj.get("tool") or obj.get("name") or obj.get("action"))
    if name in KNOWN_TOOL_NAMES:
        raw_args = obj.get("arguments")
        if raw_args is None:
            raw_args = obj.get("args", obj.get("parameters", {}))
        args = _parse_tool_arguments(raw_args)
        for key, value in obj.items():
            if key not in ("tool", "name", "action", "arguments", "args", "parameters"):
                args.setdefault(key, value)
        calls.append((name, args))
    return calls


def _extract_json_objects(text: str) -> list:
    """Estrae oggetti JSON da una risposta testuale (anche dentro code fence o testo)."""
    candidates = []
    stripped = (text or "").strip()
    if not stripped:
        return candidates

    fence_contents = re.findall(r"```(?:json|JSON)?\s*(.*?)```", stripped, flags=re.DOTALL)
    attempts = [stripped] + [chunk.strip() for chunk in fence_contents]
    for attempt in attempts:
        if not attempt:
            continue
        try:
            candidates.append(json.loads(attempt))
        except (json.JSONDecodeError, TypeError):
            pass
    if candidates:
        return candidates

    # Scansione manuale di oggetti JSON bilanciati nel testo
    depth = 0
    start = None
    in_string = False
    escape = False
    for index, char in enumerate(stripped):
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                chunk = stripped[start:index + 1]
                try:
                    candidates.append(json.loads(chunk))
                except (json.JSONDecodeError, TypeError):
                    pass
                start = None
    return candidates


def _extract_tool_invocations_from_text(text: str) -> list:
    invocations = []
    for obj in _extract_json_objects(text):
        invocations.extend(_normalize_tool_invocation_object(obj))
    return invocations


def _list_project_files_recursive(project_path: str, max_entries: int = 300) -> list:
    base = os.path.realpath(project_path)
    entries = []
    if not os.path.isdir(base):
        return entries
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fname in files:
            full = os.path.join(root, fname)
            try:
                rel = os.path.relpath(full, base).replace("\\", "/")
            except ValueError:
                continue
            entries.append(rel)
            if len(entries) >= max_entries:
                return entries
    return entries


def _list_project_folders_recursive(project_path: str, max_entries: int = 300) -> list:
    base = os.path.realpath(project_path)
    entries = []
    if not os.path.isdir(base):
        return entries
    for root, dirs, _files in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for dname in dirs:
            full = os.path.join(root, dname)
            try:
                rel = os.path.relpath(full, base).replace("\\", "/")
            except ValueError:
                continue
            entries.append(rel)
            if len(entries) >= max_entries:
                return entries
    return entries


def _normalize_write_content(args: dict) -> str:
    content = args.get("content")
    if content is None:
        content = args.get("text", "")
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, indent=2)
    return content


def _build_unified_diff(filename: str, old_content: Optional[str], new_content: Optional[str]) -> str:
    """Crea un diff unificato leggibile per l'anteprima di approvazione."""
    old_lines = (old_content or "").splitlines()
    new_lines = (new_content or "").splitlines()
    fromfile = "/dev/null" if old_content is None else f"a/{filename}"
    tofile = "/dev/null" if new_content is None else f"b/{filename}"
    lines = list(
        difflib.unified_diff(old_lines, new_lines, fromfile=fromfile, tofile=tofile, lineterm="")
    )
    if not lines:
        return "(nessuna differenza di testo)"
    max_lines = 400
    if len(lines) > max_lines:
        lines = [*lines[:max_lines], f"... (diff troncato: {len(lines) - max_lines} righe non mostrate)"]
    return "\n".join(lines)


def _fail_tool_result(name: str, message: str, filename: Optional[str] = None) -> dict:
    result = {"ok": False, "tool": name, "message": message, "error": message}
    if filename:
        result["filename"] = filename
    return result


def _build_action_preview(tool_name: str, args: dict, project_path: str) -> tuple:
    """Prepara l'anteprima di un'azione con effetti collaterali.

    Ritorna (preview, immediate_result):
    - preview: dict con tool/filename/arguments/summary/diff da proporre per approvazione;
    - immediate_result: risultato da restituire subito senza approvazione (es. errore o no-op).
    """
    name = _canonical_tool_name(tool_name)
    filename = _extract_tool_path(args, name)

    if name not in SIDE_EFFECT_TOOLS:
        return None, _fail_tool_result(name, f"Tool senza anteprima: {name}", filename or None)

    if name == "run_command":
        from sandbox.policies import normalize_argv

        argv, error = normalize_argv(args.get("command"), project_path)
        if error:
            return None, _fail_tool_result(name, f"Comando bloccato dalla policy sandbox: {error}")
        timeout = args.get("timeout")
        try:
            timeout = max(1, min(int(timeout or 30), 120))
        except (TypeError, ValueError):
            timeout = 30
        normalized_args = dict(args)
        normalized_args["command"] = argv
        normalized_args["timeout"] = timeout
        return (
            {
                "tool": name,
                "filename": filename,
                "arguments": normalized_args,
                "summary": f"Esecuzione sandbox ({args.get('language') or 'custom'}/{args.get('action') or 'custom'}): {' '.join(argv)}",
                "diff": f"$ {' '.join(argv)}\n# timeout: {timeout}s · cwd: cartella progetto",
            },
            None,
        )

    if not filename:
        return None, _fail_tool_result(name, "Parametro percorso mancante.")

    try:
        full_path = resolve_project_file(project_path, filename)
    except HTTPException as e:
        detail = e.detail if isinstance(e.detail, str) else str(e.detail)
        return None, _fail_tool_result(name, f"Operazione rifiutata: {detail}", filename)

    if name == "create_folder":
        if os.path.exists(full_path):
            if os.path.isdir(full_path):
                return None, {
                    "ok": True,
                    "tool": name,
                    "filename": filename,
                    "message": f"La cartella '{filename}' esiste già.",
                }
            return None, _fail_tool_result(
                name,
                f"Il percorso '{filename}' esiste già ed è un file, non una cartella.",
                filename,
            )
        return (
            {
                "tool": name,
                "filename": filename,
                "arguments": args,
                "summary": f"Creazione cartella '{filename}'",
                "diff": f"+ {filename}/",
            },
            None,
        )

    if name == "write_file":
        content = _normalize_write_content(args)
        if os.path.isdir(full_path):
            return None, _fail_tool_result(
                name, f"Il percorso '{filename}' è una cartella, non un file.", filename
            )
        existed = os.path.isfile(full_path)
        old_content = _read_text_best_effort(full_path) if existed else None
        if existed and old_content == content:
            return None, {
                "ok": True,
                "tool": name,
                "filename": filename,
                "message": f"Il file '{filename}' contiene già lo stesso contenuto.",
            }
        normalized_args = dict(args)
        normalized_args["content"] = content
        diff = _build_unified_diff(filename, old_content if existed else None, content)
        added = sum(1 for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))
        removed = sum(1 for line in diff.splitlines() if line.startswith("-") and not line.startswith("---"))
        summary = (
            f"{'Creazione' if not existed else 'Modifica'} file '{filename}' "
            f"(+{added}/-{removed} righe)"
        )
        return (
            {
                "tool": name,
                "filename": filename,
                "arguments": normalized_args,
                "summary": summary,
                "diff": diff,
            },
            None,
        )

    if name == "delete_file":
        if not os.path.isfile(full_path):
            return None, _fail_tool_result(name, f"File non trovato: {filename}", filename)
        old_content = _read_text_best_effort(full_path)
        diff = _build_unified_diff(filename, old_content, None)
        lines_count = len((old_content or "").splitlines())
        return (
            {
                "tool": name,
                "filename": filename,
                "arguments": args,
                "summary": f"Eliminazione file '{filename}' ({lines_count} righe)",
                "diff": diff,
            },
            None,
        )

    return None, _fail_tool_result(name, f"Tool senza anteprima: {name}", filename or None)


def _pending_row_to_dict(row) -> dict:
    try:
        args = json.loads(row["arguments"]) if row["arguments"] else {}
    except (TypeError, json.JSONDecodeError):
        args = {}
    return {
        "id": row["id"],
        "tool": row["tool"],
        "filename": row["filename"],
        "arguments": args,
        "diff": row["diff"] or "",
        "summary": row["summary"] or "",
        "status": row["status"],
        "created_at": row["created_at"],
    }


def propose_pending_action(project_id: int, preview: dict) -> dict:
    """Salva un'azione proposta dall'agente in attesa di approvazione."""
    created_at = _now_iso()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO pending_actions "
            "(project_id, tool, filename, arguments, diff, summary, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)",
            (
                project_id,
                preview.get("tool") or "",
                preview.get("filename"),
                json.dumps(preview.get("arguments") or {}, ensure_ascii=False),
                preview.get("diff") or "",
                preview.get("summary") or "",
                created_at,
            ),
        )
        action_id = cursor.lastrowid
        conn.commit()
    finally:
        conn.close()
    return {
        "id": action_id,
        "tool": preview.get("tool") or "",
        "filename": preview.get("filename"),
        "arguments": preview.get("arguments") or {},
        "diff": preview.get("diff") or "",
        "summary": preview.get("summary") or "",
        "status": "pending",
        "created_at": created_at,
    }


def list_pending_actions(project_id: int) -> list:
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT id, tool, filename, arguments, diff, summary, status, created_at "
            "FROM pending_actions WHERE project_id = ? AND status = 'pending' ORDER BY id ASC",
            (project_id,),
        ).fetchall()
    finally:
        conn.close()
    return [_pending_row_to_dict(row) for row in rows]


def execute_project_tool(
    tool_name: str,
    arguments: dict,
    project_path: str,
    project_id: Optional[int] = None,
    on_output=None,
) -> dict:
    """Esegue un tool dell'agente confinato nella cartella progetto (anti path traversal).

    Se `project_id` è fornito, registra l'operazione nella cronologia del progetto.
    """
    name = _canonical_tool_name(tool_name)
    args = arguments if isinstance(arguments, dict) else {}
    filename = _extract_tool_path(args, name)

    def fail(message, **extra):
        result = {"ok": False, "tool": name, "message": message, "error": message}
        result.update(extra)
        return result

    if name not in KNOWN_TOOL_NAMES:
        return fail(f"Tool sconosciuto: {name}")

    if name == "run_command":
        from sandbox.runner import execute_sandbox_command

        return execute_sandbox_command(
            args.get("command"),
            project_path,
            project_id=project_id,
            language=args.get("language"),
            action=args.get("action") or "custom",
            timeout=args.get("timeout"),
            on_output=on_output,
        )

    try:
        if name == "list_files":
            files = _list_project_files_recursive(project_path)
            folders = _list_project_folders_recursive(project_path)
            return {
                "ok": True,
                "tool": name,
                "filename": None,
                "message": f"{len(files)} file e {len(folders)} cartelle trovati.",
                "files": files,
                "folders": folders,
            }

        if not filename:
            return fail("Parametro percorso mancante.")

        full_path = resolve_project_file(project_path, filename)

        if name == "create_folder":
            if os.path.exists(full_path):
                if os.path.isdir(full_path):
                    return {
                        "ok": True,
                        "tool": name,
                        "filename": filename,
                        "message": f"La cartella '{filename}' esiste già.",
                    }
                return fail(
                    f"Il percorso '{filename}' esiste già ed è un file, non una cartella.",
                    filename=filename,
                )
            os.makedirs(full_path, exist_ok=True)
            if project_id:
                record_file_history(
                    project_id,
                    "folder_created",
                    filename,
                    source="agent",
                    detail=f"Cartella '{filename}' creata dall'agente.",
                )
            return {
                "ok": True,
                "tool": name,
                "filename": filename,
                "message": (
                    f"Cartella '{filename}' creata su disco. "
                    "NON creare file segnaposto (README.md, .gitkeep, index.txt, ecc.) "
                    "se l'utente non ha chiesto esplicitamente un file."
                ),
            }

        if name == "read_file":
            if not os.path.isfile(full_path):
                return fail(f"File non trovato: {filename}", filename=filename)
            with open(full_path, encoding="utf-8", errors="replace") as f:
                content = f.read()
            truncated = False
            max_chars = 20000
            if len(content) > max_chars:
                content = content[:max_chars]
                truncated = True
            return {
                "ok": True,
                "tool": name,
                "filename": filename,
                "content": content,
                "truncated": truncated,
                "message": f"File '{filename}' letto.",
            }

        if name == "write_file":
            content = _normalize_write_content(args)
            if os.path.isdir(full_path):
                return fail(
                    f"Il percorso '{filename}' è una cartella, non un file.",
                    filename=filename,
                )
            existed_before = os.path.exists(full_path)
            before_content = (
                _read_text_best_effort(full_path) if existed_before and os.path.isfile(full_path) else None
            )
            parent = os.path.dirname(full_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(full_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            size = len(content.encode("utf-8"))
            if project_id:
                record_file_history(
                    project_id,
                    "modified" if existed_before else "created",
                    filename,
                    source="agent",
                    detail=f"File '{filename}' scritto dall'agente ({len(content)} caratteri, {size} byte).",
                    before_content=before_content,
                )
            return {
                "ok": True,
                "tool": name,
                "filename": filename,
                "created": not existed_before,
                "bytes_written": size,
                "message": f"File '{filename}' scritto su disco ({len(content)} caratteri, {size} byte).",
            }

        if name == "delete_file":
            if not os.path.isfile(full_path):
                return fail(f"File non trovato: {filename}", filename=filename)
            before_content = _read_text_best_effort(full_path)
            os.remove(full_path)
            if project_id:
                record_file_history(
                    project_id,
                    "deleted",
                    filename,
                    source="agent",
                    detail=f"File '{filename}' eliminato dall'agente.",
                    before_content=before_content,
                )
            return {
                "ok": True,
                "tool": name,
                "filename": filename,
                "message": f"File '{filename}' eliminato.",
            }
    except HTTPException as e:
        detail = e.detail if isinstance(e.detail, str) else str(e.detail)
        return fail(f"Operazione rifiutata: {detail}", filename=filename or None)
    except Exception as e:
        return fail(f"Errore durante '{name}': {e}", filename=filename or None)

    return fail("Operazione non gestita.")


def _record_action(name: str, result: dict, actions: list, written_files: list) -> None:
    action_tool = result.get("tool") or _canonical_tool_name(name) or name
    action = {
        "tool": action_tool,
        "filename": result.get("filename"),
        "ok": bool(result.get("ok")),
        "message": result.get("message") or "",
    }
    if "created" in result:
        action["created"] = bool(result.get("created"))
    if result.get("pending"):
        action["pending"] = True
        action["action_id"] = result.get("action_id")
    actions.append(action)
    if (
        result.get("ok")
        and not result.get("pending")
        and action_tool == "write_file"
        and result.get("filename")
        and result["filename"] not in written_files
    ):
        written_files.append(result["filename"])


def _invocation_key(name: str, args: dict) -> str:
    # Per le operazioni con effetti collaterali la chiave è il solo percorso:
    # nella stessa richiesta lo stesso file/cartella viene creato/modificato al massimo una volta.
    if name in SIDE_EFFECT_TOOLS:
        target = _extract_tool_path(args, name)
        return f"{name}:{target}"
    try:
        canonical = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
    except Exception:
        canonical = repr(args)
    return f"{name}:{canonical}"


def _execute_invocations(
    invocations: list,
    project_path: str,
    actions: list,
    written_files: list,
    tool_cache: dict,
    allowed_tools: Optional[set] = None,
    project_id: Optional[int] = None,
    approval_mode: bool = True,
    pending_actions: Optional[list] = None,
) -> tuple:
    """Esegue le invocazioni evitando operazioni ripetute o non consentite.

    Ritorna (results, no_progress_count). Le operazioni con effetti collaterali
    (write_file, delete_file, create_folder) già eseguite con successo non vengono
    rieseguite se il modello ripete la stessa chiamata. Se `allowed_tools` è
    specificato, i tool non presenti vengono bloccati (es. richiesta di sole cartelle).
    Con `approval_mode` attivo e `project_id` fornito, le operazioni con effetti
    collaterali non vengono eseguite: vengono salvate come azioni in attesa di
    approvazione e restituite al modello come proposte.
    """
    results = []
    no_progress_count = 0
    for raw_name, args in invocations:
        name = _canonical_tool_name(raw_name)
        if allowed_tools is not None and name not in allowed_tools:
            no_progress_count += 1
            blocked_message = (
                "Operazione bloccata: l'utente ha chiesto solo cartelle. "
                "Non creare file; usa create_folder e poi rispondi."
            )
            results.append(
                (
                    name,
                    {
                        "ok": False,
                        "tool": name,
                        "filename": _extract_tool_path(args, name) or None,
                        "message": blocked_message,
                        "error": blocked_message,
                    },
                )
            )
            continue
        key = _invocation_key(name, args)
        if name in SIDE_EFFECT_TOOLS and key in tool_cache:
            no_progress_count += 1
            results.append((name, tool_cache[key]))
            continue

        if name in SIDE_EFFECT_TOOLS and project_id and approval_mode:
            preview, immediate_result = _build_action_preview(name, args, project_path)
            if immediate_result is not None:
                result = immediate_result
            else:
                pending = propose_pending_action(project_id, preview)
                if pending_actions is not None:
                    pending_actions.append(pending)
                result = {
                    "ok": True,
                    "pending": True,
                    "action_id": pending["id"],
                    "tool": name,
                    "filename": pending["filename"],
                    "message": (
                        "Azione proposta in attesa di approvazione dell'utente: "
                        f"{pending['summary']}. Non considerarla ancora eseguita."
                    ),
                }
            _record_action(name, result, actions, written_files)
            if name in SIDE_EFFECT_TOOLS and result.get("ok"):
                tool_cache[key] = result
            results.append((name, result))
            continue

        result = execute_project_tool(name, args, project_path, project_id=project_id)
        _record_action(name, result, actions, written_files)
        if name in SIDE_EFFECT_TOOLS and result.get("ok"):
            tool_cache[key] = result
        results.append((name, result))
    return results, no_progress_count


def _agent_error_result(message: str, engine: str, model: Optional[str]) -> dict:
    return {
        "response": message,
        "actions": [],
        "pending_actions": [],
        "written_files": [],
        "engine": engine,
        "model": model or None,
    }


def _tool_feedback_message(results: list) -> dict:
    feedback = "\n".join(
        f"- {name}: {json.dumps(result, ensure_ascii=False)}" for name, result in results
    )
    return {
        "role": "user",
        "content": (
            f"Risultato dei tool eseguiti:\n{feedback}\n\n"
            "Se servono altri tool rispondi con un solo oggetto JSON; "
            "altrimenti fornisci la risposta finale all'utente."
        ),
    }


def _final_summary(written_files: list, actions: list, last_content: str) -> str:
    pending = [action for action in actions if action.get("pending")]
    if pending:
        proposed = ", ".join(
            f"{action.get('tool')}" + (f" {action.get('filename')}" if action.get("filename") else "")
            for action in pending
        )
        summary = (
            f"{len(pending)} azione/i proposte in attesa di approvazione dell'utente: {proposed}."
        )
        if written_files:
            summary += f" File scritti su disco: {', '.join(written_files)}."
        return summary
    if actions:
        summary = "Operazioni completate sul progetto."
        created_folders = [
            action.get("filename")
            for action in actions
            if action.get("ok")
            and action.get("tool") == "create_folder"
            and action.get("filename")
        ]
        if created_folders:
            summary += f" Cartelle create: {', '.join(created_folders)}."
        if written_files:
            summary += f" File scritti su disco: {', '.join(written_files)}."
        return summary
    return last_content or "Nessuna risposta dall'agente."


def _with_pending_note(response: str, pending_actions: list) -> str:
    if not pending_actions:
        return response
    return (
        f"{response}\n\n⚠️ {len(pending_actions)} azione/i in attesa di approvazione "
        "dell'utente: controlla il pannello Azioni in Attesa."
    )


def _try_parse_json(body: str):
    try:
        return json.loads(body)
    except (json.JSONDecodeError, TypeError):
        return body
