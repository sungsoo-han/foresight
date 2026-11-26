"""S11. Running status from Wikipedia's 2028 primaries pages ("Candidates" section) plus FEC filings.
Produces proposals only; status never changes until Samuel accepts (spec S11)."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..candidates import Registry
from ..config_loader import sources_cfg
from .base import fetch
from .records import ScrapeResult, StatusRecord
from .wikitables import clean_text

SOURCE_ID = "status"

SECTION_STATUS = [
    (re.compile(r"^declared", re.I), "declared"),
    (re.compile(r"withdr", re.I), "withdrawn"),
    (re.compile(r"declined", re.I), "declined"),
    (re.compile(r"exploratory", re.I), "potential"),
    (re.compile(r"expressed interest|speculat|potential|publicly expressed", re.I), "potential"),
]


def _status_for(heading: str) -> str | None:
    for rx, st in SECTION_STATUS:
        if rx.search(heading):
            return st
    return None


def parse_candidates_section(html: str, party: str, url: str, reg: Registry) -> list[StatusRecord]:
    soup = BeautifulSoup(html, "lxml")
    out: list[StatusRecord] = []
    top = None
    for sec in soup.find_all("section"):
        h = sec.find(["h2"], recursive=False) or sec.find("h2")
        if h and clean_text(h.get_text()) == "Candidates":
            top = sec
            break
    if top is None:
        return out
    for sub in top.find_all("section"):
        h = sub.find(["h3", "h4"])
        if h is None or h.find_parent("section") is not sub:
            continue
        st = _status_for(clean_text(h.get_text()))
        if st is None:
            continue
        names: list[str] = []
        # Declared / interest groups list people as sub-headings; declined lists them as bullet items.
        for hh in sub.find_all(["h4", "h5"]):
            names.append(clean_text(hh.get_text()))
        for li in sub.find_all("li"):
            a = li.find("a")
            if a is not None and li.find_parent("section") is sub:
                names.append(clean_text(a.get_text()))
        for tbl in sub.find_all("table"):
            for row in tbl.find_all("tr"):
                cell = row.find(["th", "td"])
                if cell is not None:
                    names.append(clean_text(cell.get_text(" ")))
        for n in names:
            cid = reg.resolve(n)
            if cid:
                out.append(StatusRecord(raw_name=n, party=party, status=st, candidate_id=cid,
                                        evidence=f"Wikipedia: listed under “{clean_text(h.get_text())}”", source_url=url))
    # When a name appears under two headings (e.g. moved from interest to declined), the stronger wins.
    rank = {"declared": 3, "withdrawn": 4, "declined": 2, "potential": 1}
    best: dict[str, StatusRecord] = {}
    for r in out:
        if r.candidate_id not in best or rank[r.status] > rank[best[r.candidate_id].status]:
            best[r.candidate_id] = r
    return list(best.values())


def scrape(reg: Registry) -> ScrapeResult:
    cfg = sources_cfg()["status"]
    res = ScrapeResult(SOURCE_ID)
    for party, title in cfg["pages"].items():
        r = fetch(f"https://en.wikipedia.org/api/rest_v1/page/html/{title}", source_id=SOURCE_ID, cache_s=600)
        res.bytes += len(r.content)
        res.records.extend(parse_candidates_section(r.text, party, f"https://en.wikipedia.org/wiki/{title}#Candidates", reg))
    return res
