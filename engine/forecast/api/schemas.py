"""Pydantic models for every API response (spec 2.2). Mirrored by hand in ui/src/types.ts."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Status = Literal["green", "amber", "red", "off"]


class Range(BaseModel):
    median: float
    lo: float
    hi: float


class SourceStatus(BaseModel):
    id: str
    label: str
    group: str
    status: Status
    last_success: Optional[str] = None
    last_attempt: Optional[str] = None
    last_error: Optional[str] = None
    records: Optional[int] = None
    note: Optional[str] = None
    enabled: bool = True


class Notice(BaseModel):
    kind: Literal["new_name", "status_change", "unmatched", "warning", "info"]
    text: str
    candidate_id: Optional[str] = None
    proposed_status: Optional[str] = None
    source_url: Optional[str] = None
    key: Optional[str] = None


class BoardRow(BaseModel):
    id: str
    rank: int
    name: str
    short: str
    party: str
    party_name: str
    role: str
    p_pres: Range
    p_nom: Optional[float] = None
    p_party_if_nom: Optional[float] = None
    kalshi: Optional[float] = None
    polymarket: Optional[float] = None
    market_avg: Optional[float] = None
    poll_avg: Optional[float] = None
    poll_n: Optional[int] = None
    since: Optional[float] = None          # points change in median since reference date
    since_prev: Optional[float] = None     # points change since previous forecast
    trend: list[float] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)   # venue_gap, model_market_disagree, provisional, draft
    stale_note: Optional[str] = None


class Move(BaseModel):
    id: str
    name: str
    delta: float
    text: str
    input_id: Optional[str] = None


class WeightBar(BaseModel):
    key: str
    label: str
    weight: float


class PartyOdds(BaseModel):
    D: Range
    R: Range
    third_party: float
    market_D: Optional[float] = None
    market_D_kalshi: Optional[float] = None
    market_D_polymarket: Optional[float] = None


class Forecast(BaseModel):
    app_name: str = "ForeSight"
    cycle_year: int = 2028
    cycle_phase: Literal["campaign", "post_election"] = "campaign"
    election_day: Optional[str] = None
    inauguration_day: Optional[str] = None
    next_cycle_year: Optional[int] = None
    cycle_winner: Optional[str] = None
    created_at: str
    as_of_date: str
    model_version: str
    weights_version: str
    is_seed: bool = False
    headline_lead: str
    headline_tail: str
    reference_date: Optional[str] = None
    party: PartyOdds
    board: list[BoardRow]
    someone_else: Range
    moves: list[Move] = Field(default_factory=list)
    move_note: str = ""
    weights_nomination: list[WeightBar] = Field(default_factory=list)
    weights_general: list[WeightBar] = Field(default_factory=list)
    market_cap: float = 0.20
    sources: list[SourceStatus] = Field(default_factory=list)
    notices: list[Notice] = Field(default_factory=list)
    timings: dict[str, float] = Field(default_factory=dict)


class RefreshStarted(BaseModel):
    job_id: str


class RefreshProgress(BaseModel):
    job_id: str
    done: bool
    started_at: str
    finished_at: Optional[str] = None
    sources: dict[str, Literal["pending", "running", "ok", "stale", "failed", "skipped"]]
    errors: dict[str, str] = Field(default_factory=dict)
    error: Optional[str] = None
    forecast_ready: bool = False      # the model has run; display-only sources (photos, buzz) may still be loading
    model: str = "pending"            # the forecast step: pending | running | ok | skipped
    began: dict[str, str] = Field(default_factory=dict)          # when each source started
    expected_s: dict[str, float] = Field(default_factory=dict)   # typical seconds per source (from past pulls)
    labels: dict[str, str] = Field(default_factory=dict)         # display names
    background: dict[str, list[int]] = Field(default_factory=dict)  # {"profiles": [done, total], "portraits": [...]}


class CandidateBasic(BaseModel):
    id: str
    name: str
    short: str
    party: str
    party_name: str
    role: str
    status: str
    provisional: bool = False
    from_market: bool = False
    in_top10: bool = False
    rank: Optional[int] = None
    p_pres: Optional[Range] = None
    photo_url: Optional[str] = None
    has_profile: bool = False


class Bullet(BaseModel):
    text: str
    input_id: Optional[str] = None


EvidenceKind = Literal["voting_record", "sponsored_bill", "cosponsored_bill", "stated_plan", "reported", "inferred"]


class Evidence(BaseModel):
    """One piece of evidence for a stance: a verbatim quote, or a fixed sentence built from structured data."""
    kind: EvidenceKind
    text: str
    source: str = ""                  # "Voteview", "Congress.gov", "Wikipedia", or an official site's host name
    url: Optional[str] = None
    date: Optional[str] = None
    pole: Optional[float] = None      # −10 … +10 on the issue's own scale; None = shown but not scored
    sub: Optional[str] = None         # sub-score label ("China & Taiwan"), where the issue has them


class SubScore(BaseModel):
    id: str
    label: str
    score: float
    source: str                       # votes | bills | text


class Stance(BaseModel):
    issue_id: str
    issue_label: str
    stance: str
    plan: list[str] = Field(default_factory=list)
    confidence: EvidenceKind = "inferred"          # the strongest kind of evidence behind this stance
    links: list[str] = Field(default_factory=list)
    as_of: Optional[str] = None
    econ_score: Optional[float] = None
    social_score: Optional[float] = None
    evidence: list[Evidence] = Field(default_factory=list)       # up to 3, strongest first
    counts: dict[str, int] = Field(default_factory=dict)         # all evidence found, by kind
    pole: Optional[float] = None                                 # −10 (minus pole) … +10 (plus pole)
    pole_minus: str = ""
    pole_plus: str = ""
    subs: list[SubScore] = Field(default_factory=list)
    score_source: Optional[str] = None                           # votes | bills | text
    no_record: bool = False                                      # never served in Congress: no voting record to draw on
    shown: bool = True                                           # passes the admission test for this candidate's party


class Endorsement(BaseModel):
    endorser: str
    endorser_type: str
    date: Optional[str] = None
    source_url: Optional[str] = None
    points: float = 0


class HistoryPoint(BaseModel):
    date: str
    p_pres_median: Optional[float] = None
    p_pres_lo: Optional[float] = None
    p_pres_hi: Optional[float] = None
    p_nom: Optional[float] = None
    market_avg: Optional[float] = None


class CompassPoint(BaseModel):
    id: str
    name: str
    short: str
    party: str
    x: Optional[float] = None
    y: Optional[float] = None
    radius: Optional[float] = None
    quadrant: Optional[str] = None
    why: str = ""
    n_scored: int = 0
    voteview_dim1: Optional[float] = None
    p_pres: Optional[float] = None
    in_top10: bool = False


class DataPoint(BaseModel):
    kind: str                 # polls | markets | endorsements | votes | money | news
    label: str
    text: str
    source: str
    url: Optional[str] = None


class Profile(BaseModel):
    basic: CandidateBasic
    verdict: str
    intro: Optional[str] = None
    bio: Optional[str] = None
    wiki_extract: Optional[str] = None
    wiki_url: Optional[str] = None
    record: Optional[str] = None
    why_win: list[Bullet] = Field(default_factory=list)
    why_lose: list[Bullet] = Field(default_factory=list)
    beliefs: list[str] = Field(default_factory=list)
    signature_fights: list[str] = Field(default_factory=list)
    path_to_win: Optional[str] = None
    biggest_weakness: Optional[str] = None
    stats: dict[str, Optional[float]] = Field(default_factory=dict)
    endorsements: list[Endorsement] = Field(default_factory=list)
    stances: list[Stance] = Field(default_factory=list)
    compass: Optional[CompassPoint] = None
    history: list[HistoryPoint] = Field(default_factory=list)
    buzz: list[float] = Field(default_factory=list)
    buzz_source: Optional[str] = None      # "pageviews" (Wikipedia) or "gdelt" (news volume, fallback)
    sources: list[dict] = Field(default_factory=list)
    last_reviewed: Optional[str] = None
    draft: bool = True
    profile_written: bool = False
    origin: Optional[Literal["automated", "reviewed"]] = None   # automated = quoted from Wikipedia/Wikidata by rules
    data_points: list[DataPoint] = Field(default_factory=list)   # what every other source says about them


class IssueRow(BaseModel):
    id: str
    name: str
    party: str
    party_name: str
    p_pres: Optional[Range] = None
    rank: Optional[int] = None
    stance: Optional[Stance] = None
    signals: Optional[str] = None     # "Polls 33.7% · Markets 33%": the numbers behind their chance


class IssueResponse(BaseModel):
    issue_id: str
    issue_label: str
    issues: list[dict]
    rows: list[IssueRow]


class CompassResponse(BaseModel):
    points: list[CompassPoint]
    rubric_md: str = ""
    building: int = 0          # automated profiles still being built (the page refreshes itself until 0)


class SourceSetting(BaseModel):
    id: str
    label: str
    status: Status
    enabled: bool
    can_toggle: bool
    refresh_min: Optional[int] = None
    provides: str = ""
    feeds: str = ""
    method: str = ""
    why: str = ""
    cost: str = ""
    url: Optional[str] = None
    last_success: Optional[str] = None
    note: Optional[str] = None


class SettingsOut(BaseModel):
    app_name: str
    cycle_year: int
    version: str
    data_dir: str
    read_only: bool
    overview_md: str
    sources: list[SourceSetting]
    keys: dict[str, bool]            # key name -> is set (values are never returned)


class KeyIn(BaseModel):
    name: Literal["FRED_API_KEY", "FEC_API_KEY", "DDHQ_API_KEY"]
    value: str = Field(default="", max_length=200)


class PullMove(BaseModel):
    name: str
    delta: float


class Pull(BaseModel):
    """One data pull (a refresh), or a recalculation without fetching (e.g. after accepting a notice)."""
    job_id: Optional[str] = None
    started_at: str
    finished_at: Optional[str] = None
    duration_s: Optional[float] = None
    ok: list[str] = Field(default_factory=list)
    failed: list[str] = Field(default_factory=list)
    errors: dict[str, str] = Field(default_factory=dict)
    forecast: bool = False             # did this pull produce a new forecast?
    leader: Optional[str] = None
    leader_range: Optional[Range] = None
    party_D: Optional[float] = None
    moves: list[PullMove] = Field(default_factory=list)
    kind: Literal["pull", "recalc"] = "pull"


class SourceReliability(BaseModel):
    id: str
    label: str
    attempts: int
    ok: int
    failed: int
    success_rate: Optional[float] = None
    last_failure: Optional[str] = None
    last_error: Optional[str] = None


class ManualInputIn(BaseModel):
    input_type: Literal["in_party_fav", "party_fav_gap", "top_issue_trust_gap", "party_id_gap", "generic_ballot", "approval"]
    candidate_id: Optional[str] = None
    value: Optional[float] = None
    favorable: Optional[float] = None
    unfavorable: Optional[float] = None
    no_opinion: Optional[float] = None
    approve: Optional[float] = None
    disapprove: Optional[float] = None
    as_of_date: str
    source_url: str
