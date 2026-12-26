"""Agent Integration Module: dispatch unificato verso i motori supportati."""

from typing import Optional

from plugins.runner import call_plugin_agent

from agents.cloud import call_cloud_agent
from agents.magnitude import call_magnitude_agent
from agents.ollama import call_ollama_agent
from agents.tools import _agent_error_result


def call_local_agent(
    query: str,
    project_path: str,
    engine: str = "ollama",
    model: Optional[str] = None,
    project_id: Optional[int] = None,
    approval_mode: bool = True,
) -> dict:
    """Chiama l'agente selezionato (locale o cloud) con accesso ai tool per leggere/scrivere file nel progetto."""
    engine_name = (engine or "ollama").strip().lower()
    print(f"Invio query all'agente '{engine_name}' (modello: {model or 'auto'}) in contesto '{project_path}'...")

    if engine_name == "magnitude":
        return call_magnitude_agent(
            query, project_path, model, project_id=project_id, approval_mode=approval_mode
        )

    if engine_name.startswith("cloud:"):
        return call_cloud_agent(
            query, project_path, engine_name, model, project_id=project_id, approval_mode=approval_mode
        )

    if engine_name.startswith("plugin:"):
        return call_plugin_agent(
            query, project_path, engine_name, model, project_id=project_id, approval_mode=approval_mode
        )

    if engine_name != "ollama":
        return _agent_error_result(
            f"Errore: motore agente '{engine_name}' non supportato. Usa 'ollama', 'magnitude', un'AI cloud o un plugin configurato.",
            engine_name,
            model,
        )

    return call_ollama_agent(
        query, project_path, model, project_id=project_id, approval_mode=approval_mode
    )
