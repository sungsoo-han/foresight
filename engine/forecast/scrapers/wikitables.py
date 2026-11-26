"""Helpers shared by the Wikipedia poll-table parsers: cell cleaning, dates, sample sizes, headings."""
from __future__ import annotations

import io
import re
import warnings
from datetime import date, datetime
from typing import Optional

import pandas as pd
from bs4 import BeautifulSoup, Tag

MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9

STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
    "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI",
    "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS",
    "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ",
    "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY", "Puerto Rico": "PR",
}

NON_CANDIDATE_COLS = re.compile(
    r"^(poll source|pollster|date|dates|date\(s\) administered|sample size|sample|margin of error|moe|other|others|"
    r"undecided|unsure|lead|margin|net|none|someone else|wouldn.?t vote|would not vote|refused|don.?t know|no opinion|"
    r"unnamed.*|approve|disapprove|unsure/ ?other|neither|other/undecided|undecided/other)$", re.I)

FOOTNOTE = re.compile(r"\[[^\]]*\]")


def clean_text(s: object) -> str:
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    s = str(s).replace("\xa0", " ").replace(" ", " ")
    s = FOOTNOTE.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_share(v: object) -> Optional[float]:
    """'12.1%' → 12.1; '<1%' → 0.5; '–', '—', '-', '' → None (not asked, never 0)."""
    s = clean_text(v)
    if not s or s in {"–", "—", "-", "‒", "N/A", "n/a", "—%"}:
        return None
    if s.startswith("<"):
        return 0.5
    m = re.match(r"^(\d+(?:\.\d+)?)\s*%?$", s)
    if not m:
        return None
    return float(m.group(1))


def parse_sample(v: object) -> tuple[Optional[int], Optional[str]]:
    """'1,024 (LV)' → (1024, 'LV'); '3,000 (RV)[m]' → (3000, 'RV'); '726 (A)' → (726, 'A')."""
    s = clean_text(v)
    pop = None
    m = re.search(r"\((LV|RV|A|V)\)", s) or re.search(r"\b(LV|RV|A|V)\b", s)
    if m:
        pop = "A" if m.group(1) == "A" else ("RV" if m.group(1) in ("RV", "V") else "LV")
    n = re.match(r"^~?\s*(\d[\d,]*)", s)
    return (int(n.group(1).replace(",", "")) if n else None), pop


def _mk(y: int, mo: int, d: int) -> Optional[date]:
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def parse_date_range(v: object, default_year: Optional[int] = None) -> tuple[Optional[str], Optional[str]]:
    """default_year fills in tables that omit the year (approval tables sit under a "November 2026" heading).
    Handles 'November 14–16, 2026', 'October 30 – November 5, 2026', 'Nov 4-5, 2026', 'May 21, 2026',
    'Dec 28, 2025 – Jan 3, 2026'. Returns ISO (start, end)."""
    s = clean_text(v)
    if not s:
        return None, None
    s = re.sub(r"[‒–—−]", "-", s).replace(" - ", "-").replace("- ", "-").replace(" -", "-")
    s = s.replace(".", "")
    parts = s.split("-")
    tok = re.compile(r"([A-Za-z]+)?\s*(\d{1,2})?(?:,?\s*(\d{4}))?")

    def parse(p: str):
        p = p.strip()
        m = tok.fullmatch(p)
        if not m:
            return None
        mon = MONTHS.get((m.group(1) or "").lower()[:4].rstrip()) or MONTHS.get((m.group(1) or "").lower()[:3])
        day = int(m.group(2)) if m.group(2) else None
        yr = int(m.group(3)) if m.group(3) else None
        return mon, day, yr

    if default_year and not re.search(r"\d{4}", s):
        s = f"{s}, {default_year}"
        parts = s.split("-")
    if len(parts) == 1:
        e = parse(parts[0])
        if not e or not e[0] or not e[2]:
            return _fallback_dates(s)
        d = _mk(e[2], e[0], e[1] or 1)
        return (d.isoformat() if d else None), (d.isoformat() if d else None)
    a, b = parse(parts[0]), parse(parts[-1])
    if not a or not b:
        return _fallback_dates(s)
    em, ed, ey = b
    sm, sd, sy = a
    if em is None:            # 'November 14-16, 2026'
        em = sm
    if ey is None:
        return None, None
    if sm is None:
        sm = em
    if sy is None:
        sy = ey if (sm or 0) <= (em or 0) else ey - 1
    end = _mk(ey, em, ed or 1)
    start = _mk(sy, sm, sd or 1)
    return (start.isoformat() if start else None), (end.isoformat() if end else None)


def _fallback_dates(s: str) -> tuple[Optional[str], Optional[str]]:
    """Odd cells like 'September 3, 8–10, 2026': first month/day is the start, last day/month/year the end."""
    months = [MONTHS[m.lower()[:3]] for m in re.findall(r"[A-Za-z]+", s) if m.lower()[:3] in MONTHS]
    years = [int(y) for y in re.findall(r"\b(\d{4})\b", s)]
    days = [int(d) for d in re.findall(r"\b(\d{1,2})\b", s)]
    if not months or not years or not days:
        return None, None
    start = _mk(years[0] if len(years) > 1 else years[-1], months[0], days[0])
    end = _mk(years[-1], months[-1], days[-1])
    if start and end and start > end:
        start = _mk(start.year - 1, start.month, start.day)
    return (start.isoformat() if start else None), (end.isoformat() if end else None)


def flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        cols = []
        for tup in df.columns:
            vals = [clean_text(x) for x in tup if clean_text(x) and not clean_text(x).lower().startswith("unnamed")]
            cols.append(vals[0] if vals else f"Unnamed {len(cols)}")
        df = df.copy()
        df.columns = cols
    else:
        df = df.copy()
        df.columns = [clean_text(c) or f"Unnamed {i}" for i, c in enumerate(df.columns)]
    return df


def find_col(cols: list[str], *patterns: str) -> Optional[str]:
    for c in cols:
        lc = c.lower()
        if any(re.search(p, lc) for p in patterns):
            return c
    return None


def heading_path(table: Tag) -> list[str]:
    out = []
    sec = table.find_parent("section")
    while sec is not None:
        h = sec.find(["h2", "h3", "h4", "h5", "h6"])
        if h is not None:
            out.append(clean_text(h.get_text(" ", strip=True)))
        sec = sec.find_parent("section")
    return list(reversed(out))


def state_from_heading(h: str) -> Optional[str]:
    name = re.sub(r"\b(primary|caucus|caucuses|primaries|republican|democratic)\b", "", h, flags=re.I).strip(" -–")
    return STATES.get(name)


def iter_poll_tables(html: str, required=("poll source", "date")):
    """Yield (table_index, heading_path, DataFrame) for every table whose header has a pollster and date column."""
    soup = BeautifulSoup(html, "lxml")
    for i, t in enumerate(soup.find_all("table")):
        head = clean_text(" ".join(th.get_text(" ") for th in t.find_all("th")[:12])).lower()
        if not all(r in head for r in required) and not ("pollster" in head and "date" in head):
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                dfs = pd.read_html(io.StringIO(str(t)), flavor="lxml")
            except ValueError:
                continue
        if not dfs:
            continue
        yield i, heading_path(t), flatten_columns(dfs[0])


def revision_from_html(html: str) -> Optional[int]:
    """Parsoid HTML carries the revision id in <html about=".../revision/123">."""
    m = re.search(r'/revision/(\d+)', html[:5000])
    return int(m.group(1)) if m else None


def today() -> date:
    return datetime.utcnow().date()
