"""Istanza FastAPI e middleware di accesso locale."""

from core.security import LocalAccessMiddleware, get_allowed_origins
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# Solo origini/localhost fidati: evita che pagine web esterne leggano o scrivano i file del progetto.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
# Aggiunto per ultimo: Starlette lo esegue come middleware più esterno.
app.add_middleware(LocalAccessMiddleware)
