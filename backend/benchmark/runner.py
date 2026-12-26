"""Esecuzione e persistenza dei benchmark di performance dei modelli."""

from __future__ import annotations

import json
import time
from typing import Optional

from agents.streaming import stream_agent_events
from core.db import _now_iso, get_db_connection

from benchmark.hardware import get_hardware_profile

DEFAULT_PROMPT = (
    "Scrivi una breve funzione Python che calcola la somma dei numeri pari in una lista "
    "e spiega il funzionamento in due frasi."
)
MAX_PROMPT_CHARS = 4000
MIN_MAX_TOKENS = 16
MAX_MAX_TOKENS = 512
DEFAULT_MAX_TOKENS = 128
MAX_RUN_LIMIT = 100


def _row_to_dict(row) -> dict:
    return {
        "id": row["id"],
        "engine": row["engine"],
        "model": row["model"],
        "status": row["status"],
        "prompt": row["prompt"],
        "metrics": json.loads(row["metrics_json"]) if row["metrics_json"] else None,
        "hardware": json.loads(row["hardware_json"]) if row["hardware_json"] else None,
        "error": row["error"],
        "created_at": row["created_at"],
    }


def _save_run(record: dict) -> dict:
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO benchmark_runs "
            "(engine, model, status, prompt, metrics_json, hardware_json, error, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record["engine"],
                record["model"],
                record["status"],
                record["prompt"],
                json.dumps(record["metrics"], ensure_ascii=False) if record["metrics"] else None,
                json.dumps(record["hardware"], ensure_ascii=False) if record["hardware"] else None,
                record["error"],
                record["created_at"],
            ),
        )
        run_id = cursor.lastrowid
        conn.commit()
    finally:
        conn.close()
    record["id"] = run_id
    return record


def list_benchmark_runs(limit: int = 50) -> list[dict]:
    """Restituisce gli ultimi benchmark salvati, dal più recente."""
    limit = max(1, min(int(limit), MAX_RUN_LIMIT))
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM benchmark_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_dict(row) for row in rows]


def delete_benchmark_runs() -> int:
    """Cancella lo storico dei benchmark e restituisce il numero di righe rimosse."""
    conn = get_db_connection()
    try:
        cursor = conn.execute("DELETE FROM benchmark_runs")
        deleted = cursor.rowcount
        conn.commit()
    finally:
        conn.close()
    return deleted


def _finalize_metrics(metrics: dict, chunks: int, chars: int, first_token_ms: Optional[float]) -> dict:
    elapsed_ms = metrics.get("elapsed_ms") or 0
    tokens = metrics.get("eval_count") or chunks
    if metrics.get("tokens_per_second") is not None:
        metrics["tps_source"] = "provider"
    elif tokens and elapsed_ms > 0:
        metrics["tokens_per_second"] = round(tokens / (elapsed_ms / 1000), 2)
        metrics["tps_source"] = "estimated"
    metrics["chunks"] = chunks
    metrics["response_chars"] = chars
    if first_token_ms is not None:
        metrics.setdefault("first_token_ms", first_token_ms)
    return metrics


def run_benchmark(
    engine: str = "ollama",
    model: Optional[str] = None,
    prompt: Optional[str] = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    timeout: int = 300,
    save: bool = True,
) -> dict:
    """Esegue un benchmark su un modello e registra hardware + metriche nel DB.

    Restituisce un dizionario con `id`, `engine`, `model`, `status`, `metrics`,
    `hardware`, `error`, `prompt` e `created_at`.
    """
    effective_prompt = (prompt or DEFAULT_PROMPT).strip()
    if not effective_prompt:
        effective_prompt = DEFAULT_PROMPT
    if len(effective_prompt) > MAX_PROMPT_CHARS:
        effective_prompt = effective_prompt[:MAX_PROMPT_CHARS]
    try:
        max_tokens = int(max_tokens)
    except (TypeError, ValueError):
        max_tokens = DEFAULT_MAX_TOKENS
    max_tokens = max(MIN_MAX_TOKENS, min(max_tokens, MAX_MAX_TOKENS))

    hardware = get_hardware_profile()
    started = time.perf_counter()
    events = list(
        stream_agent_events(
            effective_prompt,
            engine=engine,
            model=model,
            timeout=timeout,
            max_tokens=max_tokens,
        )
    )
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

    resolved_engine = (engine or "ollama").strip().lower()
    resolved_model = model
    chunks = 0
    chars = 0
    first_token_ms = None
    metrics = {}
    error = None
    for event in events:
        kind = event.get("type")
        if kind == "meta":
            resolved_engine = event.get("engine") or resolved_engine
            resolved_model = event.get("model") or resolved_model
        elif kind == "token":
            content = event.get("content") or ""
            if content:
                chunks += 1
                chars += len(content)
                if first_token_ms is None:
                    first_token_ms = round((time.perf_counter() - started) * 1000, 1)
        elif kind == "done":
            metrics = dict(event.get("metrics") or {})
        elif kind == "error":
            error = event.get("error") or "Errore sconosciuto durante il benchmark."

    if error is None and not metrics:
        error = "Il modello non ha restituito metriche di completamento."

    metrics.setdefault("elapsed_ms", elapsed_ms)
    if error is None:
        metrics = _finalize_metrics(metrics, chunks, chars, first_token_ms)

    record = {
        "engine": resolved_engine,
        "model": resolved_model or "(auto)",
        "status": "error" if error else "ok",
        "prompt": effective_prompt,
        "metrics": metrics,
        "hardware": hardware,
        "error": error,
        "created_at": _now_iso(),
    }
    return _save_run(record) if save else record
