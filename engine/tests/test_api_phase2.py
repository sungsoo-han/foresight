"""API: refresh plumbing, sources, manual inputs, notices, auth and read-only mode (offline)."""
from fastapi.testclient import TestClient

from forecast.api.app import create_app
from forecast.db import store


def client():
    return TestClient(create_app())


def test_sources_and_candidates_endpoints():
    c = client()
    src = c.get("/api/sources").json()
    assert {s["id"] for s in src} >= {"kalshi", "polymarket", "wiki_polls", "manual", "ddhq"}
    assert next(s for s in src if s["id"] == "ddhq")["status"] == "off"
    assert next(s for s in src if s["id"] == "kalshi")["status"] == "red"      # never fetched
    cands = c.get("/api/candidates").json()
    assert len(cands) >= 25


def test_manual_input_roundtrip_and_validation():
    c = client()
    bad = c.post("/api/manual", json={"input_type": "party_fav_gap", "value": 80, "as_of_date": "2026-11-20", "source_url": "https://x.org"})
    assert bad.status_code == 422
    before = len(c.get("/api/manual").json())          # the bundled config ships sourced seed entries
    ok = c.post("/api/manual", json={"input_type": "party_fav_gap", "value": 4.5, "as_of_date": "2026-11-20", "source_url": "https://pew.org/a"})
    assert ok.status_code == 200
    rows = c.get("/api/manual").json()
    assert len(rows) == before + 1 and any(r["value"] == 4.5 for r in rows)
    assert next(s for s in c.get("/api/sources").json() if s["id"] == "manual")["records"] == before + 1


def test_token_required_for_writes(monkeypatch):
    monkeypatch.setenv("FORECAST_ENGINE_TOKEN", "secret")
    c = client()
    assert c.post("/api/refresh").status_code == 401
    assert c.post("/api/manual", headers={"Authorization": "Bearer wrong"}, json={}).status_code == 401
    assert c.get("/api/forecast").status_code == 200          # reads stay open


def test_read_only_mode(monkeypatch):
    monkeypatch.setenv("FORECAST_READ_ONLY", "1")
    c = client()
    assert c.post("/api/refresh").status_code == 403


def test_cors_allows_only_known_origins():
    c = client()
    ok = c.options("/api/forecast", headers={"Origin": "tauri://localhost", "Access-Control-Request-Method": "GET"})
    bad = c.options("/api/forecast", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "tauri://localhost"
    assert "access-control-allow-origin" not in bad.headers


def test_status_proposal_accept_changes_status():
    c = client()
    from forecast.refresh import propose_status
    propose_status("haley", "potential", "declined", "Wikipedia: listed under “Declined to run”", "https://x")
    notes = c.get("/api/notices").json()
    key = next(n["key"] for n in notes if n["kind"] == "status_change")
    assert "Nikki Haley" in next(n["text"] for n in notes if n["kind"] == "status_change")
    assert c.post(f"/api/notices/{key}?accept=true").status_code == 200
    assert store.q1("SELECT status FROM status_overrides WHERE candidate_id='haley'")["status"] == "declined"
    assert next(x for x in c.get("/api/candidates").json() if x["id"] == "haley")["status"] == "declined"
