"""S6. Economy: real GDP growth (quarterly, annualized) and real disposable income per capita.
FRED API with a free key (FRED_API_KEY in env or ~/.foresight/keys.env); keyless fallback via DBnomics."""
from __future__ import annotations

from datetime import date

from ..config_loader import api_key, sources_cfg
from .base import get_json, to_float
from .records import EconRecord, ScrapeResult

SOURCE_ID = "fred"


def parse_fred(payload: dict, series_id: str) -> list[EconRecord]:
    out = []
    for o in payload.get("observations", []):
        v = o.get("value")
        out.append(EconRecord(series_id=series_id, obs_date=o["date"], value=None if v in (".", "", None) else to_float(v),
                              realtime_start=o.get("realtime_start") or date.today().isoformat(),
                              source_url=f"https://fred.stlouisfed.org/series/{series_id}"))
    return out


def _period_to_date(p: str) -> str:
    if "-Q" in p:
        y, q = p.split("-Q")
        return f"{y}-{(int(q) - 1) * 3 + 1:02d}-01"
    if len(p) == 7:
        return f"{p}-01"
    return p


def parse_dbnomics(payload: dict, series_id: str, code: str) -> list[EconRecord]:
    docs = payload.get("series", {}).get("docs", [])
    if not docs:
        return []
    d = docs[0]
    today = date.today().isoformat()
    return [EconRecord(series_id=series_id, obs_date=_period_to_date(p), value=to_float(v), realtime_start=today,
                       source_url=f"https://db.nomics.world/{code}")
            for p, v in zip(d.get("period", []), d.get("value", [])) if v not in ("NA", None)]


def scrape() -> ScrapeResult:
    cfg = sources_cfg()["fred"]
    key = api_key("FRED_API_KEY")
    res = ScrapeResult(SOURCE_ID, meta={"via": "fred" if key else "dbnomics"})
    for _name, sid in cfg["series"].items():
        if key:
            payload = get_json(cfg["base"], source_id=SOURCE_ID, params={
                "series_id": sid, "api_key": key, "file_type": "json", "observation_start": "2015-01-01"})
            res.records.extend(parse_fred(payload, sid))
        else:
            code = cfg["dbnomics"]["series"][sid]
            payload = get_json(f"{cfg['dbnomics']['base']}/{code}", source_id=SOURCE_ID, params={"observations": "1"})
            res.records.extend(parse_dbnomics(payload, sid, code))
    return res
