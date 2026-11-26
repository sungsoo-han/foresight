"""Seed engine/forecast/config/pollsters.csv from FiveThirtyEight's archived pollster ratings.

538 closed in March 2025; its GitHub data archive is still public (fivethirtyeight/data, pollster-ratings).
- grade_weight: numeric_grade (0.5–3.0) mapped linearly to 0.4–1.0; inactive/ungraded pollsters get 0.5.
- house_lean: directional bias in D-minus-R margin points, computed from raw_polls.csv as
  mean(margin_poll - margin_actual) over two-party D-vs-R races since 2016, mean-reverted toward 0
  with weight n / (n + 20). Positive = leans Democratic ("D+"), negative = leans Republican.
  (combined.csv's bias_ppm is a skill score, not a direction, so it is not used for the lean.)
Run: engine/.venv/bin/python scripts/seed_pollsters.py
"""
import csv, io, re, sys
from pathlib import Path
import requests
import pandas as pd

BASE = "https://raw.githubusercontent.com/fivethirtyeight/data/master/pollster-ratings/"
UA = {"User-Agent": "ForeSight/1.0 (personal research app)"}
OUT = Path(__file__).resolve().parents[1] / "engine/forecast/config/pollsters.csv"


def main() -> None:
    comb = pd.read_csv(io.StringIO(requests.get(BASE + "pollster-ratings-combined.csv", headers=UA, timeout=30).text))
    raw = pd.read_csv(io.StringIO(requests.get(BASE + "raw_polls.csv", headers=UA, timeout=60).text), low_memory=False)
    raw = raw[(raw["cycle"] >= 2016) & (raw["cand1_party"] == "DEM") & (raw["cand2_party"] == "REP")]
    raw = raw.assign(err=raw["margin_poll"] - raw["margin_actual"])
    g = raw.groupby("pollster_rating_id")["err"].agg(["mean", "count"])
    rows = []
    for _, r in comb.iterrows():
        grade = r.get("numeric_grade")
        gw = 0.5 if pd.isna(grade) else round(0.4 + 0.6 * (float(grade) - 0.5) / 2.5, 3)
        lean = 0.0
        if r["pollster_rating_id"] in g.index:
            m, n = g.loc[r["pollster_rating_id"]]
            lean = round(float(m) * n / (n + 20), 2)
        name = str(r["pollster"])
        # No automatic aliases: splitting joint names ("UMass/YouGov") on "/" made partners claim
        # standalone pollsters (QC finding 6). Joint names are matched at lookup time instead.
        rows.append({"pollster": name, "aliases": "", "grade_weight": gw,
                     "house_lean": lean, "notes": f"538 id {r['pollster_rating_id']}; grade {grade}"})
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["pollster", "aliases", "grade_weight", "house_lean", "notes"])
        w.writeheader(); w.writerows(rows)
    print(f"wrote {len(rows)} pollsters to {OUT}")


if __name__ == "__main__":
    sys.exit(main())
