"""S7. FEC (openFEC): who has filed for 2028, receipts, cash on hand, small-donor ($200 and under) money.
Before a candidate files, these numbers don't exist: the model treats the signal as missing, not zero."""
from __future__ import annotations

from ..candidates import Registry
from ..config_loader import api_key, cycle_year, sources_cfg
from .base import get_json, to_float
from .records import FecRecord, ScrapeResult

SOURCE_ID = "fec"


def parse_search(payload: dict, reg: Registry) -> tuple[list[FecRecord], list[str]]:
    """Map 2028 presidential filers to tracked candidates. FEC names are 'LAST, FIRST MIDDLE'."""
    from ..candidates import normalize_name
    suffix = {"jr", "sr", "ii", "iii", "iv", "mr", "mrs", "ms", "dr"}
    out, unmatched = [], []
    for c in payload.get("results", []):
        if not c.get("candidate_id"):
            continue
        raw = c.get("name") or ""
        parts = [p.strip() for p in raw.split(",", 1)]
        display = f"{parts[1]} {parts[0]}" if len(parts) == 2 else raw
        cid = reg.resolve(display)
        if cid is None and len(parts) == 2:
            # FEC names are "LAST, FIRST MIDDLE [SUFFIX]": match exact surname + exact first given-name token.
            fec_last = normalize_name(parts[0])
            given = [t for t in normalize_name(parts[1]).split() if t not in suffix]
            for cand in reg:
                toks = [t for t in normalize_name(cand.name).split() if t not in suffix]
                if len(toks) >= 2 and given and toks[-1] == fec_last and toks[0] == given[0]:
                    cid = cand.id
                    break
        if cid is None:
            unmatched.append(display.title())
            continue
        out.append(FecRecord(candidate_id=cid, fec_candidate_id=c.get("candidate_id"), name=raw,
                             party=c.get("party") or "", first_file_date=c.get("first_file_date")))
    return out, unmatched


def parse_totals(payload: dict, rec: FecRecord) -> FecRecord:
    rows = payload.get("results", [])
    if rows:
        t = rows[0]
        rec.receipts = to_float(t.get("receipts"))
        rec.cash_on_hand = to_float(t.get("last_cash_on_hand_end_period") or t.get("cash_on_hand_end_period"))
        rec.coverage_end_date = (t.get("coverage_end_date") or "")[:10] or None
    return rec


def parse_by_size(payload: dict, rec: FecRecord) -> FecRecord:
    small = [r for r in payload.get("results", []) if r.get("size") in (0, "0")]
    if small:
        rec.small_donor_receipts = sum(to_float(r.get("total")) or 0 for r in small)
    return rec


def scrape(reg: Registry) -> ScrapeResult:
    cfg = sources_cfg()["fec"]
    key = api_key("FEC_API_KEY") or cfg.get("demo_key", "DEMO_KEY")
    res = ScrapeResult(SOURCE_ID, meta={"key": "own" if key != cfg.get("demo_key") else "demo"})
    yr = cycle_year()
    # Two calls cover it: everyone who has raised money, and the 100 most recent filers (new names).
    base_params = {"election_year": yr, "office": "P", "per_page": 100, "api_key": key}
    filers = [
        get_json(f"{cfg['base']}/candidates/search/", source_id=SOURCE_ID, params={**base_params, "has_raised_funds": "true"}),
        get_json(f"{cfg['base']}/candidates/search/", source_id=SOURCE_ID, params={**base_params, "sort": "-first_file_date"}),
    ]
    recs: list[FecRecord] = []
    seen: set[str] = set()
    for payload in filers:
        r, _unmatched = parse_search(payload, reg)   # most filers are not tracked; that's expected
        for rec in r:
            if rec.fec_candidate_id not in seen:
                seen.add(rec.fec_candidate_id)
                recs.append(rec)
    res.meta["filers"] = sum(len(p.get("results", [])) for p in filers)
    # Totals only for tracked candidates who have actually filed.
    for rec in recs:
        tot = get_json(f"{cfg['base']}/candidate/{rec.fec_candidate_id}/totals/", source_id=SOURCE_ID,
                       params={"cycle": yr, "api_key": key})
        parse_totals(tot, rec)
        size = get_json(f"{cfg['base']}/schedules/schedule_a/by_size/by_candidate/", source_id=SOURCE_ID,
                        params={"candidate_id": rec.fec_candidate_id, "cycle": yr, "api_key": key})
        parse_by_size(size, rec)
    res.records = recs
    return res
