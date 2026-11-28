"""Date-based weight tables (spec 6.2, 6.3, 6.7): linear interpolation between anchors, missing-signal
redistribution, and the 20% market cap. Every table sums to 1.000 (±0.001)."""
from __future__ import annotations

from datetime import date
from typing import Iterable, Optional

import numpy as np

NOM_KEYS = ["polls", "market", "endorsements", "favorability", "structural", "early_states", "money"]
GEN_KEYS = ["fundamentals", "mood", "market", "base", "h2h"]


def _d(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))


def interpolate(anchors: list[dict], on: date) -> dict[str, float]:
    """Linear interpolation day by day between dated anchors; flat before the first and after the last."""
    pts = sorted(((_d(a["date"]), a["weights"]) for a in anchors), key=lambda t: t[0])
    if on <= pts[0][0]:
        return dict(pts[0][1])
    if on >= pts[-1][0]:
        return dict(pts[-1][1])
    for (d0, w0), (d1, w1) in zip(pts, pts[1:]):
        if d0 <= on <= d1:
            f = (on - d0).days / max(1, (d1 - d0).days)
            return {k: w0[k] + f * (w1[k] - w0[k]) for k in w0}
    return dict(pts[-1][1])


def nomination_anchors(cfg: dict, first_contest: Optional[date]) -> list[dict]:
    """Spec 6.2: the primaries column is anchored to the party's first contest date when the calendar has one
    (default Feb 1, 2028); the left column holds until Dec 31, 2027 (or the day before the first contest)."""
    anchors = [dict(a) for a in cfg["nomination"]["anchors"]]
    if first_contest is not None:
        anchors[-1]["date"] = first_contest
        if _d(anchors[-2]["date"]) >= first_contest:
            anchors[-2]["date"] = date.fromordinal(first_contest.toordinal() - 1)
    return anchors


def enforce(weights: dict[str, float], available: Iterable[str], cap: float, market_key: str = "market") -> dict[str, float]:
    """Spread the weight of unavailable signals proportionally, then cap the market weight and spread the excess
    over the non-market signals."""
    avail = set(available)
    w = {k: (v if k in avail else 0.0) for k, v in weights.items()}
    total = sum(w.values())
    if total <= 0:
        return w
    w = {k: v / total for k, v in w.items()}
    m = w.get(market_key, 0.0)
    if m > cap:
        others = {k: v for k, v in w.items() if k != market_key and v > 0}
        excess = m - cap
        w[market_key] = cap
        so = sum(others.values())
        if so > 0:
            for k, v in others.items():
                w[k] = v + excess * v / so
        else:      # only the market is available: the rest goes to a "no information" signal (z = 0 for all)
            w["neutral"] = excess
    return w


def cap_rows(W: np.ndarray, market_idx: int, cap: float) -> np.ndarray:
    """Vectorised market cap for the 1,000-run range method (rows = runs)."""
    W = W.copy()
    m = W[:, market_idx]
    excess = np.clip(m - cap, 0, None)
    W[:, market_idx] = np.minimum(m, cap)
    others = W.copy()
    others[:, market_idx] = 0
    s = others.sum(axis=1, keepdims=True)
    s[s == 0] = 1
    W += others / s * excess[:, None]
    return W


def nomination_weights(cfg: dict, on: date, first_contest: Optional[date], available: Iterable[str]) -> dict[str, float]:
    base = interpolate(nomination_anchors(cfg, first_contest), on)
    return enforce(base, available, cfg["market_cap"])


def general_weights(cfg: dict, on: date, available: Iterable[str]) -> dict[str, float]:
    base = interpolate(cfg["general"]["anchors"], on)
    return enforce(base, available, cfg["market_cap"])


def shrink_for(cfg: dict, on: date) -> float:
    anchors = [{"date": k, "weights": {"s": v}} for k, v in cfg["electability"]["shrink_anchors"].items()]
    return interpolate(anchors, on)["s"]


def sigma_for(cfg: dict, on: date) -> float:
    sim = cfg["simulation"]
    curve = cfg.get("sigma_curve")
    if curve:
        # Fitted on 538's poll averages (docs/BACKTEST.md, calibration gate): the variance of the final margin
        # around today's reading grows linearly with the days left. Held flat beyond the days the archive covers.
        days = min(max(0, (_d(sim["election_day"]) - on).days), int(curve.get("max_days", 250)))
        return float(np.sqrt(curve["at_election_day"] ** 2 + curve["per_day"] * days))
    start, end = _d(sim["sigma_start_date"]), _d(sim["election_day"])
    if on >= end:
        return float(sim["sigma_election_day"])
    if on <= start:
        return float(sim["sigma_now"])
    f = (end - on).days / (end - start).days
    return sim["sigma_election_day"] + f * (sim["sigma_now"] - sim["sigma_election_day"])


def half_life(cfg: dict, on: date) -> float:
    h = cfg.get("poll_half_life_days") or {}
    ed = _d((cfg.get("simulation") or {}).get("election_day", "2028-11-07"))
    switch = _d(h.get("switch_date", date(ed.year, 7, 1)))
    return float(h.get("before", 14)) if on < switch else float(h.get("after", 7))
