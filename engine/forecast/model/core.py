"""The forecast model (spec 6.2–6.6 and 8), vectorised over R runs so the central forecast (R = 1, base weights,
no noise, 20,000 simulations) and the range method (R = 1,000 runs with wiggled weights and inputs, 2,000 inner
simulations each) share one code path.

P(president) = P(nomination) × P(party wins | that nominee)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

import numpy as np

from .weights import GEN_KEYS, NOM_KEYS, cap_rows, interpolate, nomination_anchors, shrink_for, sigma_for

NOM_INPUT = {"polls": "poll", "market": "market", "endorsements": "endorsements", "favorability": "favorability",
             "structural": "structural", "early_states": "early_states", "money": "money"}


@dataclass
class Result:
    ids: list[str]
    party: np.ndarray                 # (n,) 'D'/'R'
    p_nom: np.ndarray                 # (R, n)
    p_win_if_nom: np.ndarray          # (R, n)  P(party wins | i nominee), incl. third-party scaling
    p_pres: np.ndarray                # (R, n)
    someone_else_party: dict[str, np.ndarray]      # (R,) nomination share of "someone else"
    party_odds: dict[str, np.ndarray]              # (R,)
    margin: np.ndarray                # (R,) blended national D margin M
    signal_margins: dict[str, Any]    # central diagnostics
    weights_nom: dict[str, np.ndarray]             # party -> (R, 7)
    weights_gen: np.ndarray           # (R, 5)
    scores: dict[str, np.ndarray] = field(default_factory=dict)       # party -> (R, n_party)
    zs: dict[str, dict[str, np.ndarray]] = field(default_factory=dict)  # party -> signal -> (R, n_party)
    electability: Optional[np.ndarray] = None
    third_party: float = 0.01
    p_generic: dict[str, np.ndarray] = field(default_factory=dict)   # P(party wins | generic nominee), scaled


def _d(x) -> Optional[date]:
    return None if x is None else (x if isinstance(x, date) else date.fromisoformat(str(x)))


def zscores(X: np.ndarray) -> np.ndarray:
    """Standard scores across candidates (axis 1) per run; missing (NaN) → 0; fewer than 3 values or sd 0 → all 0;
    clipped to ±3."""
    have = ~np.isnan(X)
    cnt = have.sum(axis=1, keepdims=True)
    mean = np.where(cnt > 0, np.nansum(X, axis=1, keepdims=True) / np.maximum(cnt, 1), 0.0)
    dev = np.where(have, X - mean, 0.0)
    var = (dev ** 2).sum(axis=1, keepdims=True) / np.maximum(cnt, 1)
    sd = np.sqrt(var)
    # Spec: fewer than 3 values → no signal. In a field of two, two values are enough (QC P3 #7b).
    need = max(2, min(3, X.shape[1]))
    ok = (cnt >= need) & (sd > 1e-12)
    Z = np.where(ok & have, dev / np.where(sd > 0, sd, 1), 0.0)
    return np.clip(Z, -3, 3)


def _weights_matrix(base: dict[str, float], keys: list[str], available: list[str], R: int, cap: float,
                    rng: Optional[np.random.Generator], conc: float) -> np.ndarray:
    """(R, len(keys)) weights: base (or Dirichlet(conc × base) per run) over available signals, then the market cap."""
    b = np.array([base.get(k, 0.0) if k in available else 0.0 for k in keys])
    if b.sum() <= 0:
        b = np.array([1.0 if k in available else 0.0 for k in keys])
    b = b / b.sum()
    if "market" in keys:          # cap first, so the Dirichlet is centred on the weights actually used (QC P3 #5)
        b = cap_rows(b[None, :], keys.index("market"), cap)[0]
    if rng is None:
        W = np.tile(b, (R, 1))
    else:
        W = np.zeros((R, len(keys)))
        pos = b > 0
        W[:, pos] = rng.dirichlet(conc * b[pos], size=R)
    if "market" in keys:
        W = cap_rows(W, keys.index("market"), cap)
    return W


def someone_else_target(on: date, tracked_market_sum: float, first_contest: Optional[date], cfg: dict) -> float:
    se = cfg["someone_else"]
    start = _d(se["shrink_start"])
    # No nomination market data → no basis for a bigger share: use the floor. Never let the target reach 1.
    base = se["floor"] if tracked_market_sum <= 0 else min(0.95, max(se["floor"], 1 - tracked_market_sum))
    ed = _d((cfg.get("simulation") or {}).get("election_day", "2028-11-07"))
    end = first_contest or date(ed.year, 2, 1)
    if on < start:
        return base
    if on >= end:
        return se["final"]
    f = (on - start).days / max(1, (end - start).days)
    return base + f * (se["final"] - base)


class Sims:
    """Draws for 6.5: d = σ·z1 − ec_gap. D wins when M + d > 0. Common random numbers, so P(M) is monotone."""

    def __init__(self, sigma: float, ec_mean: float, ec_sd: float, n: int, rng: np.random.Generator, rows: int = 1):
        z1 = rng.standard_normal((rows, n))
        z2 = rng.standard_normal((rows, n))
        self.d = np.sort(sigma * z1 - (ec_mean + ec_sd * z2), axis=1)       # (rows, n), sorted
        self.n = n

    def p_dem(self, M: np.ndarray) -> np.ndarray:
        """Share of simulations D wins, for margins M of shape (rows, k)."""
        out = np.empty_like(M, dtype=float)
        for i in range(self.d.shape[0]):
            # count of d > -M  ==  n - searchsorted(d, -M, side='right')
            out[i] = (self.n - np.searchsorted(self.d[i], -M[i], side="right")) / self.n
        return out

    def implied_margin(self, p: np.ndarray) -> np.ndarray:
        """The margin m with P_dem(m) = p (spec G3): m = −quantile(d, 1 − p)."""
        out = np.empty_like(p, dtype=float)
        for i in range(self.d.shape[0]):
            q = np.clip(1 - p[i], 0, 1)
            out[i] = -np.quantile(self.d[i], q)
        return out


def run(inputs: dict, cfg: dict, R: int = 1, seed: int = 0, noise: bool = False, n_sims: Optional[int] = None) -> Result:
    on = _d(inputs["as_of"])
    rng = np.random.default_rng(seed)
    sim_cfg = cfg["simulation"]
    cap = float(cfg["market_cap"])
    conc = float(sim_cfg["dirichlet_concentration"])
    wrng = rng if noise else None
    k = np.full(R, float(cfg["softmax_k"]))
    if noise:
        k = k * rng.lognormal(0.0, float(sim_cfg["k_lognormal_sd"]), size=R)

    ids = list(inputs["candidates"])
    party_of = np.array([inputs["candidates"][i]["party"] for i in ids])
    n = len(ids)
    P_nom = np.zeros((R, n))
    so_party: dict[str, np.ndarray] = {}
    W_nom: dict[str, np.ndarray] = {}
    scores: dict[str, np.ndarray] = {}
    zs_all: dict[str, dict[str, np.ndarray]] = {}

    # ── Part 1: nomination (6.2) ──
    for party in ("D", "R"):
        pin = inputs["nomination"][party]
        pid = [i for i in ids if inputs["candidates"][i]["party"] == party and i in pin["candidates"]]
        if not pid:
            so_party[party] = np.ones(R)
            W_nom[party] = np.zeros((R, len(NOM_KEYS)))
            continue
        C = pin["candidates"]
        cols = {}
        for key, field_ in NOM_INPUT.items():
            if key == "polls":
                v = np.array([C[i]["poll"]["value"] if C[i]["poll"] else np.nan for i in pid])
            else:
                v = np.array([np.nan if C[i][field_] is None else float(C[i][field_]) for i in pid])
            cols[key] = np.tile(v, (R, 1))
        # A signal counts as available only if it can move anyone: its central (un-noised) z-scores aren't all zero
        # (all-zero endorsements or a 2-candidate early-state column would otherwise soak up weight; QC P3 #3).
        def _transform(c: dict) -> dict:
            out = dict(c)
            mk0 = np.clip(out["market"], 0.001, 0.999)
            out["market"] = np.log(mk0 / (1 - mk0))
            out["endorsements"] = np.log1p(out["endorsements"])
            return out
        central_z = {kk: zscores(v[:1]) for kk, v in _transform(cols).items()}
        available = [kk for kk in NOM_KEYS if np.any(central_z[kk] != 0)]
        if noise:
            pv = cols["polls"]
            neff = np.array([C[i]["poll"]["n_eff_sample"] if C[i]["poll"] else 600.0 for i in pid])
            # A Wikipedia attention spike (sudden news) makes today's polls and prices less settled: widen both.
            spike = np.array([float(C[i].get("attention_widen") or 1.0) for i in pid])
            sd = np.sqrt(np.clip(pv * (100 - pv), 0, None) / neff + 4.0) * spike
            cols["polls"] = pv + rng.standard_normal(pv.shape) * np.nan_to_num(sd)
            mk = cols["market"]
            hs = np.array([C[i]["market_half_spread"] or 0.0 for i in pid])
            # Ranges widen with realised volatility: a day's typical price swing, when it exceeds spread + 2 points.
            rv = np.array([float(C[i].get("market_rv") or 0.0) for i in pid])
            cols["market"] = np.clip(mk + rng.standard_normal(mk.shape) * np.maximum(hs + 0.02, rv) * spike, 0.001, 0.999)
            cols["favorability"] = cols["favorability"] + rng.standard_normal((R, len(pid))) * 4.0
            ev = cols["early_states"]
            en = np.array([C[i].get("early_states_n") or 600.0 for i in pid])
            cols["early_states"] = ev + rng.standard_normal(ev.shape) * np.nan_to_num(np.sqrt(np.clip(ev * (100 - ev), 0, None) / en + 4))
        Z = {kk: zscores(v) for kk, v in _transform(cols).items()}
        if on < _d(cfg["name_recognition_fade_date"]):
            r = np.array([C[i]["name_recognition"] if C[i]["name_recognition"] is not None else cfg["name_recognition_default"] for i in pid])
            floor = float(cfg.get("name_recognition_floor", 0.4))
            Z["polls"] = Z["polls"] * (floor + (1 - floor) * r)[None, :]
        base = interpolate(nomination_anchors(cfg, _d(pin.get("first_contest"))), on)
        W = _weights_matrix(base, NOM_KEYS, available, R, cap, wrng, conc)
        W_nom[party] = W
        S = sum(W[:, j:j + 1] * Z[kk] for j, kk in enumerate(NOM_KEYS))
        scores[party] = S
        zs_all[party] = Z
        target = someone_else_target(on, pin["tracked_market_sum"], _d(pin.get("first_contest")), cfg)
        E = np.exp(k[:, None] * S)
        Es = E.sum(axis=1)
        X = target * Es / (1 - target)
        shares = E / (Es + X)[:, None]
        so_party[party] = X / (Es + X)
        # Spec 6.2: a candidate accepted as the nominee (or who has clinched) gets P(nomination) = 1.
        nominee = [j for j, cid in enumerate(pid) if inputs["candidates"][cid].get("status") == "nominee"]
        if nominee:
            shares = np.zeros_like(shares)
            shares[:, nominee[0]] = 1.0
            so_party[party] = np.zeros(R)
        for j, cid in enumerate(pid):
            P_nom[:, ids.index(cid)] = shares[:, j]

    # ── Part 1b: independent / third-party field ──
    tp_base = float(sim_cfg["third_party"])
    pin_i = (inputs.get("nomination") or {}).get("I") or {"candidates": {}, "tracked_market_sum": 0.0}
    iid = [i for i in ids if inputs["candidates"][i]["party"] == "I" and i in pin_i.get("candidates", {})]
    if not iid:
        tp = np.full(R, tp_base)
        so_party["I"] = np.ones(R)
        W_nom["I"] = np.zeros((R, len(NOM_KEYS)))
    else:
        Ci = pin_i["candidates"]
        cols_i = {}
        for key, field_ in NOM_INPUT.items():
            if key == "polls":
                v = np.full(len(iid), np.nan)
            else:
                v = np.array([np.nan if Ci[i].get(field_) is None else float(Ci[i][field_]) for i in iid])
            cols_i[key] = np.tile(v, (R, 1))

        def _transform_i(c: dict) -> dict:
            out = dict(c)
            mk0 = np.clip(out["market"], 0.001, 0.999)
            out["market"] = np.log(mk0 / (1 - mk0))
            out["endorsements"] = np.log1p(out["endorsements"])
            return out

        central_z = {kk: zscores(v[:1]) for kk, v in _transform_i(cols_i).items()}
        available_i = [kk for kk in NOM_KEYS if np.any(central_z[kk] != 0)]
        if noise:
            spike_i = np.array([float(Ci[i].get("attention_widen") or 1.0) for i in iid])
            mk = cols_i["market"]
            hs = np.array([Ci[i].get("market_half_spread") or 0.0 for i in iid])
            rv = np.array([float(Ci[i].get("market_rv") or 0.0) for i in iid])
            cols_i["market"] = np.clip(mk + rng.standard_normal(mk.shape) * np.maximum(hs + 0.02, rv) * spike_i, 0.001, 0.999)
            cols_i["favorability"] = cols_i["favorability"] + rng.standard_normal((R, len(iid))) * 4.0
        Zi = {kk: zscores(v) for kk, v in _transform_i(cols_i).items()}
        if available_i:
            base_i = interpolate(nomination_anchors(cfg, None), on)
            Wi = _weights_matrix(base_i, NOM_KEYS, available_i, R, cap, wrng, conc)
            Si = sum(Wi[:, j:j + 1] * Zi[kk] for j, kk in enumerate(NOM_KEYS))
        else:
            Wi = np.zeros((R, len(NOM_KEYS)))
            Si = np.zeros((R, len(iid)))
        W_nom["I"] = Wi
        scores["I"] = Si
        zs_all["I"] = Zi
        tracked_i_mkt = float(pin_i.get("tracked_market_sum") or 0.0)
        if tracked_i_mkt > 0:
            tracked_ratio = min(0.90, tracked_i_mkt / max(tracked_i_mkt + tp_base, 0.02))
            target_i = someone_else_target(on, tracked_ratio, None, cfg)
        else:
            target_i = max(float(cfg["someone_else"]["floor"]), 0.50)
        Ei = np.exp(k[:, None] * Si)
        Esi = Ei.sum(axis=1)
        Xi = target_i * Esi / (1 - target_i)
        shares_i = Ei / (Esi + Xi)[:, None]
        so_party["I"] = Xi / (Esi + Xi)
        for j, cid in enumerate(iid):
            P_nom[:, ids.index(cid)] = shares_i[:, j]
        tp_prior = np.full(R, tp_base)
        if noise:
            tp_prior = np.clip(tp_prior * rng.lognormal(0.0, 0.35, size=R), 0.002, 0.15)
        if tracked_i_mkt > 0:
            mkt_pool = np.full(R, min(0.50, max(tp_base, tracked_i_mkt)))
            if noise:
                hs_avg = float(np.mean([Ci[i].get("market_half_spread") or 0.0 for i in iid]))
                rv_avg = float(np.mean([float(Ci[i].get("market_rv") or 0.0) for i in iid]))
                sp_avg = float(np.mean([float(Ci[i].get("attention_widen") or 1.0) for i in iid]))
                mkt_pool = np.clip(mkt_pool + rng.standard_normal(R) * max(hs_avg + 0.01, rv_avg) * sp_avg, 0.001, 0.50)
            tp = (1.0 - cap) * tp_prior + cap * mkt_pool
        else:
            tp = tp_prior

    # ── Part 2: which party wins (6.3) ──
    g = inputs["general"]
    sigma = sigma_for(cfg, on)
    n_s = n_sims or (sim_cfg["n_central"] if R == 1 else sim_cfg["n_inner"])
    sims = Sims(sigma, sim_cfg["ec_gap_mean"], sim_cfg["ec_gap_sd"], n_s, rng, rows=R if noise else 1)

    def per_run(a: np.ndarray) -> np.ndarray:            # (R,) → (rows, R or 1) layout for sims
        return a.reshape(-1, 1) if noise else a.reshape(1, -1)

    m = {kk: np.full(R, np.nan) for kk in GEN_KEYS}
    if g.get("fundamentals"):
        sd = 3.0 * (2 if g["fundamentals"].get("stale") else 1)
        m["fundamentals"] = np.full(R, float(g["fundamentals"]["margin"])) + (rng.standard_normal(R) * sd if noise else 0)
    if g.get("mood"):
        sd = 3.0 * (2 if g["mood"].get("stale") else 1)
        m["mood"] = np.full(R, float(g["mood"]["margin"])) + (rng.standard_normal(R) * sd if noise else 0)
    if g.get("market_D") is not None:
        p = np.full(R, g["market_D"])
        if noise:
            sd = max((g.get("market_half_spread") or 0) + 0.02, g.get("market_rv") or 0.0)
            p = np.clip(p + rng.standard_normal(R) * sd, 0.001, 0.999)
        m["market"] = sims.implied_margin(per_run(p)).reshape(R)
    m["base"] = np.zeros(R)
    # Head-to-heads (G5): matchups weighted by P(nom_D) × P(nom_R)
    h2h = g.get("h2h") or {}
    h2h_draw: dict[str, np.ndarray] = {}            # one draw per matchup, shared by G5 and electability
    for key_, v in h2h.items():
        h2h_draw[key_] = np.full(R, float(v["margin"])) + (
            rng.standard_normal(R) * np.sqrt(10000 / max(v["n_eff_sample"], 100) + 4) if noise else 0)
    if h2h:
        num = np.zeros(R)
        den = np.zeros(R)
        for key_, v in h2h.items():
            if v["d"] in ids and v["r"] in ids:
                w = P_nom[:, ids.index(v["d"])] * P_nom[:, ids.index(v["r"])]
                num += w * h2h_draw[key_]
                den += w
        m["h2h"] = np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)
    available = [kk for kk in GEN_KEYS if not np.all(np.isnan(m[kk]))]
    base = interpolate(cfg["general"]["anchors"], on)
    Wg = _weights_matrix(base, GEN_KEYS, available, R, cap, wrng, conc)
    M = sum(Wg[:, j] * np.nan_to_num(m[kk]) for j, kk in enumerate(GEN_KEYS))

    # ── Electability (6.4) ──
    shrink = shrink_for(cfg, on)
    e = np.zeros((R, n))
    if h2h:
        own: dict[str, dict[str, np.ndarray]] = {}  # candidate -> opponent -> own-party margin (per run)
        for key_, v in h2h.items():
            own.setdefault(v["d"], {})[v["r"]] = h2h_draw[key_]
            own.setdefault(v["r"], {})[v["d"]] = -h2h_draw[key_]
        vs_likely = np.full((R, n), np.nan)
        for i, cid in enumerate(ids):
            opps = own.get(cid)
            if not opps:
                continue
            ww = np.zeros(R)
            acc = np.zeros(R)
            for opp, mv in opps.items():
                if opp in ids:
                    w = P_nom[:, ids.index(opp)]
                    acc += w * mv
                    ww += w
            vs_likely[:, i] = np.where(ww > 0, acc / np.where(ww > 0, ww, 1), np.nan)
        for party in ("D", "R"):
            idx = [i for i, cid in enumerate(ids) if party_of[i] == party and not np.all(np.isnan(vs_likely[:, i]))]
            if not idx:
                continue
            pw = P_nom[:, idx]
            vals = vs_likely[:, idx]
            avg = (pw * vals).sum(axis=1) / np.maximum(pw.sum(axis=1), 1e-12)
            for i in idx:
                e[:, i] = vs_likely[:, i] - avg
        e = np.clip((1 - shrink) * e, -cfg["electability"]["cap"], cfg["electability"]["cap"])
    sign = np.where(party_of == "D", 1.0, -1.0)
    Mi = M[:, None] + sign[None, :] * e                      # D-margin if i is the nominee

    # ── Simulation and the Electoral College (6.5) ──
    if noise:
        pd_i = np.stack([sims.p_dem(Mi[:, i:i + 1]).reshape(R) for i in range(n)], axis=1)
        pd_generic = sims.p_dem(M.reshape(-1, 1)).reshape(R)
    else:
        pd_i = sims.p_dem(Mi.reshape(1, -1)).reshape(R, n)
        pd_generic = sims.p_dem(M.reshape(1, -1)).reshape(R)
    p_win_i = np.where(party_of[None, :] == "D", pd_i, 1 - pd_i) * (1 - tp)[:, None]
    # Keep the party-odds identity (spec 11, ±0.5 pt): electability reorders candidates within a party but must not
    # move the party's total. Rescale so the P(nom)-weighted mean of p_win equals the generic nominee's chance.
    for party in ("D", "R"):
        mask = party_of == party
        if not mask.any():
            continue
        gen = (pd_generic if party == "D" else 1 - pd_generic) * (1 - tp)
        w = P_nom[:, mask]
        wsum = w.sum(axis=1)
        cur = (w * p_win_i[:, mask]).sum(axis=1) / np.maximum(wsum, 1e-12)
        scale = np.where((wsum > 1e-9) & (cur > 1e-12), gen / np.maximum(cur, 1e-12), 1.0)
        p_win_i[:, mask] = np.clip(p_win_i[:, mask] * scale[:, None], 0.0, (1.0 - tp)[:, None])
    mask_i = party_of == "I"
    if mask_i.any():
        p_win_i[:, mask_i] = tp[:, None]

    # ── Combine (6.6) ──
    P_pres = P_nom * p_win_i
    odds = {}
    for party in ("D", "R"):
        pw = pd_generic if party == "D" else 1 - pd_generic
        mask = party_of == party
        odds[party] = P_pres[:, mask].sum(axis=1) + so_party[party] * pw * (1 - tp)
    odds["I"] = P_pres[:, mask_i].sum(axis=1) + so_party["I"] * tp

    return Result(ids=ids, party=party_of, p_nom=P_nom, p_win_if_nom=p_win_i, p_pres=P_pres, someone_else_party=so_party,
                  party_odds=odds, margin=M,
                  signal_margins={kk: (float(m[kk][0]) if not np.isnan(m[kk][0]) else None) for kk in GEN_KEYS},
                  weights_nom=W_nom, weights_gen=Wg, scores=scores, zs=zs_all, electability=e, third_party=float(tp[0]),
                  p_generic={"D": pd_generic * (1 - tp), "R": (1 - pd_generic) * (1 - tp), "I": tp})
