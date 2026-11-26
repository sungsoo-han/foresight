"""Poll averages (spec 5.4) and pollster lookup."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from ..candidates import normalize_name
from ..config_loader import load_pollsters

POP_FACTOR = {"LV": 1.0, "RV": 0.9, "A": 0.8}


@dataclass
class Avg:
    value: float
    n_polls: int
    n_eff: float              # effective number of polls (Σw)²/Σw²
    n_eff_sample: float       # effective sample size behind the average (for range noise)
    latest: str


class Pollsters:
    def __init__(self) -> None:
        self.by_name: dict[str, tuple[float, float]] = {}
        for r in load_pollsters():
            gw, lean = float(r["grade_weight"]), float(r["house_lean"])
            self.by_name[normalize_name(r["pollster"])] = (gw, lean)
            for a in filter(None, (r.get("aliases") or "").split("|")):
                self.by_name.setdefault(normalize_name(a), (gw, lean))

    def lookup(self, name: str) -> tuple[float, float]:
        """(grade_weight, house_lean in D-minus-R points). Joint names ("Economist/YouGov") fall back to the
        average of the parts we know. Unknown pollsters: 0.5 and 0."""
        key = normalize_name(name)
        if key in self.by_name:
            return self.by_name[key]
        parts = [normalize_name(p) for p in name.replace("&", "/").split("/")]
        hits = [self.by_name[p] for p in parts if p in self.by_name]
        if not hits:
            # Wikipedia often prefixes the sponsor ("The Economist"); try without a leading "the".
            hits = [self.by_name[p.removeprefix("the ")] for p in parts if p.removeprefix("the ") in self.by_name]
        if hits:
            return sum(h[0] for h in hits) / len(hits), sum(h[1] for h in hits) / len(hits)
        return 0.5, 0.0


def weighted_average(polls: list[dict], value_key: str, on: date, half_life: float, pollsters: Pollsters,
                     lean_sign: float = 0.0, min_recent: int = 2, recent_days: int = 60, max_age_days: int = 120,
                     default_n: int = 600) -> Optional[Avg]:
    """polls: dicts with pollster, end_date, sample_size, population and value_key.
    lean_sign: 0 for primaries; +1 to subtract a pollster's D lean from a D-margin; -1 for R-centred values."""
    rows = [p for p in polls if p.get(value_key) is not None and p.get("end_date")]
    rows = [p for p in rows if (on - date.fromisoformat(p["end_date"])).days <= max_age_days
            and date.fromisoformat(p["end_date"]) <= on + timedelta(days=3)]
    recent = [p for p in rows if (on - date.fromisoformat(p["end_date"])).days <= recent_days]
    if len(recent) < min_recent:
        return None
    # "No flooding": divide by the number of polls by the same pollster in the last 30 days.
    flood: dict[str, int] = {}
    for p in rows:
        if (on - date.fromisoformat(p["end_date"])).days <= 30:
            k = normalize_name(p["pollster"])
            flood[k] = flood.get(k, 0) + 1
    sw = swx = sw2 = swn = 0.0
    for p in rows:
        gw, lean = pollsters.lookup(p["pollster"])
        n = p.get("sample_size") or default_n
        age = max(0, (on - date.fromisoformat(p["end_date"])).days)
        w = (gw * math.sqrt(min(n, 3000) / 600) * 0.5 ** (age / half_life)
             * POP_FACTOR.get(p.get("population") or "", 0.9) / max(1, flood.get(normalize_name(p["pollster"]), 1)))
        x = p[value_key] - lean_sign * lean
        sw += w
        swx += w * x
        sw2 += w * w
        swn += w * n
    if sw <= 0:
        return None
    n_eff = sw * sw / sw2
    return Avg(value=swx / sw, n_polls=len(rows), n_eff=n_eff, n_eff_sample=n_eff * swn / sw,
               latest=max(p["end_date"] for p in rows))
