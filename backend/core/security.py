"""Controlli di sicurezza di base per LocalForge.

- Limitazione di origine/host e token opzionale per le richieste HTTP locali.
- Cifratura delle chiavi API a riposo tramite DPAPI (Windows), senza dipendenze esterne.
"""

import base64
import ctypes
import hmac
import logging
import os
from typing import List, Optional
from urllib.parse import parse_qsl, urlparse

from fastapi.responses import JSONResponse

logger = logging.getLogger("localforge.security")

DPAPI_PREFIX = "dpapi:v1:"

DEFAULT_ORIGINS = (
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)
DEFAULT_HOSTS = ("localhost", "127.0.0.1", "::1")


def _env_list(name: str) -> List[str]:
    raw = os.environ.get(name, "")
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]


def get_allowed_origins() -> List[str]:
    """Origini autorizzate a chiamare le API (same-origin + dev server di default)."""
    configured = _env_list("LOCALFORGE_ALLOWED_ORIGINS")
    return configured if configured else list(DEFAULT_ORIGINS)


def get_allowed_hosts() -> List[str]:
    """Host autorizzati (difesa contro DNS-rebinding e richieste da altri PC)."""
    configured = [host.lower() for host in _env_list("LOCALFORGE_ALLOWED_HOSTS")]
    return configured if configured else list(DEFAULT_HOSTS)


def get_auth_token() -> str:
    """Token opzionale richiesto su tutte le richieste HTTP se impostato nell'ambiente."""
    return os.environ.get("LOCALFORGE_AUTH_TOKEN", "").strip()


def _request_token(headers: dict) -> str:
    header_token = headers.get(b"x-localforge-token", b"").decode("latin-1").strip()
    if header_token:
        return header_token
    authorization = headers.get(b"authorization", b"").decode("latin-1").strip()
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def _query_token(scope: dict) -> str:
    """Token in query string: usato dai WebSocket, che non possono inviare header custom."""
    query = (scope.get("query_string") or b"").decode("latin-1")
    for key, value in parse_qsl(query, keep_blank_values=True):
        if key == "token":
            return value.strip()
    return ""


def _scope_security_error(scope: dict, allow_query_token: bool = False) -> Optional[tuple[int, str]]:
    """Restituisce (status, dettaglio) se host/origine/token non sono autorizzati."""
    headers = dict(scope.get("headers") or [])
    allowed_origins = get_allowed_origins()
    allowed_hosts = get_allowed_hosts()

    host_header = headers.get(b"host", b"").decode("latin-1").strip()
    hostname = (urlparse(f"http://{host_header}").hostname or "").lower() if host_header else ""
    if hostname not in allowed_hosts:
        return 403, "Host non autorizzato."

    origin = headers.get(b"origin", b"").decode("latin-1").strip().rstrip("/")
    if origin and origin.lower() not in [item.lower() for item in allowed_origins]:
        return 403, "Origine non autorizzata."

    token = get_auth_token()
    if token:
        provided = _request_token(headers)
        if not provided and allow_query_token:
            provided = _query_token(scope)
        if not hmac.compare_digest(provided.encode("utf-8"), token.encode("utf-8")):
            return 401, "Token di accesso mancante o non valido."
    return None


class LocalAccessMiddleware:
    """Rifiuta richieste da origini/host non fidati e verifica il token se configurato.

    Deve essere aggiunto *dopo* CORSMiddleware in modo da essere il primo a
    intercettare la richiesta (Starlette esegue il middleware aggiunto per ultimo
    come più esterno).
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        scope_type = scope.get("type")
        if scope_type == "websocket":
            error = _scope_security_error(scope, allow_query_token=True)
            if error is not None:
                _, detail = error
                await send(
                    {
                        "type": "websocket.close",
                        "code": 1008,
                        "reason": detail[:120],
                    }
                )
                return
            await self.app(scope, receive, send)
            return
        if scope_type != "http":
            await self.app(scope, receive, send)
            return

        error = _scope_security_error(scope)
        if error is not None:
            status, detail = error
            await JSONResponse(
                status_code=status,
                content={"detail": detail},
            )(scope, receive, send)
            return

        await self.app(scope, receive, send)


# --- DPAPI (Windows) per la cifratura delle chiavi API a riposo ---

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.c_void_p)]


def _crypt32():
    if os.name != "nt":
        return None, None
    try:
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        blob_ptr = ctypes.POINTER(_DATA_BLOB)
        crypt32.CryptProtectData.argtypes = [
            blob_ptr, ctypes.c_wchar_p, blob_ptr, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_uint32, blob_ptr,
        ]
        crypt32.CryptProtectData.restype = ctypes.c_int
        crypt32.CryptUnprotectData.argtypes = [
            blob_ptr, ctypes.POINTER(ctypes.c_wchar_p), blob_ptr, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_uint32, blob_ptr,
        ]
        crypt32.CryptUnprotectData.restype = ctypes.c_int
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        return crypt32, kernel32
    except (OSError, AttributeError) as exc:
        logger.warning("DPAPI non disponibile: %s", exc)
        return None, None


def _dpapi_protect(raw: bytes) -> Optional[bytes]:
    crypt32, kernel32 = _crypt32()
    if crypt32 is None:
        return None
    in_buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = _DATA_BLOB(len(raw), ctypes.cast(in_buf, ctypes.c_void_p))
    out_blob = _DATA_BLOB()
    ok = crypt32.CryptProtectData(
        ctypes.byref(in_blob), None, None, None, None, 0x1, ctypes.byref(out_blob)
    )
    if not ok:
        logger.warning("CryptProtectData fallita (errore %s)", ctypes.get_last_error())
        return None
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(blob: bytes) -> Optional[bytes]:
    crypt32, kernel32 = _crypt32()
    if crypt32 is None:
        return None
    in_buf = ctypes.create_string_buffer(blob, len(blob))
    in_blob = _DATA_BLOB(len(blob), ctypes.cast(in_buf, ctypes.c_void_p))
    out_blob = _DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob), None, None, None, None, 0x1, ctypes.byref(out_blob)
    )
    if not ok:
        logger.warning("CryptUnprotectData fallita (errore %s)", ctypes.get_last_error())
        return None
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def encrypt_secret(value: str) -> str:
    """Cifra una chiave API con DPAPI; su piattaforme senza DPAPI lascia il valore invariato."""
    if not value:
        return ""
    if value.startswith(DPAPI_PREFIX):
        return value
    protected = _dpapi_protect(value.encode("utf-8"))
    if protected is None:
        if os.name == "nt":
            logger.warning("Impossibile cifrare la chiave API: salvata in chiaro.")
        return value
    return DPAPI_PREFIX + base64.b64encode(protected).decode("ascii")


def decrypt_secret(stored: str) -> str:
    """Decifra una chiave API precedentemente protetta; compatibile con chiavi in chiaro legacy."""
    if not stored:
        return ""
    if not stored.startswith(DPAPI_PREFIX):
        return stored
    try:
        protected = base64.b64decode(stored[len(DPAPI_PREFIX):], validate=True)
    except (ValueError, base64.binascii.Error):
        logger.warning("Blob DPAPI non valido.")
        return ""
    raw = _dpapi_unprotect(protected)
    if raw is None:
        return ""
    return raw.decode("utf-8", errors="replace")
