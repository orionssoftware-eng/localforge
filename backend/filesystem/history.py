"""Filesystem Module: cronologia modifiche, snapshot ZIP e ripristino."""

import os
import shutil
import uuid
from typing import Optional

import core.config as config


def _create_folder_snapshot(project_id: int, target_dir: str) -> Optional[str]:
    """Crea uno snapshot ZIP di una cartella prima dell'eliminazione (per il ripristino)."""
    try:
        snap_dir = os.path.join(config.SNAPSHOTS_DIR, f"project_{project_id}")
        os.makedirs(snap_dir, exist_ok=True)
        base_name = os.path.join(snap_dir, f"folder_{uuid.uuid4().hex[:12]}")
        return shutil.make_archive(base_name, "zip", root_dir=target_dir)
    except Exception as e:
        print(f"Avviso: impossibile creare lo snapshot della cartella: {e}")
        return None


def _history_can_restore(row) -> bool:
    action = row["action"]
    if action in ("created", "folder_created"):
        return bool(row["path"])
    if action in ("modified", "deleted"):
        return row["before_content"] is not None
    if action == "restored":
        return bool(row["path"])
    if action in ("renamed", "folder_renamed"):
        return bool(row["path"] and row["new_path"])
    if action == "folder_deleted":
        return bool(row["snapshot_ref"])
    return False
