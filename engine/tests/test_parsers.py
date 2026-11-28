"""Parser tests: every scraper against at least two saved responses (one normal, one edge case). Offline."""
import json

import pytest

from forecast.candidates import load_registry
from forecast.scrapers import fec, fred, gdelt, kalshi, polymarket, status, voteview, wiki_bios, wiki_polls
from forecast.scrapers.records import FecRecord
from forecast.scrapers.wikitables import parse_date_range, parse_sample, parse_share


def load(fixtures, rel):
    return json.loads((fixtures / rel).read_text())


# ── S1 Kalshi ──
def test_kalshi_dollar_fields(fixtures):
    recs = kalshi.parse_event(load(fixtures, "kalshi/event_KXPRESPERSON-28.json"), "pres")
    by = {r.raw_name: r for r in recs}
    assert len(recs) > 40
    o = by["Jon Ossoff"]
    assert 0 < o.bid <= o.ask < 1 and o.active and o.volume > 0


def test_kalshi_party_and_nomination_events(fixtures):
    party = kalshi.parse_event(load(fixtures, "kalshi/event_KXPRESPARTY-2028.json"), "party")
    assert {r.raw_name for r in party} == {"Democratic party", "Republican party"}
    nom = kalshi.parse_event(load(fixtures, "kalshi/event_KXPRESNOMR-28.json"), "nom_r")
    assert any(r.raw_name == "J.D. Vance" for r in nom)


def test_kalshi_legacy_cents_edge_case(fixtures):
    recs = kalshi.parse_event(load(fixtures, "kalshi/event_legacy_cents.json"), "pres")
    by = {r.raw_name: r for r in recs}
    assert by["Jon Ossoff"].bid == pytest.approx(0.17)
    assert not by["Pete Buttigieg"].active          # settled market is skipped later


# ── S2 Polymarket ──
def test_polymarket_winner_event(fixtures):
    recs = polymarket.parse_event(load(fixtures, "polymarket/presidential-election-winner-2028.json"), "pres")
    o = next(r for r in recs if r.raw_name == "Jon Ossoff")
    assert 0.05 < o.last < 0.5 and o.bid is not None and o.volume_7d is not None


def test_polymarket_party_event_skips_placeholders(fixtures):
    recs = polymarket.parse_event(load(fixtures, "polymarket/which-party-wins-2028-us-presidential-election.json"), "party")
    active = [r.raw_name for r in recs if r.active]
    assert set(active) >= {"Democratic", "Republican"}
    assert all(not r.active for r in recs if r.raw_name.startswith("Party "))


# ── S3/S4 Wikipedia polls ──
def test_national_primary_tables(fixtures):
    t = "Nationwide_opinion_polling_for_the_2028_Democratic_Party_presidential_primaries"
    recs = wiki_polls.parse_poll_page((fixtures / f"wiki_polls/{t}.html").read_text(), t, "D-primary", "national")
    assert len(recs) > 100
    r = recs[0]
    assert r.geography == "US" and r.end_date and r.pollster and "[" not in r.pollster
    assert any(v is None for rec in recs for v in rec.shares.values())     # "—" stored as missing, not 0


def test_statewide_tables_map_headings_to_states(fixtures):
    t = "Statewide_opinion_polling_for_the_2028_Republican_Party_presidential_primaries"
    recs = wiki_polls.parse_poll_page((fixtures / f"wiki_polls/{t}.html").read_text(), t, "R-primary", "state")
    geos = {r.geography for r in recs}
    assert {"NH", "SC", "IA"} <= geos and "US" not in geos


def test_head_to_head_tables(fixtures):
    t = "2028_United_States_presidential_election"
    recs = wiki_polls.parse_poll_page((fixtures / f"wiki_polls/{t}.html").read_text(), t, "general", "national")
    assert any("Vance (R)" in r.shares and "Harris (D)" in r.shares for r in recs)
    assert {r.geography for r in recs} <= {"US", "NV"}


def test_approval_tables_take_year_from_heading(fixtures):
    html = (fixtures / "approval/Opinion_polling_on_the_second_Trump_presidency.html").read_text()
    recs = wiki_polls.parse_approval_page(html, "x")
    dated = [r for r in recs if r.end_date]
    # Only the nationwide job-approval tables (QC Phase 2 #1): no statewide, cabinet, transition or subgroup tables.
    assert 150 < len(recs) < 200 and dated[0].end_date.startswith("2026-11")
    assert not any(r.approve == 27.0 and r.disapprove == 67.0 for r in recs)     # California-only SurveyUSA
    assert dated[0].population in ("RV", "LV", "A")


def test_revision_batch(fixtures, monkeypatch):
    monkeypatch.setattr(wiki_polls, "get_json", lambda *a, **k: load(fixtures, "wiki_polls/revisions.json"))
    revs = wiki_polls.latest_revisions(["Nationwide_opinion_polling_for_the_2028_United_States_presidential_election",
                                         "2028_United_States_presidential_election"], "wiki_polls")
    assert revs.get("2028_United_States_presidential_election", 0) > 0


@pytest.mark.parametrize("raw,expected", [
    ("November 14–16, 2026", ("2026-11-14", "2026-11-16")),
    ("October 30 – November 5, 2026", ("2026-10-30", "2026-11-05")),
    ("Dec 28, 2025 – Jan 3, 2026", ("2025-12-28", "2026-01-03")),
    ("May 21, 2026", ("2026-05-21", "2026-05-21")),
    ("September 3, 8–10, 2026", ("2026-09-03", "2026-09-10")),
    ("garbage", (None, None)),
])
def test_date_ranges(raw, expected):
    assert parse_date_range(raw) == expected


def test_cells():
    assert parse_share("<1%") == 0.5
    assert parse_share("—") is None and parse_share("–") is None
    assert parse_share("12.1%[a]") == 12.1
    assert parse_sample("3,000 (RV)[m]") == (3000, "RV")
    assert parse_sample("1,100 A") == (1100, "A")


# ── S6 FRED / DBnomics ──
def test_fred_api_format(fixtures):
    recs = fred.parse_fred(load(fixtures, "fred/fred_api_sample.json"), "A191RL1Q225SBEA")
    assert [r.value for r in recs] == [2.2, 3.4, None]          # "." = missing
    assert recs[0].realtime_start == "2026-10-30"


def test_dbnomics_quarterly_and_monthly(fixtures):
    q = fred.parse_dbnomics(load(fixtures, "fred/dbnomics_A191RL-Q.json"), "A191RL1Q225SBEA", "x")
    m = fred.parse_dbnomics(load(fixtures, "fred/dbnomics_A229RX-M.json"), "A229RX0", "x")
    assert q[-1].obs_date.endswith(("-01-01", "-04-01", "-07-01", "-10-01")) and len(q) > 100
    assert m[-1].value > 10000


# ── S7 FEC ──
def test_fec_search_maps_tracked_names(fixtures):
    reg = load_registry()
    recs, unmatched = fec.parse_search(load(fixtures, "fec/search_with_tracked.json"), reg)
    assert [r.candidate_id for r in recs] == ["ossoff"] and unmatched == ["Jane Doe"]


def test_fec_real_search_has_no_tracked_filers(fixtures):
    recs, unmatched = fec.parse_search(load(fixtures, "fec/search_2028_P.json"), load_registry())
    assert recs == [] and len(unmatched) > 10


def test_fec_totals_and_small_donors(fixtures):
    rec = FecRecord(candidate_id="ossoff", fec_candidate_id="P80000001")
    fec.parse_totals(load(fixtures, "fec/totals_sample.json"), rec)
    fec.parse_by_size(load(fixtures, "fec/by_size_sample.json"), rec)
    assert rec.receipts == 1250000.5 and rec.cash_on_hand == 800000 and rec.small_donor_receipts == 400000


# ── S12 bios ──
def test_wiki_bios_batch(fixtures):
    by_title = {"Jon_Ossoff": "ossoff", "JD_Vance": "vance", "John_McEntee_(political_aide)": "mcentee",
                "Not_A_Real_Page_Forecast2028": "nobody"}
    recs = wiki_bios.parse_batch(load(fixtures, "wiki_bios/batch.json"), by_title)
    ids = {r.candidate_id for r in recs}
    assert {"ossoff", "vance"} <= ids and "nobody" not in ids
    assert all(r.extract for r in recs)


# ── S13 Voteview ──
def test_voteview_csv(fixtures):
    recs = voteview.parse_csv((fixtures / "voteview/members_sample.csv").read_text(), {"O000174", "V000137"})
    assert {r.bioguide_id for r in recs} == {"O000174", "V000137"}
    assert all(r.nominate_dim1 is None or -1 <= r.nominate_dim1 <= 1 for r in recs)


def test_voteview_missing_scores(fixtures):
    recs = voteview.parse_csv((fixtures / "voteview/members_missing_cols.csv").read_text(), {"O000174"})
    assert recs[0].nominate_dim1 is None


# ── S14 GDELT ──
def test_gdelt_timeline(fixtures):
    recs = gdelt.parse_timeline(load(fixtures, "gdelt/timeline_sample.json"), "ossoff")
    assert [r.date for r in recs][:2] == ["2026-11-01", "2026-11-02"]
    assert gdelt.parse_timeline(load(fixtures, "gdelt/timeline_empty.json"), "x") == []


# ── S11 status ──
def test_status_sections(fixtures):
    reg = load_registry()
    d = status.parse_candidates_section(
        (fixtures / "status/2028_Democratic_Party_presidential_primaries.html").read_text(),
        "D", "https://en.wikipedia.org/wiki/Dem#Candidates", reg,
    )
    r = status.parse_candidates_section(
        (fixtures / "status/2028_Republican_Party_presidential_primaries.html").read_text(),
        "R", "https://en.wikipedia.org/wiki/Rep#Candidates", reg,
    )
    by_id = {x.candidate_id: x for x in d + r}
    assert by_id["newsom"].status == "potential" and by_id["vance"].status == "potential"
    assert by_id["haley"].status == "declined" and by_id["haley"].confident
    assert by_id["ossoff"].status == "declined" and by_id["ossoff"].confident
    # Links point to the specific candidate heading or subsection + text fragment, never just #Candidates.
    assert by_id["newsom"].source_url == "https://en.wikipedia.org/wiki/Dem#Gavin_Newsom"
    assert by_id["haley"].source_url.startswith("https://en.wikipedia.org/wiki/Rep#Declined_to_run:~:text=Nikki%20Haley")
    assert by_id["ossoff"].source_url.startswith("https://en.wikipedia.org/wiki/Dem#Declined_to_run:~:text=Jon%20Ossoff")


def test_status_uncertainty_flags_human_review():
    reg = load_registry()
    html = """
    <section><h2>Candidates</h2>
      <section><h3 id="Expressed_interest">Expressed interest</h3>
        <section><h4 id="Gavin_Newsom">Gavin Newsom</h4></section>
      </section>
      <section><h3 id="Declined_to_run">Declined to run</h3>
        <ul>
          <li><a href="./Jon_Ossoff">Jon Ossoff</a>, U.S. senator from Georgia<sup class="mw-ref"><a href="#cite_note-1">[1]</a></sup></li>
          <li><a href="./Tim_Walz">Tim Walz</a>, governor of Minnesota</li>
          <li><a href="./Josh_Shapiro">Josh Shapiro</a>, governor of Pennsylvania<sup class="mw-ref"><a href="#cite_note-2">[2]</a></sup>[better source needed]</li>
          <li><a href="./Gavin_Newsom">Gavin Newsom</a>, governor of California<sup class="mw-ref"><a href="#cite_note-3">[3]</a></sup></li>
          <li><a href="./Pete_Buttigieg">Pete Buttigieg</a>, former secretary, has not ruled out a run<sup class="mw-ref"><a href="#cite_note-4">[4]</a></sup></li>
        </ul>
      </section>
    </section>
    """
    recs = {r.candidate_id: r for r in status.parse_candidates_section(html, "D", "https://en.wikipedia.org/wiki/Dem#Candidates", reg)}
    assert recs["ossoff"].confident is True
    assert recs["walz"].confident is False and "no citation" in recs["walz"].uncertainty_reason
    assert recs["shapiro"].confident is False and "better source" in recs["shapiro"].uncertainty_reason
    assert recs["newsom"].confident is False and "multiple sections" in recs["newsom"].uncertainty_reason
    assert recs["buttigieg"].confident is False and "ambiguous" in recs["buttigieg"].uncertainty_reason
    # Every uncertain record still carries a deep link for human review.
    for cid in ("walz", "shapiro", "newsom", "buttigieg"):
        assert "#Declined_to_run:~:text=" in recs[cid].source_url
