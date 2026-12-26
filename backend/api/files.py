"""API REST: file, cartelle, albero, cronologia e ricerca."""

from __future__ import annotations

import os
import shutil

import core.config as config
from core.db import get_db_connection, record_file_history
from fastapi import Body, HTTPException
from filesystem.history import _create_folder_snapshot, _history_can_restore
from filesystem.operations import (
    FileCreateRequest,
    FileDeleteRequest,
    FileRenameRequest,
    FolderCreateRequest,
    FolderDeleteRequest,
    FolderRenameRequest,
)
from filesystem.paths import (
    _read_text_best_effort,
    _validate_entry_name,
    check_consent_and_project,
    resolve_project_file,
    resolve_project_folder,
)

from api.app import app


@app.get("/api/project/{project_id}/files")
def list_project_files(project_id: int):
    """Elenca tutti i file presenti nella cartella del progetto."""
    project_path = check_consent_and_project(project_id)
    try:
        if not os.path.exists(project_path):
            return {"files": []}
        files = os.listdir(project_path)
        files = [f for f in files if os.path.isfile(os.path.join(project_path, f))]
        return {"files": files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore durante l'elenco dei file: {e}")


@app.get("/api/project/{project_id}/files/{filename:path}")
def read_file_content(project_id: int, filename: str):
    """Legge il contenuto di un file specifico (anche in sottocartelle)."""
    project_path = check_consent_and_project(project_id)
    full_path = resolve_project_file(project_path, filename)
    
    if not os.path.exists(full_path) or not os.path.isfile(full_path):
        raise HTTPException(status_code=404, detail="File non trovato")
        
    try:
        with open(full_path, encoding='utf-8') as f:
            content = f.read()
        return {"filename": filename, "content": content}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore durante la lettura: {e}")


@app.post("/api/project/{project_id}/files/{filename:path}/write")
def write_file_content(project_id: int, filename: str, content: str = Body(...)):
    """Sovrascrive/crea un file nel progetto (richiede consenso)."""
    project_path = check_consent_and_project(project_id)
    full_path = resolve_project_file(project_path, filename)
    existed_before = os.path.isfile(full_path)
    previous_content = None
    if existed_before:
        try:
            with open(full_path, encoding='utf-8') as f:
                previous_content = f.read()
        except Exception:
            previous_content = None
    
    try:
        parent = os.path.dirname(full_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
        if not existed_before or previous_content != content:
            record_file_history(
                project_id,
                "created" if not existed_before else "modified",
                filename,
                source="editor",
                detail=f"Salvato dall'editor ({len(content)} caratteri).",
                before_content=previous_content if existed_before else None,
            )
        return {"status": "Success", "message": f"File {filename} scritto/sovrascritto con successo."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore durante la scrittura: {e}")


@app.patch("/api/project/{project_id}/files/{filename:path}")
def edit_file_content(project_id: int, filename: str, old_string: str = Body(...), new_string: str = Body(...)):
    """Modifica parte di un file specifico (richiede consenso)."""
    project_path = check_consent_and_project(project_id)
    full_path = resolve_project_file(project_path, filename)

    if not os.path.exists(full_path) or not os.path.isfile(full_path):
        raise HTTPException(status_code=404, detail="File non trovato")

    try:
        # Leggi il contenuto attuale per validazione (necessario per l'endpoint 'edit')
        with open(full_path, encoding='utf-8') as f:
            current_content = f.read()
        
        if old_string not in current_content:
             raise HTTPException(status_code=400, detail="Stringa 'old' non trovata nel file.")

        # Esegui la modifica
        new_content = current_content.replace(old_string, new_string)

        # Scrivi il nuovo contenuto (sovrascrittura parziale)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(new_content)

        if new_content != current_content:
            record_file_history(
                project_id,
                "modified",
                filename,
                source="editor",
                detail="Modifica mirata dall'editor.",
                before_content=current_content,
            )
        return {"status": "Success", "message": f"File {filename} modificato con successo."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore durante la modifica: {e}")


@app.get("/api/project/{project_id}/tree")
def get_project_tree(project_id: int):
    """Restituisce l'albero di cartelle e file del progetto (percorsi relativi)."""
    project_path = check_consent_and_project(project_id)
    base = os.path.realpath(project_path)
    if not os.path.isdir(base):
        return {"tree": []}

    counter = {"count": 0}
    max_entries = 2000

    def build(dir_path: str) -> list:
        entries = []
        try:
            with os.scandir(dir_path) as iterator:
                items = list(iterator)
        except OSError:
            return entries
        items.sort(key=lambda item: (0 if item.is_dir(follow_symlinks=False) else 1, item.name.lower()))
        for item in items:
            if counter["count"] >= max_entries:
                break
            counter["count"] += 1
            rel_path = os.path.relpath(item.path, base).replace("\\", "/")
            if item.is_dir(follow_symlinks=False):
                entries.append({
                    "name": item.name,
                    "path": rel_path,
                    "type": "folder",
                    "children": build(item.path),
                })
            elif item.is_file(follow_symlinks=False):
                entries.append({"name": item.name, "path": rel_path, "type": "file"})
        return entries

    try:
        return {"tree": build(base)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore nel caricamento dell'albero: {e}")


@app.get("/api/project/{project_id}/history")
def get_file_history(project_id: int, limit: int = 100):
    """Restituisce la cronologia delle modifiche ai file/cartelle del progetto (più recenti prima)."""
    check_consent_and_project(project_id)
    try:
        safe_limit = max(1, min(int(limit), 500))
    except (TypeError, ValueError):
        safe_limit = 100

    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT id, action, path, new_path, source, detail, before_content, snapshot_ref, created_at "
            "FROM file_history WHERE project_id = ? ORDER BY id DESC LIMIT ?",
            (project_id, safe_limit),
        ).fetchall()
    finally:
        conn.close()

    return {
        "history": [
            {
                "id": row["id"],
                "action": row["action"],
                "path": row["path"],
                "new_path": row["new_path"],
                "source": row["source"],
                "detail": row["detail"] or "",
                "timestamp": row["created_at"],
                "can_restore": _history_can_restore(row),
            }
            for row in rows
        ]
    }


@app.post("/api/project/{project_id}/history/{history_id}/restore")
def restore_history_entry(project_id: int, history_id: int):
    """Ripristina lo stato precedente all'evento di cronologia indicato."""
    project_path = check_consent_and_project(project_id)
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT id, action, path, new_path, before_content, snapshot_ref "
            "FROM file_history WHERE id = ? AND project_id = ?",
            (history_id, project_id),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail="Evento di cronologia non trovato.")
    if not _history_can_restore(row):
        raise HTTPException(
            status_code=400,
            detail="Questo evento non dispone di uno snapshot ripristinabile.",
        )

    action = row["action"]
    rel = row["path"] or ""
    new_rel = row["new_path"]
    before = row["before_content"]

    if action == "created":
        target = resolve_project_file(project_path, rel)
        if not os.path.exists(target):
            return {
                "status": "Restored",
                "path": rel,
                "message": f"Il file '{rel}' è già assente.",
            }
        if not os.path.isfile(target):
            raise HTTPException(status_code=400, detail=f"'{rel}' non è un file eliminabile.")
        current = _read_text_best_effort(target)
        try:
            os.remove(target)
        except OSError as e:
            raise HTTPException(status_code=500, detail=f"Impossibile rimuovere il file: {e}")
        record_file_history(
            project_id,
            "restored",
            rel,
            source="restore",
            detail=f"Annullata creazione del file (evento #{history_id}).",
            before_content=current,
        )
        return {
            "status": "Restored",
            "path": rel,
            "message": f"Creazione di '{rel}' annullata (file rimosso).",
        }

    if action in ("modified", "deleted", "restored"):
        target = resolve_project_file(project_path, rel)
        if os.path.isdir(target):
            raise HTTPException(
                status_code=400,
                detail="Il percorso ripristinabile è occupato da una cartella.",
            )
        current = _read_text_best_effort(target) if os.path.isfile(target) else None

        if before is None:
            if action in ("modified", "deleted"):
                raise HTTPException(
                    status_code=400,
                    detail="Nessuna versione precedente disponibile per questo evento (file binario o non leggibile).",
                )
            # Un evento 'restored' con before None significa che prima del ripristino il file era assente
            if os.path.isfile(target):
                try:
                    os.remove(target)
                except OSError as e:
                    raise HTTPException(status_code=500, detail=f"Impossibile rimuovere il file: {e}")
                record_file_history(
                    project_id,
                    "restored",
                    rel,
                    source="restore",
                    detail=f"Annullato ripristino (evento #{history_id}).",
                    before_content=current,
                )
                return {
                    "status": "Restored",
                    "path": rel,
                    "message": f"Ripristino annullato: '{rel}' rimosso.",
                }
            return {
                "status": "Restored",
                "path": rel,
                "message": f"Il file '{rel}' è già assente.",
            }

        try:
            parent = os.path.dirname(target)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="\n") as f:
                f.write(before)
        except OSError as e:
            raise HTTPException(status_code=500, detail=f"Impossibile ripristinare il file: {e}")

        record_file_history(
            project_id,
            "restored",
            rel,
            source="restore",
            detail=f"Ripristinata versione precedente (evento #{history_id}).",
            before_content=current,
        )
        return {
            "status": "Restored",
            "path": rel,
            "message": f"File '{rel}' ripristinato alla versione precedente all'evento #{history_id}.",
        }

    if action in ("renamed", "folder_renamed"):
        if not new_rel:
            raise HTTPException(status_code=400, detail="Percorso di destinazione mancante.")
        old_path = resolve_project_file(project_path, rel)
        new_path = resolve_project_file(project_path, new_rel)
        if not os.path.exists(new_path):
            return {
                "status": "Restored",
                "path": rel,
                "message": f"Il percorso '{new_rel}' non esiste più: rinomina già annullata.",
            }
        if os.path.exists(old_path):
            raise HTTPException(
                status_code=400,
                detail=f"Impossibile annullare la rinomina: '{rel}' esiste già.",
            )
        try:
            os.rename(new_path, old_path)
        except OSError as e:
            raise HTTPException(status_code=500, detail=f"Impossibile annullare la rinomina: {e}")
        record_file_history(
            project_id,
            action,
            new_rel,
            new_path=rel,
            source="restore",
            detail=f"Rinomina annullata (evento #{history_id}).",
        )
        return {
            "status": "Restored",
            "path": rel,
            "message": f"Rinomina annullata: '{new_rel}' riportato a '{rel}'.",
        }

    if action == "folder_created":
        target = resolve_project_file(project_path, rel)
        if not os.path.exists(target):
            return {
                "status": "Restored",
                "path": rel,
                "message": f"La cartella '{rel}' è già assente.",
            }
        if not os.path.isdir(target):
            raise HTTPException(status_code=400, detail=f"'{rel}' non è una cartella.")
        if os.listdir(target):
            raise HTTPException(
                status_code=400,
                detail=f"La cartella '{rel}' non è vuota: elimina prima i file contenuti.",
            )
        try:
            os.rmdir(target)
        except OSError as e:
            raise HTTPException(status_code=500, detail=f"Impossibile rimuovere la cartella: {e}")
        record_file_history(
            project_id,
            "folder_deleted",
            rel,
            source="restore",
            detail=f"Annullata creazione cartella (evento #{history_id}).",
        )
        return {
            "status": "Restored",
            "path": rel,
            "message": f"Creazione della cartella '{rel}' annullata.",
        }

    if action == "folder_deleted":
        snapshot_ref = row["snapshot_ref"]
        if not snapshot_ref or not os.path.isfile(snapshot_ref):
            raise HTTPException(status_code=400, detail="Snapshot della cartella non disponibile.")
        target = resolve_project_file(project_path, rel)
        if os.path.exists(target):
            raise HTTPException(
                status_code=400,
                detail=f"Il percorso '{rel}' esiste già: spostalo o eliminalo prima del ripristino.",
            )
        try:
            parent = os.path.dirname(target)
            if parent:
                os.makedirs(parent, exist_ok=True)
            os.makedirs(target, exist_ok=True)
            shutil.unpack_archive(snapshot_ref, target, "zip")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Impossibile ripristinare la cartella: {e}")
        record_file_history(
            project_id,
            "folder_created",
            rel,
            source="restore",
            detail=f"Cartella ripristinata da snapshot (evento #{history_id}).",
        )
        return {
            "status": "Restored",
            "path": rel,
            "message": f"Cartella '{rel}' ripristinata con tutto il contenuto.",
        }

    raise HTTPException(status_code=400, detail="Evento non ripristinabile.")


@app.post("/api/project/{project_id}/folders/rename")
def rename_project_folder(project_id: int, payload: FolderRenameRequest = Body(...)):
    """Rinomina una cartella del progetto (richiede consenso e conferma dall'utente)."""
    project_path = check_consent_and_project(project_id)
    raw_path = (payload.path or "").strip()
    if not raw_path:
        raise HTTPException(status_code=400, detail="Percorso cartella mancante.")
    new_name = _validate_entry_name(payload.new_name)

    base = os.path.realpath(project_path)
    source = resolve_project_file(project_path, raw_path)
    if os.path.normcase(source) == os.path.normcase(base):
        raise HTTPException(status_code=400, detail="Non è possibile rinominare la cartella radice del progetto.")
    if not os.path.isdir(source):
        raise HTTPException(status_code=404, detail="Cartella non trovata.")

    old_name = os.path.basename(source)
    old_rel = os.path.relpath(source, base).replace("\\", "/")
    if new_name == old_name:
        return {
            "status": "Folder renamed",
            "old_path": old_rel,
            "new_path": old_rel,
            "message": f"La cartella ha già il nome '{new_name}'.",
        }

    parent = os.path.dirname(source)
    destination = os.path.join(parent, new_name)
    try:
        common = os.path.commonpath([base, os.path.realpath(destination)])
    except ValueError:
        raise HTTPException(status_code=400, detail="Percorso non consentito")
    if os.path.normcase(common) != os.path.normcase(base):
        raise HTTPException(status_code=400, detail="Percorso non consentito")

    same_location = (
        os.path.normcase(os.path.abspath(destination))
        == os.path.normcase(os.path.abspath(source))
    )
    if not same_location and os.path.exists(destination):
        raise HTTPException(
            status_code=400,
            detail=f"Esiste già un file o una cartella chiamata '{new_name}'.",
        )

    try:
        os.rename(source, destination)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Impossibile rinominare la cartella: {e}")

    new_rel = os.path.relpath(destination, base).replace("\\", "/")
    record_file_history(
        project_id,
        "folder_renamed",
        old_rel,
        new_path=new_rel,
        source="folder",
        detail=f"Cartella rinominata in '{new_rel}'.",
    )
    return {
        "status": "Folder renamed",
        "old_path": old_rel,
        "new_path": new_rel,
        "message": f"Cartella rinominata in '{new_rel}'.",
    }


@app.post("/api/project/{project_id}/folders/delete")
def delete_project_folder(project_id: int, payload: FolderDeleteRequest = Body(...)):
    """Elimina definitivamente una cartella del progetto e il suo contenuto (richiede consenso)."""
    project_path = check_consent_and_project(project_id)
    raw_path = (payload.path or "").strip()
    if not raw_path:
        raise HTTPException(status_code=400, detail="Percorso cartella mancante.")

    base = os.path.realpath(project_path)
    target = resolve_project_file(project_path, raw_path)
    if os.path.normcase(target) == os.path.normcase(base):
        raise HTTPException(status_code=400, detail="Non è possibile eliminare la cartella radice del progetto.")
    if not os.path.exists(target):
        raise HTTPException(status_code=404, detail="Cartella non trovata.")
    if not os.path.isdir(target) or os.path.islink(target):
        raise HTTPException(status_code=400, detail="Il percorso selezionato non è una cartella eliminabile.")

    normalized_real = os.path.normcase(os.path.normpath(target))
    _drive, tail = os.path.splitdrive(target)
    home_path = os.path.normcase(os.path.normpath(os.path.realpath(os.path.expanduser("~"))))
    if tail in ("", os.sep) or normalized_real == home_path:
        raise HTTPException(
            status_code=400,
            detail="Eliminazione rifiutata: la cartella corrisponde a una radice di disco o alla cartella utente.",
        )

    app_dir = os.path.realpath(config._BACKEND_DIR)
    try:
        if os.path.normcase(os.path.commonpath([normalized_real, os.path.normcase(app_dir)])) == normalized_real:
            raise HTTPException(
                status_code=400,
                detail="Eliminazione rifiutata: la cartella contiene l'applicazione LocalForge.",
            )
    except ValueError:
        pass

    rel_path = os.path.relpath(target, base).replace("\\", "/")
    snapshot_ref = _create_folder_snapshot(project_id, target)
    try:
        shutil.rmtree(target)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Impossibile eliminare la cartella: {e}")

    record_file_history(
        project_id,
        "folder_deleted",
        rel_path,
        source="folder",
        detail="Cartella eliminata con tutto il contenuto.",
        snapshot_ref=snapshot_ref,
    )
    return {
        "status": "Folder deleted",
        "path": rel_path,
        "message": f"Cartella '{rel_path}' eliminata definitivamente dal disco.",
    }


@app.post("/api/project/{project_id}/files/create")
def create_project_file(project_id: int, payload: FileCreateRequest = Body(...)):
    """Crea un nuovo file (vuoto o con contenuto) nella cartella indicata."""
    project_path = check_consent_and_project(project_id)
    filename = _validate_entry_name(payload.filename)
    parent = resolve_project_folder(project_path, payload.folder or "")
    full_path = os.path.join(parent, filename)
    base = os.path.realpath(project_path)
    try:
        common = os.path.commonpath([base, os.path.realpath(full_path)])
    except ValueError:
        raise HTTPException(status_code=400, detail="Percorso non consentito")
    if os.path.normcase(common) != os.path.normcase(base):
        raise HTTPException(status_code=400, detail="Percorso non consentito")
    if os.path.exists(full_path):
        raise HTTPException(
            status_code=400, detail=f"Esiste già un file o una cartella chiamata '{filename}'."
        )
    try:
        os.makedirs(parent, exist_ok=True)
        with open(full_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(payload.content or "")
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Impossibile creare il file: {e}")

    rel_path = os.path.relpath(full_path, base).replace("\\", "/")
    record_file_history(
        project_id,
        "created",
        rel_path,
        source="ui",
        detail="File creato dalla UI.",
        before_content=None,
    )
    return {
        "status": "File created",
        "path": rel_path,
        "message": f"File '{rel_path}' creato.",
    }


@app.post("/api/project/{project_id}/folders/create")
def create_project_folder(project_id: int, payload: FolderCreateRequest = Body(...)):
    """Crea una nuova cartella nella cartella indicata."""
    project_path = check_consent_and_project(project_id)
    name = _validate_entry_name(payload.name)
    parent = resolve_project_folder(project_path, payload.parent or "")
    full_path = os.path.join(parent, name)
    base = os.path.realpath(project_path)
    try:
        common = os.path.commonpath([base, os.path.realpath(full_path)])
    except ValueError:
        raise HTTPException(status_code=400, detail="Percorso non consentito")
    if os.path.normcase(common) != os.path.normcase(base):
        raise HTTPException(status_code=400, detail="Percorso non consentito")
    if os.path.exists(full_path):
        raise HTTPException(
            status_code=400, detail=f"Esiste già un file o una cartella chiamata '{name}'."
        )
    try:
        os.makedirs(full_path, exist_ok=True)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Impossibile creare la cartella: {e}")

    rel_path = os.path.relpath(full_path, base).replace("\\", "/")
    record_file_history(
        project_id,
        "folder_created",
        rel_path,
        source="ui",
        detail="Cartella creata dalla UI.",
    )
    return {
        "status": "Folder created",
        "path": rel_path,
        "message": f"Cartella '{rel_path}' creata.",
    }


@app.post("/api/project/{project_id}/files/rename")
def rename_project_file(project_id: int, payload: FileRenameRequest = Body(...)):
    """Rinomina un file mantenendolo nella stessa cartella."""
    project_path = check_consent_and_project(project_id)
    raw_path = (payload.path or "").strip()
    if not raw_path:
        raise HTTPException(status_code=400, detail="Percorso file mancante.")
    new_name = _validate_entry_name(payload.new_name)
    base = os.path.realpath(project_path)
    source = resolve_project_file(project_path, raw_path)
    if not os.path.isfile(source):
        raise HTTPException(status_code=404, detail="File non trovato.")

    old_name = os.path.basename(source)
    old_rel = os.path.relpath(source, base).replace("\\", "/")
    if new_name == old_name:
        return {
            "status": "File renamed",
            "old_path": old_rel,
            "new_path": old_rel,
            "message": f"Il file ha già il nome '{new_name}'.",
        }

    parent = os.path.dirname(source)
    destination = os.path.join(parent, new_name)
    try:
        common = os.path.commonpath([base, os.path.realpath(destination)])
    except ValueError:
        raise HTTPException(status_code=400, detail="Percorso non consentito")
    if os.path.normcase(common) != os.path.normcase(base):
        raise HTTPException(status_code=400, detail="Percorso non consentito")
    same_location = os.path.normcase(os.path.abspath(destination)) == os.path.normcase(
        os.path.abspath(source)
    )
    if not same_location and os.path.exists(destination):
        raise HTTPException(
            status_code=400,
            detail=f"Esiste già un file o una cartella chiamata '{new_name}'.",
        )
    try:
        os.rename(source, destination)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Impossibile rinominare il file: {e}")

    new_rel = os.path.relpath(destination, base).replace("\\", "/")
    record_file_history(
        project_id,
        "renamed",
        old_rel,
        new_path=new_rel,
        source="ui",
        detail=f"File rinominato in '{new_rel}'.",
    )
    return {
        "status": "File renamed",
        "old_path": old_rel,
        "new_path": new_rel,
        "message": f"File rinominato in '{new_rel}'.",
    }


@app.post("/api/project/{project_id}/files/delete")
def delete_project_file(project_id: int, payload: FileDeleteRequest = Body(...)):
    """Elimina un file dal progetto conservandone lo snapshot per il ripristino."""
    project_path = check_consent_and_project(project_id)
    raw_path = (payload.path or "").strip()
    if not raw_path:
        raise HTTPException(status_code=400, detail="Percorso file mancante.")
    base = os.path.realpath(project_path)
    target = resolve_project_file(project_path, raw_path)
    if not os.path.exists(target):
        raise HTTPException(status_code=404, detail="File non trovato.")
    if not os.path.isfile(target) or os.path.islink(target):
        raise HTTPException(status_code=400, detail="Il percorso selezionato non è un file eliminabile.")
    rel_path = os.path.relpath(target, base).replace("\\", "/")
    before_content = _read_text_best_effort(target)
    try:
        os.remove(target)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Impossibile eliminare il file: {e}")
    record_file_history(
        project_id,
        "deleted",
        rel_path,
        source="ui",
        detail="File eliminato dalla UI.",
        before_content=before_content,
    )
    return {
        "status": "File deleted",
        "path": rel_path,
        "message": f"File '{rel_path}' eliminato.",
    }


@app.get("/api/project/{project_id}/search")
def search_project(project_id: int, q: str = ""):
    """Cerca file per nome e testo nel contenuto del progetto."""
    project_path = check_consent_and_project(project_id)
    query = (q or "").strip()
    if len(query) < 2:
        return {"query": query, "file_matches": [], "content_matches": []}

    base = os.path.realpath(project_path)
    if not os.path.isdir(base):
        return {"query": query, "file_matches": [], "content_matches": []}

    skipped_dirs = {
        "node_modules",
        "__pycache__",
        "venv",
        ".venv",
        "dist",
        "build",
        ".next",
        ".cache",
    }
    query_lower = query.lower()
    file_matches = []
    content_matches = []
    max_file_matches = 100
    max_content_matches = 200
    max_matches_per_file = 20
    max_file_size = 1_000_000

    try:
        for root, dirs, files in os.walk(base):
            dirs[:] = sorted(
                d for d in dirs if not d.startswith(".") and d not in skipped_dirs
            )
            files.sort(key=str.lower)
            for fname in files:
                full = os.path.join(root, fname)
                try:
                    rel = os.path.relpath(full, base).replace("\\", "/")
                except ValueError:
                    continue

                if len(file_matches) < max_file_matches and (
                    query_lower in fname.lower() or query_lower in rel.lower()
                ):
                    file_matches.append({"path": rel, "name": fname, "type": "file"})

                if len(content_matches) >= max_content_matches:
                    continue
                try:
                    if not os.path.isfile(full) or os.path.getsize(full) > max_file_size:
                        continue
                    with open(full, "rb") as fh:
                        sample = fh.read(1024)
                    if b"\x00" in sample:
                        continue
                    with open(full, encoding="utf-8", errors="replace") as fh:
                        text = fh.read()
                except OSError:
                    continue

                found_in_file = 0
                for line_number, line in enumerate(text.splitlines(), start=1):
                    if query_lower in line.lower():
                        content_matches.append(
                            {
                                "path": rel,
                                "line": line_number,
                                "text": line.strip()[:240],
                            }
                        )
                        found_in_file += 1
                        if (
                            found_in_file >= max_matches_per_file
                            or len(content_matches) >= max_content_matches
                        ):
                            break
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Errore durante la ricerca: {e}")

    return {
        "query": query,
        "file_matches": file_matches,
        "content_matches": content_matches,
    }
