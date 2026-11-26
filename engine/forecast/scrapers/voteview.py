"""S13. Voteview DW-NOMINATE scores (members of Congress). Free CSV; refreshed monthly."""
from __future__ import annotations

import io

import pandas as pd

from ..config_loader import sources_cfg
from .base import fetch
from .records import ScrapeResult, VoteviewRecord

SOURCE_ID = "voteview"


def parse_csv(text: str, bioguide_ids: set[str]) -> list[VoteviewRecord]:
    df = pd.read_csv(io.StringIO(text), usecols=["congress", "chamber", "bioguide_id", "nominate_dim1", "nominate_dim2"],
                     dtype={"bioguide_id": str}, low_memory=False)
    # each member's place in their chamber (computed over everyone, before keeping only the people we track)
    df = df[df["chamber"].isin(["House", "Senate"])].copy()
    df["chamber_pct"] = df.groupby(["congress", "chamber"])["nominate_dim1"].rank(pct=True, method="average")
    df = df[df["bioguide_id"].isin(bioguide_ids)]
    return [VoteviewRecord(bioguide_id=r.bioguide_id, congress=int(r.congress), chamber=str(r.chamber),
                           nominate_dim1=None if pd.isna(r.nominate_dim1) else float(r.nominate_dim1),
                           nominate_dim2=None if pd.isna(r.nominate_dim2) else float(r.nominate_dim2),
                           chamber_pct=None if pd.isna(r.chamber_pct) else float(r.chamber_pct))
            for r in df.itertuples()]


def scrape(bioguide_ids: set[str]) -> ScrapeResult:
    r = fetch(sources_cfg()["voteview"]["url"], source_id=SOURCE_ID, cache_s=7 * 86400)
    res = ScrapeResult(SOURCE_ID, bytes=len(r.content))
    res.records = parse_csv(r.text, bioguide_ids)
    if not res.records:
        res.raw.append(r.text[:200000])
    return res
