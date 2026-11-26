"""Plain records every scraper returns. Scrapers never write to the database; refresh.py validates and stores."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class MarketRecord:
    venue: str                 # kalshi | polymarket
    market: str                # pres | party | nom_d | nom_r
    raw_name: str
    bid: Optional[float] = None
    ask: Optional[float] = None
    last: Optional[float] = None
    volume: Optional[float] = None
    volume_24h: Optional[float] = None
    volume_7d: Optional[float] = None
    active: bool = True
    source_url: str = ""
    source_ts: Optional[str] = None
    # filled by cleaning
    candidate_id: Optional[str] = None
    party: Optional[str] = None
    mid: Optional[float] = None
    used_price: Optional[float] = None
    wide_spread: bool = False


@dataclass
class PollRecord:
    pollster: str
    start_date: Optional[str]
    end_date: Optional[str]
    sample_size: Optional[int]
    population: Optional[str]          # LV | RV | A | None
    geography: str                     # US or two-letter state code
    race: str                          # D-primary | R-primary | general
    shares: dict[str, Optional[float]]  # raw column name -> share (None = not asked)
    matchup: Optional[str] = None
    source_url: str = ""
    wiki_revision: Optional[int] = None
    table_index: int = 0
    row_index: int = 0
    section: str = ""


@dataclass
class ApprovalRecord:
    pollster: str
    start_date: Optional[str]
    end_date: Optional[str]
    sample_size: Optional[int]
    population: Optional[str]
    approve: Optional[float]
    disapprove: Optional[float]
    source_url: str = ""
    wiki_revision: Optional[int] = None


@dataclass
class EconRecord:
    series_id: str
    obs_date: str
    value: Optional[float]
    realtime_start: str
    source_url: str = ""


@dataclass
class FecRecord:
    candidate_id: str
    fec_candidate_id: str
    name: str = ""
    party: str = ""
    first_file_date: Optional[str] = None
    receipts: Optional[float] = None
    cash_on_hand: Optional[float] = None
    small_donor_receipts: Optional[float] = None
    coverage_end_date: Optional[str] = None


@dataclass
class BioRecord:
    candidate_id: str
    title: str
    extract: str = ""
    thumbnail_url: Optional[str] = None
    page_url: Optional[str] = None


@dataclass
class VoteviewRecord:
    bioguide_id: str
    congress: int
    chamber: str
    nominate_dim1: Optional[float]
    nominate_dim2: Optional[float]
    chamber_pct: Optional[float] = None     # share of the same chamber and Congress that is more liberal (0 … 1)


@dataclass
class BuzzRecord:
    candidate_id: str
    date: str
    value: float


@dataclass
class StatusRecord:
    raw_name: str
    party: str
    status: str               # declared | potential | withdrawn | declined | exploratory
    evidence: str = ""
    source_url: str = ""
    candidate_id: Optional[str] = None


@dataclass
class ScrapeResult:
    source_id: str
    records: list[Any] = field(default_factory=list)
    unchanged: bool = False            # e.g. Wikipedia revision unchanged: keep last good values
    meta: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    http_status: Optional[int] = None
    bytes: int = 0
    raw: list[str] = field(default_factory=list)     # raw payloads, saved to cache/failed/ if the layout guard trips
