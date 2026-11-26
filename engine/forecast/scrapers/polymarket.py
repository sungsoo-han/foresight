"""S2. Polymarket Gamma API (no key). Global venue prices (sources.yaml records the venue)."""
from __future__ import annotations

import json

from ..config_loader import sources_cfg
from .base import FetchError, get_json, to_float, to_prob
from .records import MarketRecord, ScrapeResult

SOURCE_ID = "polymarket"


def _yes_price(m: dict) -> float | None:
    raw = m.get("outcomePrices")
    try:
        arr = json.loads(raw) if isinstance(raw, str) else raw
        return to_prob(arr[0]) if arr else None
    except (ValueError, TypeError, IndexError):
        return None


def parse_event(payload: list | dict, market: str) -> list[MarketRecord]:
    events = payload if isinstance(payload, list) else [payload]
    if not events:
        return []
    ev = events[0]
    url = f"https://polymarket.com/event/{ev.get('slug', '')}"
    out = []
    for m in ev.get("markets") or []:
        name = (m.get("groupItemTitle") or m.get("question") or "").strip()
        bid, ask = to_prob(m.get("bestBid")), to_prob(m.get("bestAsk"))
        out.append(MarketRecord(
            venue="polymarket", market=market, raw_name=name, bid=bid, ask=ask,
            # Spec 4.2 S2: fallback price is the first value of outcomePrices (Yes).
            last=_yes_price(m),
            volume=to_float(m.get("volumeNum") if m.get("volumeNum") is not None else m.get("volume")),
            volume_24h=to_float(m.get("volume24hr")), volume_7d=to_float(m.get("volume1wk")),
            active=bool(m.get("active")) and not bool(m.get("closed")),
            source_url=url, source_ts=m.get("updatedAt"),
        ))
    return out


def scrape() -> ScrapeResult:
    cfg = sources_cfg()["polymarket"]
    res = ScrapeResult(SOURCE_ID)
    for market, slug in cfg["events"].items():
        payload = get_json(f"{cfg['base']}/events", source_id=SOURCE_ID, params={"slug": slug})
        if not payload:
            raise FetchError(f"Polymarket event not found: {slug}")
        recs = parse_event(payload, market)
        res.raw.append(json.dumps(payload)[:500000])
        res.records.extend(recs)
        res.meta[market] = len(recs)
    return res
