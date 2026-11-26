"""Wikipedia pageviews (Workstream B3): daily views of each tracked candidate's English Wikipedia article, from the
Wikipedia action API (prop=pageviews, public, no key, CC0 data): up to 50 candidates per request, last 60 days.
The long history used for backtesting comes from the per-article REST API once, offline (scripts/build_calibration_data.py).

Used two ways: a pageview-based name-recognition estimate where no survey number exists (only if it passes the
backtest gate, see docs/BACKTEST.md), and attention spikes, which widen that candidate's forecast range."""
from __future__ import annotations

from datetime import date, timedelta

from ..candidates import Candidate
from .base import get_mediawiki
from .records import PageviewRecord, ScrapeResult

SOURCE_ID = "pageviews"
BASE = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user"
DAYS = 90


def parse(payload: dict, cid: str, title: str) -> list[PageviewRecord]:
    out = []
    for it in payload.get("items") or []:
        ts = str(it.get("timestamp", ""))[:8]
        if len(ts) == 8 and it.get("views") is not None:
            out.append(PageviewRecord(candidate_id=cid, date=f"{ts[:4]}-{ts[4:6]}-{ts[6:]}", views=int(it["views"]), title=title))
    return out


WP = "https://en.wikipedia.org/w/api.php"
BATCH_DAYS = 60   # the most prop=pageviews returns


def scrape(cands: list[Candidate], today: date | None = None) -> ScrapeResult:
    """One batched request per 50 candidates (instead of one per candidate)."""
    res = ScrapeResult(SOURCE_ID)
    missing = [c.short or c.name for c in cands if not c.wikipedia_title]
    want = [(c, c.wikipedia_title.replace("_", " ")) for c in cands if c.wikipedia_title]
    for i in range(0, len(want), 50):
        chunk = want[i:i + 50]
        d = get_mediawiki(WP, source_id=SOURCE_ID, cache_s=6 * 3600, params={
            "action": "query", "prop": "pageviews", "pvipdays": BATCH_DAYS, "redirects": "1", "format": "json",
            "formatversion": "2", "titles": "|".join(t for _, t in chunk)})
        q = d.get("query") or {}
        alias = {x["from"]: x["to"] for x in (q.get("normalized") or []) + (q.get("redirects") or [])}
        pages = {p.get("title"): p for p in q.get("pages") or []}
        for c, t in chunk:
            final = t
            for _ in range(3):
                final = alias.get(final, final)
            views = (pages.get(final) or {}).get("pageviews") or {}
            recs = [PageviewRecord(candidate_id=c.id, date=day, views=int(v), title=t.replace(" ", "_"))
                    for day, v in sorted(views.items()) if v is not None]
            if recs:
                res.records.extend(recs)
            else:
                missing.append(c.short or c.name)
    if missing:
        res.warnings.append(f"No pageviews for {len(missing)} candidate(s): " + ", ".join(missing[:5]))
    res.meta["candidates"] = len({r.candidate_id for r in res.records})
    return res
