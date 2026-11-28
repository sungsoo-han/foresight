"""The one-line verdict on a profile, built from the candidate's own numbers by fixed rules (no AI):

1. where they stand (front-runner, party leader, contender, within reach, or long shot), with their chance,
   their place in their party, and who they trail or lead;
2. a qualifier when one applies (sitting VP, little-known front-runner, new name from the markets);
3. at most one "what's happening": a real move over the last month, a news-coverage surge, or markets and polls
   disagreeing about them.

Long shots with nothing going on get one short sentence; anyone who starts moving gets specifics."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

from ..db import store
from .text import fill, ordinal, pct_txt, templates

MIN_SPAN_DAYS = 5          # a "move" needs at least this much history behind it


def _pct(p: Optional[float]) -> Optional[str]:
    t = pct_txt(p)
    return None if t is None else ("under 1%" if t == "<1" else f"{t}%")


def _party_noun(p: str) -> str:
    return {"D": "Democrat", "R": "Republican", "I": "Independent / third-party"}.get(p, p)


def _history(cid: str, today: Optional[str]) -> Optional[tuple[float, float, str]]:
    """(chance then, chance now, date then) over the last ~30 days, if there's enough history."""
    end = date.fromisoformat(today) if today else date.today()
    rows = store.q("SELECT date, p_pres_median FROM candidate_daily WHERE candidate_id=? AND date>=? AND p_pres_median IS NOT NULL "
                   "ORDER BY date", (cid, (end - timedelta(days=30)).isoformat()))
    if len(rows) < 2:
        return None
    first, last = rows[0], rows[-1]
    if (date.fromisoformat(last["date"]) - date.fromisoformat(first["date"])).days < MIN_SPAN_DAYS:
        return None
    return first["p_pres_median"], last["p_pres_median"], first["date"]


def _buzz(cid: str, field: list[str]) -> tuple[bool, Optional[float], str]:
    """(leads the field in attention this week, this week ÷ last week, source). Wikipedia pageviews when we have
    them for this candidate, else GDELT news volume."""
    since = (date.today() - timedelta(days=14)).isoformat()
    src = "pageviews"
    rows = store.q("SELECT candidate_id, date, views AS value FROM pageviews WHERE date >= ?", (since,))
    if not any(r["candidate_id"] == cid for r in rows):
        src = "gdelt"
        rows = store.q("SELECT candidate_id, date, value FROM gdelt_buzz WHERE date >= ?", (since,))
    cut = (date.today() - timedelta(days=7)).isoformat()
    week: dict[str, list[float]] = {}
    prev: dict[str, list[float]] = {}
    for r in rows:
        if r["value"] is None:
            continue
        (week if r["date"] >= cut else prev).setdefault(r["candidate_id"], []).append(r["value"])
    mean = lambda v: sum(v) / len(v) if v else None   # noqa: E731
    mine = mean(week.get(cid, []))
    if mine is None:
        return False, None, src
    others = [mean(week[c]) for c in field if c != cid and week.get(c)]
    leads = bool(others) and len(others) >= 3 and mine > max(others)
    before = mean(prev.get(cid, []))
    return leads, (mine / before if before else None), src


def _month(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}"


def verdict(cid: str, inputs: dict, details: dict, ref_date: Optional[str] = None) -> Optional[str]:
    T = templates()["verdict_dynamic"]
    cands = inputs.get("candidates", {})
    me = cands.get(cid)
    det = (details.get("candidates") or {}).get(cid) or {}
    if me is None or det.get("p_pres") is None:
        return None
    if me.get("status") in ("declined", "withdrawn"):
        return T["declined"]
    party = me["party"]
    C = (inputs.get("nomination") or {}).get(party, {}).get("candidates", {})
    nom = C.get(cid, {})
    allc = details.get("candidates") or {}
    ranked = sorted([c for c in allc if allc[c].get("p_pres") is not None], key=lambda c: -allc[c]["p_pres"])
    in_party = [c for c in ranked if (cands.get(c) or {}).get("party") == party
                and (cands.get(c) or {}).get("status") not in ("declined", "withdrawn")]
    prank = in_party.index(cid) + 1 if cid in in_party else None
    p = det["p_pres"]
    short = lambda c: (cands.get(c) or {}).get("short") or c   # noqa: E731
    ctx: dict[str, Any] = {"p": _pct(p), "p_nom": _pct(det.get("p_nom")), "party": _party_noun(party),
                           "rank_party": (ordinal(prank) or "").capitalize() or None}

    # 1. where they stand
    if det.get("rank") == 1 and len(ranked) > 1:
        nxt = ranked[1]
        s = fill(T["front_runner"], next=short(nxt), next_p=_pct(allc[nxt]["p_pres"]), **ctx)
    elif party == "I":
        if prank == 1 and p >= 0.02:
            s = fill(T["ind_leader"], **ctx)
        elif p >= 0.02:
            s = fill(T["ind_contender"], **ctx)
        else:
            s = fill(T["ind_long_shot"], **ctx)
    elif prank == 1:
        rival = in_party[1] if len(in_party) > 1 else None
        s = fill(T["party_leader"], rival=short(rival) if rival else None, **ctx) or fill(T["party_leader_alone"], **ctx)
    elif p >= 0.05:
        s = fill(T["contender"], leader=short(in_party[0]) if in_party else None, **ctx)
    elif p >= 0.02:
        s = fill(T["within_reach"], **ctx)
    else:
        s = fill(T["long_shot"], **ctx)
    out = [s] if s else []

    # 2. a qualifier
    flags = nom.get("structural_flags") or {}
    nr = nom.get("name_recognition")
    if me.get("provisional"):
        out.append(T["provisional"])
    elif flags.get("sitting_vp"):
        out.append(T["sitting_vp"])
    elif prank == 1 and nr is not None and nr < 0.5:
        out.append(T["unknown_leader"])

    # 3. one thing that's happening
    happening = None
    h = _history(cid, ref_date)
    if h:
        a, b, since = h
        if b - a >= 0.005 and b >= a * 1.4:
            happening = fill(T["rising"], a=_pct(a), b=_pct(b), since=_month(since))
        elif a - b >= 0.005 and b <= a / 1.4:
            happening = fill(T["falling"], a=_pct(a), b=_pct(b), since=_month(since))
    if not happening:
        leads, ratio, src = _buzz(cid, list(allc))
        sfx = "_pv" if src == "pageviews" and "buzz_surge_pv" in T else ""
        if ratio is not None and ratio >= 2:
            happening = fill(T["buzz_surge" + sfx], x=f"{ratio:.0f}" if ratio >= 3 else f"{ratio:.1f}")
        elif leads and p >= 0.02:
            happening = T["buzz_leader" + sfx]
    if not happening:
        m, pr = det.get("market_rank_in_party"), det.get("poll_rank_in_party")
        if m and pr and pr - m >= 3:
            happening = fill(T["markets_over_polls"], m_rank=ordinal(m), p_rank=ordinal(pr))
        elif m and pr and m - pr >= 3:
            happening = fill(T["polls_over_markets"], m_rank=ordinal(m), p_rank=ordinal(pr))
    if happening:
        out.append(happening)
    return " ".join(out) or None
