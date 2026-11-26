"""Backtest sanity check (spec 11): general-election half on 1980–2024 and nomination half on 2008–2024, using only
inputs available at the time. Weights are NOT fitted to these races; this only flags anything absurd (e.g. a winner
given under 10%). Also re-fits the "Time for Change" coefficients on 1948–2024 and compares their stability
(leave-one-out) with the spec's starting values (spec 6.3, G1).

Run:  engine/.venv/bin/python -m forecast.model.backtest   → writes docs/BACKTEST.md"""
from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from ..config_loader import weights_cfg
from .core import zscores
from .weights import interpolate, sigma_for

DATA = Path(__file__).with_name("data")
OUT = Path(__file__).resolve().parents[3] / "docs" / "BACKTEST.md"


def _phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def p_dem_win(margin: float, sigma: float, ec_mean: float, ec_sd: float) -> float:
    """Closed form of the 6.5 simulation: D wins if M + N(0,σ) − N(μ_ec, sd_ec) > 0."""
    return _phi((margin - ec_mean) / math.sqrt(sigma ** 2 + ec_sd ** 2))


def first_term(row) -> int:
    return int(bool(row.incumbent_running) and not bool(row.in_party_two_plus_terms))


def tfc_share(row, coef, form: str = "terms") -> float:
    a, b_app, b_gdp, b_x = coef
    x = first_term(row) if form == "inc" else row.in_party_two_plus_terms
    return a + b_app * row.net_approval_june + b_gdp * row.gdp_q2_growth + b_x * x


def fit_tfc(df: pd.DataFrame, form: str = "terms") -> np.ndarray:
    x = [first_term(r) for r in df.itertuples()] if form == "inc" else df.in_party_two_plus_terms
    X = np.column_stack([np.ones(len(df)), df.net_approval_june, df.gdp_q2_growth, x])
    y = df.in_party_two_party_share.to_numpy(float)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    return coef


def general(cfg: dict) -> tuple[str, list[dict]]:
    f = DATA / "general_history.csv"
    if not f.exists():
        return "_general_history.csv not found_", []
    df = pd.read_csv(f)
    need = ["year", "in_party", "in_party_two_party_share", "winner_party", "net_approval_june", "gdp_q2_growth",
            "in_party_two_plus_terms", "incumbent_running"]
    df = df.dropna(subset=need)
    hist = df[df.year.between(1948, 2024)]
    variants = []
    # (label, form, coefficients, out-of-sample errors)
    spec = (47.3, 0.107, 0.54, -4.3)
    variants.append(("Spec starting values", "terms", spec, [tfc_share(r, spec) - r.in_party_two_party_share for r in hist.itertuples()]))
    for label, form, sample in (("Re-fit, two-terms dummy, all years", "terms", hist),
                                ("Re-fit, first-term-incumbent dummy, excl. 2020 (in use)", "inc", hist[hist.year != 2020])):
        coef = fit_tfc(sample, form)
        loo = []
        for r in sample.itertuples():
            c = fit_tfc(sample[sample.year != r.year], form)
            loo.append(tfc_share(r, tuple(c), form) - r.in_party_two_party_share)
        variants.append((label, form, tuple(coef), loo))
    sim = cfg["simulation"]
    on = date(2028, 6, 30)                       # the June-of-election-year reading, ~130 days out
    sigma = sigma_for(cfg, on)
    w = interpolate(cfg["general"]["anchors"], on)
    wf, wb = w["fundamentals"] / (w["fundamentals"] + w["base"]), w["base"] / (w["fundamentals"] + w["base"])
    rows = []
    for label, form, coef, _ in variants:
        for r in df[df.year.between(1980, 2024)].itertuples():
            share = tfc_share(r, coef, form)
            m_in = 2 * (share - 50)
            M = wf * (m_in if r.in_party == "D" else -m_in)
            p_d = p_dem_win(M, sigma, sim["ec_gap_mean"], sim["ec_gap_sd"]) * (1 - sim["third_party"])
            p_win = p_d if r.winner_party == "D" else (1 - sim["third_party"]) - p_d
            rows.append({"variant": label, "year": int(r.year), "winner": r.winner_party, "p_dem": p_d, "p_winner": p_win,
                         "brier": (p_d / (1 - sim["third_party"]) - (1.0 if r.winner_party == "D" else 0.0)) ** 2,
                         "pred_share": share, "actual_share": r.in_party_two_party_share})
    res = pd.DataFrame(rows)
    lines = ["## General election, 1980–2024 (fundamentals + 50/50 base only)", "",
             f"June-of-election-year setting: σ = {sigma:.1f} points, weights fundamentals {wf:.0%} / base {wb:.0%} "
             "(party mood, markets and head-to-heads did not exist in comparable form, so their weight is spread as the "
             "model does when a signal is missing).", "",
             "| Time-for-Change coefficients | intercept | approval | GDP | dummy | Out-of-sample RMSE (pts) | Brier | Winners under 10% |",
             "|---|---|---|---|---|---|---|---|"]
    for label, form, coef, errs in variants:
        sub = res[res.variant == label]
        under = ", ".join(str(y) for y in sub[sub.p_winner < 0.10].year) or "none"
        rmse = float(np.sqrt(np.mean(np.square(errs))))
        dummy = "first-term incumbent" if form == "inc" else "2+ terms"
        lines.append(f"| {label} | {coef[0]:.2f} | {coef[1]:.3f} | {coef[2]:.3f} | {coef[3]:+.2f} ({dummy}) | {rmse:.2f} | "
                     f"{sub.brier.mean():.3f} | {under} |")
    lines += ["", "**In use: the first-term-incumbent re-fit excluding 2020** (Neon's Phase 3 review). The spec's starting "
              "values subtract 4.3 points after two terms but have no first-term incumbency bonus, so they under-predict "
              "the in-party in most years. A re-fit with only the two-terms dummy hides a sitting-incumbent bonus in its "
              "intercept, which wrongly favours the in-party in an open-seat year like 2028, and 2020's −28% COVID quarter "
              "distorts its GDP slope. The published Time for Change model uses the first-term-incumbent dummy; "
              "2028 has no incumbent running, so it is 0.", "",
              "| Year | Winner | P(D wins), in use | P(winner) | Predicted in-party share | Actual |", "|---|---|---|---|---|---|"]
    for r in res[res.variant == variants[-1][0]].itertuples():
        lines.append(f"| {r.year} | {r.winner} | {r.p_dem:.0%} | {r.p_winner:.0%} | {r.pred_share:.1f} | {r.actual_share:.1f} |")
    return "\n".join(lines), rows


def nomination(cfg: dict) -> str:
    f = DATA / "nomination_history.csv"
    if not f.exists():
        return "_nomination_history.csv not found_"
    df = pd.read_csv(f)
    on = date(2027, 12, 31)          # the pre-Iowa reading: "now" column of the weights
    base = interpolate(cfg["nomination"]["anchors"], on)
    k = float(cfg["softmax_k"])
    lines = ["## Nominations, 2008–2024 (polls + endorsements only)", "",
             "Pre-first-contest national poll average and endorsement points, with the spec's \"now\" weights; markets, "
             "favorability, early states and money are missing historically, so their weight is spread over the two signals. "
             "Name-recognition discount off (it fades by the first contest). Someone-else share 10%.", "",
             "| Race | Winner | Model P(winner) | Model favourite | Brier |", "|---|---|---|---|---|"]
    briers, under = [], []
    for (year, party), g in df.groupby(["year", "party"]):
        polls = g.national_poll_avg_pre_iowa.to_numpy(float)
        endorse = g.endorsement_points.to_numpy(float)
        have_e = not np.all(np.isnan(endorse))
        w_p, w_e = base["polls"], base["endorsements"] if have_e else 0.0
        tot = w_p + w_e
        z = (w_p / tot) * zscores(polls[None, :])[0]
        if have_e:
            z += (w_e / tot) * zscores(np.log1p(endorse)[None, :])[0]
        e = np.exp(k * z)
        x = 0.10 * e.sum() / 0.90
        p = e / (e.sum() + x)
        won = g.won_nomination.to_numpy(int)
        b = float(((p - won) ** 2).sum())
        briers.append(b)
        wi = int(np.argmax(won)) if won.any() else None
        pw = float(p[wi]) if wi is not None else float("nan")
        if wi is not None and pw < 0.10:
            under.append(f"{year} {party}")
        fav = g.candidate.iloc[int(np.argmax(p))]
        lines.append(f"| {year} {party} | {g.candidate.iloc[wi] if wi is not None else '—'} | {pw:.0%} | {fav} | {b:.3f} |")
    lines += ["", f"Mean Brier (sum over candidates per race): {np.mean(briers):.3f}. Winners under 10%: {', '.join(under) or 'none'}."]
    return "\n".join(lines)


def main() -> None:
    cfg = weights_cfg()
    g, _ = general(cfg)
    n = nomination(cfg)
    # Keep the calibration-gate section (written by calibrate.py) when rewriting the sanity check.
    from .calibrate import END, START
    old = OUT.read_text() if OUT.exists() else ""
    gate = old[old.index(START):old.index(END) + len(END)] if START in old and END in old else ""
    OUT.write_text("# Backtest sanity check\n\n"
                   "Spec section 11: a sanity check, **not** a fit. The weights stay as set by judgment; this only flags anything "
                   "absurd. Data and sources: `engine/forecast/model/data/` (see its README).\n\n" + g + "\n\n" + n + "\n"
                   + ("\n" + gate + "\n" if gate else ""))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
