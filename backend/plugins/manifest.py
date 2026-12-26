"""Validazione dei manifest dichiarativi dei plugin (nessun codice caricato)."""

from __future__ import annotations

import ipaddress
import json
import re
from typing import Literal, Optional
from urllib.parse import urlparse

import core.config as config
from core.security import encrypt_secret
from pydantic import BaseModel, Field, field_validator

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,48}$")
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$")
_BLOCKED_HOSTS = {"169.254.169.254", "metadata.google.internal", "metadata", "0.0.0.0"}


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return slug[:49]


def validate_plugin_url(raw_url: str) -> str:
    """Consente solo http(s) e blocca URL ambigui o endpoint cloud metadata."""
    url = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("L'endpoint del plugin deve usare http o https.")
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("L'endpoint del plugin non deve contenere credenziali, query o frammenti.")
    host = parsed.hostname.lower()
    if host in _BLOCKED_HOSTS:
        raise ValueError("Endpoint non consentito dalla policy di sicurezza.")
    port = parsed.port  # può sollevare ValueError per porte non valide
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("Porta non valida.")

    is_local = host in ("localhost",) or host.endswith(".local")
    if not is_local:
        try:
            ip = ipaddress.ip_address(host)
            is_local = ip.is_loopback or ip.is_private
        except ValueError:
            is_local = False
    if parsed.scheme == "http" and not is_local:
        raise ValueError("Gli endpoint remoti devono usare https.")
    return url


class PluginManifest(BaseModel):
    """Schema dichiarativo di un plugin agente di terze parti."""

    plugin_id: Optional[str] = None
    name: str = Field(min_length=2, max_length=80)
    version: str = Field(default="1.0.0", max_length=32)
    description: str = Field(default="", max_length=500)
    kind: Literal["openai_compatible", "ollama_compatible"] = "openai_compatible"
    base_url: str = Field(max_length=500)
    model: str = Field(min_length=1, max_length=120)
    api_key: Optional[str] = Field(default=None, max_length=512)
    capabilities: list[str] = Field(default_factory=list)
    timeout: int = Field(default=config.PLUGIN_DEFAULT_TIMEOUT_SEC, ge=1, le=config.PLUGIN_MAX_TIMEOUT_SEC)
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Il nome del plugin è obbligatorio.")
        return cleaned

    @field_validator("version")
    @classmethod
    def _check_version(cls, value: str) -> str:
        cleaned = value.strip()
        if not _VERSION_RE.match(cleaned):
            raise ValueError("Versione non valida: usa semantic versioning (es. 1.0.0).")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        return validate_plugin_url(value)

    @field_validator("model")
    @classmethod
    def _clean_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Il modello del plugin è obbligatorio.")
        return cleaned

    @field_validator("capabilities")
    @classmethod
    def _check_capabilities(cls, values: list[str]) -> list[str]:
        unknown = [item for item in values if item not in config.PLUGIN_CAPABILITIES]
        if unknown:
            raise ValueError(f"Capacità non supportate: {', '.join(unknown)}.")
        return sorted(set(values))

    def resolved_id(self) -> str:
        candidate = (self.plugin_id or "").strip().lower() or _slugify(self.name)
        if not _ID_RE.match(candidate):
            raise ValueError("Identificativo plugin non valido (usa lettere minuscole, cifre, '-' o '_').")
        return candidate

    def capabilities_map(self) -> dict:
        return {name: name in self.capabilities for name in config.PLUGIN_CAPABILITIES}

    def to_record(self) -> dict:
        return {
            "plugin_id": self.resolved_id(),
            "name": self.name,
            "version": self.version,
            "description": self.description.strip(),
            "kind": self.kind,
            "base_url": self.base_url,
            "model": self.model,
            "api_key": encrypt_secret((self.api_key or "").strip()),
            "capabilities_json": json.dumps(self.capabilities_map()),
            "timeout": self.timeout,
            "enabled": 1 if self.enabled else 0,
        }
