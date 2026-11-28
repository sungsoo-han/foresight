"""Automatic U.S. presidential election cycle rollover (2028 -> 2032 -> 2036 ...).

Lifecycle per cycle year Y (where Y % 4 == 0):
- Campaign:      through Election Day (Tuesday after the first Monday in November of year Y)
- Post-election: day after Election Day through January 19 of year Y+1 (shows the chosen winner)
- Rollover:      on Inauguration Day (January 20 of year Y+1), automatically advances to cycle Y+4.
"""
from __future__ import annotations

import copy
import os
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, Optional


@dataclass(frozen=True)
class CycleInfo:
    year: int
    phase: Literal["campaign", "post_election"]
    election_day: date
    inauguration_day: date
    next_year: int


def election_day(year: int) -> date:
    """U.S. federal Election Day (3 U.S.C. § 1): Tuesday next after the first Monday in November."""
    nov1 = date(year, 11, 1)
    first_monday = 1 + (7 - nov1.weekday()) % 7
    return date(year, 11, first_monday + 1)


def inauguration_day(year: int) -> date:
    """20th Amendment: January 20 of the year following a presidential election."""
    return date(year + 1, 1, 20)


def active_cycle(
    on: Optional[date] = None,
    *,
    base_year: int = 2028,
    auto_rollover: bool = True,
) -> CycleInfo:
    """Resolve the active presidential cycle and phase for `on` (defaults to today or FORECAST_TODAY)."""
    env_today = os.environ.get("FORECAST_TODAY", "").strip()
    today = on or (date.fromisoformat(env_today) if env_today else date.today())

    env_year = os.environ.get("FORECAST_CYCLE_YEAR", "").strip()
    if env_year.isdigit():
        y = int(env_year)
        ed, inaug = election_day(y), inauguration_day(y)
        phase: Literal["campaign", "post_election"] = "post_election" if ed < today < inaug else "campaign"
        return CycleInfo(year=y, phase=phase, election_day=ed, inauguration_day=inaug, next_year=y + 4)

    if not auto_rollover:
        ed, inaug = election_day(base_year), inauguration_day(base_year)
        phase = "post_election" if ed < today < inaug else "campaign"
        return CycleInfo(year=base_year, phase=phase, election_day=ed, inauguration_day=inaug, next_year=base_year + 4)

    # Presidential years are divisible by 4. Stay on year Y through Jan 19 of Y+1 (post-election window),
    # then roll over to Y+4 on Inauguration Day (Jan 20 of Y+1).
    if today.year % 4 == 1 and today < date(today.year, 1, 20):
        y = today.year - 1
    else:
        prev = (today.year // 4) * 4
        y = prev if today.year == prev else prev + 4

    # Never roll backwards earlier than the configured base cycle.
    if y < base_year:
        y = base_year

    ed, inaug = election_day(y), inauguration_day(y)
    phase = "post_election" if ed < today < inaug else "campaign"
    return CycleInfo(year=y, phase=phase, election_day=ed, inauguration_day=inaug, next_year=y + 4)


def shift_date(val: Any, delta_years: int) -> Any:
    """Shift a date or ISO date string by `delta_years`, clamping Feb 29 to Feb 28 in non-leap years."""
    if delta_years == 0:
        return val
    is_date = isinstance(val, date)
    if is_date:
        d = val
    elif isinstance(val, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
        d = date.fromisoformat(val)
    else:
        return val
    try:
        shifted = d.replace(year=d.year + delta_years)
    except ValueError:
        shifted = d.replace(year=d.year + delta_years, day=28)
    return shifted if is_date else shifted.isoformat()


def _replace_year_str(s: str, base_year: int, target_year: int) -> str:
    b4, t4 = str(base_year), str(target_year)
    b2, t2 = f"{base_year % 100:02d}", f"{target_year % 100:02d}"
    s = s.replace(b4, t4)
    # Two-digit suffix in Kalshi tickers (e.g. KXPRESPERSON-28 -> KXPRESPERSON-32)
    s = re.sub(rf"(?<=-){re.escape(b2)}(?=$|[^0-9])", t2, s)
    return s


def adapt_sources(cfg: dict, base_year: int, target_year: int) -> dict:
    """Rewrite cycle-scoped tickers, slugs, and Wikipedia titles when rolled over to `target_year`."""
    if target_year == base_year:
        return cfg
    out = copy.deepcopy(cfg)
    for venue in ("kalshi", "polymarket"):
        ev = (out.get(venue) or {}).get("events")
        if isinstance(ev, dict):
            for k, v in list(ev.items()):
                if isinstance(v, str):
                    ev[k] = _replace_year_str(v, base_year, target_year)
    for page in (out.get("wiki_polls") or {}).get("pages") or []:
        if isinstance(page, dict) and isinstance(page.get("title"), str):
            page["title"] = _replace_year_str(page["title"], base_year, target_year)
    status_pages = (out.get("status") or {}).get("pages")
    if isinstance(status_pages, dict):
        for k, v in list(status_pages.items()):
            if isinstance(v, str):
                status_pages[k] = _replace_year_str(v, base_year, target_year)
    rcp = out.get("realclearpolling")
    if isinstance(rcp, dict) and isinstance(rcp.get("compare_url"), str):
        rcp["compare_url"] = _replace_year_str(rcp["compare_url"], base_year, target_year)
    return out


def adapt_weights(cfg: dict, base_year: int, target_year: int) -> dict:
    """Shift weight ramp dates and Election Day when rolled over to `target_year`."""
    if target_year == base_year:
        return cfg
    delta = target_year - base_year
    out = copy.deepcopy(cfg)
    if "name_recognition_fade_date" in out:
        out["name_recognition_fade_date"] = shift_date(out["name_recognition_fade_date"], delta)
    for section in ("nomination", "general"):
        for a in (out.get(section) or {}).get("anchors") or []:
            if "date" in a:
                a["date"] = shift_date(a["date"], delta)
    if isinstance(out.get("someone_else"), dict) and "shrink_start" in out["someone_else"]:
        out["someone_else"]["shrink_start"] = shift_date(out["someone_else"]["shrink_start"], delta)
    if isinstance(out.get("electability"), dict) and isinstance(out["electability"].get("shrink_anchors"), dict):
        out["electability"]["shrink_anchors"] = {
            shift_date(k, delta): v for k, v in out["electability"]["shrink_anchors"].items()
        }
    if isinstance(out.get("simulation"), dict):
        sim = out["simulation"]
        if "sigma_start_date" in sim:
            sim["sigma_start_date"] = shift_date(sim["sigma_start_date"], delta)
        sim["election_day"] = election_day(target_year)
    if isinstance(out.get("poll_half_life_days"), dict) and "switch_date" in out["poll_half_life_days"]:
        out["poll_half_life_days"]["switch_date"] = shift_date(out["poll_half_life_days"]["switch_date"], delta)
    return out


def detect_winner(board: list[Any]) -> Optional[str]:
    """During the post-election transition window, identify the winning candidate from settled markets or board #1."""
    if not board:
        return None

    def _get(row: Any, key: str) -> Any:
        return row.get(key) if isinstance(row, dict) else getattr(row, key, None)

    # Settled prediction markets (>= 90%) are the cleanest signal right after Election Day.
    best_mkt: tuple[float, str] = (0.0, "")
    for r in board:
        prices = [p for p in (_get(r, "market_avg"), _get(r, "kalshi"), _get(r, "polymarket")) if isinstance(p, (int, float))]
        if prices:
            hi = max(prices)
            if hi > best_mkt[0]:
                best_mkt = (hi, str(_get(r, "name") or ""))
    if best_mkt[0] >= 0.90 and best_mkt[1]:
        return best_mkt[1]
    # Otherwise fall back to the board leader if clearly ahead (>= 50% median).
    top = board[0]
    p_pres = _get(top, "p_pres")
    med = p_pres.get("median") if isinstance(p_pres, dict) else getattr(p_pres, "median", 0)
    if isinstance(med, (int, float)) and med >= 0.50:
        return str(_get(top, "name") or "") or None
    return str(_get(top, "name") or "") or None
