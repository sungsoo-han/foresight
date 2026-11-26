"""Who may call what (QC finding 4).

- CORS: only the Tauri webview and the Vite dev server by default; FORECAST_ALLOWED_ORIGINS (comma list) adds
  origins for the hosted website.
- POST routes (refresh, manual inputs, accepting notices) need `Authorization: Bearer <token>` when
  FORECAST_ENGINE_TOKEN is set (the Tauri shell sets a random one per launch).
- FORECAST_READ_ONLY=1 turns every POST route off (public website: the server refreshes on its own schedule)."""
from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException

DEFAULT_ORIGINS = [
    "tauri://localhost", "http://tauri.localhost", "https://tauri.localhost",
    "http://localhost:5173", "http://127.0.0.1:5173",
]


def allowed_origins() -> list[str]:
    extra = [o.strip().rstrip("/") for o in os.environ.get("FORECAST_ALLOWED_ORIGINS", "").split(",") if o.strip()]
    return DEFAULT_ORIGINS + extra


def read_only() -> bool:
    return os.environ.get("FORECAST_READ_ONLY", "").lower() in ("1", "true", "yes")


def require_writer(authorization: str | None = Header(default=None)) -> None:
    if read_only():
        raise HTTPException(status_code=403, detail="This engine is read-only.")
    token = os.environ.get("FORECAST_ENGINE_TOKEN")
    if not token:
        return
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied, token):
        raise HTTPException(status_code=401, detail="Missing or wrong engine token.")
