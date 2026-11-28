"""Profiles, issue stances and compass positions (spec 9). The issue list lives in content/issues.yaml; evidence
for each stance (votes, bills, quotes) is assembled in evidence.py."""
from __future__ import annotations

import functools
import math
import re
from urllib.parse import quote
from pathlib import Path
from typing import Any, Optional

import yaml

from . import evidence as E
from . import issues as I
from .api import schemas as S
from .db import store
from .paths import CONTENT_DIR

def issue_list() -> list[tuple[str, str]]:
    return [(i.id, i.label) for i in I.all_issues()]


NO_POSITION = "No clear public position yet."
RING_BASE = 6.0          # compass units (−10..10): ring radius for one well-documented issue
INFERRED_WEIGHT = 0.25   # an inferred stance counts a quarter (its uncertainty is doubled)
VOTE_SCORED_WEIGHT = 0.5 # on the economic axis, when DW-NOMINATE (built from the same roll calls) is blended in


def _load(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        with path.open() as f:
            return yaml.safe_load(f) or {}
    except yaml.YAMLError:
        return None


def reviewed_profile(cid: str) -> Optional[dict]:
    """A hand-checked profile Samuel has marked `status: reviewed` (overrides the automated one)."""
    p = _load(CONTENT_DIR / "profiles" / f"{cid}.yaml")
    return p if p and p.get("status") == "reviewed" else None


def profile(cid: str) -> Optional[dict]:
    """Reviewed profile if there is one; otherwise the automated, extractive profile (never AI-written)."""
    rp = reviewed_profile(cid)
    if rp:
        return {**rp, "origin": "reviewed"}
    from .autoprofile import get as auto_get
    return auto_get(cid)


def _bioguide(cid: str) -> Optional[str]:
    from .db.content import current_registry
    c = current_registry().get(cid)
    if c is not None and c.bioguide_id:
        return c.bioguide_id
    r = store.q1("SELECT bioguide_id FROM identities WHERE candidate_id=?", (cid,))
    return r["bioguide_id"] if r else None


def _compass(iss: I.Issue, pole: Optional[float]) -> tuple[Optional[float], Optional[float]]:
    """An issue's pole score → its compass contribution, by the weights in content/issues.yaml."""
    if pole is None:
        return None, None
    return (None if iss.econ is None else _num(pole * iss.econ)), (None if iss.social is None else _num(pole * iss.social))


def _reviewed_stances(cid: str) -> list[S.Stance]:
    """Hand-checked stances (content/stances/<id>.yaml), one line per issue, shown as written."""
    raw = {I.canonical(k): v for k, v in (_load(CONTENT_DIR / "stances" / f"{cid}.yaml") or {}).items()}
    out = []
    for iss in I.all_issues():
        s = raw.get(iss.id) or {}
        conf = s.get("confidence") if s.get("confidence") in ("stated_plan", "voting_record", "inferred", "reported") else "inferred"
        links = s.get("links") or []
        ev = [S.Evidence(kind=conf, text=s["stance"], source="Reviewed profile", url=links[0] if links else None,
                         date=str(s["as_of"]) if s.get("as_of") else None)] if s.get("stance") else []
        out.append(S.Stance(issue_id=iss.id, issue_label=iss.label, stance=s.get("stance") or NO_POSITION, plan=s.get("plan") or [],
                            confidence=conf, links=links, as_of=str(s["as_of"]) if s.get("as_of") else None,
                            econ_score=_num(s.get("econ_score")), social_score=_num(s.get("social_score")), evidence=ev,
                            counts={conf: 1} if ev else {}, pole_minus=iss.minus, pole_plus=iss.plus))
    return out


def stances(cid: str, shown: Optional[dict[str, list[str]]] = None, party: Optional[str] = None) -> list[S.Stance]:
    """One stance per issue with its evidence (up to three items, strongest first), its score and its sub-scores.
    `shown` is the admission-test result ({issue: [parties]}); with `party` it marks which issues to display."""
    if reviewed_profile(cid):
        return _reviewed_stances(cid)
    bioguide = _bioguide(cid)
    out = []
    found = E.for_candidate(cid, bioguide)
    for iss in I.all_issues():
        ev = found.get(iss.id) or E.IssueEvidence(issue_id=iss.id)
        top = ev.items[:E.SHOWN]
        econ, social = _compass(iss, ev.pole)
        kinds = [k for k in E.KINDS if ev.counts.get(k)]
        sub_label = {s.id: s.label for s in iss.subs}
        out.append(S.Stance(
            issue_id=iss.id, issue_label=iss.label, stance=top[0]["text"] if top else NO_POSITION,
            confidence=kinds[0] if kinds else "inferred", links=[i["url"] for i in top if i.get("url")],
            as_of=next((i["date"] for i in top if i.get("date")), None), econ_score=econ, social_score=social,
            evidence=[S.Evidence(kind=i["kind"], text=i["text"], source=i.get("source") or "", url=i.get("url"),
                                 date=i.get("date"), pole=i.get("pole"), sub=sub_label.get(i.get("sub"))) for i in top],
            counts=ev.counts, pole=ev.pole, pole_minus=iss.minus, pole_plus=iss.plus,
            subs=[S.SubScore(**x) for x in ev.subs], score_source=ev.source, no_record=not bioguide,
            shown=bool(top) or shown is None or party is None or party in shown.get(iss.id, [])))
    return out


def admitted() -> dict[str, list[str]]:
    """Admission test for every issue: which parties it shows for (see evidence.admitted)."""
    from .db.content import current_registry
    return E.admitted(list(current_registry()))


def _num(v: Any) -> Optional[float]:
    try:
        return None if v is None else max(-10.0, min(10.0, float(v)))
    except (TypeError, ValueError):
        return None


def voteview_dim1(bioguide: Optional[str]) -> Optional[float]:
    if not bioguide:
        return None
    r = store.q1("SELECT nominate_dim1 FROM voteview WHERE bioguide_id=? AND nominate_dim1 IS NOT NULL ORDER BY congress DESC LIMIT 1",
                 (bioguide,))
    return r["nominate_dim1"] if r else None


def quadrant(x: float, y: float) -> str:
    return ("Authoritarian " if y >= 0 else "Libertarian ") + ("Left" if x < 0 else "Right")


def compass_point(cand, p_pres: Optional[float] = None, in_top10: bool = False) -> S.CompassPoint:
    st = stances(cand.id)
    soc = [s.social_score for s in st if s.social_score is not None]
    scored = [s for s in st if s.econ_score is not None or s.social_score is not None]
    dim1 = voteview_dim1(cand.bioguide_id)
    econ = [(s.econ_score, s.score_source == "votes") for s in st if s.econ_score is not None]
    x: Optional[float] = None
    if econ:
        x = sum(v for v, _ in econ) / len(econ)
        if dim1 is not None:      # spec 9.3: blend with the voting record for (former) members of Congress
            # Anchor votes are roll calls DW-NOMINATE already counts, so the issue side's half of the blend shrinks by
            # VOTE_SCORED_WEIGHT for the share of issues scored from votes (all from votes: issues 1/3, Voteview 2/3).
            f_votes = sum(1 for _, v in econ if v) / len(econ)
            a = 0.5 * (1 - (1 - VOTE_SCORED_WEIGHT) * f_votes)
            x = (a * x + 0.5 * dim1 * 10) / (a + 0.5)
    elif dim1 is not None:
        x = dim1 * 10
    y = sum(soc) / len(soc) if soc else None
    n_eff = sum(INFERRED_WEIGHT if s.confidence in ("inferred", "reported") else 1.0 for s in scored)
    radius = min(7.0, RING_BASE / math.sqrt(n_eff)) if n_eff > 0 else None
    prof = profile(cand.id) or {}
    why = re.sub(r"\s*\[\d+\]", "", prof.get("compass_why") or "").strip()
    if x is not None and y is not None and not why:
        why = f"{'Left' if x < 0 else 'Right'} of center on economics and {'more authoritarian' if y >= 0 else 'more libertarian'} on personal freedom, " \
              f"based on {len(scored)} scored issue{'s' if len(scored) != 1 else ''}" + \
              (" and their congressional voting record (Voteview)." if dim1 is not None else ".")
    return S.CompassPoint(id=cand.id, name=cand.name, short=cand.short, party=cand.party,
                          x=None if x is None else round(x, 2), y=None if y is None else round(y, 2),
                          radius=None if radius is None else round(radius, 2),
                          quadrant=quadrant(x, y) if x is not None and y is not None else None, why=why,
                          n_scored=len(scored), voteview_dim1=dim1, p_pres=p_pres, in_top10=in_top10)


@functools.lru_cache(maxsize=1)
def rubric_md() -> str:
    for p in (CONTENT_DIR / "RUBRIC.md", CONTENT_DIR.parent.parent.parent / "docs" / "RUBRIC.md"):
        if p.exists():
            return p.read_text()
    return ""


MARKER = re.compile(r"\[(\d+)\]")


def sources(prof: dict) -> list[dict]:
    return [s for s in (prof.get("sources") or []) if isinstance(s, dict) and s.get("url")]


# ───────────────────────── "In the data": what every other source says about this candidate ─────────────────────────

def _fmt_money(v: float) -> str:
    return f"${v / 1e6:.1f}M" if v >= 1e6 else f"${v / 1e3:.0f}K" if v >= 1e3 else f"${v:.0f}"


def _date_words(iso: Optional[str]) -> Optional[str]:
    from datetime import date
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return None
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def data_points(cand, inputs: dict, details: dict, cycle_year: int) -> list[S.DataPoint]:
    """One plain sentence per source that has something on this candidate, each linked to where it came from.
    Fixed templates over the stored numbers; a source with nothing on them is skipped (FEC says so explicitly)."""
    from .candidates import PARTY_NAMES
    out: list[S.DataPoint] = []
    party_word = {"D": "Democratic", "R": "Republican", "I": "Independent / third-party"}.get(cand.party, cand.party)
    nom = (((inputs.get("nomination") or {}).get(cand.party) or {}).get("candidates") or {}).get(cand.id) or {}
    det = (details.get("candidates") or {}).get(cand.id) or {}

    poll = nom.get("poll") or {}
    if poll.get("value") is not None:
        src = store.q1("SELECT source_url FROM polls WHERE candidate_id=? AND source_url IS NOT NULL ORDER BY end_date DESC LIMIT 1", (cand.id,))
        rank = det.get("poll_rank_in_party")
        latest = f"; latest {_date_words(poll.get('latest'))}" if poll.get("latest") else ""
        out.append(S.DataPoint(kind="polls", label="Primary polls",
                               text=f"Averaging {poll['value']:.1f}% in national {party_word} primary polls"
                                    f"{f' ({_ord(rank)} in the field)' if rank else ''} across {poll.get('n_polls', 0)} polls"
                                    f"{latest}.",
                               source="Wikipedia polls", url=src["source_url"] if src else None))
    if cand.party in ("D", "R") and nom.get("market_raw") is not None:
        r = det.get("market_rank_in_party")
        out.append(S.DataPoint(kind="markets", label="Nomination markets",
                               text=f"Betting markets give them a {nom['market_raw'] * 100:.1f}% chance to win the {party_word} nomination"
                                    f"{f' ({_ord(r)} in the field)' if r else ''}.",
                               source="Kalshi · Polymarket", url=None))
    comp = ((inputs.get("comparison") or {}).get(cand.id) or {}).get("avg")
    if comp is not None:
        out.append(S.DataPoint(kind="markets", label="Presidency markets",
                               text=f"Betting markets give them a {comp * 100:.1f}% chance to win the presidency.",
                               source="Kalshi · Polymarket", url=None))
    fav, unf = nom.get("favorability"), nom.get("unfavorable")
    nr = nom.get("name_recognition")
    known = f"; about {nr * 100:.0f}% know enough to form an opinion" if nr is not None else ""
    if fav is not None:
        group_word = "Democrats" if cand.party == "D" else "Republicans" if cand.party == "R" else "voters"
        fav_label = "Favorability" if cand.party == "I" else "Standing in their party"
        out.append(S.DataPoint(kind="polls", label=fav_label,
                               text=f"{fav:.0f}% of {group_word} view them favorably"
                                    f"{f' and {unf:.0f}% unfavorably' if unf is not None else ''}"
                                    f"{known}.",
                               source="Party favorability polls", url=None))
    ends = store.q("SELECT endorser, source_url FROM endorsements WHERE candidate_id=? ORDER BY date DESC", (cand.id,))
    if ends:
        names = ", ".join(e["endorser"] for e in ends[:3])
        out.append(S.DataPoint(kind="endorsements", label="Endorsements",
                               text=(f"{len(ends)} tracked endorsements, including {names}." if len(ends) > 1
                                     else f"1 tracked endorsement, from {names}."),
                               source="Wikipedia endorsements", url=next((e["source_url"] for e in ends if e["source_url"]), None)))
    if cand.bioguide_id:
        v = store.q1("SELECT congress, chamber, nominate_dim1, chamber_pct FROM voteview WHERE bioguide_id=? AND nominate_dim1 IS NOT NULL "
                     "ORDER BY congress DESC LIMIT 1", (cand.bioguide_id,))
        if v:
            body = "Senate" if v["chamber"] == "Senate" else "House"
            if v["chamber_pct"] is not None:
                pct = v["chamber_pct"]
                lean = (f"more conservative than {pct * 100:.0f}%" if pct >= 0.5 else f"more liberal than {(1 - pct) * 100:.0f}%")
                text = (f"Voted {lean} of the {body} in the {_ord(v['congress'])} Congress (Voteview score "
                        f"{v['nominate_dim1']:+.2f}, from −1 most liberal to +1 most conservative).")
            else:
                text = (f"Voteview score of {v['nominate_dim1']:+.2f} in the {body} during the {_ord(v['congress'])} Congress "
                        f"(−1 most liberal to +1 most conservative).")
            out.append(S.DataPoint(kind="votes", label="Voting record", text=text, source="Voteview", url="https://voteview.com/congress/" + body.lower()))
    fil = store.q1("SELECT fec_candidate_id, first_file_date FROM fec_filings WHERE candidate_id=? ORDER BY first_file_date DESC LIMIT 1", (cand.id,))
    if fil:
        tot = store.q1("SELECT receipts, cash_on_hand, coverage_end_date FROM fec_totals WHERE candidate_id=? ORDER BY fetched_at DESC LIMIT 1", (cand.id,))
        money = (f" Raised {_fmt_money(tot['receipts'])}, {_fmt_money(tot['cash_on_hand'] or 0)} on hand as of {_date_words(tot['coverage_end_date'])}."
                 if tot and tot["receipts"] is not None else "")
        out.append(S.DataPoint(kind="money", label="Campaign money",
                               text=f"Filed a presidential campaign with the FEC on {_date_words(fil['first_file_date'])}.{money}",
                               source="FEC", url=f"https://www.fec.gov/data/candidate/{fil['fec_candidate_id']}/"))
    else:
        out.append(S.DataPoint(kind="money", label="Campaign money",
                               text=f"No {cycle_year} presidential campaign filed with the FEC yet. Fundraising totals will appear here once they file.",
                               source="FEC", url="https://www.fec.gov/data/candidates/president/"))
    pv = [r["views"] for r in store.q("SELECT views FROM pageviews WHERE candidate_id=? ORDER BY date DESC LIMIT 14", (cand.id,))]
    if len(pv) >= 7:
        wk, prev = sum(pv[:7]) / 7, (sum(pv[7:14]) / len(pv[7:14]) if len(pv) > 7 else None)
        trend = ""
        if prev:
            ch = wk / prev - 1
            trend = (f" Up {ch * 100:.0f}% from the week before." if ch >= 0.15 else
                     f" Down {-ch * 100:.0f}% from the week before." if ch <= -0.15 else " About the same as the week before.")
        title = cand.wikipedia_title or ""
        out.append(S.DataPoint(kind="attention", label="Public attention",
                               text=f"Their English Wikipedia article was read about {wk:,.0f} times a day over the past week.{trend}",
                               source="Wikipedia pageviews",
                               url=f"https://pageviews.wmcloud.org/?project=en.wikipedia.org&pages={quote(title, safe="")}&range=latest-90"))
    rows = store.q("SELECT date, value FROM gdelt_buzz WHERE candidate_id=? ORDER BY date DESC LIMIT 14", (cand.id,))
    vals = [r["value"] for r in rows if r["value"] is not None]
    if len(vals) >= 7:
        wk, prev = sum(vals[:7]) / 7, (sum(vals[7:14]) / len(vals[7:14]) if len(vals) > 7 else None)
        trend = ""
        if prev:
            ch = wk / prev - 1
            trend = " Up " + f"{ch * 100:.0f}% from the week before." if ch >= 0.15 else " Down " + f"{-ch * 100:.0f}% from the week before." if ch <= -0.15 else " Roughly steady from the week before."
        out.append(S.DataPoint(kind="news", label="News coverage",
                               text=f"Mentioned in {wk:.3f}% of worldwide news articles tracked by GDELT on an average day over the past week.{trend}",
                               source="GDELT", url="https://www.gdeltproject.org/"))
    return out


def _ord(n: Optional[int]) -> str:
    from .explain.text import ordinal
    return ordinal(n) or ""


def signal_line(cid: str, party: str, inputs: dict, reg) -> Optional[str]:
    """Compact "Polls 33.7% · Markets 33% · Votes: more conservative than 80% of the Senate" for list rows."""
    nom = (((inputs.get("nomination") or {}).get(party) or {}).get("candidates") or {}).get(cid) or {}
    bits = []
    if party == "I":
        comp = ((inputs.get("comparison") or {}).get(cid) or {}).get("avg")
        if comp is not None:
            bits.append(f"Presidency markets {comp * 100:.1f}%")
    else:
        if (nom.get("poll") or {}).get("value") is not None:
            bits.append(f"Primary polls {nom['poll']['value']:.1f}%")
        if nom.get("market_raw") is not None:
            bits.append(f"Nomination markets {nom['market_raw'] * 100:.1f}%")
    c = reg.get(cid) if reg else None
    if c is not None and c.bioguide_id:
        v = store.q1("SELECT chamber, chamber_pct FROM voteview WHERE bioguide_id=? AND chamber_pct IS NOT NULL ORDER BY congress DESC LIMIT 1",
                     (c.bioguide_id,))
        if v:
            pct = v["chamber_pct"]
            body = "Senate" if v["chamber"] == "Senate" else "House"
            bits.append(f"Votes {'right' if pct >= 0.5 else 'left'} of {(pct if pct >= 0.5 else 1 - pct) * 100:.0f}% of the {body}")
    return " · ".join(bits) or None
