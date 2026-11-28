"""Runs the model on a refresh: gather inputs → central forecast → 1,000-run ranges → what moved → save the
forecast snapshot and the daily history row. Registers itself as refresh.MODEL_HOOK."""
from __future__ import annotations

import copy
import hashlib
import json
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np

from .. import refresh
from ..api import schemas as S
from ..candidates import PARTY_NAMES
from ..config_loader import weights_cfg
from ..db import content, store
from ..explain.text import fill, pct_txt, pts, rule, templates
from . import core
from .inputs import gather
from .weights import GEN_KEYS, NOM_KEYS

MODEL_VERSION = "1.1.0"   # Quant v2 Phase 1: calibrated σ, market depth, pageviews
NOM_GROUPS = NOM_KEYS
GEN_GROUPS = {"fundamentals": "fundamentals", "mood": "mood", "party_market": "market_D", "h2h": "h2h"}


def _seed(inputs: dict) -> int:
    """Same inputs → same seed → identical ranges between identical refreshes."""
    h = hashlib.sha256(json.dumps(inputs, sort_keys=True, default=str).encode()).hexdigest()
    return int(h[:8], 16)


def central(inputs: dict, cfg: dict) -> core.Result:
    return core.run(inputs, cfg, R=1, seed=12345, noise=False)


def ranges(inputs: dict, cfg: dict) -> core.Result:
    return core.run(inputs, cfg, R=int(cfg["simulation"]["n_range_runs"]), seed=_seed(inputs), noise=True)


def _range(central_v: float, runs: np.ndarray) -> S.Range:
    lo, hi = np.percentile(runs, [10, 90])
    # The dot (base weights, no noise) can sit just outside the 10–90 band when the run distribution is skewed;
    # the band is widened to include it so the bar always contains its dot (DECISIONS.md).
    return S.Range(median=float(central_v), lo=float(min(lo, central_v)), hi=float(max(hi, central_v)))


# ───────────────────────── what moved (7.1) ─────────────────────────

def _align(old: dict, new: dict) -> dict:
    """Old inputs on the new candidate set: newcomers take their new values (their change is 'the field changed')."""
    o = copy.deepcopy(old)
    o["candidates"] = copy.deepcopy(new["candidates"])
    o["as_of"] = new["as_of"]
    for party in ("D", "R", "I"):
        if party not in new["nomination"]:
            continue
        nc = new["nomination"][party]["candidates"]
        if party not in o["nomination"]:
            o["nomination"][party] = copy.deepcopy(new["nomination"][party])
            continue
        oc = o["nomination"][party]["candidates"]
        o["nomination"][party]["candidates"] = {cid: (oc[cid] if cid in oc else copy.deepcopy(nc[cid])) for cid in nc}
    return o


def _swap(base: dict, new: dict, group: str) -> dict:
    x = copy.deepcopy(base)
    if group in NOM_GROUPS:
        field = core.NOM_INPUT[group]
        extra = {"market": ["market_raw", "market_half_spread", "market_rv"], "endorsements": ["endorsement_count", "top_endorser"],
                 "favorability": ["name_recognition", "unfavorable"], "structural": ["structural_flags"]}.get(group, [])
        for party in ("D", "R", "I"):
            if party not in new["nomination"]:
                continue
            x["nomination"].setdefault(party, copy.deepcopy(new["nomination"][party]))
            for cid, v in new["nomination"][party]["candidates"].items():
                x["nomination"][party]["candidates"].setdefault(cid, copy.deepcopy(v))
                for f in [field, *extra]:
                    x["nomination"][party]["candidates"][cid][f] = v.get(f)
            if group == "market":
                x["nomination"][party]["tracked_market_sum"] = new["nomination"][party]["tracked_market_sum"]
    else:
        key = GEN_GROUPS[group]
        x["general"][key] = copy.deepcopy(new["general"].get(key))
        if key == "market_D":
            x["general"]["market_half_spread"] = new["general"].get("market_half_spread")
            x["general"]["market_rv"] = new["general"].get("market_rv")
    return x


def what_moved(old_inputs: Optional[dict], new_inputs: dict, new_central: core.Result, cfg: dict,
               top: list[str]) -> tuple[list[S.Move], dict[str, float]]:
    if not old_inputs:
        return [], {}
    T = templates()
    base_in = _align(old_inputs, new_inputs)
    base_res = central(base_in, cfg)
    idx = {cid: i for i, cid in enumerate(new_central.ids)}
    old_full = central(old_inputs, cfg) if set(old_inputs["candidates"]) != set(new_inputs["candidates"]) else base_res
    old_idx = {cid: i for i, cid in enumerate(old_full.ids)}
    total = {cid: float(new_central.p_pres[0, idx[cid]] - (old_full.p_pres[0, old_idx[cid]] if cid in old_idx else 0.0))
             for cid in top}
    contrib: dict[str, dict[str, float]] = {cid: {} for cid in top}
    for g in [*NOM_GROUPS, *GEN_GROUPS]:
        r = central(_swap(base_in, new_inputs, g), cfg)
        for cid in top:
            contrib[cid][g] = float(r.p_pres[0, idx[cid]] - base_res.p_pres[0, idx[cid]])
    roster_changed = set(old_inputs["candidates"]) != set(new_inputs["candidates"])
    for cid in top:
        # The field changing is its own cause, measured directly; the signal swaps share the rest (QC P3 #6).
        roster = 0.0
        if roster_changed:
            roster = float(base_res.p_pres[0, idx[cid]] - (old_full.p_pres[0, old_idx[cid]] if cid in old_idx else 0.0))
        rest = total[cid] - roster
        s = sum(contrib[cid].values())
        same_sign = all(v * s >= 0 for v in contrib[cid].values())
        if abs(s) > 1e-9 and same_sign:              # normalise so the parts add up to the total change
            contrib[cid] = {g: v * rest / s for g, v in contrib[cid].items()}
        if roster_changed:
            contrib[cid]["roster"] = roster
    moves = []
    for cid in sorted(top, key=lambda c: -abs(total[c])):
        d = total[cid]
        if abs(d) < 0.005:
            continue
        g = max(contrib[cid], key=lambda k: abs(contrib[cid][k]))
        c = new_inputs["candidates"][cid]
        party = c["party"]
        text = _move_text(g, cid, party, old_inputs, new_inputs, contrib[cid][g], T)
        moves.append(S.Move(id=cid, name=c["name"], delta=d, text=text, input_id=g))
        if len(moves) == 5:
            break
    return moves, total


def _move_text(g: str, cid: str, party: str, old: dict, new: dict, part: float, T: dict) -> str:
    pname = {"D": "Democratic", "R": "Republican", "I": "Independent / third-party"}.get(party, party)
    up = "up" if part > 0 else "down"
    t = T["moves"]
    nc = (new["nomination"].get(party) or {}).get("candidates", {}).get(cid, {})
    oc = (old["nomination"].get(party) or {}).get("candidates", {}).get(cid, {})
    out = None
    if g == "market":
        a, b = oc.get("market_raw"), nc.get("market_raw")
        if party == "I":
            if a is not None and b is not None and abs(b - a) >= 0.005:
                out = f"Presidency market moved {'up' if b > a else 'down'} {pts((b - a) * 100)} points, to {pct_txt(b)}%."
            else:
                out = "Presidency betting market shifted among independent and third-party contenders."
        elif a is not None and b is not None and abs(b - a) >= 0.005:
            out = fill(t["market"], party=pname, dir="up" if b > a else "down", change=pts((b - a) * 100), new=pct_txt(b))
        else:   # their own price barely moved: the change came from rivals' prices
            out = fill(t["market_rivals"] if part > 0 else t["market_rivals_down"], party=pname)
    elif g == "polls":
        a, b = (oc.get("poll") or {}).get("value"), (nc.get("poll") or {}).get("value")
        if a is not None and b is not None and abs(b - a) >= 0.5:
            out = fill(t["polls"], party=pname, dir="up" if b > a else "down", change=pts(b - a), new=f"{b:.1f}")
        else:
            out = fill(t["polls_rivals"], party=pname)
    elif g == "early_states":
        a, b = oc.get("early_states"), nc.get("early_states")
        if a is not None and b is not None:
            out = fill(t["early_states"], dir="up" if b > a else "down", change=pts(b - a))
    elif g == "endorsements":
        out = fill(t["endorsements"], count=nc.get("endorsement_count"))
    elif g in ("favorability", "structural", "money", "h2h"):
        out = fill(t[g], party=pname)
    elif g in ("fundamentals", "mood", "party_market"):
        if party == "I":
            out = f"General-election shift moved independent / third-party odds {up}."
        else:
            # direction for this candidate's party
            out = fill(t[g], dir="up" if part > 0 else "down", party_name="Democrat" if party == "D" else "Republican")
    elif g == "roster":
        added = [new["candidates"][c]["short"] for c in new["candidates"] if c not in old["candidates"]]
        gone = [old["candidates"][c]["short"] for c in old["candidates"] if c not in new["candidates"]]
        bits = ([f"{', '.join(added)} joined the forecast"] if added else []) + ([f"{', '.join(gone)} left the forecast"] if gone else [])
        out = fill(t["roster"], names="; ".join(bits)) if bits else None
    return out or f"Driven mostly by {g.replace('_', ' ')} ({up})."


# ───────────────────────── forecast payload ─────────────────────────

def headline(board: list[S.BoardRow]) -> tuple[str, str]:
    T = templates()["headline"]
    if not board:
        return "No forecast yet,", "loading the first numbers."
    a = board[0]
    b = board[1] if len(board) > 1 else None
    ctx = {"leader": a.name, "lo": pct_txt(a.p_pres.lo), "hi": pct_txt(a.p_pres.hi), "leader_hi": a.p_pres.hi,
           "second": b.name if b else None, "lo2": pct_txt(b.p_pres.lo) if b else None, "hi2": pct_txt(b.p_pres.hi) if b else None}
    for r in T:
        if rule(r["when"], ctx):
            lead, tail = fill(r["lead"], **ctx), fill(r["tail"], **ctx)
            if lead and tail:
                return lead, tail
    return f"{a.name} leads.", ""


def _reference(now: datetime, days: int) -> Optional[dict]:
    cutoff = (now - timedelta(days=days)).isoformat().replace("+00:00", "Z")
    row = store.q1("SELECT created_at, json FROM forecasts WHERE created_at <= ? ORDER BY created_at DESC LIMIT 1", (cutoff,))
    return {"created_at": row["created_at"], "board": json.loads(row["json"])} if row else None


def build(inputs: dict, cfg: dict, prev: Optional[dict], timings: dict) -> tuple[S.Forecast, dict]:
    t0 = time.perf_counter()
    c = central(inputs, cfg)
    timings["central_s"] = round(time.perf_counter() - t0, 3)
    t1 = time.perf_counter()
    rr = ranges(inputs, cfg)
    timings["ranges_s"] = round(time.perf_counter() - t1, 3)
    ids = c.ids
    pc = c.p_pres[0]
    comp = inputs["comparison"]
    order = sorted(range(len(ids)), key=lambda i: (-pc[i], -((comp.get(ids[i]) or {}).get("avg") or 0)))
    top_idx = order[:10]
    top = [ids[i] for i in top_idx]
    now = datetime.now(timezone.utc)
    ref_days = 30
    ref = _reference(now, ref_days)
    ref_map = {}
    if ref:
        ref_map = {b["id"]: b["p_pres"]["median"] for b in ref["board"].get("board", [])}
    prev_map = {b["id"]: b["p_pres"]["median"] for b in (prev or {}).get("board", {}).get("board", [])} if prev else {}

    board = []
    for rank, i in enumerate(top_idx, 1):
        cid = ids[i]
        cand = inputs["candidates"][cid]
        party = cand["party"]
        nomc = (inputs["nomination"].get(party) or {}).get("candidates", {}).get(cid, {})
        cm = comp.get(cid) or {}
        flags = []
        if cm.get("kalshi") is not None and cm.get("polymarket") is not None and abs(cm["kalshi"] - cm["polymarket"]) > 0.05:
            flags.append("venue_gap")
        if cm.get("avg") is not None and abs(pc[i] - cm["avg"]) > 0.08:
            flags.append("model_market_disagree")
        if cand.get("provisional"):
            flags.append("provisional")
        board.append(S.BoardRow(
            id=cid, rank=rank, name=cand["name"], short=cand["short"], party=party, party_name=PARTY_NAMES.get(party, party),
            role=cand["role"], p_pres=_range(pc[i], rr.p_pres[:, i]),
            p_nom=None if party == "I" else float(c.p_nom[0, i]),
            p_party_if_nom=None if party == "I" else float(c.p_win_if_nom[0, i]),
            kalshi=cm.get("kalshi"), polymarket=cm.get("polymarket"),
            market_avg=cm.get("avg"), poll_avg=(nomc.get("poll") or {}).get("value"), poll_n=(nomc.get("poll") or {}).get("n_polls"),
            since=(float(pc[i] - ref_map[cid]) if cid in ref_map else None),
            since_prev=(float(pc[i] - prev_map[cid]) if cid in prev_map else None),
            trend=_trend(cid), flags=flags))
    outside = [i for i in range(len(ids)) if i not in top_idx]
    so_c = sum(c.someone_else_party[p][0] * c.p_generic[p][0] for p in ("D", "R", "I") if p in c.someone_else_party) + sum(pc[i] for i in outside)
    so_r = sum(rr.someone_else_party[p] * rr.p_generic[p] for p in ("D", "R", "I") if p in rr.someone_else_party) + rr.p_pres[:, outside].sum(axis=1)
    moves, _tot = what_moved(prev.get("inputs") if prev else None, inputs, c, cfg, top) if prev else ([], {})
    lead, tail = headline(board)
    labels = templates()["weight_labels"]
    wn = {}
    for party in ("D", "R"):
        wn[party] = {k: float(c.weights_nom[party][0, j]) for j, k in enumerate(NOM_KEYS)}
    # Show the weights in use for the party race with more signals (they only differ by availability).
    nom_party = max(("D", "R"), key=lambda p: sum(1 for v in wn[p].values() if v > 0))
    weights_nom = [S.WeightBar(key=k, label=labels["nomination"][k], weight=v) for k, v in wn[nom_party].items() if v > 0.0005]
    weights_gen = [S.WeightBar(key=k, label=labels["general"][k], weight=float(c.weights_gen[0, j]))
                   for j, k in enumerate(GEN_KEYS) if c.weights_gen[0, j] > 0.0005]
    gm = inputs["general"]
    move_note = ("Changes since the previous refresh." if moves else templates()["moves"]["none"]) if prev else \
        "First forecast run. Changes will appear here after the next refresh."
    f = S.Forecast(
        created_at=now.replace(microsecond=0).isoformat().replace("+00:00", "Z"), as_of_date=inputs["as_of"],
        model_version=MODEL_VERSION, weights_version=str(cfg["version"]), headline_lead=lead, headline_tail=tail,
        reference_date=(ref["created_at"][:10] if ref else (now - timedelta(days=ref_days)).date().isoformat()),
        party=S.PartyOdds(D=_range(c.party_odds["D"][0], rr.party_odds["D"]), R=_range(c.party_odds["R"][0], rr.party_odds["R"]),
                          third_party=c.third_party, market_D=gm.get("market_D"),
                          market_D_kalshi=(gm.get("market_D_raw") or {}).get("kalshi"),
                          market_D_polymarket=(gm.get("market_D_raw") or {}).get("polymarket")),
        board=board, someone_else=_range(float(so_c), np.asarray(so_r)), moves=moves, move_note=move_note,
        weights_nomination=weights_nom, weights_general=weights_gen, market_cap=float(cfg["market_cap"]), timings=timings)
    details = _details(c, inputs, top)
    for i, cid in enumerate(ids):                  # keep every candidate's range, not just the board's (QC P3 #10)
        if cid in details["candidates"]:
            rg = _range(pc[i], rr.p_pres[:, i])
            details["candidates"][cid].update({"p_pres_lo": rg.lo, "p_pres_hi": rg.hi})
    return f, details


def _trend(cid: str, days: int = 30) -> list[float]:
    rows = store.q("SELECT p_pres_median FROM candidate_daily WHERE candidate_id=? ORDER BY date DESC LIMIT ?", (cid, days))
    return [r["p_pres_median"] for r in reversed(rows)]


def _details(c: core.Result, inputs: dict, top: list[str]) -> dict:
    """Per-candidate drivers (w × z per signal) and ranks, for profiles' verdicts and why-win / why-lose bullets."""
    out: dict[str, Any] = {"top": top, "candidates": {}, "margins": c.signal_margins, "M": float(c.margin[0])}
    for party in ("D", "R", "I"):
        pin = inputs["nomination"].get(party) or {}
        C = pin.get("candidates") or {}
        pid = [i for i in c.ids if inputs["candidates"][i]["party"] == party and i in C]
        if not pid or party not in c.zs:
            continue
        W = c.weights_nom[party][0]
        poll_rank = sorted([i for i in pid if C[i]["poll"]], key=lambda i: -C[i]["poll"]["value"])
        mkt_rank = sorted([i for i in pid if C[i]["market"] is not None], key=lambda i: -C[i]["market"])
        early_rank = sorted([i for i in pid if C[i]["early_states"] is not None], key=lambda i: -C[i]["early_states"])
        money_rank = sorted([i for i in pid if C[i]["money"] is not None], key=lambda i: -C[i]["money"])
        for j, cid in enumerate(pid):
            gi = c.ids.index(cid)
            out["candidates"][cid] = {
                "drivers": {k: float(W[n] * c.zs[party][k][0, j]) for n, k in enumerate(NOM_KEYS)},
                "poll_rank_in_party": poll_rank.index(cid) + 1 if cid in poll_rank else None,
                "market_rank_in_party": mkt_rank.index(cid) + 1 if cid in mkt_rank else None,
                "early_rank": early_rank.index(cid) + 1 if cid in early_rank else None,
                "money_rank": money_rank.index(cid) + 1 if cid in money_rank else None,
                "poll_leader": poll_rank[0] if poll_rank else None,
                "electability": float(c.electability[0, gi]) if c.electability is not None else 0.0,
                "p_nom": None if party == "I" else float(c.p_nom[0, gi]),
                "p_win_if_nom": float(c.p_win_if_nom[0, gi]), "p_pres": float(c.p_pres[0, gi]),
                "rank": (top.index(cid) + 1) if cid in top else None,
            }
    return out


def save(f: S.Forecast, inputs: dict, details: dict, job_id: Optional[str] = None) -> None:
    with store.tx() as con:
        con.execute("INSERT INTO forecasts(created_at, json, model_version, weights_version, inputs_json, job_id) VALUES (?,?,?,?,?,?)",
                    (f.created_at, f.model_dump_json(), f.model_version, f.weights_version,
                     json.dumps({"inputs": inputs, "details": details}, default=str), job_id))
        day = f.created_at[:10]
        ids_on_board = {b.id for b in f.board}
        for cid, d in details["candidates"].items():
            b = next((x for x in f.board if x.id == cid), None)
            comp = inputs["comparison"].get(cid) or {}
            con.execute("""INSERT OR REPLACE INTO candidate_daily(date, candidate_id, p_pres_median, p_pres_lo, p_pres_hi, p_nom,
                           p_party, market_avg) VALUES (?,?,?,?,?,?,?,?)""",
                        (day, cid, d["p_pres"], d.get("p_pres_lo"), d.get("p_pres_hi"), d["p_nom"],
                         d["p_win_if_nom"], comp.get("avg")))
        _ = ids_on_board


def previous() -> Optional[dict]:
    row = store.q1("SELECT json, inputs_json FROM forecasts ORDER BY id DESC LIMIT 1")
    if not row:
        return None
    ij = json.loads(row["inputs_json"] or "{}")
    return {"board": json.loads(row["json"]), "inputs": ij.get("inputs")}


def run_model(job: Optional[refresh.Job] = None) -> S.Forecast:
    cfg = weights_cfg()
    reg = content.current_registry()
    t0 = time.perf_counter()
    inputs = gather(reg)
    timings = {"inputs_s": round(time.perf_counter() - t0, 3)}
    prev = previous()
    f, details = build(inputs, cfg, prev, timings)
    timings["model_total_s"] = round(time.perf_counter() - t0, 3)
    if job is not None:
        timings.update(job.timings)
    f.timings = timings
    save(f, inputs, details, job.id if job is not None else None)
    return f


def latest_details() -> dict:
    row = store.q1("SELECT inputs_json FROM forecasts ORDER BY id DESC LIMIT 1")
    return json.loads(row["inputs_json"]) if row and row["inputs_json"] else {}


refresh.MODEL_HOOK = run_model
