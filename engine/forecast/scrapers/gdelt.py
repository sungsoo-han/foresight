"""S14. GDELT news volume ("buzz"). Display only: never feeds the forecast."""
from __future__ import annotations

from ..candidates import Candidate
from ..config_loader import sources_cfg
from .base import get_json
from .records import BuzzRecord, ScrapeResult

SOURCE_ID = "gdelt"


def parse_timeline(payload: dict, cid: str) -> list[BuzzRecord]:
    out = []
    for series in payload.get("timeline", []):
        for pt in series.get("data", []):
            d = str(pt.get("date", ""))[:8]
            if len(d) == 8:
                out.append(BuzzRecord(candidate_id=cid, date=f"{d[:4]}-{d[4:6]}-{d[6:]}", value=float(pt.get("value") or 0)))
    return out


def scrape(cands: list[Candidate]) -> ScrapeResult:
    """Only the candidates passed in (refresh passes the current top 10) to respect GDELT's rate limit."""
    base = sources_cfg()["gdelt"]["base"]
    res = ScrapeResult(SOURCE_ID)
    for c in cands:
        # Display-only and heavily rate-limited: no retries; the first failure ends this run (refresh backs off).
        payload = get_json(base, source_id=SOURCE_ID, retries=[], timeout=20, params={
            "query": f'"{c.name}"', "mode": "timelinevol", "timespan": "30d", "format": "json"})
        res.records.extend(parse_timeline(payload, c.id))
    return res
