"""Spec section 11 model checks (acceptance criteria only)."""
import copy
from datetime import date, timedelta

import numpy as np
import pytest

from forecast.config_loader import weights_cfg
from forecast.model import core
from forecast.model.run import central, ranges
from forecast.model.weights import GEN_KEYS, NOM_KEYS, general_weights, nomination_weights

CFG = weights_cfg()


def snapshot():
    """A small but realistic inputs snapshot (offline)."""
    def c(poll, market, endorse=0.0, struct=0.0, fav=None, nr=None):
        return {"poll": {"value": poll, "n_polls": 8, "n_eff": 5, "n_eff_sample": 3000, "latest": "2026-11-20"} if poll else None,
                "market": market, "market_raw": market, "market_half_spread": 0.005, "endorsements": endorse,
                "endorsement_count": 0, "top_endorser": None, "favorability": fav, "unfavorable": None, "name_recognition": nr,
                "structural": struct, "structural_flags": {}, "early_states": None, "money": None}
    cands = {"a": ("D", c(15, 0.22)), "b": ("D", c(17, 0.05, struct=4)), "c": ("D", c(12, 0.18, endorse=5)),
             "d": ("D", c(4, 0.05)), "e": ("D", None and c(0, 0) or c(None, 0.02)),
             "v": ("R", c(34, 0.32, endorse=13, struct=10)), "r": ("R", c(31, 0.22, endorse=4)), "s": ("R", c(10, 0.15)),
             "t": ("R", c(2, 0.03))}
    nom = {"D": {"candidates": {}, "first_contest": "2028-01-22", "early_states": [], "tracked_market_sum": 0.52},
           "R": {"candidates": {}, "first_contest": None, "early_states": [], "tracked_market_sum": 0.72}}
    for cid, (p, v) in cands.items():
        nom[p]["candidates"][cid] = v
    return {"as_of": "2026-11-25",
            "candidates": {cid: {"name": cid.upper(), "short": cid, "party": p, "role": "", "status": "potential", "provisional": False}
                           for cid, (p, _) in cands.items()},
            "nomination": nom,
            "general": {"fundamentals": {"margin": 6.4, "stale": False}, "mood": None, "market_D": 0.67, "market_D_raw": {},
                        "market_half_spread": 0.005,
                        "h2h": {"a|v": {"d": "a", "r": "v", "margin": 2.0, "n_polls": 3, "n_eff_sample": 2000},
                                "c|v": {"d": "c", "r": "v", "margin": -4.0, "n_polls": 3, "n_eff_sample": 2000}}},
            "comparison": {}}


def test_weight_tables_sum_to_one_and_market_capped_every_day():
    d = date(2026, 11, 1)
    while d <= date(2028, 11, 7):
        for fc in (None, date(2028, 1, 22)):
            w = nomination_weights(CFG, d, fc, NOM_KEYS)
            assert abs(sum(w.values()) - 1) < 1e-3 and w["market"] <= 0.20 + 1e-9
        g = general_weights(CFG, d, GEN_KEYS)
        assert abs(sum(g.values()) - 1) < 1e-3 and g["market"] <= 0.20 + 1e-9
        # Missing signals: the market cap must survive redistribution.
        g2 = general_weights(CFG, d, ["market", "base"])
        assert g2["market"] <= 0.20 + 1e-9 and abs(sum(g2.values()) - 1) < 1e-3
        d += timedelta(days=1)


def test_probabilities_add_up():
    res = central(snapshot(), CFG)
    for p in ("D", "R"):
        mask = res.party == p
        assert res.p_nom[0, mask].sum() + res.someone_else_party[p][0] == pytest.approx(1, abs=1e-9)
    total = res.p_pres[0].sum() + sum(res.someone_else_party[p][0] * res.p_generic[p][0] for p in "DR") + res.third_party
    assert total == pytest.approx(1, abs=0.005)


def test_party_odds_match_party_race_within_half_a_point():
    res = central(snapshot(), CFG)
    for p in ("D", "R"):
        assert abs(res.party_odds[p][0] - res.p_generic[p][0]) < 0.005


def test_ranges_contain_central_and_are_deterministic():
    from forecast.model.run import _range
    s = snapshot()
    c = central(s, CFG)
    r1, r2 = ranges(s, CFG), ranges(s, CFG)
    assert np.array_equal(r1.p_pres, r2.p_pres)
    for i in range(len(c.ids)):
        rg = _range(c.p_pres[0, i], r1.p_pres[:, i])
        assert rg.lo <= rg.median <= rg.hi


@pytest.mark.parametrize("drop", ["polls", "market", "endorsements", "structural", "fundamentals", "party_market", "h2h"])
def test_missing_any_source_still_forecasts(drop):
    s = snapshot()
    if drop in ("polls", "market", "endorsements", "structural"):
        field = core.NOM_INPUT[drop]
        for p in "DR":
            for v in s["nomination"][p]["candidates"].values():
                v[field] = None if drop in ("polls", "market") else 0.0
            if drop == "market":
                s["nomination"][p]["tracked_market_sum"] = 0.0      # no market at all (QC P3 #2)
    elif drop == "fundamentals":
        s["general"]["fundamentals"] = None
    elif drop == "party_market":
        s["general"]["market_D"] = None
    else:
        s["general"]["h2h"] = {}
    res = central(s, CFG)
    assert np.all(np.isfinite(res.p_pres)) and res.p_pres.sum() > 0
    for p in "DR":
        assert np.isfinite(res.someone_else_party[p]).all() and res.p_nom[0, res.party == p].sum() > 0.5


def test_model_and_ranges_fast_enough():
    import time
    s = snapshot()
    t = time.perf_counter()
    ranges(s, CFG)
    assert time.perf_counter() - t < 3.0


def test_party_odds_identity_late_in_cycle():
    s = snapshot()
    s["as_of"] = "2028-10-20"           # small sigma, little shrink: where drift used to exceed 0.5 pt (QC P3 #9)
    s["general"]["h2h"]["a|v"]["margin"] = 9.0
    s["general"]["h2h"]["c|v"]["margin"] = -9.0
    res = central(s, CFG)
    for p in ("D", "R"):
        assert abs(res.party_odds[p][0] - res.p_generic[p][0]) < 0.005


def test_independent_candidates_preserve_probabilities_and_market_cap():
    from forecast.model.run import _range, build
    s = snapshot()
    s["candidates"]["ind_a"] = {"name": "Dwayne Johnson", "short": "Johnson", "party": "I", "role": "New in the markets",
                                "status": "potential", "provisional": False}
    s["candidates"]["ind_b"] = {"name": "Third Party B", "short": "PartyB", "party": "I", "role": "New in the markets",
                                "status": "potential", "provisional": False}
    s["nomination"]["I"] = {
        "candidates": {
            "ind_a": {"poll": None, "market": 0.04, "market_raw": 0.04, "market_half_spread": 0.005, "market_rv": None,
                      "endorsements": 0.0, "endorsement_count": 0, "top_endorser": None, "favorability": None,
                      "unfavorable": None, "name_recognition": None, "attention_widen": 1.0, "structural": 0.0,
                      "structural_flags": {}, "early_states": None, "money": None},
            "ind_b": {"poll": None, "market": 0.01, "market_raw": 0.01, "market_half_spread": 0.005, "market_rv": None,
                      "endorsements": 0.0, "endorsement_count": 0, "top_endorser": None, "favorability": None,
                      "unfavorable": None, "name_recognition": None, "attention_widen": 1.0, "structural": 0.0,
                      "structural_flags": {}, "early_states": None, "money": None},
        },
        "first_contest": None, "early_states": [], "tracked_market_sum": 0.05,
    }
    s["comparison"]["ind_a"] = {"kalshi": 0.04, "polymarket": 0.04, "avg": 0.04}
    s["comparison"]["ind_b"] = {"kalshi": 0.01, "polymarket": 0.01, "avg": 0.01}

    c = central(s, CFG)
    r = ranges(s, CFG)
    ia, ib = c.ids.index("ind_a"), c.ids.index("ind_b")
    assert c.p_pres[0, ia] > c.p_pres[0, ib] > 0
    # Market cap (20%) limits how much the third-party pool moves from base 1% toward 5% market sum.
    assert c.third_party == pytest.approx(0.8 * 0.01 + 0.2 * 0.05, abs=1e-6)
    assert sum(c.party_odds[p][0] for p in ("D", "R", "I")) == pytest.approx(1.0, abs=1e-6)
    total = c.p_pres[0].sum() + sum(c.someone_else_party[p][0] * c.p_generic[p][0] for p in ("D", "R", "I"))
    assert total == pytest.approx(1.0, abs=1e-6)
    for i in (ia, ib):
        rg = _range(c.p_pres[0, i], r.p_pres[:, i])
        assert rg.lo <= rg.median <= rg.hi
    # Building a forecast against an older snapshot that had no "I" nomination block must work seamlessly.
    old = snapshot()
    f, details = build(s, CFG, {"inputs": old, "board": {"board": []}}, {})
    assert "ind_a" in details["candidates"] and details["candidates"]["ind_a"]["p_nom"] is None
    assert f.party.third_party == pytest.approx(c.third_party, abs=1e-6)
