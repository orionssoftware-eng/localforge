"""Incrementa la versione applicazione salvata nel DB.

Usato dal git hook post-commit (githooks/post-commit) e utilizzabile anche
manualmente: python backend/bump_version.py
"""
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "project_metadata.db")


def increment_version(version: str) -> str:
    parts = (version or "1.0.0").split(".")
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return f"{version}.1"
    while len(numbers) < 3:
        numbers.append(0)
    numbers[2] += 1
    return ".".join(str(n) for n in numbers[:3])


def bump_version() -> str:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS app_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            version TEXT NOT NULL
        )
        """
    )
    cursor.execute("INSERT OR IGNORE INTO app_state (id, version) VALUES (1, '1.0.0')")
    current = cursor.execute("SELECT version FROM app_state WHERE id = 1").fetchone()[0]
    new_version = increment_version(current)
    cursor.execute(
        "INSERT OR REPLACE INTO app_state (id, version) VALUES (1, ?)",
        (new_version,)
    )
    conn.commit()
    conn.close()
    return new_version


if __name__ == "__main__":
    print(bump_version())
