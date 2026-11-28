import os
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Every test gets its own empty data dir (DB, cache, user config)."""
    monkeypatch.setenv("FORESIGHT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FORECAST_ENGINE_TOKEN", raising=False)
    monkeypatch.delenv("FORECAST_READ_ONLY", raising=False)
    monkeypatch.delenv("FORECAST_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("FORECAST_ADMIN_PASSWORD_HASH", raising=False)
    for k in ("FRED_API_KEY", "FEC_API_KEY", "DDHQ_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    from forecast import config_loader
    config_loader.settings.cache_clear()
    yield tmp_path / "home"
    config_loader.settings.cache_clear()


@pytest.fixture
def fixtures():
    return FIXTURES
