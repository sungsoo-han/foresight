"""A forecast built only from the spec's seed snapshot (Phase 1, and the empty-database fallback).
Clearly marked is_seed so the UI says "Getting the first numbers…" instead of presenting it as a model run."""
from __future__ import annotations

from datetime import datetime, timezone

from .api import schemas as S
from .candidates import PARTY_NAMES, load_registry
from .config_loader import load_yaml


def seed_forecast() -> S.Forecast:
    snap = load_yaml("seed_snapshot.yaml")
    reg = load_registry()
    rows = []
    for c in snap["candidates"]:
        cand = reg.get(c["id"])
        if cand is None:
            continue
        mid = (c["kalshi"] + c["polymarket"]) / 2
        rows.append(S.BoardRow(
            id=cand.id, rank=0, name=cand.name, short=cand.short, party=cand.party,
            party_name=PARTY_NAMES.get(cand.party, cand.party), role=cand.role,
            p_pres=S.Range(median=mid, lo=mid * 0.7, hi=mid * 1.3),
            kalshi=c["kalshi"], polymarket=c["polymarket"], market_avg=mid, poll_avg=c.get("poll"),
            flags=["seed"],
        ))
    rows.sort(key=lambda r: -r.p_pres.median)
    for i, r in enumerate(rows):
        r.rank = i + 1
    d = (snap["party"]["D"]["kalshi"] + snap["party"]["D"]["polymarket"]) / 2
    other = max(0.0, 1 - sum(r.p_pres.median for r in rows) - 0.01)
    lead = rows[0]
    return S.Forecast(
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        as_of_date=str(snap["as_of"]), model_version="seed", weights_version="seed", is_seed=True,
        headline_lead=f"{lead.name} leads the markets,", headline_tail="but the model has not run yet.",
        party=S.PartyOdds(D=S.Range(median=d, lo=d, hi=d), R=S.Range(median=1 - d, lo=1 - d, hi=1 - d),
                          third_party=0.01, market_D=d),
        board=rows, someone_else=S.Range(median=other, lo=other, hi=other),
        move_note="Seed snapshot from Nov 25, 2026. Press Refresh for live numbers.",
    )
