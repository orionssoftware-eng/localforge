"""Shim di compatibilità: l'implementazione è in core/security.py."""

from core.security import (
    DEFAULT_HOSTS,
    DEFAULT_ORIGINS,
    DPAPI_PREFIX,
    LocalAccessMiddleware,
    decrypt_secret,
    encrypt_secret,
    get_allowed_hosts,
    get_allowed_origins,
    get_auth_token,
)

__all__ = [
    "DEFAULT_HOSTS",
    "DEFAULT_ORIGINS",
    "DPAPI_PREFIX",
    "LocalAccessMiddleware",
    "decrypt_secret",
    "encrypt_secret",
    "get_allowed_hosts",
    "get_allowed_origins",
    "get_auth_token",
]
