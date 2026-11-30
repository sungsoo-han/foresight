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
    from forecast.refresh import is_due, propose_status
    propose_status("haley", "potential", "declined", "Wikipedia: listed under “Declined to run”", "https://x#Candidates")
    # Legacy #Candidates URLs are upgraded on the fly in /api/notices and mark status due for refresh.
    legacy = next(n for n in c.get("/api/notices").json() if n["kind"] == "status_change")
    assert legacy["source_url"] == "https://x#Declined_to_run:~:text=Nikki%20Haley"
    assert is_due("status", force=False) is True
    # Re-proposing updates source_url in place without duplicating the notice.
    propose_status("haley", "potential", "declined", "Wikipedia: listed under “Declined to run”", "https://x#Declined_to_run:~:text=Nikki%20Haley%2C%2029th")
    notes = c.get("/api/notices").json()
    note = next(n for n in notes if n["kind"] == "status_change")
    key = note["key"]
    assert "Nikki Haley" in note["text"]
    assert note["source_url"] == "https://x#Declined_to_run:~:text=Nikki%20Haley%2C%2029th"
    assert c.post(f"/api/notices/{key}?accept=true").status_code == 200
    assert store.q1("SELECT status FROM status_overrides WHERE candidate_id='haley'")["status"] == "declined"
    assert next(x for x in c.get("/api/candidates").json() if x["id"] == "haley")["status"] == "declined"


def test_store_status_auto_removes_restores_and_flags_uncertain():
    c = client()
    from forecast.db.content import current_registry
    from forecast.refresh import store_status
    from forecast.scrapers.records import ScrapeResult, StatusRecord

    # 1. Confident declined auto-removes; uncertain declined queues a deep-linked notice for human review.
    res1 = ScrapeResult(
        source_id="status",
        meta={"parsed_parties": ["D", "R"]},
        records=[
            StatusRecord(raw_name="Jon Ossoff", party="D", status="declined", candidate_id="ossoff",
                         evidence="Wikipedia: listed under “Declined to run”",
                         source_url="https://en.wikipedia.org/wiki/Dem#Declined_to_run:~:text=Jon%20Ossoff",
                         confident=True),
            StatusRecord(raw_name="Tim Walz", party="D", status="declined", candidate_id="walz",
                         evidence="Wikipedia: listed under “Declined to run”",
                         source_url="https://en.wikipedia.org/wiki/Dem#Declined_to_run:~:text=Tim%20Walz",
                         confident=False, uncertainty_reason="no citation on Wikipedia"),
        ],
    )
    store_status("status", res1, current_registry())
    cands = {x["id"]: x for x in c.get("/api/candidates").json()}
    assert cands["ossoff"]["status"] == "declined"
    assert cands["walz"]["status"] == "potential"
    notes = [n for n in c.get("/api/notices").json() if n["kind"] == "status_change"]
    assert len(notes) == 1 and notes[0]["candidate_id"] == "walz"
    assert "needs review (no citation on Wikipedia)" in notes[0]["text"]
    assert notes[0]["source_url"] == "https://en.wikipedia.org/wiki/Dem#Declined_to_run:~:text=Tim%20Walz"

    # 2. Dismissing a notice prevents future refreshes from auto-removing that candidate.
    assert c.post(f"/api/notices/{notes[0]['key']}?accept=false").status_code == 200
    res2 = ScrapeResult(
        source_id="status",
        meta={"parsed_parties": ["D"]},
        records=[
            StatusRecord(raw_name="Tim Walz", party="D", status="declined", candidate_id="walz",
                         evidence="Wikipedia: listed under “Declined to run”",
                         source_url="https://en.wikipedia.org/wiki/Dem#Declined_to_run:~:text=Tim%20Walz",
                         confident=True),
        ],
    )
    store_status("status", res2, current_registry())
    cands2 = {x["id"]: x for x in c.get("/api/candidates").json()}
    assert cands2["walz"]["status"] == "potential"
    # 3. Meanwhile Ossoff disappeared from Declined to run on a parsed D page -> automatically restored!
    assert cands2["ossoff"]["status"] == "potential"


def test_emergency_refresh_password_and_rate_limit(monkeypatch):
    from forecast import refresh
    from forecast.api import security

    security.reset_admin_failures()
    monkeypatch.setenv("FORECAST_READ_ONLY", "1")
    monkeypatch.delenv("FORECAST_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("FORECAST_ADMIN_PASSWORD_HASH", raising=False)
    c = client()
    h = c.get("/api/health").json()
    assert h["ok"] is True and h["read_only"] is True and h["emergency_refresh"] is False and h["auto_refresh_minutes"] == 240
    assert c.post("/api/refresh/emergency").status_code == 403

    pw_hash = security.hash_admin_password("top-secret-pass")
    monkeypatch.setenv("FORECAST_ADMIN_PASSWORD_HASH", pw_hash)
    assert c.get("/api/health").json()["emergency_refresh"] is True

    started = []
    monkeypatch.setattr(refresh, "start", lambda force=False, wait=False, only=None: (started.append((force, only)) or type("J", (), {"id": "job123"})()))
    # Correct password works even in read-only mode.
    ok = c.post("/api/refresh/emergency?force=true", headers={"Authorization": "Bearer top-secret-pass"})
    assert ok.status_code == 200 and ok.json()["job_id"] == "job123"
    assert started == [(True, None)]

    # Wrong password returns 401 and throttles after 5 failures.
    for _ in range(5):
        assert c.post("/api/refresh/emergency", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert c.post("/api/refresh/emergency", headers={"Authorization": "Bearer top-secret-pass"}).status_code == 429
    security.reset_admin_failures()


def test_direct_refresh_blocked_when_admin_password_configured(monkeypatch):
    from forecast import refresh
    from forecast.api import security

    security.reset_admin_failures()
    monkeypatch.delenv("FORECAST_READ_ONLY", raising=False)
    monkeypatch.setenv("FORECAST_ADMIN_PASSWORD_HASH", security.hash_admin_password("local-pass"))
    c = client()
    # Even when not read-only (e.g. local Mac app), /api/refresh is blocked once an admin password is set.
    assert c.post("/api/refresh").status_code == 403
    started = []
    monkeypatch.setattr(refresh, "start", lambda force=False, wait=False, only=None: (started.append((force, only)) or type("J", (), {"id": "job456"})()))
    ok = c.post("/api/refresh/emergency?force=true", headers={"Authorization": "Bearer local-pass"})
    assert ok.status_code == 200 and ok.json()["job_id"] == "job456"
    assert started == [(True, None)]
    security.reset_admin_failures()


def test_prune_old_records_keeps_last_24h_and_latest_snapshots():
    from datetime import datetime, timezone

    now = datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)
    old = "2026-11-25T10:00:00Z"
    recent = "2026-11-27T12:00:00Z"
    with store.tx() as con:
        con.execute("INSERT INTO forecasts(created_at, model_version, weights_version, json) VALUES (?,?,?,?)", (old, "1", "1", "{}"))
        con.execute("INSERT INTO forecasts(created_at, model_version, weights_version, json) VALUES (?,?,?,?)", (recent, "1", "1", "{}"))
        con.execute("INSERT INTO fetch_log(source_id, started_at, status) VALUES (?,?,?)", ("kalshi", old, "ok"))
        con.execute("INSERT INTO fetch_log(source_id, started_at, status) VALUES (?,?,?)", ("kalshi", recent, "ok"))
        con.execute("INSERT INTO market_prices(fetched_at, venue, market, raw_name, used_price) VALUES (?,?,?,?,?)", (old, "kalshi", "pres", "A", 0.5))
        con.execute("INSERT INTO market_prices(fetched_at, venue, market, raw_name, used_price) VALUES (?,?,?,?,?)", (recent, "kalshi", "pres", "A", 0.6))
        con.execute("INSERT INTO market_prices(fetched_at, venue, market, raw_name, used_price) VALUES (?,?,?,?,?)", (old, "polymarket", "pres", "A", 0.4))
        con.execute("INSERT INTO candidate_daily(date, candidate_id, p_pres_median) VALUES (?,?,?)", ("2026-11-24", "harris", 0.2))
        con.execute("INSERT INTO candidate_daily(date, candidate_id, p_pres_median) VALUES (?,?,?)", ("2026-11-26", "harris", 0.21))
        con.execute("INSERT INTO candidate_daily(date, candidate_id, p_pres_median) VALUES (?,?,?)", ("2026-11-27", "harris", 0.22))

    deleted = store.prune_old_records(hours=24, now=now)
    assert deleted["forecasts"] == 1 and deleted["fetch_log"] == 1 and deleted["candidate_daily"] == 1
    assert len(store.q("SELECT * FROM forecasts")) == 1
    # kalshi old row pruned because recent exists; polymarket old row kept because it is the latest for that venue+market
    assert len(store.q("SELECT * FROM market_prices WHERE venue='kalshi'")) == 1
    assert len(store.q("SELECT * FROM market_prices WHERE venue='polymarket'")) == 1
    assert [r["date"] for r in store.q("SELECT date FROM candidate_daily ORDER BY date")] == ["2026-11-26", "2026-11-27"]


def test_unmatched_market_name_tracked_as_independent_and_reclassified(monkeypatch):
    from urllib.parse import quote
    c = client()
    name = "Dwayne 'The Rock' Johnson"
    store.log_unmatched(name, "kalshi:pres", 0.014, "new name in markets")
    store.log_unmatched(name, "polymarket:pres", 0.012, "new name in markets")
    now = store.now_iso()
    with store.tx() as con:
        con.execute("""INSERT INTO market_prices(fetched_at, venue, market, candidate_id, raw_name, used_price)
                       VALUES (?,?,?,NULL,?,?)""", (now, "kalshi", "pres", name, 0.014))

    notes = [n for n in c.get("/api/notices").json() if n.get("key") == f"unmatched:{name}"]
    assert len(notes) == 1          # deduplicated across venues

    key = quote(f"unmatched:{name}", safe="")
    res = c.post(f"/api/notices/{key}?accept=true&party=I")
    assert res.status_code == 200
    assert not [n for n in c.get("/api/notices").json() if n.get("key") == f"unmatched:{name}"]

    cands = c.get("/api/candidates").json()
    rock = next(x for x in cands if x["name"] == name)
    assert rock["party"] == "I" and rock["party_name"] == "Independent / Third Party"
    assert rock["status"] == "declared" and rock["provisional"] is False and rock["from_market"] is True
    assert next(x for x in cands if x["id"] == "harris")["from_market"] is False
    linked = store.q1("SELECT candidate_id FROM market_prices WHERE raw_name=?", (name,))
    assert linked["candidate_id"] == rock["id"]

    prof = c.get(f"/api/candidates/{rock['id']}").json()
    assert prof["basic"]["party"] == "I" and prof["basic"]["from_market"] is True
    assert prof["stats"]["p_nom"] is None
    assert prof["stats"]["market_pres"] == 0.014
    assert prof["verdict"]

    # Undeclared (potential) candidates cannot be moved to Independent / Third Party without declared=true.
    assert c.post("/api/candidates/harris/party?party=I").status_code == 422
    # Seeded (non-market) candidates cannot be removed via /remove.
    assert c.post("/api/candidates/harris/remove").status_code == 404
    # Unconfirmed/undeclared independent rows stay hidden from /api/candidates.
    with store.tx() as con:
        con.execute("""INSERT INTO provisional_candidates(id, name, party, first_seen_at, source, max_price, state)
                       VALUES ('speculative_ind', 'Speculative Ind', 'I', ?, 'kalshi:pres', 0.02, 'active')""", (now,))
    assert not any(x["id"] == "speculative_ind" for x in c.get("/api/candidates").json())

    # Reclassify to Republican if they later run on a major-party ticket.
    assert c.post(f"/api/candidates/{rock['id']}/party?party=R").status_code == 200
    rock_r = next(x for x in c.get("/api/candidates").json() if x["id"] == rock["id"])
    assert rock_r["party"] == "R" and rock_r["party_name"] == "Republican"

    # Security invariant: write endpoints enforce require_writer.
    monkeypatch.setenv("FORECAST_ENGINE_TOKEN", "secret")
    assert c.post(f"/api/candidates/{rock['id']}/party?party=D").status_code == 401
    assert c.post(f"/api/candidates/{rock['id']}/party?party=D",
                  headers={"Authorization": "Bearer secret"}).status_code == 200
    assert c.post(f"/api/candidates/{rock['id']}/remove").status_code == 401
    assert c.post(f"/api/candidates/{rock['id']}/remove",
                  headers={"Authorization": "Bearer secret"}).status_code == 200
    assert not any(x["id"] == rock["id"] for x in c.get("/api/candidates").json())
    assert store.q1("SELECT context FROM unmatched_names WHERE name=?", (name,))["context"] == "dismissed"


def test_scheduler_catchup_ignores_recalcs_and_handles_backoff(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from forecast import refresh
    from forecast.api.app import _scheduler_step

    c = client()
    t0 = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
    iso = lambda dt: dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")

    # Mark every source freshly fetched at t0, and satisfy wiki_bios/voteview/bills checks.
    for sid in refresh.ALL_SOURCES:
        store.put_state(sid, last_success=iso(t0), last_attempt=iso(t0), consecutive_failures=0, last_error=None)
    monkeypatch.setattr("forecast.autoprofile.stale", lambda reg: [])

    # Inside the 4-hour window -> nothing due, scheduler does not trigger.
    started = []
    monkeypatch.setattr(refresh, "start", lambda force=False, wait=False, only=None: (started.append((force, wait)) or refresh.Job(id="j1", force=force, started_at=iso(t0))))
    assert _scheduler_step(now=t0 + timedelta(hours=2)) is None
    assert started == []

    # Missed cutoff (9 hours later) -> catches up EVEN IF a recent non-fetch recalculation wrote a fresh forecast row!
    t_miss = t0 + timedelta(hours=9)
    with store.tx() as con:
        con.execute("INSERT INTO forecasts(created_at, model_version, weights_version, json, job_id) VALUES (?,?,?,?,NULL)",
                    (iso(t_miss - timedelta(minutes=10)), "1", "1", "{}"))
    assert _scheduler_step(now=t_miss) is not None
    assert started == [(False, True)]

    # Manual refresh at t0 + 2h -> not due at t0 + 4h, due on time at t0 + 6h (no 6h stretch).
    t_manual = t0 + timedelta(hours=2)
    for sid in refresh.ALL_SOURCES:
        store.put_state(sid, last_success=iso(t_manual), last_attempt=iso(t_manual), consecutive_failures=0, last_error=None)
    assert refresh.due_sources(now=t0 + timedelta(hours=4)) == []
    due_6h = refresh.due_sources(now=t0 + timedelta(hours=6))
    assert "kalshi" in due_6h and "polymarket" in due_6h

    # Exponential retry backoff on transient (non-429) model-source failure (e.g. opened offline).
    store.put_state("kalshi", last_success=iso(t0), last_attempt=iso(t_miss), consecutive_failures=1, last_error="ConnectionError: offline")
    assert refresh.is_due("kalshi", force=False, now=t_miss + timedelta(minutes=2)) is False
    assert refresh.is_due("kalshi", force=False, now=t_miss + timedelta(minutes=5)) is True
    store.put_state("kalshi", last_success=iso(t0), last_attempt=iso(t_miss), consecutive_failures=2, last_error="ConnectionError: offline")
    assert refresh.is_due("kalshi", force=False, now=t_miss + timedelta(minutes=10)) is False
    assert refresh.is_due("kalshi", force=False, now=t_miss + timedelta(minutes=15)) is True

    # HTTP 429 still backs off for the full 6-hour rate-limit window.
    store.put_state("kalshi", last_success=iso(t0), last_attempt=iso(t_miss), consecutive_failures=1, last_error="FetchError: HTTP 429")
    assert refresh.is_due("kalshi", force=False, now=t_miss + timedelta(hours=2)) is False
    assert refresh.is_due("kalshi", force=False, now=t_miss + timedelta(hours=6)) is True

    # /api/health reports scheduler_enabled, active_job_id, and latest_forecast_at.
    h_idle = c.get("/api/health").json()
    assert h_idle["scheduler_enabled"] is False
    assert h_idle["active_job_id"] is None
    assert h_idle["latest_forecast_at"] == iso(t_miss - timedelta(minutes=10))

    fake_active = refresh.Job(id="active99", force=False, started_at=iso(t_miss))
    monkeypatch.setattr(refresh, "active_job", lambda: fake_active)
    assert c.get("/api/health").json()["active_job_id"] == "active99"


def test_refresh_skips_model_when_all_model_sources_fail_and_coalesces_siblings(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from forecast import refresh

    client()
    now = datetime.now(timezone.utc)
    iso = lambda dt: dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    monkeypatch.setattr("forecast.autoprofile.stale", lambda reg: [])

    # Seed every source recently, except kalshi just crossed 240m and polymarket is 2m behind it (within 5m grace).
    for sid in refresh.ALL_SOURCES:
        store.put_state(sid, last_success=iso(now - timedelta(minutes=10)), last_attempt=iso(now - timedelta(minutes=10)),
                        consecutive_failures=0, last_error=None)
    store.put_state("kalshi", last_success=iso(now - timedelta(minutes=241)), last_attempt=iso(now - timedelta(minutes=241)),
                    consecutive_failures=0, last_error=None)
    store.put_state("polymarket", last_success=iso(now - timedelta(minutes=238)), last_attempt=iso(now - timedelta(minutes=238)),
                    consecutive_failures=0, last_error=None)

    # 1. Offline failure: both coalesced sources run and fail -> MODEL_HOOK must be skipped so forecast timestamp stays honest.
    ran = []
    model_calls = []
    monkeypatch.setattr(refresh, "run_source", lambda sid, reg, force, job_id: (ran.append(sid) or ("failed", "offline", 0)))
    monkeypatch.setattr(refresh, "MODEL_HOOK", lambda job: model_calls.append(job.id))

    j1 = refresh.start(force=False, wait=True)
    assert set(ran) == {"kalshi", "polymarket"}
    assert j1.model == "skipped"
    assert model_calls == []

    # 2. When at least one model source succeeds, MODEL_HOOK runs.
    ran.clear()
    monkeypatch.setattr(refresh, "run_source", lambda sid, reg, force, job_id: (ran.append(sid) or ("ok", None, 5)))
    j2 = refresh.start(force=False, wait=True, only=["kalshi"])
    assert ran == ["kalshi"]
    assert j2.model == "ok"
    assert model_calls == [j2.id]
