"""S11. Running status from Wikipedia's primaries pages ("Candidates" section) plus FEC filings.
Clear, sourced status changes apply automatically on refresh (and revert automatically if a candidate re-enters);
uncertain or conflicting entries produce a deep-linked notice for human review."""
from __future__ import annotations

import re
from urllib.parse import quote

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

_DISPUTE_RX = re.compile(
    r"\b(?:citation needed|better source needed|dubious|verification needed|failed verification|disputed|unreliable source)\b",
    re.I,
)
_AMBIGUOUS_DECLINE_RX = re.compile(
    r"\b(?:has not ruled out|not ruled out|may reconsider|might reconsider|considering a run|unclear whether|rumored)\b",
    re.I,
)


def _status_for(heading: str) -> str | None:
    for rx, st in SECTION_STATUS:
        if rx.search(heading):
            return st
    return None


def _plain_text(el) -> str:
    """Visible text with footnote superscripts ([95], [a]) removed and whitespace collapsed."""
    parts = [str(node) for node in el.descendants if isinstance(node, str) and node.find_parent("sup") is None]
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def _text_snippet(el, max_words: int = 6) -> str:
    """Short leading snippet of a list item or table row for a browser text-fragment link (#:~:text=)."""
    txt = _plain_text(el)
    head = re.split(r"\s*[\(;]", txt, maxsplit=1)[0].strip(" ,.;:")
    words = head.split()
    if len(words) < 2:
        words = txt.split()
    if len(words) > max_words:
        words = words[:max_words]
    return " ".join(words).rstrip(" ,.;:")


def _has_citation(el) -> bool:
    if el.find("sup", class_="mw-ref") or el.find("sup", class_="reference"):
        return True
    if el.find(attrs={"rel": "dc:references"}):
        return True
    return any((a.get("href") or "").find("#cite_note") != -1 for a in el.find_all("a"))


def _uncertainty(el, raw_name: str, st: str, page_party: str, cand_party: str | None) -> str:
    """Return a plain-English reason if a status entry should go to human review instead of auto-applying."""
    reasons: list[str] = []
    if len(raw_name.split()) < 2:
        reasons.append("matched by a single name only")
    if cand_party and cand_party != page_party:
        reasons.append("listed on a different party's primary page")
    if el is not None:
        raw_txt = el.get_text(" ", strip=True)
        if _DISPUTE_RX.search(raw_txt):
            reasons.append("marked as disputed or needing a better source on Wikipedia")
        if st in ("declined", "withdrawn"):
            if not _has_citation(el):
                reasons.append("no citation on Wikipedia")
            if _AMBIGUOUS_DECLINE_RX.search(_plain_text(el)):
                reasons.append("wording is ambiguous on Wikipedia")
    return "; ".join(reasons)


def _anchor_url(base_url: str, fallback_frag: str, section_id: str | None, item_id: str | None,
                snippet: str | None, before_section_lower: str) -> str:
    if item_id:
        return f"{base_url}#{quote(item_id, safe='_-.:')}"
    frag = quote(section_id, safe="_-.:") if section_id else fallback_frag
    if snippet and snippet.lower() not in before_section_lower:
        encoded = quote(snippet, safe="").replace("-", "%2D")
        return f"{base_url}#{frag}:~:text={encoded}" if frag else f"{base_url}#:~:text={encoded}"
    return f"{base_url}#{frag}" if frag else base_url


def _has_candidates_section(html: str) -> bool:
    soup = BeautifulSoup(html, "lxml")
    for sec in soup.find_all("section"):
        h = sec.find(["h2"], recursive=False) or sec.find("h2")
        if h and clean_text(h.get_text()) == "Candidates":
            return True
    return False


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
    base_url, _, fallback_frag = url.partition("#")
    full_lower = _plain_text(soup).lower()
    for sub in top.find_all("section"):
        h = sub.find(["h3", "h4"])
        if h is None or h.find_parent("section") is not sub:
            continue
        heading_text = clean_text(h.get_text())
        st = _status_for(heading_text)
        if st is None:
            continue
        section_id = h.get("id")
        sub_lower = _plain_text(sub).lower()
        pos = full_lower.find(sub_lower) if sub_lower else -1
        before_lower = full_lower[:pos] if pos >= 0 else ""
        matches: list[tuple[str, str | None, str | None, object]] = []
        # Declared / interest groups list people as sub-headings; declined lists them as bullet items.
        for hh in sub.find_all(["h4", "h5"]):
            parent_sec = hh.find_parent("section")
            matches.append((clean_text(hh.get_text()), hh.get("id"), None, parent_sec if parent_sec is not sub else None))
        for li in sub.find_all("li"):
            a = li.find("a")
            if a is not None and li.find_parent("section") is sub:
                matches.append((clean_text(a.get_text()), None, _text_snippet(li), li))
        for tbl in sub.find_all("table"):
            for row in tbl.find_all("tr"):
                cell = row.find(["th", "td"])
                if cell is not None:
                    matches.append((clean_text(cell.get_text(" ")), None, _text_snippet(row), row))
        for n, item_id, snippet, el in matches:
            cid = reg.resolve(n)
            if cid:
                cand = reg.get(cid)
                reason = _uncertainty(el, n, st, party, cand.party if cand else None)
                rec_url = _anchor_url(base_url, fallback_frag, section_id, item_id, snippet, before_lower)
                out.append(StatusRecord(raw_name=n, party=party, status=st, candidate_id=cid,
                                        evidence=f"Wikipedia: listed under “{heading_text}”", source_url=rec_url,
                                        confident=not reason, uncertainty_reason=reason))
    # When a name appears under two different statuses (e.g. both Expressed interest and Declined), keep the
    # stronger status but mark it uncertain so a human reviews it via the deep link.
    rank = {"declared": 3, "withdrawn": 4, "declined": 2, "potential": 1}
    seen_statuses: dict[str, set[str]] = {}
    best: dict[str, StatusRecord] = {}
    for r in out:
        seen_statuses.setdefault(r.candidate_id, set()).add(r.status)
        if r.candidate_id not in best or rank[r.status] > rank[best[r.candidate_id].status]:
            best[r.candidate_id] = r
    for cid, statuses in seen_statuses.items():
        if len(statuses) > 1:
            rec = best[cid]
            rec.confident = False
            conflict = "listed under multiple sections on Wikipedia"
            rec.uncertainty_reason = f"{rec.uncertainty_reason}; {conflict}" if rec.uncertainty_reason else conflict
    return list(best.values())


def scrape(reg: Registry) -> ScrapeResult:
    cfg = sources_cfg()["status"]
    res = ScrapeResult(SOURCE_ID)
    parsed_parties: list[str] = []
    for party, title in cfg["pages"].items():
        r = fetch(f"https://en.wikipedia.org/api/rest_v1/page/html/{title}", source_id=SOURCE_ID, cache_s=600)
        res.bytes += len(r.content)
        if _has_candidates_section(r.text):
            parsed_parties.append(party)
        res.records.extend(parse_candidates_section(r.text, party, f"https://en.wikipedia.org/wiki/{title}#Candidates", reg))
    res.meta["parsed_parties"] = parsed_parties
    return res
