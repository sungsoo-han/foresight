"""S13. Voteview (members of Congress). Free CSVs, no key; refreshed monthly.

Two things come from here:
- DW-NOMINATE scores for each tracked member (the all-members file);
- how tracked members voted on the anchor roll calls in content/anchor_votes.yaml, read from the per-Congress
  `{H|S}{congress}_votes.csv` and `_rollcalls.csv` files (never the very large all-votes file). Every anchor is
  checked against the roll-call file (date, bill, tally) before any vote is used."""
from __future__ import annotations

import hashlib
import io
import logging
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd
import yaml

from ..config_loader import sources_cfg
from ..paths import CONTENT_DIR
from .base import fetch
from .records import ScrapeResult, VoteviewRecord

SOURCE_ID = "voteview"
FILES_BASE = "https://voteview.com/static/data/out"
CHAMBER = {"H": "House", "S": "Senate"}
CAST = {1: "yea", 2: "yea", 3: "yea", 4: "nay", 5: "nay", 6: "nay", 7: "present", 8: "present", 9: "absent"}
log = logging.getLogger("foresight.voteview")


def parse_csv(text: str, bioguide_ids: set[str]) -> list[VoteviewRecord]:
    df = pd.read_csv(io.StringIO(text), usecols=["congress", "chamber", "icpsr", "bioguide_id", "nominate_dim1", "nominate_dim2"],
                     dtype={"bioguide_id": str}, low_memory=False)
    # each member's place in their chamber (computed over everyone, before keeping only the people we track)
    df = df[df["chamber"].isin(["House", "Senate"])].copy()
    df["chamber_pct"] = df.groupby(["congress", "chamber"])["nominate_dim1"].rank(pct=True, method="average")
    df = df[df["bioguide_id"].isin(bioguide_ids)]
    return [VoteviewRecord(bioguide_id=r.bioguide_id, congress=int(r.congress), chamber=str(r.chamber),
                           nominate_dim1=None if pd.isna(r.nominate_dim1) else float(r.nominate_dim1),
                           nominate_dim2=None if pd.isna(r.nominate_dim2) else float(r.nominate_dim2),
                           chamber_pct=None if pd.isna(r.chamber_pct) else float(r.chamber_pct),
                           icpsr=None if pd.isna(r.icpsr) else int(r.icpsr))
            for r in df.itertuples()]


# ───────────────────────── anchor votes ─────────────────────────

@dataclass
class Anchor:
    congress: int
    chamber: str          # H | S
    roll: int
    date: str
    issue: str
    plus: str             # yea | nay | none
    text: str
    bill: str = ""
    tally: str = ""
    sub: Optional[str] = None
    strength: float = 6.0

    @property
    def key(self) -> tuple[int, str, int]:
        return self.congress, self.chamber, self.roll

    @property
    def url(self) -> str:
        return f"https://voteview.com/rollcall/R{self.chamber}{self.congress:03d}{self.roll:04d}"


def load_anchors(path=None) -> list[Anchor]:
    raw = yaml.safe_load((path or CONTENT_DIR / "anchor_votes.yaml").read_text()) or {}
    default = float(raw.get("default_strength", 6))
    out = []
    for v in raw.get("votes") or []:
        out.append(Anchor(congress=int(v["c"]), chamber=str(v["ch"]).upper(), roll=int(v["roll"]), date=str(v["date"]),
                          issue=v["issue"], plus=str(v.get("plus", "none")).lower(), text=v["text"], bill=str(v.get("bill") or ""),
                          tally=str(v.get("tally") or ""), sub=v.get("sub"), strength=float(v.get("strength", default))))
    return out


def check_anchors(rollcalls_csv: str, anchors: list[Anchor]) -> tuple[list[Anchor], list[str]]:
    """Compare each anchor with Voteview's roll-call file. Returns the ones that match and a note for each that doesn't."""
    df = pd.read_csv(io.StringIO(rollcalls_csv), usecols=["rollnumber", "date", "bill_number", "yea_count", "nay_count"],
                     dtype={"bill_number": str})
    rows = {int(r.rollnumber): r for r in df.itertuples()}
    ok, bad = [], []
    for a in anchors:
        r = rows.get(a.roll)
        name = f"{a.congress} {a.chamber} #{a.roll}"
        if r is None:
            bad.append(f"{name}: no such roll call")
        elif str(r.date) != a.date:
            bad.append(f"{name}: date is {r.date}, list says {a.date}")
        elif a.bill and str(r.bill_number) != a.bill:
            bad.append(f"{name}: bill is {r.bill_number}, list says {a.bill}")
        elif a.tally and f"{int(r.yea_count)}-{int(r.nay_count)}" != a.tally:
            bad.append(f"{name}: tally is {int(r.yea_count)}-{int(r.nay_count)}, list says {a.tally}")
        else:
            ok.append(a)
    return ok, bad


def parse_votes(votes_csv: str, rolls: set[int], icpsr_to_bio: dict[int, str]) -> list[tuple[str, int, str]]:
    """(bioguide, roll number, yea|nay|present|absent) for the wanted roll calls and members."""
    df = pd.read_csv(io.StringIO(votes_csv), usecols=["rollnumber", "icpsr", "cast_code"])
    df = df[df["rollnumber"].isin(rolls) & df["icpsr"].isin(icpsr_to_bio)]
    return [(icpsr_to_bio[int(r.icpsr)], int(r.rollnumber), CAST[int(r.cast_code)])
            for r in df.itertuples() if int(r.cast_code) in CAST]


def roster_key(bioguides: list[str], anchors: list[Anchor]) -> str:
    raw = ",".join(sorted(bioguides)) + "|" + ",".join(f"{a.roll}:{a.date}" for a in sorted(anchors, key=lambda a: a.roll))
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


@dataclass
class AnchorVotes:
    cast: list[dict] = field(default_factory=list)       # rows for anchor_votes_cast
    done: list[dict] = field(default_factory=list)       # rows for anchor_votes_state
    problems: list[str] = field(default_factory=list)    # anchors that failed the check, or files that failed to load
    bytes: int = 0


def scrape_anchor_votes(members: list[dict], state: dict[tuple[int, str], str], current_congress: int,
                        anchors: Optional[list[Anchor]] = None) -> AnchorVotes:
    """Read the vote files that are needed and nothing more.

    members: [{bioguide_id, congress, chamber ("House"|"Senate"), icpsr}] for tracked people.
    state: {(congress, "H"|"S"): roster_key} for files already read. A finished Congress is read once per roster and
    anchor list; the current Congress is read again on every run. A file that fails keeps its last good rows."""
    anchors = load_anchors() if anchors is None else anchors
    base = (sources_cfg().get("voteview") or {}).get("files_base", FILES_BASE)
    out = AnchorVotes()
    groups: dict[tuple[int, str], list[Anchor]] = {}
    for a in anchors:
        groups.setdefault((a.congress, a.chamber), []).append(a)
    for (congress, ch), group in sorted(groups.items()):
        who = {int(m["icpsr"]): m["bioguide_id"] for m in members
               if m["congress"] == congress and m["chamber"] == CHAMBER[ch] and m.get("icpsr") is not None}
        if not who:
            continue
        key = roster_key(list(who.values()), group)
        if state.get((congress, ch)) == key and congress < current_congress:
            continue
        try:
            rc = fetch(f"{base}/rollcalls/{ch}{congress}_rollcalls.csv", source_id=SOURCE_ID, cache_s=0, timeout=60)
            good, bad = check_anchors(rc.text, group)
            out.problems.extend(bad)
            vt = fetch(f"{base}/votes/{ch}{congress}_votes.csv", source_id=SOURCE_ID, cache_s=0, timeout=120)
            out.bytes += len(rc.content) + len(vt.content)
            dates = {a.roll: a.date for a in good}
            for bio, roll, cast in parse_votes(vt.text, set(dates), who):
                out.cast.append({"bioguide_id": bio, "congress": congress, "chamber": ch, "rollnumber": roll, "cast": cast,
                                 "vote_date": dates[roll]})
            out.done.append({"congress": congress, "chamber": ch, "roster_key": key})
        except Exception as e:   # one file failing leaves the others, and that file's last good rows, in place
            log.warning("anchor votes %s%s failed: %s", ch, congress, e)
            out.problems.append(f"{ch}{congress}: {type(e).__name__}")
    return out


def scrape(bioguide_ids: set[str]) -> ScrapeResult:
    r = fetch(sources_cfg()["voteview"]["url"], source_id=SOURCE_ID, cache_s=7 * 86400)
    res = ScrapeResult(SOURCE_ID, bytes=len(r.content))
    res.records = parse_csv(r.text, bioguide_ids)
    if not res.records:
        res.raw.append(r.text[:200000])
    return res
