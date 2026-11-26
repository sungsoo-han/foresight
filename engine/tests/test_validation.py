"""Each validation rule in spec 5.3 gets a bad record that must be rejected or flagged."""
from datetime import datetime, timezone

import pytest

from forecast.candidates import load_registry
from forecast.clean import validate as V
from forecast.scrapers.records import ApprovalRecord, EconRecord, FecRecord, MarketRecord, PollRecord

NOW = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
REG = load_registry()


def mk(name="Jon Ossoff", bid=0.17, ask=0.18, last=0.17, market="pres", venue="kalshi", **kw):
    return MarketRecord(venue=venue, market=market, raw_name=name, bid=bid, ask=ask, last=last, **kw)


def full_event(**over):
    """A plausible event summing to ~1 so the sum rule doesn't fire unless a test wants it to."""
    rows = [mk("Jon Ossoff", 0.30, 0.31, 0.3), mk("J.D. Vance", 0.30, 0.31, 0.3), mk("Kamala Harris", 0.39, 0.40, 0.39)]
    return rows


# ── markets ──
def test_price_outside_range_is_dropped():
    c = V.clean_markets([mk(bid=None, ask=None, last=1.2)] + full_event(), REG, {})
    assert not any(r["candidate_id"] == "ossoff" and r["used_price"] > 0.999 for r in c.rows)
    assert any("outside" in why for _, why in c.rejects)


def test_bid_above_ask_rejected():
    c = V.clean_markets([mk("Kamala Harris", bid=0.40, ask=0.20)], REG, {})
    assert c.rows == [] and c.rejects[0][1] == "bid above ask"


def test_wide_spread_uses_last_and_flags():
    c = V.clean_markets([mk("Gavin Newsom", bid=0.05, ask=0.30, last=0.09)], REG, {})
    row = c.rows[0]
    assert row["wide_spread"] == 1 and row["used_price"] == 0.09


def test_missing_bid_uses_last():
    c = V.clean_markets([mk(bid=None, ask=0.18, last=0.16)], REG, {})
    assert c.rows[0]["used_price"] == 0.16 and c.rows[0]["wide_spread"] == 1


def test_event_sum_outside_range_flags_amber():
    c = V.clean_markets([mk("Jon Ossoff", 0.10, 0.11, 0.1), mk("J.D. Vance", 0.10, 0.11, 0.1)], REG, {})
    assert any("don't add up" in f for f in c.flags)
    ok = V.clean_markets(full_event(), REG, {})
    assert not any("don't add up" in f for f in ok.flags)


def test_suspicious_jump_on_thin_volume_keeps_previous():
    prev = {("kalshi", "pres", "ossoff"): 0.10}
    c = V.clean_markets([mk(bid=0.30, ask=0.31, last=0.3, volume_24h=100)], REG, prev)
    assert c.rows[0]["used_price"] == 0.10
    assert any("suspicious" in why for _, why in c.rejects)
    thick = V.clean_markets([mk(bid=0.30, ask=0.31, last=0.3, volume_24h=50000)], REG, prev)
    assert thick.rows[0]["used_price"] == pytest.approx(0.305)


def test_closed_market_skipped():
    c = V.clean_markets([mk(active=False)], REG, {})
    assert c.rows == []


def test_unknown_names_logged_or_made_provisional():
    c = V.clean_markets([mk("Brand New Person", 0.02, 0.03, 0.025, market="nom_d"),
                         mk("Tiny Longshot", 0.001, 0.004, 0.003, market="nom_d")], REG, {})
    assert c.new_names[0]["name"] == "Brand New Person" and c.new_names[0]["party"] == "D"
    assert c.unmatched == ["Tiny Longshot"]
    prov = V.provisional_from_new_names(c.new_names, REG)
    assert prov[0]["id"] == "brand_new_person"


def test_provisional_slugs_never_collide():
    names = [{"name": "Donald J. Trump", "party": "R", "price": 0.014, "venue": "kalshi", "market": "nom_r"},
             {"name": "Ivanka Trump", "party": "R", "price": 0.011, "venue": "polymarket", "market": "nom_r"},
             {"name": "Ben Shapiro", "party": "R", "price": 0.01, "venue": "kalshi", "market": "nom_r"}]
    ids = [p["id"] for p in V.provisional_from_new_names(names, REG)]
    assert len(set(ids)) == 3 and "shapiro" not in ids


def test_party_market_maps_labels():
    c = V.clean_markets([mk("Democratic party", 0.66, 0.67, 0.67, market="party"),
                         mk("Republican party", 0.33, 0.34, 0.33, market="party")], REG, {})
    assert {r["party"] for r in c.rows} == {"D", "R"}


# ── polls ──
def poll(**kw):
    base = dict(pollster="Emerson College", start_date="2026-11-10", end_date="2026-11-12", sample_size=800,
                population="LV", geography="US", race="D-primary",
                shares={"Jon Ossoff": 20.0, "Kamala Harris": 18.0, "Other": None})
    base.update(kw)
    return PollRecord(**base)


@pytest.mark.parametrize("bad,reason", [
    (dict(pollster=""), "missing pollster"),
    (dict(end_date=None), "missing pollster"),
    (dict(shares={"Jon Ossoff": 20.0}), "fewer than two"),
    (dict(end_date="2026-12-20"), "future"),
    (dict(start_date="2026-11-20", end_date="2026-11-12"), "start after end"),
    (dict(shares={"Jon Ossoff": 120.0, "Kamala Harris": 1.0}), "outside 0–100"),
    (dict(shares={"Jon Ossoff": 60.0, "Kamala Harris": 50.0}), "sum"),
    (dict(sample_size=50), "sample size"),
])
def test_bad_polls_rejected(bad, reason):
    c = V.clean_polls([poll(**bad)], REG, NOW)
    assert c.rows == [] and reason in c.rejects[0][1]


def test_missing_sample_allowed():
    c = V.clean_polls([poll(sample_size=None)], REG, NOW)
    assert len(c.rows) == 2


def test_unknown_poll_column_logged():
    c = V.clean_polls([poll(shares={"Jon Ossoff": 20.0, "Kamala Harris": 18.0, "Bernie Sanders": 9.0})], REG, NOW)
    assert c.unmatched == ["Bernie Sanders"]


def test_duplicate_polls_keep_newest_revision():
    a = poll(wiki_revision=1, shares={"Jon Ossoff": 20.0, "Kamala Harris": 18.0})
    b = poll(wiki_revision=2, shares={"Jon Ossoff": 22.0, "Kamala Harris": 18.0}, table_index=5)
    c = V.clean_polls([a, b], REG, NOW)
    o = [r for r in c.rows if r["candidate_id"] == "ossoff"]
    assert len(o) == 1 and o[0]["share"] == 22.0


def test_poll_versions_keep_most_tracked_and_flag_others():
    full = poll(shares={"Jon Ossoff": 16.5, "Kamala Harris": 6.1, "Pete Buttigieg": 6.0}, row_index=0)
    alt = poll(shares={"Jon Ossoff": 17.0, "Kamala Harris": 15.5}, row_index=1)
    c = V.clean_polls([full, alt], REG, NOW)
    main = [r for r in c.rows if r["version_flag"] is None]
    assert {r["candidate_id"] for r in main} == {"ossoff", "harris", "buttigieg"}
    assert any(r["version_flag"] == "alt_version" for r in c.rows)


def test_general_needs_two_way_d_vs_r():
    ok = poll(race="general", shares={"Vance (R)": 45.0, "Harris (D)": 49.0})
    three = poll(race="general", shares={"Vance (R)": 40.0, "Harris (D)": 44.0, "Rodgers (I)": 8.0})
    c = V.clean_polls([ok, three], REG, NOW)
    assert {r["matchup"] for r in c.rows} == {"harris-vs-vance"}
    # The three-way version must not overwrite the two-way numbers (QC Phase 2 #2).
    assert {r["candidate_id"]: r["share"] for r in c.rows} == {"vance": 45.0, "harris": 49.0}


# ── approval ──
def test_approval_rules():
    good = ApprovalRecord("YouGov", "2026-11-01", "2026-11-03", 1500, "RV", 40.0, 57.0)
    bad_range = ApprovalRecord("YouGov", "2026-11-01", "2026-11-03", 1500, "RV", 15.0, 57.0)
    bad_sum = ApprovalRecord("YouGov", "2026-11-01", "2026-11-04", 1500, "RV", 50.0, 55.0)
    c = V.clean_approval([good, bad_range, bad_sum], NOW)
    assert len(c.rows) == 1 and len(c.rejects) == 2


# ── manual ──
@pytest.mark.parametrize("entry,ok", [
    (dict(input_type="party_fav_gap", value=5, as_of_date="2026-11-20", source_url="https://pew.org/x"), True),
    (dict(input_type="party_fav_gap", value=5, as_of_date="2026-11-20", source_url=""), False),
    (dict(input_type="party_fav_gap", value=55, as_of_date="2026-11-20", source_url="https://x"), False),
    (dict(input_type="in_party_fav", candidate_id="ossoff", favorable=60, unfavorable=30, no_opinion=20,
          as_of_date="2026-11-20", source_url="https://x"), False),
    (dict(input_type="in_party_fav", candidate_id="ossoff", favorable=50, unfavorable=20, no_opinion=30,
          as_of_date="2026-11-20", source_url="https://x"), True),
])
def test_manual_rules(entry, ok):
    assert (V.validate_manual(entry) is None) == ok


# ── FRED / FEC ──
def test_fred_growth_bounds():
    c = V.clean_econ([EconRecord("A191RL1Q225SBEA", "2020-04-01", -28.0, "2026-11-25"),
                      EconRecord("A191RL1Q225SBEA", "2026-07-01", 3.4, "2026-11-25")])
    assert len(c.rows) == 1 and c.rejects


def test_fec_negative_and_cash_flag():
    neg = FecRecord("ossoff", "P1", receipts=-5.0)
    odd = FecRecord("vance", "P2", receipts=100.0, cash_on_hand=500.0)
    c = V.clean_fec([neg, odd], {"vance": 100.0})
    assert len(c.rejects) == 1 and c.rows[0]["flag"]


# ── layout guard ──
def test_layout_guard():
    assert V.layout_guard(0, None) and V.layout_guard(40, 100)
    assert not V.layout_guard(60, 100) and not V.layout_guard(5, None)
