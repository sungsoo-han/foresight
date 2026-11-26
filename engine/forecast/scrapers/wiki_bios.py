"""S12. Wikipedia bios: summary extract, photo URL, page URL. Batched through the Action API (20 titles a call)
instead of one REST summary call per person, to stay polite under the 3 s per-host gap."""
from __future__ import annotations

from ..candidates import Candidate
from .base import get_json
from .records import BioRecord, ScrapeResult

SOURCE_ID = "wiki_bios"
API = "https://en.wikipedia.org/w/api.php"


def parse_batch(payload: dict, by_title: dict[str, str]) -> list[BioRecord]:
    q = payload.get("query", {})
    alias = {}
    for k in ("normalized", "redirects"):
        for r in q.get(k, []):
            alias[r["to"]] = alias.get(r["from"], r["from"])
    out = []
    for p in q.get("pages", []):
        if p.get("missing"):
            continue
        title = p["title"]
        orig = alias.get(title, title)
        orig = alias.get(orig, orig)
        cid = by_title.get(orig.replace(" ", "_")) or by_title.get(title.replace(" ", "_"))
        if not cid:
            continue
        out.append(BioRecord(candidate_id=cid, title=title, extract=(p.get("extract") or "").strip(),
                             thumbnail_url=(p.get("thumbnail") or {}).get("source"), page_url=p.get("fullurl")))
    return out


def scrape(cands: list[Candidate]) -> ScrapeResult:
    res = ScrapeResult(SOURCE_ID)
    by_title = {c.wikipedia_title: c.id for c in cands if c.wikipedia_title}
    titles = list(by_title)
    for i in range(0, len(titles), 20):
        chunk = titles[i:i + 20]
        payload = get_json(API, source_id=SOURCE_ID, params={
            "action": "query", "format": "json", "formatversion": "2", "redirects": "1",
            "prop": "extracts|pageimages|info", "exintro": "1", "explaintext": "1", "exlimit": "20",
            "piprop": "thumbnail", "pithumbsize": "640", "inprop": "url", "titles": "|".join(chunk)})
        res.records.extend(parse_batch(payload, by_title))
    return res
