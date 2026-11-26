"""Wikipedia pageviews (Workstream B3): daily views of each tracked candidate's English Wikipedia article, from the
Wikimedia REST API (public, no key, CC0 data). One request per candidate for the last 90 days.

Used two ways: a pageview-based name-recognition estimate where no survey number exists (only if it passes the
backtest gate, see docs/BACKTEST.md), and attention spikes, which widen that candidate's forecast range."""
from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import quote

from ..candidates import Candidate
from ..config_loader import sources_cfg
from .base import FetchError, get_json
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


def scrape(cands: list[Candidate], today: date | None = None) -> ScrapeResult:
    """cands: oldest data first (refresh.py orders them), so a run cut short by a rate limit resumes where it stopped."""
    today = today or date.today()
    base = (sources_cfg().get("pageviews") or {}).get("base") or BASE
    end, start = today - timedelta(days=1), today - timedelta(days=DAYS)
    res = ScrapeResult(SOURCE_ID)
    missing = []
    for c in cands:
        if not c.wikipedia_title:
            missing.append(c.short or c.name)
            continue
        title = c.wikipedia_title.replace(" ", "_")
        url = f"{base}/{quote(title, safe='')}/daily/{start:%Y%m%d}00/{end:%Y%m%d}00"
        try:
            payload = get_json(url, source_id=SOURCE_ID, cache_s=20 * 3600, retries=[])
        except FetchError as e:
            if e.status == 404:          # no views recorded under this exact title (e.g. a brand-new article)
                missing.append(c.short or c.name)
                continue
            if e.status == 429 and res.records:
                # Wikimedia's rate limit: keep what we have; the next run starts with the ones we missed.
                res.warnings.append("Wikimedia asked us to slow down; the rest will load on the next refresh")
                break
            raise
        res.records.extend(parse(payload, c.id, title))
    if missing:
        res.warnings.append(f"No pageviews for {len(missing)} candidate(s) without a Wikipedia article: " + ", ".join(missing[:5]))
    res.meta["candidates"] = len({r.candidate_id for r in res.records})
    return res
