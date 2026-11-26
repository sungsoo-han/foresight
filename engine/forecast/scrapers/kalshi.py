"""S1. Kalshi public market data (no key). One event per market: pres, party, nom_d, nom_r."""
from __future__ import annotations

from ..config_loader import sources_cfg
from .base import get_json, to_float, to_prob
from .records import MarketRecord, ScrapeResult

SOURCE_ID = "kalshi"


def _price(m: dict, name: str) -> float | None:
    """Kalshi moved to dollar-string fields (yes_bid_dollars …); older payloads used integer cents."""
    if m.get(f"{name}_dollars") not in (None, ""):
        return to_prob(m[f"{name}_dollars"])
    return to_prob(m.get(name), cents=True)


def _num(m: dict, name: str) -> float | None:
    for k in (f"{name}_fp", name):
        if m.get(k) not in (None, ""):
            return to_float(m[k])
    return None


def parse_event(payload: dict, market: str, url: str = "") -> list[MarketRecord]:
    ev = payload.get("event") or {}
    markets = ev.get("markets") or payload.get("markets") or []
    out = []
    for m in markets:
        name = m.get("yes_sub_title") or m.get("subtitle") or m.get("title") or ""
        status = (m.get("status") or "").lower()
        out.append(MarketRecord(
            venue="kalshi", market=market, raw_name=name.strip(),
            bid=_price(m, "yes_bid"), ask=_price(m, "yes_ask"), last=_price(m, "last_price"),
            volume=_num(m, "volume"), volume_24h=_num(m, "volume_24h"),
            active=status in ("active", "open", "initialized") and not m.get("result"),
            source_url=url, source_ts=m.get("updated_time"),
        ))
    return out


def scrape() -> ScrapeResult:
    cfg = sources_cfg()["kalshi"]
    res = ScrapeResult(SOURCE_ID)
    for market, ticker in cfg["events"].items():
        url = f"{cfg['base']}/events/{ticker}"
        payload = get_json(url, source_id=SOURCE_ID, params={"with_nested_markets": "true"})
        recs = parse_event(payload, market, url=f"https://kalshi.com/markets/{ticker.lower()}")
        import json as _json
        res.raw.append(_json.dumps(payload)[:500000])
        res.records.extend(recs)
        res.meta[market] = len(recs)
    return res
