from fastapi.testclient import TestClient

from forecast.api.app import create_app
from forecast.candidates import load_registry, normalize_name


def test_forecast_endpoint_lists_ten_seed_candidates():
    c = TestClient(create_app())
    d = c.get("/api/forecast").json()
    assert len(d["board"]) == 10
    assert [r["rank"] for r in d["board"]] == list(range(1, 11))


def test_alias_map_normalizes_names():
    reg = load_registry()
    assert normalize_name("J.D. Vance") == normalize_name("JD Vance")
    for c in reg:
        assert reg.resolve(c.name) == c.id
    assert reg.resolve("Robert\xa0F. Kennedy Jr.") is None   # unknown names never auto-map
