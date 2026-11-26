"""Build the Phase 1 calibration set once, offline, into engine/forecast/model/data/.

Three parts, each written as a small CSV next to its licence note (see model/data/README.md):

1. FiveThirtyEight poll averages (CC BY 4.0): national general-election averages 1968-2024 and national
   primary averages 1980-2024, sampled weekly. 538 closed in March 2025; 1968-2016 and the primaries come from
   its GitHub archive (fivethirtyeight/data), 2020 and 2024 general averages from Wayback Machine copies of its
   projects site.
2. Settled election markets on Polymarket (public, no key): closed, mutually exclusive election events with at
   least 3 outcomes and $2M+ volume (the 60 largest), priced at fixed horizons before they closed. Used to fit the long-shot
   exponent and to compare the spot price with a 24-hour time-weighted price.
3. Wikipedia pageviews (Wikimedia REST API, CC0) for the candidates in the 2016-2024 primary averages (pageview
   data starts July 2015) and for the candidates with a sourced name-recognition number in manual_inputs.yaml.

Polite: every request goes through the engine's fetch (>= 3 s per host, honest User-Agent, on-disk cache).
Run:  engine/.venv/bin/python scripts/build_calibration_data.py --raw <empty scratch dir> [--skip-markets]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "engine" / "forecast" / "model" / "data"

GH = "https://raw.githubusercontent.com/fivethirtyeight/data/master/"
RAW_FILES = {
    "pres_pollaverages_1968-2016.csv": GH + "polls/pres_pollaverages_1968-2016.csv",
    "pres_primary_avgs_1980-2016.csv": GH + "polls/pres_primary_avgs_1980-2016.csv",
    "presidential_primary_averages_2024.csv": GH + "polls/2024-averages/presidential_primary_averages_2024.csv",
    # 538's projects site is gone; these are the Wayback Machine's unmodified ("id_") copies.
    "presidential_general_averages_2024.csv": "https://web.archive.org/web/20241106063946id_/"
                                              "https://projects.fivethirtyeight.com/polls/data/presidential_general_averages.csv",
}

# Historical record (who won each nomination), used only to score the backtest. Races where the sitting
# president ran for renomination are left out: 2028 has no incumbent.
NOMINEES = {
    "1980R": "Ronald Reagan", "1984D": "Walter F. Mondale", "1988D": "Michael S. Dukakis", "1988R": "George Bush",
    "1992D": "Bill Clinton", "1996R": "Bob Dole", "2000D": "Al Gore", "2000R": "George W. Bush",
    "2004D": "John Kerry", "2008D": "Barack Obama", "2008R": "John McCain", "2012R": "Mitt Romney",
    "2016D": "Hillary Rodham Clinton", "2016R": "Donald Trump", "2020D": "Joseph R. Biden Jr.", "2024R": "Trump",
}
PAGEVIEW_RACES = ("2016D", "2016R", "2020D", "2024R")
MAX_EVENTS = 60          # the largest settled events by volume; keeps the one-time download to about an hour


def _d(s: str) -> date | None:
    s = (s or "").strip()
    if not s:
        return None
    if "/" in s:
        m, d_, y = s.split("/")
        return date(int(y), int(m), int(d_))
    return date.fromisoformat(s[:10])


def fetch_raw(raw: Path) -> None:
    from forecast.scrapers.base import fetch
    for name, url in RAW_FILES.items():
        p = raw / name
        if p.exists() and p.stat().st_size > 1000:
            continue
        r = fetch(url, source_id="calibration", timeout=180, cache_s=30 * 86400)
        if r.text.lstrip().startswith("<"):
            raise SystemExit(f"{name}: got HTML, not CSV")
        p.write_bytes(r.content)
        print("downloaded", name, len(r.content))


def build_general(raw: Path) -> None:
    """Weekly national D and R averages, counting back from Election Day."""
    hist = {int(r["year"]): r for r in csv.DictReader((OUT / "general_history.csv").open())}
    series: dict[int, dict[date, dict[str, tuple[str, float]]]] = defaultdict(lambda: defaultdict(dict))
    eday: dict[int, date] = {}

    def add(cycle: int, d: date, name: str, pct: float, party: str) -> None:
        series[cycle][d][party] = (name, pct)

    for r in csv.DictReader((raw / "pres_pollaverages_1968-2016.csv").open()):
        if r["state"] != "National" or not r["modeldate"]:
            continue
        cyc = int(r["cycle"])
        eday[cyc] = _d(r["election_date"])
        v = r["pct_estimate"] or r["pct_trend_adjusted"]
        if not v:
            continue
        party = _party_general(cyc, r["candidate_name"], hist)
        if party:
            add(cyc, _d(r["modeldate"]), r["candidate_name"], float(v), party)
    for r in csv.DictReader((raw / "presidential_general_averages_2024.csv").open()):
        if r["state"] != "National":
            continue
        cyc = int(r["cycle"])
        v = r["pct_estimate"] or r["pct_trend_adjusted"]
        if not v:
            continue
        party = _party_general(cyc, r["candidate"], hist)
        if party:
            d = _d(r["date"])
            prev = series[cyc][d].get(party)
            # 2024: Biden until he withdrew, Harris after (whoever 538 averaged for the Democrats that day).
            if prev is None or r["candidate"] == "Harris":
                add(cyc, d, r["candidate"], float(v), party)
    eday.update({2020: date(2020, 11, 3), 2024: date(2024, 11, 5)})
    rows = []
    for cyc in sorted(series):
        days = series[cyc]
        e = eday[cyc]
        for back in range(0, 400, 7):
            d = e - timedelta(days=back)
            have = [x for x in days if x <= d and (d - x).days <= 3 and "D" in days[x] and "R" in days[x]]
            if not have:
                continue
            x = max(have)
            h = hist[cyc]
            rows.append({"cycle": cyc, "date": x.isoformat(), "days_to_election": (e - x).days,
                         "dem": round(days[x]["D"][1], 2), "rep": round(days[x]["R"][1], 2),
                         "dem_candidate": days[x]["D"][0], "rep_candidate": days[x]["R"][0],
                         "actual_d_two_party": h["d_two_party_share"], "winner_party": h["winner_party"]})
    _write("538_general_national.csv", rows)


def _party_general(cyc: int, name: str, hist: dict) -> str | None:
    n = name.lower()
    if "convention bounce" in n:
        return None
    dem = {1968: "humphrey", 1972: "mcgovern", 1976: "carter", 1980: "carter", 1984: "mondale", 1988: "dukakis",
           1992: "clinton", 1996: "clinton", 2000: "gore", 2004: "kerry", 2008: "obama", 2012: "obama",
           2016: "clinton", 2020: "biden", 2024: ("biden", "harris")}
    rep = {1968: "nixon", 1972: "nixon", 1976: "ford", 1980: "reagan", 1984: "reagan", 1988: "bush", 1992: "bush",
           1996: "dole", 2000: "bush", 2004: "bush", 2008: "mccain", 2012: "romney", 2016: "trump", 2020: "trump",
           2024: "trump"}
    dk = dem[cyc] if isinstance(dem[cyc], tuple) else (dem[cyc],)
    if any(k in n for k in dk):
        return "D"
    if rep[cyc] in n:
        return "R"
    return None


def build_primary(raw: Path) -> dict[str, dict]:
    """Weekly national primary averages before each race's first contest (first state contest in the file)."""
    by: dict[str, dict[date, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    first: dict[str, date] = {}
    for r in csv.DictReader((raw / "pres_primary_avgs_1980-2016.csv").open()):
        race = r["race"]
        if race not in NOMINEES:
            continue
        if r["state"] != "National":
            cd = _d(r["contestdate"])
            if cd and (race not in first or cd < first[race]):
                first[race] = cd
            continue
        by[race][_d(r["modeldate"])][r["candidate_name"]] = float(r["pct_estimate"] or r["pct_trend_adjusted"])
    for r in csv.DictReader((raw / "presidential_primary_averages_2024.csv").open()):
        race = r["cycle"] + {"DEM": "D", "REP": "R"}.get(r["party"], "?")
        if race not in NOMINEES or r["state"] != "National":
            continue
        v = r["pct_estimate"] or r["pct_trend_adjusted"]
        if v:
            by[race][_d(r["date"])][r["candidate"]] = float(v)
    # 2020 and 2024 primary files carry no contest dates: Iowa caucuses.
    first.update({"2020D": date(2020, 2, 3), "2024R": date(2024, 1, 15)})
    rows, races = [], {}
    for race in sorted(by):
        days = by[race]
        fc = first[race]
        races[race] = {"race": race, "cycle": int(race[:4]), "party": race[4], "first_contest": fc.isoformat(),
                       "nominee": NOMINEES[race]}
        for back in range(0, 400, 7):
            d = fc - timedelta(days=back + 1)
            have = [x for x in days if x <= d and (d - x).days <= 3]
            if not have:
                continue
            x = max(have)
            for cand, pct in sorted(days[x].items()):
                rows.append({"race": race, "date": x.isoformat(), "days_to_first_contest": (fc - x).days,
                             "candidate": cand, "pct": round(pct, 2), "won": int(cand == NOMINEES[race])})
    winners = {(r["race"], r["candidate"]) for r in rows if r["won"]}
    missing = [r for r in NOMINEES if r in races and not any(w[0] == r for w in winners)]
    if missing:
        raise SystemExit(f"nominee name not found in averages: {missing}")
    _write("538_primary_national.csv", rows)
    _write("538_primary_races.csv", list(races.values()))
    return races


# ───────────────────────── pageviews ─────────────────────────

# English Wikipedia article titles for the candidates in the 2016-2024 primary averages (historical record, written
# out by hand so no lookup calls are needed). Alternatives cover articles that were renamed after the race: the
# pageviews API counts views under the exact title in use on each day, so every listed title is summed.
TITLES = {
    "Bernard Sanders": ["Bernie_Sanders"], "Hillary Rodham Clinton": ["Hillary_Clinton"], "Martin O'Malley": ["Martin_O'Malley"],
    "Benjamin S. Carson": ["Ben_Carson"], "Carly Fiorina": ["Carly_Fiorina"], "Chris Christie": ["Chris_Christie"],
    "Donald Trump": ["Donald_Trump"], "George Pataki": ["George_Pataki"], "James S. Gilmore III": ["Jim_Gilmore"],
    "Jeb Bush": ["Jeb_Bush"], "John Richard Kasich": ["John_Kasich"], "Lindsey Graham": ["Lindsey_Graham"],
    "Marco Rubio": ["Marco_Rubio"], "Mike Huckabee": ["Mike_Huckabee"], "Piyush Amrit Jindal": ["Bobby_Jindal"],
    "Rand Paul": ["Rand_Paul"], "Rick Santorum": ["Rick_Santorum"], "Ted Cruz": ["Ted_Cruz"],
    "Amy Klobuchar": ["Amy_Klobuchar"], "Andrew Yang": ["Andrew_Yang"], "Beto O'Rourke": ["Beto_O'Rourke"],
    "Bill de Blasio": ["Bill_de_Blasio"], "Cory A. Booker": ["Cory_Booker"], "Deval Patrick": ["Deval_Patrick"],
    "Elizabeth Warren": ["Elizabeth_Warren"], "Eric Swalwell": ["Eric_Swalwell"], "Jay Robert Inslee": ["Jay_Inslee"],
    "Joe Sestak": ["Joe_Sestak"], "John Hickenlooper": ["John_Hickenlooper"],
    "John K. Delaney": ["John_Delaney_(Maryland_politician)"], "Joseph R. Biden Jr.": ["Joe_Biden"],
    "Julián Castro": ["Julián_Castro"], "Kamala D. Harris": ["Kamala_Harris"], "Kirsten E. Gillibrand": ["Kirsten_Gillibrand"],
    "Marianne Williamson": ["Marianne_Williamson"], "Michael Bloomberg": ["Michael_Bloomberg"],
    "Michael F. Bennet": ["Michael_Bennet"], "Mike Gravel": ["Mike_Gravel"], "Pete Buttigieg": ["Pete_Buttigieg"],
    "Seth Moulton": ["Seth_Moulton"], "Steve Bullock": ["Steve_Bullock_(American_politician)", "Steve_Bullock_(Montana_politician)"],
    "Tim Ryan": ["Tim_Ryan_(Ohio_politician)", "Tim_Ryan_(politician)"], "Tom Steyer": ["Tom_Steyer"],
    "Tulsi Gabbard": ["Tulsi_Gabbard"],
    "Burgum": ["Doug_Burgum"], "Christie": ["Chris_Christie"], "DeSantis": ["Ron_DeSantis"], "Haley": ["Nikki_Haley"],
    "Hurd": ["Will_Hurd"], "Hutchinson": ["Asa_Hutchinson"], "Pence": ["Mike_Pence"], "Ramaswamy": ["Vivek_Ramaswamy"],
    "Scott": ["Tim_Scott"], "Suarez": ["Francis_Suarez"], "Trump": ["Donald_Trump"],
}


def daily_views(title: str, start: date, end: date) -> dict[str, int]:
    from urllib.parse import quote
    from forecast.scrapers.base import FetchError, get_json
    url = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
           f"{quote(title, safe='')}/daily/{start:%Y%m%d}00/{end:%Y%m%d}00")
    import time
    for attempt in range(4):
        try:
            js = get_json(url, source_id="calibration", cache_s=365 * 86400)
            break
        except FetchError as e:
            if e.status == 404:
                return {}
            if e.status != 429 or attempt == 3:
                raise
            time.sleep(120 * (attempt + 1))     # Wikimedia rate limit: back off for minutes, then continue

    return {it["timestamp"][:8]: int(it["views"]) for it in js.get("items", [])}


def build_pageviews(races: dict[str, dict]) -> None:
    prim = list(csv.DictReader((OUT / "538_primary_national.csv").open()))
    rows, titles = [], []
    for race in PAGEVIEW_RACES:
        fc = date.fromisoformat(races[race]["first_contest"])
        cands = sorted({r["candidate"] for r in prim if r["race"] == race})
        dates = sorted({r["date"] for r in prim if r["race"] == race})
        start = max(date(2015, 7, 1), date.fromisoformat(dates[0]) - timedelta(days=70))
        for c in cands:
            summed: dict[str, int] = defaultdict(int)
            used = []
            for t in TITLES.get(c, []):
                got = daily_views(t, start, fc)
                if got:
                    used.append(t)
                for day, v in got.items():
                    summed[day] += v
            titles.append({"race": race, "candidate": c, "wikipedia_title": "|".join(used)})
            for day, v in sorted(summed.items()):
                rows.append({"race": race, "candidate": c, "date": f"{day[:4]}-{day[4:6]}-{day[6:]}", "views": v})
    # Live candidates with a sourced in-party name-recognition number (Economist/YouGov in manual_inputs.yaml).
    import yaml
    man = yaml.safe_load((ROOT / "engine/forecast/config/manual_inputs.yaml").open())["entries"]
    cands = {c["id"]: c for c in yaml.safe_load((ROOT / "engine/forecast/config/candidates.yaml").open())}
    live = []
    for e in man:
        if e.get("input_type") != "in_party_fav" or e.get("no_opinion") is None or e["candidate_id"] not in cands:
            continue
        t = cands[e["candidate_id"]].get("wikipedia_title")
        end = date.fromisoformat(str(e["as_of_date"]))
        v = daily_views(t, end - timedelta(days=60), end) if t else {}
        vals = sorted(v.values())
        live.append({"candidate_id": e["candidate_id"], "wikipedia_title": t, "as_of_date": str(e["as_of_date"]),
                     "no_opinion": e["no_opinion"], "median_daily_views_60d": vals[len(vals) // 2] if vals else "",
                     "source_url": e.get("source_url", "")})
    _write("pageviews_history.csv", rows)
    _write("pageviews_titles.csv", titles)
    _write("pageviews_name_recognition.csv", live)


# ───────────────────────── settled markets ─────────────────────────

def build_markets() -> None:
    from forecast.scrapers.base import FetchError, get_json
    gamma, clob = "https://gamma-api.polymarket.com", "https://clob.polymarket.com"
    events = []
    for off in range(0, 500, 100):
        page = get_json(f"{gamma}/events", source_id="calibration", cache_s=30 * 86400, params={
            "tag_id": 144, "closed": "true", "order": "volume", "ascending": "false", "limit": 100, "offset": off})
        if not page:
            break
        events += page
        if float(page[-1].get("volume") or 0) < 2_000_000:
            break
    lo, hi = datetime(2023, 7, 1, tzinfo=timezone.utc), datetime(2026, 11, 25, tzinfo=timezone.utc)
    rows, kept = [], 0
    for ev in events:
        ms = ev.get("markets") or []
        vol = float(ev.get("volume") or 0)
        ct = _ts(ev.get("closedTime") or ev.get("endDate"))
        if not ev.get("negRisk") or len(ms) < 3 or vol < 2_000_000 or ct is None or not (lo <= ct <= hi):
            continue
        won = [m for m in ms if _yes(m) == 1.0]
        if len(won) != 1 or any(_yes(m) not in (0.0, 1.0) for m in ms):
            continue
        cycle = "2024" if ct < datetime(2025, 2, 1, tzinfo=timezone.utc) else "2026"
        ms = sorted(ms, key=lambda m: -float(m.get("volumeNum") or 0))
        pick = [m for m in ms if float(m.get("volumeNum") or 0) >= max(20_000, 0.005 * vol)][:10]
        if won[0] not in pick:
            pick.append(won[0])
        kept += 1
        if kept > MAX_EVENTS:
            break
        print(f"[{kept}] {ev['slug']} ({cycle}, {len(ms)} outcomes, {len(pick)} fetched)", flush=True)
        for m in pick:
            try:
                tok = json.loads(m["clobTokenIds"])[0]
            except (KeyError, ValueError, TypeError):
                continue
            mclose = _ts(m.get("closedTime")) or ct
            try:
                daily = get_json(f"{clob}/prices-history", source_id="calibration", cache_s=365 * 86400,
                                 params={"market": tok, "interval": "max", "fidelity": 1440}).get("history", [])
                a, b = ct - timedelta(days=16), ct - timedelta(days=6)
                hourly = get_json(f"{clob}/prices-history", source_id="calibration", cache_s=365 * 86400, params={
                    "market": tok, "startTs": int(a.timestamp()), "endTs": int(b.timestamp()), "fidelity": 60}).get("history", [])
            except FetchError as e:
                print("  skip", m.get("groupItemTitle"), e)
                continue
            for h in (7, 14, 30, 90):
                t = ct - timedelta(days=h)
                if t < _ts(ev.get("startDate") or ev.get("creationDate") or "2000-01-01"):
                    continue
                closed_before = mclose <= t
                pd_ = 0.0 if closed_before and _yes(m) == 0.0 else _at(daily, t)
                spot = twap = None
                if h in (7, 14):
                    spot = 0.0 if closed_before and _yes(m) == 0.0 else _at(hourly, t, max_gap_h=6)
                    twap = 0.0 if closed_before and _yes(m) == 0.0 else _twap(hourly, t)
                if pd_ is None and spot is None:
                    continue
                rows.append({"event": ev["slug"], "cycle": cycle, "event_close": ct.date().isoformat(),
                             "outcomes_in_event": len(ms), "outcome": (m.get("groupItemTitle") or "").strip(),
                             "won": int(_yes(m) == 1.0), "horizon_days": h,
                             "price_daily": "" if pd_ is None else round(pd_, 4),
                             "spot_hourly": "" if spot is None else round(spot, 4),
                             "twap24_hourly": "" if twap is None else round(twap, 4),
                             "market_volume": round(float(m.get("volumeNum") or 0))})
    _write("settled_markets_polymarket.csv", rows)


def _ts(s) -> datetime | None:
    if not s:
        return None
    s = str(s).replace("Z", "+00:00").replace(" ", "T")
    if len(s) == 10:
        s += "T00:00:00+00:00"
    if s.endswith("+00"):
        s += ":00"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _yes(m: dict):
    try:
        return float(json.loads(m.get("outcomePrices") or "[]")[0])
    except (ValueError, IndexError, TypeError):
        return None


def _at(hist: list[dict], t: datetime, max_gap_h: float = 72) -> float | None:
    ts = t.timestamp()
    best = None
    for p in hist:
        if p["t"] <= ts and (best is None or p["t"] > best["t"]):
            best = p
    if best is None or ts - best["t"] > max_gap_h * 3600:
        return None
    return float(best["p"])


def _twap(hist: list[dict], t: datetime) -> float | None:
    ts = t.timestamp()
    win = [float(p["p"]) for p in hist if ts - 86400 < p["t"] <= ts]
    return sum(win) / len(win) if len(win) >= 6 else None


def _write(name: str, rows: list[dict]) -> None:
    p = OUT / name
    with p.open("w", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"wrote {p.relative_to(ROOT)} ({len(rows)} rows)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, help="scratch folder for the raw 538 downloads (not committed)")
    ap.add_argument("--skip-markets", action="store_true")
    ap.add_argument("--only", choices=["538", "pageviews", "markets"])
    a = ap.parse_args()
    raw = Path(a.raw)
    raw.mkdir(parents=True, exist_ok=True)
    # Cache and settings in a throwaway home, so the app's own cache is untouched.
    os.environ.setdefault("FORESIGHT_HOME", str(raw / "home"))
    sys.path.insert(0, str(ROOT / "engine"))
    if a.only in (None, "538", "pageviews"):
        fetch_raw(raw)
        build_general(raw)
        races = build_primary(raw)
        if a.only in (None, "pageviews"):
            build_pageviews(races)
    if a.only == "markets" or (a.only is None and not a.skip_markets):
        build_markets()


if __name__ == "__main__":
    main()
