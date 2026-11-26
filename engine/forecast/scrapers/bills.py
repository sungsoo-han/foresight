"""Bills sponsored and cosponsored by tracked members of Congress.

Source: the Library of Congress bill status data (the records behind Congress.gov), published in bulk by GovInfo at
https://www.govinfo.gov/bulkdata/BILLSTATUS. No key and no account: one zip per Congress and bill type, each bill an
XML file with its sponsor, cosponsors (by Bioguide id), CRS policy area, title and latest action. robots.txt allows
/bulkdata, and requests go through the shared polite fetcher (3 s between requests to the host).

Only what is needed is read: Congresses in which a tracked member served, and only bills and joint resolutions for
that member's chamber. A finished Congress is read once per roster; the current one is asked for again each week with
If-Modified-Since, so an unchanged file costs one small request. A file that fails to load keeps its last good rows.

`fetch_member_bills` is the only entry point, so another backend (for example the Congress.gov API with a user's own
api.data.gov key) can replace this one without touching anything else."""
from __future__ import annotations

import hashlib
import io
import logging
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Optional

from ..config_loader import sources_cfg
from .base import fetch

SOURCE_ID = "bills"
BASE = "https://www.govinfo.gov/bulkdata/BILLSTATUS"
TYPES = {"Senate": ["s", "sjres"], "House": ["hr", "hjres"]}
SLUG = {"S": "senate-bill", "HR": "house-bill", "SJRES": "senate-joint-resolution", "HJRES": "house-joint-resolution"}
PRETTY = {"S": "S.", "HR": "H.R.", "SJRES": "S.J.Res.", "HJRES": "H.J.Res."}
log = logging.getLogger("foresight.bills")


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def bill_url(congress: int, bill_type: str, number: int) -> str:
    return f"https://www.congress.gov/bill/{_ordinal(congress)}-congress/{SLUG.get(bill_type.upper(), 'bill')}/{number}"


def bill_ref(bill_type: str, number: int) -> str:
    return f"{PRETTY.get(bill_type.upper(), bill_type.upper())} {number}"


def _text(el: Optional[ET.Element], path: str) -> str:
    x = el.find(path) if el is not None else None
    return (x.text or "").strip() if x is not None and x.text else ""


def parse_bill(xml: bytes, wanted: set[str]) -> list[dict]:
    """One bill status file → a row for each tracked member who sponsored or cosponsored it (withdrawn names dropped)."""
    bill = ET.fromstring(xml).find("bill")
    if bill is None:
        return []
    try:
        congress, number = int(_text(bill, "congress")), int(_text(bill, "number") or _text(bill, "billNumber"))
    except ValueError:
        return []
    base = {"congress": congress, "bill_type": (_text(bill, "type") or _text(bill, "billType")).upper(), "number": number,
            "title": _text(bill, "title"), "policy_area": _text(bill, "policyArea/name"),
            "introduced": _text(bill, "introducedDate")[:10], "latest_action": _text(bill, "latestAction/text")[:300],
            "became_law": int(bill.find("laws/item") is not None)}
    out = []
    for it in bill.findall("sponsors/item"):
        if _text(it, "bioguideId") in wanted:
            out.append({**base, "bioguide_id": _text(it, "bioguideId"), "role": "sponsor"})
    for it in bill.findall("cosponsors/item"):
        if _text(it, "bioguideId") in wanted and not _text(it, "sponsorshipWithdrawnDate"):
            out.append({**base, "bioguide_id": _text(it, "bioguideId"), "role": "cosponsor"})
    return out


def parse_zip(data: bytes, wanted: set[str]) -> tuple[list[dict], int]:
    """All rows for tracked members in one BILLSTATUS zip, and how many bills the zip holds."""
    marks = [f"<bioguideId>{b}</bioguideId>".encode() for b in wanted]
    rows, n = [], 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if not name.endswith(".xml"):
                continue
            n += 1
            xml = z.read(name)
            if not any(m in xml for m in marks):     # cheap check first: most bills involve no tracked member
                continue
            try:
                rows.extend(parse_bill(xml, wanted))
            except ET.ParseError:
                continue
    return rows, n


def roster_key(bioguides: list[str]) -> str:
    return hashlib.sha1(",".join(sorted(bioguides)).encode()).hexdigest()[:16]


@dataclass
class BillsResult:
    files: list[dict] = field(default_factory=list)      # {congress, bill_type, roster_key, last_modified, bills, rows: [...]}
    problems: list[str] = field(default_factory=list)
    unchanged: int = 0
    bytes: int = 0


def fetch_member_bills(members: list[dict], state: dict[tuple[int, str], dict], current_congress: int) -> BillsResult:
    """members: [{bioguide_id, congress, chamber ("House"|"Senate")}] for tracked people.
    state: {(congress, bill_type): {roster_key, last_modified}} for files already read."""
    cfg = sources_cfg().get("bills") or {}
    base, floor = cfg.get("base", BASE), int(cfg.get("min_congress", 116))
    out = BillsResult()
    served: dict[tuple[int, str], set[str]] = {}
    for m in members:
        if m["congress"] >= floor and m["chamber"] in TYPES:
            served.setdefault((m["congress"], m["chamber"]), set()).add(m["bioguide_id"])
    for (congress, chamber), who in sorted(served.items()):
        key = roster_key(list(who))
        for t in TYPES[chamber]:
            prev = state.get((congress, t)) or {}
            same_roster = prev.get("roster_key") == key
            if same_roster and congress < current_congress:
                continue
            headers = {"If-Modified-Since": prev["last_modified"]} if same_roster and prev.get("last_modified") else None
            try:
                r = fetch(f"{base}/{congress}/{t}/BILLSTATUS-{congress}-{t}.zip", source_id=SOURCE_ID, cache_s=0,
                          headers=headers, timeout=180)
                if r.status_code == 304:
                    out.unchanged += 1
                    continue
                rows, n = parse_zip(r.content, who)
                out.bytes += len(r.content)
                out.files.append({"congress": congress, "bill_type": t, "roster_key": key,
                                  "last_modified": r.headers.get("Last-Modified"), "bills": n, "rows": rows})
            except Exception as e:      # this file keeps its last good rows; the others carry on
                log.warning("bills %s-%s failed: %s", congress, t, e)
                out.problems.append(f"{congress} {t}: {type(e).__name__}")
    return out
