"""Automated profile identity matching and stale/building tracking."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from forecast import autoprofile
from forecast.api.app import create_app
from forecast.candidates import Candidate
from forecast.db import store


def _facts(**overrides):
    base = {
        "P31": [autoprofile.HUMAN],
        "P106": [],
        "P102": [],
        "P1157": [],
        "P856": [],
        "P27": [],
        "P570": [],
        "elections": {},
        "label": "",
        "desc": "",
        "p39": [],
    }
    base.update(overrides)
    return base


def test_accepts_non_politician_public_figures_and_prefers_politicians(monkeypatch):
    chelsea = Candidate(id="chelsea_clinton", name="Chelsea Clinton", short="Clinton", party="D", from_market=True)
    outsider = Candidate(id="mark_cuban", name="Mark Cuban", short="Cuban", party="D", from_market=True)
    homonym = Candidate(id="john_smith", name="John Smith", short="Smith", party="R", from_market=True)

    searches = {
        "Chelsea Clinton": ["Chelsea_Clinton", "Clinton_Foundation"],
        "Mark Cuban": ["Mark_Cuban"],
        "John Smith": ["John_Smith_(actor)", "John_Smith_(politician)"],
    }
    monkeypatch.setattr(autoprofile, "_wp", lambda params, **kw: {"query": {"search": [{"title": t} for t in searches[params["srsearch"]]]}})
    monkeypatch.setattr(autoprofile, "qids_for_titles", lambda titles: {
        "Chelsea_Clinton": "Q229671",
        "Clinton_Foundation": "Q1101",
        "Mark_Cuban": "Q318503",
        "John_Smith_(actor)": "Q1001",
        "John_Smith_(politician)": "Q1002",
    })
    monkeypatch.setattr(autoprofile, "facts_for", lambda qids: {
        "Q229671": _facts(label="Chelsea Clinton", desc="American author and global health advocate", P102=["Q29552"], P106=["Q36180"]),
        "Q1101": _facts(P31=["Q43229"], label="Clinton Foundation"),
        "Q318503": _facts(label="Mark Cuban", desc="American businessman", P27=["Q30"], P106=["Q43845"]),
        "Q1001": _facts(label="John Smith", desc="American actor", P27=["Q30"], P106=["Q33999"]),
        "Q1002": _facts(label="John Smith", desc="American politician", P27=["Q30"], P106=[autoprofile.POLITICIAN]),
    })

    idents = autoprofile.resolve_identities([chelsea, outsider, homonym])
    assert idents["chelsea_clinton"]["wikidata_id"] == "Q229671"
    assert idents["mark_cuban"]["wikidata_id"] == "Q318503"
    # Politician hit still wins over a non-politician homonym even when the non-politician ranks higher in search.
    assert idents["john_smith"]["wikidata_id"] == "Q1002"


def test_rejects_deceased_wrong_party_and_non_american_non_politicians():
    cand = Candidate(id="alex_doe", name="Alex Doe", short="Doe", party="D", from_market=True)
    deceased = _facts(label="Alex Doe", desc="American author", P27=["Q30"], P570=["1990-01-01T00:00:00Z"])
    wrong_party = _facts(label="Alex Doe", desc="American author", P27=["Q30"], P102=["Q29468"])
    foreign = _facts(label="Alex Doe", desc="French footballer", P27=["Q142"])
    surname_only = _facts(label="Morgan Doe", desc="American author", P27=["Q30"])

    for f in (deceased, wrong_party, foreign, surname_only):
        assert not autoprofile._accept(cand, "Alex_Doe", "Q999", f, seeded=False, allow_nonpolitical=True)


def test_unmatched_candidate_is_cached_and_not_stuck_in_stale(monkeypatch):
    ghost = Candidate(id="other_field", name="Other Field", short="Field", party="D", from_market=True)
    calls = 0

    def fake_wp(params, **kw):
        nonlocal calls
        calls += 1
        return {"query": {"search": []}}

    monkeypatch.setattr(autoprofile, "_wp", fake_wp)
    monkeypatch.setattr(autoprofile, "qids_for_titles", lambda titles: {})
    monkeypatch.setattr(autoprofile, "facts_for", lambda qids: {})

    assert autoprofile.resolve_identities([ghost]) == {}
    assert calls == 1
    row = store.q1("SELECT * FROM identities WHERE candidate_id=?", ("other_field",))
    assert row is not None and row["wikidata_id"] is None and row["confidence"] == "unmatched"
    assert autoprofile.stale([ghost]) == []

    # Second lookup within UNMATCHED_TTL uses the negative cache without hitting Wikipedia again.
    assert autoprofile.resolve_identity(ghost) is None
    assert calls == 1

    # After UNMATCHED_TTL expires, it becomes eligible to retry.
    old = (datetime.now(timezone.utc) - autoprofile.UNMATCHED_TTL - timedelta(hours=1)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    with store.tx() as con:
        con.execute("UPDATE identities SET checked_at=? WHERE candidate_id=?", (old, "other_field"))
    assert [c.id for c in autoprofile.stale([ghost])] == ["other_field"]


def test_compass_reports_building_only_while_build_is_running():
    c = TestClient(create_app())
    assert c.get("/api/compass").json()["building"] == 0

    assert autoprofile._BUILD_LOCK.acquire(blocking=False)
    try:
        assert c.get("/api/compass").json()["building"] > 0
    finally:
        autoprofile._BUILD_LOCK.release()

    assert c.get("/api/compass").json()["building"] == 0
