"""Gather the latest good value of every model input from the database into one plain, JSON-serialisable
snapshot. The model only ever sees this snapshot, so "what moved" can swap one signal at a time."""
from __future__ import annotations

import math
from dataclasses import asdict
from datetime import date, datetime, timezone
from typing import Any, Optional

from ..candidates import Registry
from ..config_loader import weights_cfg
from ..db import store
from ..freshness import manual_status, source_status
from .polls import Pollsters, weighted_average
from .weights import half_life

MARKETS = ("pres", "party", "nom_d", "nom_r")


def _latest_micro(max_age_hours: float = 3.0) -> dict[tuple, dict]:
    """Latest order-book and price-history summary per (venue, market, candidate or party), if fresh enough."""
    out: dict[tuple, dict] = {}
    now = datetime.now(timezone.utc)
    for venue in ("kalshi", "polymarket"):
        last = store.q1("SELECT MAX(fetched_at) AS t FROM market_micro WHERE venue=?", (venue,))
        t = store.parse_iso(last["t"]) if last and last["t"] else None
        if t is None or (now - t).total_seconds() > max_age_hours * 3600:
            continue
        for r in store.q("SELECT * FROM market_micro WHERE venue=? AND fetched_at=?", (venue, last["t"])):
            who = r["candidate_id"] or r["party"]
            if who:
                out[(venue, r["market"], who)] = dict(r)
    return out


def _latest_market_rows(market: str, micro: Optional[dict] = None, use_twap: bool = False) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for venue in ("kalshi", "polymarket"):
        last = store.q1("SELECT MAX(fetched_at) AS t FROM market_prices WHERE venue=? AND market=?", (venue, market))
        if last and last["t"]:
            out[venue] = [dict(r) for r in store.q(
                "SELECT * FROM market_prices WHERE venue=? AND market=? AND fetched_at=?", (venue, market, last["t"]))]
            for r in out[venue]:
                m = (micro or {}).get((venue, market, r.get("candidate_id") or r.get("party")))
                if not m:
                    continue
                r["rv_daily"] = m.get("rv_daily")
                # The 24-hour time-weighted price, when the calibration gate adopted it (weights.yaml market_twap).
                if use_twap and m.get("twap_24h") is not None and 0.001 <= m["twap_24h"] <= 0.999:
                    r["used_price"] = m["twap_24h"]
    return out


def _pageview_stats(on: date, window: int = 60) -> dict[str, dict]:
    """Per candidate: median daily Wikipedia views over the last `window` days and the mean of the last 7."""
    since = date.fromordinal(on.toordinal() - window).isoformat()
    by: dict[str, list[tuple[str, int]]] = {}
    for r in store.q("SELECT candidate_id, date, views FROM pageviews WHERE date > ? AND date <= ?", (since, on.isoformat())):
        by.setdefault(r["candidate_id"], []).append((r["date"], r["views"]))
    out = {}
    for cid, rows in by.items():
        if len(rows) < 20:
            continue
        rows.sort()
        vals = sorted(v for _, v in rows)
        med = vals[len(vals) // 2]
        week_ago = date.fromordinal(on.toordinal() - 7).isoformat()
        recent = [v for d, v in rows if d > week_ago]
        if not recent:          # no readings in the past week: a stale spike must not keep widening the range
            continue
        out[cid] = {"median": med, "recent": sum(recent) / len(recent)}
    return out



def blend_event(rows_by_venue: dict[str, list[dict]], key: str, exponent: float) -> dict[str, dict]:
    """Spec 6.1: per venue, trim the long-shot bias (p ** exponent) and rescale the whole event (including names
    we don't track) to 1; then blend venues by volume (7-day where both venues have it, else total)."""
    per: dict[str, dict[str, dict]] = {}
    for venue, rows in rows_by_venue.items():
        tot = sum((r["used_price"] or 0) ** exponent for r in rows)
        if tot <= 0:
            continue
        for r in rows:
            who = r.get(key)
            if not who:
                continue
            per.setdefault(who, {})[venue] = {
                "raw": r["used_price"], "trimmed": (r["used_price"] ** exponent) / tot,
                "vol7": r.get("volume_7d"), "vol": r.get("volume") or 0.0,
                "half_spread": ((r["ask"] - r["bid"]) / 2) if r.get("ask") is not None and r.get("bid") is not None else 0.05,
                "rv": r.get("rv_daily"),
            }
    out = {}
    for who, venues in per.items():
        use7 = all(v.get("vol7") for v in venues.values()) and len(venues) > 1
        vols = {k: (v["vol7"] if use7 else v["vol"]) or 0.0 for k, v in venues.items()}
        vt = sum(vols.values())
        if vt > 0:
            p = sum(v["trimmed"] * vols[k] for k, v in venues.items()) / vt
        else:
            p = sum(v["trimmed"] for v in venues.values()) / len(venues)
        out[who] = {
            "p": p,
            "raw": {k: v["raw"] for k, v in venues.items()},
            "raw_avg": sum(v["raw"] for v in venues.values()) / len(venues),
            "half_spread": sum(v["half_spread"] for v in venues.values()) / len(venues),
            "rv": (lambda xs: sum(xs) / len(xs) if xs else None)([v["rv"] for v in venues.values() if v.get("rv") is not None]),
        }
    return out


def _polls(race: str, geo: str = "US") -> list[dict]:
    return [dict(r) for r in store.q(
        """SELECT pollster, end_date, sample_size, population, candidate_id, share, matchup, poll_key
           FROM polls WHERE race=? AND geography=? AND version_flag IS NULL""", (race, geo))]


def _avg_dict(a) -> Optional[dict]:
    return asdict(a) if a else None


def gather(reg: Registry, on: Optional[date] = None) -> dict[str, Any]:
    cfg = weights_cfg()
    on = on or datetime.now().astimezone().date()     # the machine's local date (what the reader sees)
    hl = half_life(cfg, on)
    pol = Pollsters()
    exp = float(cfg["longshot_exponent"])
    active = [c for c in reg if c.active and c.party in ("D", "R", "I")]

    # Markets (with the order-book summary from market_depth: time-weighted price if adopted, realised volatility)
    micro = _latest_micro()
    twap = bool(cfg.get("market_twap", False))
    pres = blend_event(_latest_market_rows("pres"), "candidate_id", exp)
    nom = {"D": blend_event(_latest_market_rows("nom_d", micro, twap), "candidate_id", exp),
           "R": blend_event(_latest_market_rows("nom_r", micro, twap), "candidate_id", exp)}
    party_evt = blend_event(_latest_market_rows("party", micro, twap), "party", exp)

    # Wikipedia attention spikes widen ranges (never the central number). Pageviews do not set name recognition: that
    # failed the calibration gate (docs/BACKTEST.md).
    pv_stats = _pageview_stats(on)
    rng_cfg = cfg.get("ranges") or {}
    spike_ratio, spike_widen = float(rng_cfg.get("attention_spike_ratio", 0) or 0), float(rng_cfg.get("attention_spike_widen", 1.0))

    # Endorsements and structural points
    pts_cfg = cfg["endorsement_points"]
    endorse: dict[str, float] = {}
    endorse_n: dict[str, int] = {}
    top_endorser: dict[str, tuple[float, str]] = {}
    for r in store.q("SELECT * FROM endorsements"):
        cand = reg.get(r["candidate_id"])
        if cand is None:
            continue
        t = r["endorser_type"]
        pts = pts_cfg.get(t, 0)
        if t == "president" and cand.party != "R":     # spec S8: Trump 25 (Republicans only)
            pts = 0
        endorse[cand.id] = endorse.get(cand.id, 0) + pts
        if pts > 0:
            endorse_n[cand.id] = endorse_n.get(cand.id, 0) + 1
            if pts > top_endorser.get(cand.id, (0, ""))[0]:
                top_endorser[cand.id] = (pts, r["endorser"])
    s_cfg = cfg["structural_points"]
    structural: dict[str, float] = {}
    structural_flags: dict[str, dict] = {}
    for r in store.q("SELECT * FROM structural"):
        structural[r["candidate_id"]] = sum(s_cfg[k] for k in s_cfg if r[k])
        structural_flags[r["candidate_id"]] = {k: bool(r[k]) for k in s_cfg}

    # Manual inputs: latest per (type, candidate)
    manual: dict[tuple, dict] = {}
    for r in store.q("SELECT * FROM manual_inputs ORDER BY as_of_date, id"):
        manual[(r["input_type"], r["candidate_id"])] = dict(r)
    manual_red = manual_status().status == "red"

    # FEC money (latest per candidate)
    money: dict[str, dict] = {}
    for r in store.q("""SELECT * FROM fec_totals f WHERE fetched_at=(SELECT MAX(fetched_at) FROM fec_totals f2
                        WHERE f2.candidate_id=f.candidate_id)"""):
        money[r["candidate_id"]] = dict(r)

    # Calendar
    cal: dict[str, list[dict]] = {"D": [], "R": []}
    for r in store.q("SELECT * FROM calendar ORDER BY party, ord"):
        cal[r["party"]].append(dict(r))

    nomination: dict[str, Any] = {}
    for party in ("D", "R"):
        race = f"{party}-primary"
        nat = _polls(race, "US")
        first = next((c["date"] for c in cal[party] if c.get("date")), None)
        early_states = [c["state"] for c in cal[party][:4]]
        state_polls = {s: _polls(race, s) for s in early_states}
        cands = {}
        for c in active:
            if c.party != party:
                continue
            mine = [{**p, "v": p["share"]} for p in nat if p["candidate_id"] == c.id]
            pa = weighted_average(mine, "v", on, hl, pol)
            # Early states: calendar position weights 1, 1/2, 1/3, 1/4 over states with an average.
            ew = ev = en = 0.0
            for pos, s in enumerate(early_states, 1):
                sp = [{**p, "v": p["share"]} for p in state_polls[s] if p["candidate_id"] == c.id]
                a = weighted_average(sp, "v", on, hl, pol)
                if a:
                    ew += 1 / pos
                    ev += a.value / pos
                    en += a.n_eff_sample / pos
            fav = manual.get(("in_party_fav", c.id))
            m = money.get(c.id)
            mval = None
            if m and (m.get("small_donor_receipts") is not None or m.get("cash_on_hand") is not None):
                mval = 0.7 * math.log1p(m.get("small_donor_receipts") or 0) + 0.3 * math.log1p(m.get("cash_on_hand") or 0)
            nm = nom[party].get(c.id)
            pvs = pv_stats.get(c.id)
            spike = bool(pvs and spike_ratio > 0 and pvs["median"] >= 50 and pvs["recent"] >= spike_ratio * pvs["median"])
            cands[c.id] = {
                "poll": _avg_dict(pa),
                "market": nm["p"] if nm else None,
                "market_raw": nm["raw_avg"] if nm else None,
                "market_half_spread": nm["half_spread"] if nm else None,
                "market_rv": nm.get("rv") if nm else None,
                "endorsements": endorse.get(c.id, 0.0),
                "endorsement_count": endorse_n.get(c.id, 0),
                "top_endorser": top_endorser.get(c.id, (0, None))[1],
                "favorability": (fav["favorable"] - fav["unfavorable"]) if fav else None,
                "unfavorable": fav["unfavorable"] if fav else None,
                "name_recognition": (1 - (fav["no_opinion"] or 0) / 100) if fav and fav.get("no_opinion") is not None else None,
                "pageviews_median": pvs["median"] if pvs else None,
                "attention_widen": spike_widen if spike else 1.0,
                "structural": structural.get(c.id, 0.0),
                "structural_flags": structural_flags.get(c.id, {}),
                "early_states": (ev / ew) if ew > 0 else None,
                "early_states_n": (en / ew) if ew > 0 else None,
                "money": mval,
            }
        tracked_sum = sum(nom[party][cid]["raw_avg"] for cid in cands if cid in nom[party])
        nomination[party] = {"candidates": cands, "first_contest": first, "early_states": early_states,
                             "tracked_market_sum": tracked_sum}

    # Independent / third-party contenders (no primary nomination market; presidency market + endorsements/money/fav).
    cands_i = {}
    for c in active:
        if c.party != "I":
            continue
        fav = manual.get(("in_party_fav", c.id))
        m = money.get(c.id)
        mval = None
        if m and (m.get("small_donor_receipts") is not None or m.get("cash_on_hand") is not None):
            mval = 0.7 * math.log1p(m.get("small_donor_receipts") or 0) + 0.3 * math.log1p(m.get("cash_on_hand") or 0)
        pm = pres.get(c.id)
        pvs = pv_stats.get(c.id)
        spike = bool(pvs and spike_ratio > 0 and pvs["median"] >= 50 and pvs["recent"] >= spike_ratio * pvs["median"])
        cands_i[c.id] = {
            "poll": None,
            "market": pm["p"] if pm else None,
            "market_raw": pm["raw_avg"] if pm else None,
            "market_half_spread": pm["half_spread"] if pm else None,
            "market_rv": pm.get("rv") if pm else None,
            "endorsements": endorse.get(c.id, 0.0),
            "endorsement_count": endorse_n.get(c.id, 0),
            "top_endorser": top_endorser.get(c.id, (0, None))[1],
            "favorability": (fav["favorable"] - fav["unfavorable"]) if fav else None,
            "unfavorable": fav["unfavorable"] if fav else None,
            "name_recognition": (1 - (fav["no_opinion"] or 0) / 100) if fav and fav.get("no_opinion") is not None else None,
            "pageviews_median": pvs["median"] if pvs else None,
            "attention_widen": spike_widen if spike else 1.0,
            "structural": structural.get(c.id, 0.0),
            "structural_flags": structural_flags.get(c.id, {}),
            "early_states": None,
            "early_states_n": None,
            "money": mval,
        }
    tracked_i_sum = sum(pres[cid]["raw_avg"] for cid in cands_i if cid in pres)
    nomination["I"] = {"candidates": cands_i, "first_contest": None, "early_states": [],
                       "tracked_market_sum": tracked_i_sum}

    # Party race inputs
    appr_rows = [dict(r) for r in store.q("SELECT pollster, end_date, sample_size, population, approve, disapprove FROM approval_polls")]
    for (t, _), m in manual.items():
        if t == "approval":
            appr_rows.append({"pollster": "Manual entry", "end_date": m["as_of_date"], "sample_size": None, "population": "A",
                              "approve": m["approve"], "disapprove": m["disapprove"]})
    for r in appr_rows:
        r["net"] = r["approve"] - r["disapprove"]
    in_party = cfg["fundamentals"]["in_party"]
    # A pollster leaning D by L points understates a Republican president's net approval by about L: add it back.
    appr = weighted_average(appr_rows, "net", on, hl, pol, lean_sign=-1.0 if in_party == "R" else 1.0)
    gdp_row = store.q1("""SELECT obs_date, value FROM econ WHERE series_id='A191RL1Q225SBEA' ORDER BY obs_date DESC, realtime_start DESC LIMIT 1""")
    fund = None
    if appr and gdp_row:
        f = cfg["fundamentals"]
        share = (f["intercept"] + f["approval"] * appr.value + f["gdp"] * gdp_row["value"]
                 + f.get("first_term_incumbent", 0.0) * (1 if f.get("in_party_first_term_incumbent_running") else 0)
                 + f.get("two_terms", 0.0) * (1 if f.get("in_party_two_plus_terms") else 0))
        margin_in = 2 * (share - 50)
        stale = source_status("approval").status == "red" or source_status("fred").status == "red"
        fund = {"margin": margin_in if in_party == "D" else -margin_in, "net_approval": appr.value, "approval_polls": appr.n_polls,
                "gdp": gdp_row["value"], "gdp_quarter": gdp_row["obs_date"], "in_party_share": share, "stale": stale}

    mc = cfg["mood"]
    pieces = {k: (manual.get((k, None)) or {}).get("value") for k in ("generic_ballot", "party_fav_gap", "top_issue_trust_gap", "party_id_gap")}
    have = {k: v for k, v in pieces.items() if v is not None}
    mood = None
    if have:
        wsum = sum(mc[k] for k in have)
        mood = {"margin": mc["shrink"] * sum(mc[k] * v for k, v in have.items()) / wsum, "pieces": pieces, "stale": manual_red}

    # Head-to-heads: average D margin per two-way matchup (house-lean adjusted)
    h2h: dict[str, dict] = {}
    gen = _polls("general", "US")
    by_poll: dict[str, dict] = {}
    for p in gen:
        by_poll.setdefault(p["poll_key"], {"pollster": p["pollster"], "end_date": p["end_date"], "sample_size": p["sample_size"],
                                           "population": p["population"], "matchup": p["matchup"], "shares": {}})["shares"][p["candidate_id"]] = p["share"]
    by_matchup: dict[str, list[dict]] = {}
    for pk, p in by_poll.items():
        ids = list(p["shares"])
        if len(ids) != 2:
            continue
        d = next((i for i in ids if reg.get(i) and reg.get(i).party == "D"), None)
        r = next((i for i in ids if reg.get(i) and reg.get(i).party == "R"), None)
        if not d or not r:
            continue
        by_matchup.setdefault(f"{d}|{r}", []).append({**p, "margin": p["shares"][d] - p["shares"][r]})
    for key, rows in by_matchup.items():
        a = weighted_average(rows, "margin", on, hl, pol, lean_sign=1.0)
        if a:
            d, r = key.split("|")
            h2h[key] = {"d": d, "r": r, "margin": a.value, "n_polls": a.n_polls, "n_eff_sample": a.n_eff_sample}

    party_mkt = party_evt.get("D")
    general = {"fundamentals": fund, "mood": mood,
               "market_D": party_mkt["p"] / (party_mkt["p"] + party_evt.get("R", {"p": 1 - party_mkt["p"]})["p"]) if party_mkt else None,
               "market_D_raw": party_mkt["raw"] if party_mkt else {}, "market_half_spread": party_mkt["half_spread"] if party_mkt else None,
               "market_rv": party_mkt.get("rv") if party_mkt else None,
               "h2h": h2h}

    comparison = {cid: {"kalshi": v["raw"].get("kalshi"), "polymarket": v["raw"].get("polymarket"), "avg": v["raw_avg"]}
                  for cid, v in pres.items()}
    return {"as_of": on.isoformat(), "candidates": {c.id: {"name": c.name, "short": c.short, "party": c.party, "role": c.role,
                                                          "status": c.status, "provisional": c.provisional} for c in active},
            "nomination": nomination, "general": general, "comparison": comparison}
