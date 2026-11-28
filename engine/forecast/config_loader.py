"""Load YAML/CSV config. A user-editable copy (in the data dir) overrides the bundled file."""
from __future__ import annotations

import csv
import functools
import os
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from .cycle import CycleInfo, active_cycle, adapt_sources, adapt_weights
from .paths import CONFIG_DIR, keys_file, user_config_dir


def _resolve(name: str) -> Path:
    user = user_config_dir() / name
    return user if user.exists() else CONFIG_DIR / name


def load_yaml(name: str) -> Any:
    with _resolve(name).open() as f:
        return yaml.safe_load(f)


def save_user_yaml(name: str, data: Any) -> Path:
    p = user_config_dir() / name
    tmp = p.with_suffix(".tmp")
    with tmp.open("w") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)
    tmp.replace(p)
    return p


@functools.lru_cache(maxsize=1)
def settings() -> dict:
    return load_yaml("settings.yaml")


def current_cycle(on: date | None = None) -> CycleInfo:
    """Active presidential cycle and phase (automatically rolls over to the next cycle on Jan 20 post-election)."""
    app_cfg = settings().get("app", {})
    base = int(app_cfg.get("cycle_year", 2028))
    auto = bool(app_cfg.get("auto_rollover", True))
    return active_cycle(on=on, base_year=base, auto_rollover=auto)


def cycle_year(on: date | None = None) -> int:
    return current_cycle(on).year


def weights_cfg(on: date | None = None) -> dict:
    raw = load_yaml("weights.yaml")
    base = int(settings().get("app", {}).get("cycle_year", 2028))
    return adapt_weights(raw, base, current_cycle(on).year)


def sources_cfg(on: date | None = None) -> dict:
    raw = load_yaml("sources.yaml")
    base = int(settings().get("app", {}).get("cycle_year", 2028))
    return adapt_sources(raw, base, current_cycle(on).year)


def load_pollsters() -> list[dict]:
    with _resolve("pollsters.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def set_api_key(name: str, value: str) -> None:
    """Write (or clear, with an empty value) one key in the keys file. The file is created private (0600)."""
    kf = keys_file()
    kf.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lines = kf.read_text().splitlines() if kf.exists() else []
    lines = [l for l in lines if not l.strip().startswith(f"{name}=")]
    if value.strip():
        lines.append(f"{name}={value.strip()}")
    # Created private from the first byte (never world-readable), then swapped in atomically.
    tmp = kf.with_name(kf.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    os.replace(tmp, kf)


def set_source_enabled(source_id: str, enabled: bool) -> None:
    data = load_yaml("sources.yaml")
    key = "approval" if source_id == "approval" else source_id
    data.setdefault(key, {})["enabled"] = bool(enabled)
    save_user_yaml("sources.yaml", data)


def api_key(name: str) -> str | None:
    """Keys come from the environment or ~/.foresight/keys.env (never from the repo)."""
    if os.environ.get(name):
        return os.environ[name]
    kf = keys_file()
    if kf.exists():
        for line in kf.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() == name and v.strip():
                    return v.strip().strip('"')
    return None
