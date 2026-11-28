"""Dynamic U.S. presidential election cycle rollover (2028 -> post-election -> 2032 -> 2036)."""
from datetime import date

from fastapi.testclient import TestClient

from forecast import config_loader, cycle
from forecast.api.app import create_app


def test_federal_election_day_and_inauguration_dates():
    assert cycle.election_day(2024) == date(2024, 11, 5)
    assert cycle.election_day(2028) == date(2028, 11, 7)
    assert cycle.election_day(2032) == date(2032, 11, 2)
    assert cycle.election_day(2036) == date(2036, 11, 4)
    assert cycle.inauguration_day(2028) == date(2029, 1, 20)
    assert cycle.inauguration_day(2032) == date(2033, 1, 20)


def test_active_cycle_lifecycle_and_auto_rollover():
    # Pre-election 2028 campaign
    c = cycle.active_cycle(date(2026, 11, 27))
    assert (c.year, c.phase, c.election_day, c.inauguration_day, c.next_year) == (
        2028, "campaign", date(2028, 11, 7), date(2029, 1, 20), 2032,
    )
    # On Election Day itself: still campaign
    c = cycle.active_cycle(date(2028, 11, 7))
    assert (c.year, c.phase) == (2028, "campaign")
    # Day after Election Day through Jan 19, 2029: post-election window (shows 2028 winner)
    for d in (date(2028, 11, 8), date(2028, 12, 15), date(2029, 1, 19)):
        c = cycle.active_cycle(d)
        assert (c.year, c.phase, c.next_year) == (2028, "post_election", 2032)
    # Inauguration Day (Jan 20, 2029): automatically rolls over to 2032
    c = cycle.active_cycle(date(2029, 1, 20))
    assert (c.year, c.phase, c.election_day, c.inauguration_day, c.next_year) == (
        2032, "campaign", date(2032, 11, 2), date(2033, 1, 20), 2036,
    )
    # And rolls over again from 2032 to 2036 after Jan 20, 2033
    assert (cycle.active_cycle(date(2032, 11, 3)).year, cycle.active_cycle(date(2032, 11, 3)).phase) == (2032, "post_election")
    assert (cycle.active_cycle(date(2033, 1, 20)).year, cycle.active_cycle(date(2033, 1, 20)).phase) == (2036, "campaign")


def test_sources_and_weights_adapt_automatically_on_rollover(monkeypatch):
    monkeypatch.setenv("FORECAST_TODAY", "2029-01-20")
    assert config_loader.cycle_year() == 2032

    sc = config_loader.sources_cfg()
    assert sc["kalshi"]["events"]["pres"] == "KXPRESPERSON-32"
    assert sc["kalshi"]["events"]["party"] == "KXPRESPARTY-2032"
    assert sc["kalshi"]["events"]["nom_d"] == "KXPRESNOMD-32"
    assert sc["polymarket"]["events"]["pres"] == "presidential-election-winner-2032"
    assert all("2032" in p["title"] for p in sc["wiki_polls"]["pages"])
    assert sc["status"]["pages"]["D"].startswith("2032_")
    assert sc["realclearpolling"]["compare_url"].endswith("/2032")

    wc = config_loader.weights_cfg()
    assert wc["simulation"]["election_day"] == date(2032, 11, 2)
    assert str(wc["name_recognition_fade_date"]) == "2032-01-01"
    assert str(wc["poll_half_life_days"]["switch_date"]) == "2032-07-01"
    assert str(wc["nomination"]["anchors"][-1]["date"]) == "2032-02-01"


def test_detect_winner_and_api_cycle_fields(monkeypatch):
    board = [
        {"name": "Candidate A", "market_avg": 0.04, "p_pres": {"median": 0.45}},
        {"name": "Candidate B", "market_avg": 0.96, "p_pres": {"median": 0.55}},
    ]
    assert cycle.detect_winner(board) == "Candidate B"

    # Post-election window (Nov 10, 2028)
    monkeypatch.setenv("FORECAST_TODAY", "2028-11-10")
    c = TestClient(create_app())
    fc = c.get("/api/forecast").json()
    assert fc["cycle_year"] == 2028
    assert fc["cycle_phase"] == "post_election"
    assert fc["election_day"] == "2028-11-07"
    assert fc["inauguration_day"] == "2029-01-20"
    assert fc["next_cycle_year"] == 2032

    # Post-inauguration (Jan 20, 2029): rolled over to 2032
    monkeypatch.setenv("FORECAST_TODAY", "2029-01-20")
    fc2 = c.get("/api/forecast").json()
    assert fc2["cycle_year"] == 2032
    assert fc2["cycle_phase"] == "campaign"
    assert fc2["election_day"] == "2032-11-02"
    assert fc2["inauguration_day"] == "2033-01-20"
    assert fc2["next_cycle_year"] == 2036
    assert c.get("/api/settings").json()["cycle_year"] == 2032
