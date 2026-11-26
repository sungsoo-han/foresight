"""Phase 1 calibration gate (Quant v2, Workstream B).

Every fitted or new-data value is compared with the hand-set value it would replace, on leave-one-cycle-out Brier
score and log loss: fit on every cycle but one, score the one left out, repeat, then pool. A candidate replaces
the hand-set value only if it is better on BOTH metrics. Results (winners and losers) go into docs/BACKTEST.md
between the calibration markers; backtest.py keeps that block when it rewrites the file.

Data (all bundled in model/data/, built once by scripts/build_calibration_data.py; see the README there):
  538_general_national.csv     538 national general-election averages 1968-2024 (CC BY 4.0)
  538_primary_national.csv     538 national primary averages, 16 races without an incumbent 1980-2024 (CC BY 4.0)
  settled_markets_polymarket.csv  settled multi-outcome election markets, 2024 and 2025-26 cycles
  pageviews_*.csv              Wikipedia pageviews (CC0)

Run:  engine/.venv/bin/python -m forecast.model.calibrate"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import pandas as pd

from ..config_loader import weights_cfg
from .core import zscores

DATA = Path(__file__).with_name("data")
DOC = Path(__file__).resolve().parents[3] / "docs" / "BACKTEST.md"
START, END = "<!-- calibration:start -->", "<!-- calibration:end -->"
EPS = 1e-6


def _phi(x: np.ndarray) -> np.ndarray:
    from scipy.special import ndtr
    return ndtr(x)


@dataclass
class Score:
    brier: float
    logloss: float
    n_rows: int
    n_groups: int


@dataclass
class Comparison:
    name: str
    old_label: str
    new_label: str
    old: Score
    new: Score
    fitted: str           # the value(s) a full-sample fit gives, shown for the record
    note: str = ""
    veto: str = ""        # a stated reason the scores can't be trusted (a broken premise), which blocks adoption

    @property
    def wins(self) -> bool:
        return self.new.brier < self.old.brier and self.new.logloss < self.old.logloss

    @property
    def adopted(self) -> bool:
        return self.wins and not self.veto


# ───────────────────────── 1. σ by days to Election Day ─────────────────────────

def sigma_linear(cfg: dict, days: np.ndarray) -> np.ndarray:
    """The hand-set σ: sigma_now at the start date, falling linearly to sigma_election_day."""
    sim = cfg["simulation"]
    span = (date.fromisoformat(str(sim["election_day"])) - date.fromisoformat(str(sim["sigma_start_date"]))).days
    f = np.clip(days / span, 0, 1)
    return sim["sigma_election_day"] + f * (sim["sigma_now"] - sim["sigma_election_day"])


def sigma_sqrt(a: float, b: float, days: np.ndarray) -> np.ndarray:
    """Random-walk form: the variance of the final margin around today's average grows linearly with days left."""
    return np.sqrt(a * a + b * np.maximum(days, 0))


def fit_sigma(err: np.ndarray, days: np.ndarray) -> tuple[float, float]:
    """Maximum likelihood for err ~ N(0, a² + b·days)."""
    from scipy.optimize import minimize

    def nll(x: np.ndarray) -> float:
        v = x[0] ** 2 + np.exp(x[1]) * days
        return float(np.sum(np.log(v) + err ** 2 / v))
    r = minimize(nll, x0=np.array([3.0, math.log(0.05)]), method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-6})
    return abs(float(r.x[0])), float(np.exp(r.x[1]))


def general_set() -> pd.DataFrame:
    df = pd.read_csv(DATA / "538_general_national.csv")
    df["poll_margin"] = 100 * (df.dem - df.rep) / (df.dem + df.rep)
    df["actual_margin"] = 2 * (df.actual_d_two_party - 50)
    df["y"] = (df.winner_party == "D").astype(float)
    return df[df.days_to_election >= 0].reset_index(drop=True)


def p_dem(margin: np.ndarray, sigma: np.ndarray, cfg: dict) -> np.ndarray:
    sim = cfg["simulation"]
    return _phi((margin - sim["ec_gap_mean"]) / np.sqrt(sigma ** 2 + sim["ec_gap_sd"] ** 2))


def binary_score(p: np.ndarray, y: np.ndarray, groups: np.ndarray) -> Score:
    p = np.clip(p, EPS, 1 - EPS)
    b = (p - y) ** 2
    ll = -(y * np.log(p) + (1 - y) * np.log(1 - p))
    # Each cycle counts once, however many weekly readings it has.
    g = pd.DataFrame({"g": groups, "b": b, "ll": ll}).groupby("g").mean()
    return Score(float(g.b.mean()), float(g.ll.mean()), len(p), len(g))


def gate_sigma(cfg: dict) -> tuple[Comparison, dict]:
    df = general_set()
    old_p = p_dem(df.poll_margin.to_numpy(), sigma_linear(cfg, df.days_to_election.to_numpy()), cfg)
    new_p = np.zeros(len(df))
    for c in df.cycle.unique():
        tr, te = df.cycle != c, df.cycle == c
        a, b = fit_sigma((df.actual_margin - df.poll_margin)[tr].to_numpy(), df.days_to_election[tr].to_numpy())
        new_p[te.to_numpy()] = p_dem(df.poll_margin[te].to_numpy(), sigma_sqrt(a, b, df.days_to_election[te].to_numpy()), cfg)
    a, b = fit_sigma((df.actual_margin - df.poll_margin).to_numpy(), df.days_to_election.to_numpy())
    y, g = df.y.to_numpy(), df.cycle.to_numpy()
    span = (date.fromisoformat(str(cfg["simulation"]["election_day"])) - date.fromisoformat(str(cfg["simulation"]["sigma_start_date"]))).days
    comp = Comparison(
        "σ by days to Election Day", f"straight line, {cfg['simulation']['sigma_now']:.1f} pts now → {cfg['simulation']['sigma_election_day']:.1f} on Election Day",
        "√(a² + b·days), fitted", binary_score(old_p, y, g), binary_score(new_p, y, g),
        f"a = {a:.2f} pts, b = {b:.4f} pts²/day (σ = {sigma_sqrt(a, b, np.array([0]))[0]:.1f} on Election Day, "
        f"{sigma_sqrt(a, b, np.array([250]))[0]:.1f} at 250 days, {sigma_sqrt(a, b, np.array([span]))[0]:.1f} at {span} days)",
        "Scored on 538's national poll average, 0 to about 250 days out (the archive starts in the spring of each "
        "election year). Each of the 15 cycles counts once.")
    return comp, {"a": a, "b": b}


def gate_sigma_fundamentals(cfg: dict, fit: dict) -> Comparison:
    """The same σ curves on the model's own early reading: Time-for-Change fundamentals blended with the 50/50 base,
    as the model weights them in June of the election year (the backtest's setting), 1952-2024 without 2020.
    Fundamentals coefficients are re-fitted without the scored year, so nothing is scored in-sample."""
    from .backtest import fit_tfc, tfc_share
    from .weights import interpolate
    df = pd.read_csv(DATA / "general_history.csv")
    df = df[(df.year.between(1952, 2024)) & (df.year != 2020)].reset_index(drop=True)
    on = date(2028, 6, 30)
    days = (date.fromisoformat(str(cfg["simulation"]["election_day"])) - on).days
    w = interpolate(cfg["general"]["anchors"], on)
    wf = w["fundamentals"] / (w["fundamentals"] + w["base"])
    M = []
    for r in df.itertuples():
        coef = fit_tfc(df[df.year != r.year], "inc")
        m_in = 2 * (tfc_share(r, tuple(coef), "inc") - 50)
        M.append(wf * (m_in if r.in_party == "D" else -m_in))
    M, y, g = np.array(M), (df.winner_party == "D").to_numpy(float), df.year.to_numpy()
    old = binary_score(p_dem(M, sigma_linear(cfg, np.full(len(M), days)), cfg), y, g)
    new = binary_score(p_dem(M, sigma_sqrt(fit["a"], fit["b"], np.full(len(M), min(days, 250))), cfg), y, g)
    return Comparison("σ on the model's own June reading", f"σ = {sigma_linear(cfg, np.array([days]))[0]:.1f} pts",
                      f"σ = {sigma_sqrt(fit['a'], fit['b'], np.array([min(days, 250)]))[0]:.1f} pts (fitted curve)", old, new,
                      f"the curve gives σ = {sigma_sqrt(fit['a'], fit['b'], np.array([min(days, 250)]))[0]:.1f} at {days} days out", "Fundamentals (Time for Change, re-fitted without each scored year) plus the "
                      "50/50 base, 1952-2024 without 2020: 18 elections, one reading each. A second test of the same σ "
                      "curve; it must win both to be adopted.")


# ───────────────────────── 2. softmax k (nominations) ─────────────────────────

def primary_set() -> pd.DataFrame:
    df = pd.read_csv(DATA / "538_primary_national.csv")
    races = pd.read_csv(DATA / "538_primary_races.csv").set_index("race")
    df["cycle"] = df.race.map(races.cycle)
    return df[df.days_to_first_contest >= 7]


def nom_probs(pct: np.ndarray, k: float, factor: np.ndarray, someone_else: float = 0.10) -> np.ndarray:
    """The model's nomination step with polls as the only signal: z-scores × name-recognition factor, softmax with k,
    and a fixed 'someone else' share."""
    z = zscores(pct[None, :])[0] * factor
    e = np.exp(k * z)
    x = someone_else * e.sum() / (1 - someone_else)
    return e / (e.sum() + x)


def multi_score(snaps: list[tuple[np.ndarray, np.ndarray, str]]) -> Score:
    """snaps: (probabilities, outcomes, group). Brier sums over outcomes in a snapshot (plus 'someone else');
    log loss is −log P(winner). Snapshots are averaged within each group (race or event), then across groups."""
    by: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for p, y, g in snaps:
        rest = max(0.0, 1 - p.sum())
        y_rest = 0.0 if y.sum() > 0 else 1.0
        b = float(((p - y) ** 2).sum() + (rest - y_rest) ** 2)
        pw = float(p[y == 1].sum()) if y.sum() > 0 else rest
        by[g].append((b, -math.log(max(pw, EPS))))
    bs = [np.mean([x[0] for x in v]) for v in by.values()]
    ls = [np.mean([x[1] for x in v]) for v in by.values()]
    return Score(float(np.mean(bs)), float(np.mean(ls)), sum(len(v) for v in by.values()), len(by))


def _nom_snaps(df: pd.DataFrame, k: float, factor_fn: Callable[[pd.DataFrame], np.ndarray]) -> list:
    out = []
    for (race, d), g in df.groupby(["race", "date"]):
        if len(g) < 2:
            continue
        out.append((nom_probs(g.pct.to_numpy(float), k, factor_fn(g)), g.won.to_numpy(float), race))
    return out


def _fit_k(df: pd.DataFrame, factor_fn) -> float:
    grid = np.arange(0.2, 4.01, 0.05)
    lls = [multi_score(_nom_snaps(df, k, factor_fn)).logloss for k in grid]
    return float(grid[int(np.argmin(lls))])


def gate_k(cfg: dict) -> tuple[Comparison, dict]:
    df = primary_set()
    k0 = float(cfg["softmax_k"])
    uniform = lambda g: np.full(len(g), cfg.get("name_recognition_floor", 0.4) + (1 - cfg.get("name_recognition_floor", 0.4)) * cfg["name_recognition_default"])
    old = multi_score(_nom_snaps(df, k0, uniform))
    snaps, ks = [], []
    for c in sorted(df.cycle.unique()):
        k = _fit_k(df[df.cycle != c], uniform)
        ks.append(k)
        snaps += _nom_snaps(df[df.cycle == c], k, uniform)
    kf = _fit_k(df, uniform)
    comp = Comparison("Softmax k (nominations)", f"k = {k0:.2f}", "k fitted on the other cycles", old, multi_score(snaps),
                      f"k = {kf:.2f} on all races (leave-one-out fits ranged {min(ks):.2f} to {max(ks):.2f})",
                      "16 nomination races without an incumbent, 1980-2024 (12 cycles), polls as the only signal, weekly "
                      "readings from 7 days to about a year before the first contest (most races only have the last 3 "
                      "months). In the live model the score blends several signals, so its spread is narrower.")
    return comp, {"k": kf}


# ───────────────────────── 3. name recognition from pageviews ─────────────────────────

def pageview_mapping() -> tuple[float, float, int, float]:
    """Least-squares line from log10(median daily views) to in-party name recognition (1 − 'no opinion'), using
    the sourced Economist/YouGov numbers in manual_inputs.yaml. Returns (log10 views at 0, at 1, n, r²)."""
    f = DATA / "pageviews_name_recognition.csv"
    df = pd.read_csv(f).dropna(subset=["median_daily_views_60d"])
    df = df[df.median_daily_views_60d > 0]
    x = np.log10(df.median_daily_views_60d.to_numpy(float))
    y = 1 - df.no_opinion.to_numpy(float) / 100
    slope, icpt = np.polyfit(x, y, 1)
    r2 = float(np.corrcoef(x, y)[0, 1] ** 2) if len(x) > 2 else float("nan")
    return float(-icpt / slope), float((1 - icpt) / slope), len(df), r2


def recognition_from_views(views: float, lo: float, hi: float) -> float:
    if not views or views <= 0:
        return 0.0
    return float(np.clip((math.log10(views) - lo) / (hi - lo), 0.0, 1.0))


def _median_views(pv: pd.DataFrame, race: str, cand: str, d: str, days: int = 60) -> Optional[float]:
    end = date.fromisoformat(d)
    g = pv[(pv.race == race) & (pv.candidate == cand)]
    w = g[(g.date > (end - timedelta(days=days)).isoformat()) & (g.date <= d)]
    return float(w.views.median()) if len(w) >= 20 else None


def gate_name_recognition(cfg: dict) -> tuple[list[Comparison], dict]:
    pv = pd.read_csv(DATA / "pageviews_history.csv")
    lo, hi, n_map, r2 = pageview_mapping()
    df = primary_set()
    df = df[df.race.isin(pv.race.unique())].copy()
    df["views"] = [_median_views(pv, r.race, r.candidate, r.date) or np.nan for r in df.itertuples()]
    have = df.groupby(["race", "date"]).views.transform(lambda s: s.notna().mean())
    df = df[have >= 0.8].copy()            # readings where nearly everyone has 60 days of views
    df["r"] = [recognition_from_views(v, lo, hi) if v == v else 0.0 for v in df.views]
    lv = np.log10(df.views.fillna(df.views.min()))
    # Within-field version: 0 for the least-read candidate in that reading, 1 for the most-read.
    df["rel"] = lv.groupby([df.race, df.date]).transform(lambda s: (s - s.min()) / (s.max() - s.min() + 1e-9))
    k = float(cfg["softmax_k"])
    floor0, r0 = float(cfg.get("name_recognition_floor", 0.4)), float(cfg["name_recognition_default"])
    default = lambda g: np.full(len(g), floor0 + (1 - floor0) * r0)
    c1 = Comparison(
        "Name recognition from pageviews", f"everyone {r0:.1f}", "pageviews, line fitted to surveys",
        multi_score(_nom_snaps(df, k, default)), multi_score(_nom_snaps(df, k, lambda g: floor0 + (1 - floor0) * g.r.to_numpy())),
        f"0 at 10^{lo:.1f} and 1 at 10^{hi:.1f} views a day, from {n_map} candidates, r² = {r2:.3f}",
        f"The line from pageviews to name recognition is fitted to the {n_map} candidates with a sourced in-party "
        "'no opinion' share (Economist/YouGov, Nov 2026). Scored on 2016 D, 2016 R, 2020 D and 2024 R (pageview data "
        "starts July 2015): 4 races in 3 cycles.",
        veto=(f"pageviews do not track surveyed name recognition (r² = {r2:.3f}); the fitted line is nearly flat, so this "
              "only scales every poll up a little. That scaling is what k already does, and the 16-race k test does not "
              "support it.") if r2 < 0.3 else "")
    grid = np.arange(0.2, 6.01, 0.1)

    def loco_k(fn) -> tuple[Score, list[float]]:
        snaps, ks = [], []
        for c in sorted(df.cycle.unique()):
            tr = df[df.cycle != c]
            kk = float(grid[int(np.argmin([multi_score(_nom_snaps(tr, x, fn)).logloss for x in grid]))])
            ks.append(kk)
            snaps += _nom_snaps(df[df.cycle == c], kk, fn)
        return multi_score(snaps), ks
    s_const, k_const = loco_k(default)
    s_rel, k_rel = loco_k(lambda g: floor0 + (1 - floor0) * g.rel.to_numpy())
    edge = max(k_const + k_rel) >= grid[-1] - 1e-9
    c2 = Comparison(
        "Pageviews ranked within the field (k re-fitted for each)", "same for everyone, own k", "ranked by pageviews, own k",
        s_const, s_rel, f"k re-fitted: {', '.join(f'{x:.1f}' for x in k_const)} (same) and {', '.join(f'{x:.1f}' for x in k_rel)} (ranked)",
        "This isolates whether pageviews carry information: both sides get their own k, so a plain sharpening of the "
        "poll signal can't explain a win.",
        veto=("in all 4 races the poll leader won, so the fits push k to the top of the search range "
              f"({grid[-1]:.0f}) for both versions; the sample can't tell these apart.") if edge else "")
    return [c1, c2], {"lo": lo, "hi": hi, "r2": r2}


# ───────────────────────── 4-5. markets: long-shot exponent, time-weighted price ─────────────────────────

def market_set() -> pd.DataFrame:
    return pd.read_csv(DATA / "settled_markets_polymarket.csv", dtype={"cycle": str})


def _mkt_snaps(df: pd.DataFrame, col: str, alpha: float) -> list:
    out = []
    for (ev, h), g in df.groupby(["event", "horizon_days"]):
        g = g.dropna(subset=[col])
        p = g[col].to_numpy(float)
        if len(g) < 2 or g.won.sum() != 1 or p.sum() <= 0.2:
            continue
        q = np.clip(p, 0.0005, 0.9995) ** alpha
        out.append((q / q.sum(), g.won.to_numpy(float), ev))
    return out


def _fit_alpha(df: pd.DataFrame, col: str) -> float:
    grid = np.arange(0.8, 1.81, 0.01)
    return float(grid[int(np.argmin([multi_score(_mkt_snaps(df, col, a)).logloss for a in grid]))])


def gate_markets(cfg: dict) -> tuple[list[Comparison], dict]:
    df = market_set()
    a0 = float(cfg["longshot_exponent"])
    old = multi_score(_mkt_snaps(df, "price_daily", a0))
    snaps, fits = [], {}
    for c in sorted(df.cycle.unique()):
        fits[c] = _fit_alpha(df[df.cycle != c], "price_daily")
        snaps += _mkt_snaps(df[df.cycle == c], "price_daily", fits[c])
    af = _fit_alpha(df, "price_daily")
    n_ev = df.groupby("cycle").event.nunique().to_dict()
    raw = multi_score(_mkt_snaps(df, "price_daily", 1.0))
    c1 = Comparison("Long-shot exponent", f"α = {a0:.2f}", "α fitted on the other cycle", old, multi_score(snaps),
                    f"α = {af:.2f} on both cycles (fitted on 2024 only: {fits.get('2026', float('nan')):.2f}; on 2025-26 only: "
                    f"{fits.get('2024', float('nan')):.2f}). For reference, no adjustment (α = 1) scores Brier {raw.brier:.4f}, "
                    f"log loss {raw.logloss:.4f}",
                    "Hand-set 1.15 held up better out of sample because the two cycles disagree (1.33 vs 0.90 above). "
                    "In-sample, no adjustment at all (α = 1) scores slightly better than 1.15, so the evidence that the "
                    "long-shot trim helps is weak either way; it stays because changing it needs an out-of-sample win. "
                    f"Settled Polymarket election events with 3+ outcomes and $2M+ volume: {n_ev.get('2024', 0)} in the "
                    f"2024 cycle, {n_ev.get('2026', 0)} in 2025-26, priced 7, 14, 30 and 90 days before they closed. "
                    "Only 2 cycles, so leave-one-cycle-out means fitting on one and scoring the other. US and foreign "
                    "elections are pooled.")
    # Time-weighted price: no parameter to fit, so the same α is used for both and the comparison is direct.
    a_use = af if c1.adopted else a0
    both = df.dropna(subset=["spot_hourly", "twap24_hourly"])
    spot = multi_score(_mkt_snaps(both, "spot_hourly", a_use))
    twap = multi_score(_mkt_snaps(both, "twap24_hourly", a_use))
    c2 = Comparison("24-hour time-weighted market price", "latest price", "24-hour time-weighted price", spot, twap,
                    "no parameter", "Same settled events, 7 and 14 days before close, hourly prices; the same "
                    f"long-shot exponent (α = {a_use:.2f}) for both. The latest price was the better guide: averaging "
                    "over a day mostly lags real news.")
    return [c1, c2], {"alpha": af}


# ───────────────────────── report ─────────────────────────

def _row(c: Comparison) -> str:
    verdict = "**adopted**" if c.adopted else ("kept the old value (see note)" if c.wins else "kept the old value")
    return (f"| {c.name} | {c.old_label} | {c.old.brier:.4f} | {c.old.logloss:.4f} | {c.new_label} | {c.new.brier:.4f} | "
            f"{c.new.logloss:.4f} | {c.new.n_groups} / {c.new.n_rows} | {verdict} |")


def run_all(cfg: Optional[dict] = None) -> tuple[list[Comparison], dict]:
    cfg = cfg or weights_cfg()
    comps: list[Comparison] = []
    fitted: dict = {}
    for fn in (gate_sigma, gate_k):
        c, f = fn(cfg)
        comps.append(c)
        fitted[fn.__name__] = f
        if fn is gate_sigma:
            c2 = gate_sigma_fundamentals(cfg, f)
            comps.append(c2)
            if not c2.wins:
                c.veto = "the same curve lost the second σ test (the model's own June reading, next row)."
            # Sensitivity, reported only: the fit on the modern era alone.
            df = general_set()
            mod = df[df.cycle >= 2000]
            a, b = fit_sigma((mod.actual_margin - mod.poll_margin).to_numpy(), mod.days_to_election.to_numpy())
            fitted["sigma_2000_2024"] = {"a": a, "b": b}
            c.note += (f" Fitted on 2000-2024 alone the curve is much narrower: σ = {a:.1f} on Election Day and "
                       f"{sigma_sqrt(a, b, np.array([250]))[0]:.1f} at 250 days, close to the hand-set line "
                       f"({sigma_linear(cfg, np.array([0]))[0]:.1f} and {sigma_linear(cfg, np.array([250]))[0]:.1f}); "
                       "most of the wider error comes from 1968-1996 (1968 and 1980 missed by 8 to 9 points).")
    cs, f = gate_name_recognition(cfg)
    comps += cs
    fitted["gate_name_recognition"] = f
    if (DATA / "settled_markets_polymarket.csv").exists():
        cs, f = gate_markets(cfg)
        comps += cs
        fitted["gate_markets"] = f
    return comps, fitted


def report(comps: list[Comparison]) -> str:
    lines = [START, "## Calibration gate (Quant v2, Phase 1)", "",
             "A fitted or new-data value replaces a hand-set one only if it scores better on **both** leave-one-cycle-out "
             "Brier score and log loss (lower is better for both). Brier and log loss are averaged within each race, "
             "cycle or market event first, so every group counts once. *n* is groups / scored readings. Weekly "
             "readings within one cycle are highly correlated, so the number of groups is the honest sample size, and "
             "it is small. Rebuild with `engine/.venv/bin/python -m forecast.model.calibrate`.", "",
             "| Parameter | Hand-set | Brier | Log loss | Candidate | Brier | Log loss | n | Result |",
             "|---|---|---|---|---|---|---|---|---|"]
    lines += [_row(c) for c in comps]
    lines += ["", "Notes:", ""]
    for c in comps:
        why = f" Scored better but not adopted: {c.veto}" if c.wins and c.veto else ""
        lines.append(f"- **{c.name}.** Full-sample fit: {c.fitted}. {c.note}{why}".rstrip())
    lines += ["", "Range-only changes (realised market volatility and Wikipedia attention spikes) only ever widen a "
              "range and never move a central number, so Brier score and log loss cannot score them; they are not "
              "gated and are described in the Methodology.", END]
    return "\n".join(lines)


def write(block: str) -> None:
    text = DOC.read_text() if DOC.exists() else "# Backtest sanity check\n"
    if START in text and END in text:
        a, b = text.index(START), text.index(END) + len(END)
        text = text[:a] + block + text[b:]
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    DOC.write_text(text)


def main() -> None:
    comps, fitted = run_all()
    block = report(comps)
    write(block)
    print(block)
    print("\nfitted:", fitted)


if __name__ == "__main__":
    main()
