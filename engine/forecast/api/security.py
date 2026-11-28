"""Who may call what (QC finding 4).

- CORS: only the Tauri webview and the Vite dev server by default; FORECAST_ALLOWED_ORIGINS (comma list) adds
  origins for the hosted website.
- POST routes (refresh, manual inputs, accepting notices) need `Authorization: Bearer <token>` when
  FORECAST_ENGINE_TOKEN is set (the Tauri shell sets a random one per launch).
- FORECAST_READ_ONLY=1 turns every POST route off (public website: the server refreshes on its own schedule)."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time

from fastapi import Header, HTTPException, Request

from ..config_loader import api_key

DEFAULT_ORIGINS = [
    "tauri://localhost", "http://tauri.localhost", "https://tauri.localhost",
    "http://localhost:5173", "http://127.0.0.1:5173",
]

_ADMIN_FAILS: dict[str, list[float]] = {}
_ADMIN_LOCK = threading.Lock()
_ADMIN_WINDOW_S = 15 * 60
_ADMIN_MAX_FAILS = 5


def allowed_origins() -> list[str]:
    extra = [o.strip().rstrip("/") for o in os.environ.get("FORECAST_ALLOWED_ORIGINS", "").split(",") if o.strip()]
    return DEFAULT_ORIGINS + extra


def read_only() -> bool:
    return os.environ.get("FORECAST_READ_ONLY", "").lower() in ("1", "true", "yes")


def hash_admin_password(password: str) -> str:
    """Create a salted scrypt hash string suitable for FORECAST_ADMIN_PASSWORD_HASH (never stored in the repo)."""
    salt = secrets.token_hex(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt}${dk.hex()}"


def _verify_hash(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=len(expected))
    return hmac.compare_digest(dk, expected)


def admin_password() -> str | None:
    pw = (api_key("FORECAST_ADMIN_PASSWORD") or "").strip()
    return pw or None


def admin_password_hash() -> str | None:
    h = (api_key("FORECAST_ADMIN_PASSWORD_HASH") or "").strip()
    return h or None


def has_admin_password() -> bool:
    return admin_password_hash() is not None or admin_password() is not None


def reset_admin_failures() -> None:
    with _ADMIN_LOCK:
        _ADMIN_FAILS.clear()


def require_writer(authorization: str | None = Header(default=None)) -> None:
    if read_only():
        raise HTTPException(status_code=403, detail="This engine is read-only.")
    token = os.environ.get("FORECAST_ENGINE_TOKEN")
    if not token:
        return
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied, token):
        raise HTTPException(status_code=401, detail="Missing or wrong engine token.")


def require_direct_refresh(authorization: str | None = Header(default=None)) -> None:
    """Direct manual refresh is allowed only when writable and no admin password is configured."""
    require_writer(authorization)
    if has_admin_password():
        raise HTTPException(status_code=403, detail="Manual refresh requires the admin password.")


def require_admin(request: Request, authorization: str | None = Header(default=None)) -> None:
    """Password check for emergency refreshes (works even in read-only mode), with per-IP brute-force throttling."""
    pw_hash = admin_password_hash()
    pw = admin_password()
    if not pw_hash and not pw:
        raise HTTPException(status_code=403, detail="Emergency refresh is not enabled on this server.")
    client_ip = (request.headers.get("cf-connecting-ip")
                 or (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
                 or (request.client.host if request.client else "unknown"))
    now = time.monotonic()
    with _ADMIN_LOCK:
        recent = [t for t in _ADMIN_FAILS.get(client_ip, []) if now - t < _ADMIN_WINDOW_S]
        if len(recent) >= _ADMIN_MAX_FAILS:
            _ADMIN_FAILS[client_ip] = recent
            raise HTTPException(status_code=429, detail="Too many failed attempts. Try again later.")
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    ok = bool(supplied) and (_verify_hash(supplied, pw_hash) if pw_hash else hmac.compare_digest(supplied, pw or ""))
    if not ok:
        with _ADMIN_LOCK:
            recent = [t for t in _ADMIN_FAILS.get(client_ip, []) if now - t < _ADMIN_WINDOW_S]
            recent.append(now)
            _ADMIN_FAILS[client_ip] = recent
        raise HTTPException(status_code=401, detail="Wrong password.")
    with _ADMIN_LOCK:
        _ADMIN_FAILS.pop(client_ip, None)
