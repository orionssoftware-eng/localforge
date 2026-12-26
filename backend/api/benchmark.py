"""API REST: profilo hardware e benchmark dei modelli (P3)."""

from __future__ import annotations

from typing import Optional

from benchmark.hardware import get_hardware_profile
from benchmark.runner import (
    DEFAULT_MAX_TOKENS,
    delete_benchmark_runs,
    list_benchmark_runs,
    run_benchmark,
)
from fastapi import Body, Query
from pydantic import BaseModel, Field

from api.app import app


class BenchmarkRunRequest(BaseModel):
    engine: str = "ollama"
    model: Optional[str] = None
    prompt: Optional[str] = None
    max_tokens: int = Field(default=DEFAULT_MAX_TOKENS, ge=16, le=512)


@app.get("/api/benchmark/hardware")
def benchmark_hardware():
    """Restituisce CPU, RAM, GPU e piattaforma rilevati sul server locale."""
    return get_hardware_profile()


@app.post("/api/benchmark/run")
def benchmark_run(payload: BenchmarkRunRequest = Body(...)):
    """Esegue un benchmark sul modello selezionato e salva le metriche nel DB."""
    return run_benchmark(
        engine=payload.engine,
        model=payload.model,
        prompt=payload.prompt,
        max_tokens=payload.max_tokens,
    )


@app.get("/api/benchmark/runs")
def benchmark_runs(limit: int = Query(default=50, ge=1, le=100)):
    """Restituisce lo storico dei benchmark eseguiti."""
    return {"runs": list_benchmark_runs(limit=limit)}


@app.delete("/api/benchmark/runs")
def benchmark_runs_clear():
    """Cancella lo storico dei benchmark."""
    deleted = delete_benchmark_runs()
    return {"status": "Benchmark history cleared", "deleted": deleted}
