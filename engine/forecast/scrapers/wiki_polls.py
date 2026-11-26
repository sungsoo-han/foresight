"""S3 + S4. Wikipedia poll tables: national and early-state primary polls, head-to-head general polls,
and presidential approval polls. Uses the REST HTML endpoint plus a batched revision check so unchanged
pages are not re-parsed."""
from __future__ import annotations

import re
from typing import Iterable, Optional

from ..config_loader import sources_cfg
from ..db import store
from .base import fetch, get_json
from .records import ApprovalRecord, PollRecord, ScrapeResult
from .wikitables import (NON_CANDIDATE_COLS, clean_text, find_col, iter_poll_tables, parse_date_range,
                         parse_sample, parse_share, revision_from_html, state_from_heading)

API = "https://en.wikipedia.org/w/api.php"


def page_url(title: str) -> str:
    return f"https://en.wikipedia.org/wiki/{title}"


def latest_revisions(titles: Iterable[str], source_id: str) -> dict[str, int]:
    titles = list(titles)
    data = get_json(API, source_id=source_id, params={
        "action": "query", "prop": "revisions", "rvprop": "ids", "format": "json", "formatversion": "2",
        "titles": "|".join(t.replace("_", " ") for t in titles), "redirects": "1"})
    q = data.get("query", {})
    hop = {n["from"]: n["to"] for n in q.get("normalized", [])}
    hop.update({r["from"]: r["to"] for r in q.get("redirects", [])})
    revs = {p["title"]: int(p["revisions"][0]["revid"]) for p in q.get("pages", [])
            if not p.get("missing") and p.get("revisions")}
    out = {}
    for t in titles:                      # follow normalisation and redirects for every requested title
        cur, seen = t.replace("_", " "), set()
        while cur in hop and cur not in seen:
            seen.add(cur)
            cur = hop[cur]
        if cur in revs:
            out[t] = revs[cur]
    return out


def fetch_html(title: str, source_id: str) -> tuple[str, Optional[int], int]:
    r = fetch(f"{sources_cfg()['wiki_polls']['base']}{title}", source_id=source_id, cache_s=300)
    html = r.text
    return html, revision_from_html(html), len(r.content)


def _is_banner_row(cells: list[str]) -> bool:
    vals = {c for c in cells if c}
    return len(vals) <= 2   # e.g. "2026 United States elections held." repeated across every column


def parse_poll_page(html: str, title: str, race: str, scope: str, revision: Optional[int] = None) -> list[PollRecord]:
    out: list[PollRecord] = []
    for ti, path, df in iter_poll_tables(html):
        cols = list(df.columns)
        c_src = find_col(cols, r"^poll source$", r"^pollster$")
        c_date = find_col(cols, r"^date")
        c_n = find_col(cols, r"^sample")
        if not c_src or not c_date:
            continue
        cand_cols = [c for c in cols if c not in (c_src, c_date, c_n) and not NON_CANDIDATE_COLS.match(c)]
        if scope == "national" and race != "general":
            geo = "US"
        elif race == "general":
            geo = "US"
            if any("statewide" in h.lower() for h in path):
                geo = next((g for g in (state_from_heading(h) for h in reversed(path)) if g), None)
                if geo is None:
                    continue
        else:
            geo = None
            for h in reversed(path):
                geo = state_from_heading(h)
                if geo:
                    break
            if geo is None:
                continue
        section = " / ".join(path)
        for ri, row in df.iterrows():
            cells = [clean_text(row[c]) for c in cols]
            if _is_banner_row(cells):
                continue
            pollster = clean_text(row[c_src])
            start, end = parse_date_range(row[c_date])
            n, pop = parse_sample(row[c_n]) if c_n else (None, None)
            shares = {clean_text(c): parse_share(row[c]) for c in cand_cols}
            out.append(PollRecord(
                pollster=pollster, start_date=start, end_date=end, sample_size=n, population=pop,
                geography=geo, race=race, shares=shares, source_url=page_url(title), wiki_revision=revision,
                table_index=ti, row_index=int(ri), section=section,
                matchup=section.split(" / ")[-1] if race == "general" else None,
            ))
    return out


def parse_approval_page(html: str, title: str, revision: Optional[int] = None) -> list[ApprovalRecord]:
    out: list[ApprovalRecord] = []
    for _ti, path, df in iter_poll_tables(html):
        # Only national job-approval polls: the page also has statewide, cabinet-official, transition and
        # demographic-subgroup tables with the same columns (QC Phase 2 #1).
        low = [h.lower() for h in path]
        if not any("nationwide job approval" in h for h in low) or any("transition" in h or "subgroup" in h
                                                                     or "demographic" in h for h in low):
            continue
        # Approval tables omit the year in the date cell; it's in the heading ("November 2026").
        year = next((int(m.group(0)) for h in reversed(path) for m in [re.search(r"\b(20\d\d)\b", h)] if m), None)
        cols = list(df.columns)
        c_src = find_col(cols, r"^poll source$", r"^pollster$")
        c_date = find_col(cols, r"^date")
        c_ap = find_col(cols, r"^approve$")
        c_dis = find_col(cols, r"^disapprove$")
        c_n = find_col(cols, r"^sample")
        if not (c_src and c_date and c_ap and c_dis):
            continue
        for _, row in df.iterrows():
            cells = [clean_text(row[c]) for c in cols]
            if _is_banner_row(cells):
                continue
            start, end = parse_date_range(row[c_date], default_year=year)
            n, pop = parse_sample(row[c_n]) if c_n else (None, None)
            out.append(ApprovalRecord(pollster=clean_text(row[c_src]), start_date=start, end_date=end, sample_size=n,
                                      population=pop, approve=parse_share(row[c_ap]), disapprove=parse_share(row[c_dis]),
                                      source_url=page_url(title), wiki_revision=revision))
    return out


def _scrape_pages(source_id: str, pages: list[dict], force: bool, parse) -> ScrapeResult:
    res = ScrapeResult(source_id)
    state = store.get_state(source_id)
    known: dict = state.get("meta", {}).get("revisions", {})
    counts: dict = state.get("meta", {}).get("counts", {})
    try:
        latest = latest_revisions([p["title"] for p in pages], source_id)
    except Exception as e:  # revision check is an optimisation; fall back to fetching
        latest, res.warnings = {}, [f"revision check failed: {e}"]
    changed = [p for p in pages if force or not latest.get(p["title"]) or latest.get(p["title"]) != known.get(p["title"])]
    res.meta = {"revisions": dict(known), "counts": dict(counts), "pages": {}}
    if not changed:
        res.unchanged = True
        return res
    for p in changed:
        html, rev, nbytes = fetch_html(p["title"], source_id)
        res.bytes += nbytes
        rev = rev or latest.get(p["title"])
        recs = parse(html, p, rev)
        res.records.extend(recs)
        res.raw.append(html)
        res.meta["pages"][p["title"]] = {"records": len(recs), "revision": rev, "previous": counts.get(p["title"])}
        res.meta["revisions"][p["title"]] = rev
        res.meta["counts"][p["title"]] = len(recs)
    return res


def scrape(force: bool = False) -> ScrapeResult:
    pages = sources_cfg()["wiki_polls"]["pages"]
    return _scrape_pages("wiki_polls", pages, force,
                         lambda html, p, rev: parse_poll_page(html, p["title"], p["race"], p["scope"], rev))


def scrape_approval(force: bool = False) -> ScrapeResult:
    title = sources_cfg()["approval"]["title"]
    return _scrape_pages("approval", [{"title": title}], force,
                         lambda html, p, rev: parse_approval_page(html, p["title"], rev))


def h2h_parties(col: str) -> Optional[str]:
    m = re.search(r"\(([RDI])\)", col)
    return m.group(1) if m else None
