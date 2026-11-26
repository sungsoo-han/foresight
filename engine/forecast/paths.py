"""Filesystem locations. Works from source and from a PyInstaller bundle."""
from __future__ import annotations

import os
import sys
from pathlib import Path

_MEIPASS = getattr(sys, "_MEIPASS", None)
PKG_DIR = Path(_MEIPASS) / "forecast" if _MEIPASS else Path(__file__).resolve().parent
CONFIG_DIR = PKG_DIR / "config"
CONTENT_DIR = PKG_DIR / "content"


def data_dir() -> Path:
    """~/Library/Application Support/ForeSight (override with FORESIGHT_HOME, used by tests)."""
    override = os.environ.get("FORESIGHT_HOME")
    if override:
        d = Path(override)
    elif sys.platform == "darwin":
        d = Path.home() / "Library" / "Application Support" / "ForeSight"
    else:
        d = Path.home() / ".foresight"
    d.mkdir(parents=True, exist_ok=True)
    return d


def user_config_dir() -> Path:
    """Editable copies of hand-kept YAML (manual inputs, accepted statuses) live next to the DB,
    so the packaged app can write them. Falls back to the bundled config for reading."""
    d = data_dir() / "config"
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return data_dir() / "forecast.db"


def cache_dir() -> Path:
    d = data_dir() / "cache"
    (d / "failed").mkdir(parents=True, exist_ok=True)
    return d


def keys_file() -> Path:
    """API keys file. FORESIGHT_KEYS_FILE overrides; under a test/alternate home it lives inside that home."""
    if os.environ.get("FORESIGHT_KEYS_FILE"):
        return Path(os.environ["FORESIGHT_KEYS_FILE"])
    if os.environ.get("FORESIGHT_HOME"):
        return Path(os.environ["FORESIGHT_HOME"]) / "keys.env"
    return Path.home() / ".foresight" / "keys.env"
