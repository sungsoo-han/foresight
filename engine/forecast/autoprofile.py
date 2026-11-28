"""Automated candidate profiles: extractive and rule-based only, never written by an AI model (Samuel, Nov 25, 2026).

For every candidate (seed list and new names from the markets):
- identity: Wikipedia page + Wikidata item, found automatically (search + checks that it's a person in politics);
- summary: the opening sentences of their Wikipedia article, quoted;
- role and record: Wikidata "position held" (P39) with dates, put into fixed sentence templates;
- flags: ran nationally (Wikidata candidacies), won statewide in a swing state (positions held);
- issue evidence: sentences quoted verbatim from their Wikipedia articles (their own, "Political positions of…", and
  related articles found through Wikipedia's search) and from their official website's issues page, filed under the
  issues in content/issues.yaml. Votes and bills are added when a profile is shown (evidence.py), so they stay current.
Everything carries a link to where it was quoted from."""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional


from . import issues as I
from .candidates import Candidate, normalize_name
from .db import store
from .scrapers.base import get_json, get_mediawiki
from .scrapers.wikitables import STATES

log = logging.getLogger("foresight.autoprofile")
WP = "https://en.wikipedia.org/w/api.php"
WD = "https://www.wikidata.org/w/api.php"
SOURCE = "wiki_bios"
SWING = {"Arizona", "Georgia", "Michigan", "Nevada", "North Carolina", "Pennsylvania", "Wisconsin"}
PARTY_QID = {"Q29552": "D", "Q29468": "R"}
HUMAN, POLITICIAN, US_QID = "Q5", "Q82955", "Q30"
UNMATCHED_TTL = timedelta(days=7)
PROFILE_VERSION = 3          # bump when extraction/scoring changes: older stored profiles are rebuilt automatically
_BUILD_LOCK = threading.Lock()

POSITION_PRETTY = {
    "united states senator": "U.S. Senator",
    "member of the united states house of representatives": "U.S. Representative",
    "united states representative": "U.S. Representative",
    "united states secretary of state": "Secretary of State",
    "united states secretary of transportation": "Secretary of Transportation",
    "united states ambassador to japan": "Ambassador to Japan",
    "united states ambassador to the united nations": "Ambassador to the United Nations",
}


# ───────────────────────── fetch helpers (polite: shared per-host gap and cache) ─────────────────────────

def _wp(params: dict, cache_s: float = 86400) -> dict:
    return get_mediawiki(WP, source_id=SOURCE, cache_s=cache_s, params={"format": "json", "formatversion": "2", **params})


def _wd(params: dict, cache_s: float = 86400) -> dict:
    # Wikidata rate-limits bursts: one gentle retry, then give up on this person until the next weekly run.
    return get_mediawiki(WD, source_id=SOURCE, cache_s=cache_s, retries=[10], params={"format": "json", **params})


def _labels(qids: list[str]) -> dict[str, str]:
    """English names for Wikidata items, from a lasting local cache first (offices and elections repeat across
    candidates), then one batched request for anything new."""
    out: dict[str, str] = {}
    qids = [q for q in dict.fromkeys(qids) if q]
    if qids:
        rows = store.q(f"SELECT qid, label FROM wd_labels WHERE qid IN ({','.join('?' * len(qids))})", qids)
        out.update({r["qid"]: r["label"] for r in rows})
    qids = [q for q in qids if q not in out]
    for i in range(0, len(qids), 50):
        d = _wd({"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "props": "labels|descriptions", "languages": "en"})
        new = {}
        for q, e in (d.get("entities") or {}).items():
            new[q] = ((e.get("labels") or {}).get("en") or {}).get("value", "")
        out.update(new)
        with store.tx() as con:
            con.executemany("INSERT OR REPLACE INTO wd_labels(qid, label) VALUES (?,?)", list(new.items()))
    return out


def _claim_ids(entity: dict, prop: str) -> list[str]:
    out = []
    for s in (entity.get("claims") or {}).get(prop, []):
        v = (s.get("mainsnak") or {}).get("datavalue", {}).get("value")
        if isinstance(v, dict) and v.get("id"):
            out.append(v["id"])
        elif isinstance(v, str):
            out.append(v)
    return out


# ───────────────────────── batched Wikidata facts (query service: 2 requests for everyone) ─────────────────────────

SPARQL = "https://query.wikidata.org/sparql"


def _sparql(query: str) -> list[dict]:
    d = get_json(SPARQL, source_id=SOURCE, cache_s=86400, retries=[20],
                 params={"query": query, "format": "json"}, headers={"Accept": "application/sparql-results+json"})
    return (d.get("results") or {}).get("bindings", [])


def _q(b: dict, k: str) -> Optional[str]:
    v = (b.get(k) or {}).get("value")
    return v.rsplit("/", 1)[-1] if v and v.startswith("http://www.wikidata.org/entity/") else v


def facts_for(qids: list[str]) -> dict[str, dict]:
    """Everything the profiles need from Wikidata, for all candidates at once."""
    blank = lambda: {"P31": [], "P106": [], "P102": [], "P1157": [], "P856": [], "P27": [], "P570": [], "elections": {}, "label": "", "desc": "", "p39": []}  # noqa: E731
    out: dict[str, dict] = {q: blank() for q in qids}
    for i in range(0, len(qids), 80):
        chunk = qids[i:i + 80]
        values = " ".join(f"wd:{q}" for q in chunk)
        unions = " UNION ".join(f'{{ ?item wdt:{pp} ?val . BIND("{pp}" AS ?prop) }}' for pp in ("P31", "P106", "P102", "P1157", "P3602", "P856", "P27", "P570"))
        for b in _sparql(f"""SELECT ?item ?prop ?val ?valLabel ?itemLabel ?itemDescription WHERE {{
              VALUES ?item {{ {values} }} {unions}
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
            q, prop, val = _q(b, "item"), (b.get("prop") or {}).get("value"), _q(b, "val")
            f = out.setdefault(q, blank())
            f["label"] = f["label"] or (b.get("itemLabel") or {}).get("value", "")
            f["desc"] = f["desc"] or (b.get("itemDescription") or {}).get("value", "")
            if not val:
                continue
            if prop == "P3602":
                f["elections"][val] = (b.get("valLabel") or {}).get("value", "")
            elif val not in f[prop]:
                f[prop].append(val)
        for b in _sparql(f"""SELECT ?item ?pos ?posLabel ?start ?end ?district ?districtLabel ?rank WHERE {{
              VALUES ?item {{ {values} }}
              ?item p:P39 ?st . ?st ps:P39 ?pos ; wikibase:rank ?rank .
              OPTIONAL {{ ?st pq:P580 ?start }} OPTIONAL {{ ?st pq:P582 ?end }}
              OPTIONAL {{ ?st pq:P768 ?district }}
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
            q = _q(b, "item")
            if q in out and not (b.get("rank") or {}).get("value", "").endswith("DeprecatedRank"):
                out[q]["p39"].append({"pos_label": (b.get("posLabel") or {}).get("value", ""),
                                      "district_label": (b.get("districtLabel") or {}).get("value", ""),
                                      "start": _year((b.get("start") or {}).get("value")), "end": _year((b.get("end") or {}).get("value"))})
    return out


def qids_for_titles(titles: list[str]) -> dict[str, str]:
    """Wikipedia title → Wikidata id, 50 titles per request (follows redirects)."""
    out: dict[str, str] = {}
    titles = [t for t in dict.fromkeys(titles) if t]
    for i in range(0, len(titles), 50):
        chunk = titles[i:i + 50]
        d = _wp({"action": "query", "prop": "pageprops", "ppprop": "wikibase_item", "redirects": "1", "titles": "|".join(chunk)})
        q = d.get("query") or {}
        hop = {n["from"]: n["to"] for n in q.get("normalized", [])}
        hop.update({r["from"]: r["to"] for r in q.get("redirects", [])})
        ids = {p["title"]: (p.get("pageprops") or {}).get("wikibase_item") for p in q.get("pages", []) if not p.get("missing")}
        for t in chunk:
            cur = t.replace("_", " ")
            for _ in range(3):
                cur = hop.get(cur, cur)
            if ids.get(cur):
                out[t] = ids[cur]
    return out


# ───────────────────────── identity ─────────────────────────

def _accept(c: Candidate, title: str, qid: str, f: dict, seeded: bool, *, allow_nonpolitical: bool = False) -> bool:
    if HUMAN not in f["P31"]:
        return False
    if seeded:
        return True
    political = bool(POLITICIAN in f["P106"] or f["p39"] or f["elections"])
    raw = f["label"] if f["label"] and not re.fullmatch(r"Q\d+", f["label"]) else title.replace("_", " ")
    label = re.sub(r"\s*\(.*?\)\s*$", "", raw)        # "John McEntee (political aide)" → "John McEntee"
    lp, cp = normalize_name(label).split(), normalize_name(c.name).split()
    parties = {PARTY_QID[p] for p in f["P102"] if p in PARTY_QID}
    if c.party in ("D", "R") and parties and c.party not in parties:
        return False
    if political:
        return bool(lp and cp and lp[-1] == cp[-1])
    if not allow_nonpolitical or f.get("P570"):
        return False
    full_name_ok = bool(lp and cp and (lp == cp or (len(lp) >= 2 and len(cp) >= 2 and lp[0] == cp[0] and lp[-1] == cp[-1])))
    american = c.party in parties or US_QID in f.get("P27", []) or bool(re.search(r"\b(american|u\.s\.|united states)\b", f.get("desc") or "", re.I))
    return full_name_ok and american


def _store_identity(c: Candidate, title: str, qid: str, f: dict, seeded: bool) -> dict:
    row = {"candidate_id": c.id, "wikipedia_title": title, "wikidata_id": qid,
           "bioguide_id": next(iter(f["P1157"]), None), "confidence": "seed" if seeded else "matched",
           "checked_at": store.now_iso()}
    with store.tx() as con:
        con.execute("INSERT OR REPLACE INTO identities VALUES (?,?,?,?,?,?)", tuple(row.values()))
    return row


def _store_unmatched_identity(c: Candidate) -> None:
    with store.tx() as con:
        con.execute("INSERT OR REPLACE INTO identities VALUES (?,?,?,?,?,?)",
                    (c.id, None, None, None, "unmatched", store.now_iso()))


def _is_recently_unmatched(row: Any, now: Optional[datetime] = None) -> bool:
    if row["wikidata_id"] or row["confidence"] != "unmatched":
        return False
    checked = store.parse_iso(row["checked_at"])
    if checked is None:
        return False
    return ((now or datetime.now(timezone.utc)) - checked) < UNMATCHED_TTL


def resolve_identity(c: Candidate) -> Optional[dict]:
    """Find one candidate's Wikipedia page and Wikidata item (used for new names during the bios step)."""
    cached = store.q1("SELECT * FROM identities WHERE candidate_id=?", (c.id,))
    if cached and cached["wikidata_id"]:
        return dict(cached)
    if cached and not c.wikipedia_title and _is_recently_unmatched(cached):
        return None
    return resolve_identities([c]).get(c.id)


def resolve_identities(cands: list[Candidate]) -> dict[str, dict]:
    """Identities for many candidates with a handful of requests: one batch of Wikipedia page → Wikidata ids, a
    Wikipedia search only for names without a page, then one batched Wikidata facts query to check them."""
    out: dict[str, dict] = {}
    rows = store.q("SELECT * FROM identities")
    known = {r["candidate_id"]: dict(r) for r in rows if r["wikidata_id"]}
    unmatched = {r["candidate_id"] for r in rows if _is_recently_unmatched(r)}
    todo = [c for c in cands if c.id not in known and (c.wikipedia_title or c.id not in unmatched)]
    out.update({c.id: known[c.id] for c in cands if c.id in known})
    if not todo:
        return out
    options: dict[str, list[str]] = {}
    for c in todo:
        if c.wikipedia_title:
            options[c.id] = [c.wikipedia_title]
        else:
            d = _wp({"action": "query", "list": "search", "srsearch": c.name, "srlimit": "5", "srnamespace": "0"})
            options[c.id] = [h["title"].replace(" ", "_") for h in (d.get("query") or {}).get("search", [])]
    t2q = qids_for_titles([t for ts in options.values() for t in ts])
    facts = facts_for(list(dict.fromkeys(t2q.values())))
    for c in todo:
        seeded = bool(c.wikipedia_title)
        matched = False
        for allow_nonpolitical in ((False,) if seeded else (False, True)):
            for t in options[c.id]:
                q = t2q.get(t)
                if q and q in facts and _accept(c, t, q, facts[q], seeded, allow_nonpolitical=allow_nonpolitical):
                    out[c.id] = _store_identity(c, t, q, facts[q], seeded)
                    matched = True
                    break
            if matched:
                break
        if not matched:
            _store_unmatched_identity(c)
    return out


# ───────────────────────── Wikidata facts → templates ─────────────────────────

def _year(t: Optional[str]) -> Optional[int]:
    m = re.match(r"[+-]?(\d{4})", t or "")
    return int(m.group(1)) if m else None


def _pretty_position(label: str) -> str:
    return POSITION_PRETTY.get(label.lower(), label[:1].upper() + label[1:])


def _state_in(label: str) -> Optional[str]:
    for s in sorted(STATES, key=len, reverse=True):
        if s in label:
            return s
    return None


def offices(f: dict) -> list[dict]:
    """Positions held, merged across consecutive terms: [{label, state, start, end}] newest first."""
    merged: dict[tuple, dict] = {}
    for r in f["p39"]:
        label = _pretty_position(r["pos_label"]) if r["pos_label"] and not re.match(r"^Q\d+$", r["pos_label"]) else ""
        if not label:
            continue
        state = _state_in(r["district_label"] or "") or _state_in(label)
        m = merged.setdefault((label, state), {"label": label, "state": state, "start": r["start"], "end": r["end"], "open": False})
        if r["start"] and (m["start"] is None or r["start"] < m["start"]):
            m["start"] = r["start"]
        if r["end"] is None:
            m["open"] = True
        elif m["end"] is None or r["end"] > m["end"]:
            m["end"] = r["end"]
    out = [o for o in merged.values() if not re.search(r"-elect\b|\belect$", o["label"], re.I)]
    if any(o["start"] for o in out):          # undated, generic entries ("Justice minister") are Wikidata noise
        out = [o for o in out if o["start"]]
    for o in out:
        if o["open"]:
            o["end"] = None
    # Drop vague duplicates ("Vice president" with no dates when "Vice President of the United States" is listed).
    out = [o for o in out if o["start"] or not any(p is not o and o["label"].lower() in p["label"].lower() for p in out)]
    out.sort(key=lambda o: (o["end"] is None, o["start"] or 0), reverse=True)
    return out


def office_text(o: dict) -> str:
    name = o["label"]
    if o["state"] and o["state"] not in name:
        name = f"{name}, {o['state']}"
    span = f"{o['start']}–{'present' if o['end'] is None else o['end']}" if o["start"] else ""
    return f"{name} ({span})" if span else name


# ───────────────────────── Wikipedia text → quoted evidence ─────────────────────────
#
# What changed in profile version 3 (the old code matched one heading's own text and kept the first sentence):
#   - a heading that matches an issue brings its subsections with it;
#   - country and topic headings map to issues ("China" → War & alliances, "Israel" → Israel & Gaza);
#   - related articles (Political positions of…, Governorship of…, Tenure of… as…, … presidential campaign) are found
#     through Wikipedia's search and read as well;
#   - every candidate sentence is ranked (is it in a section about the issue, does it state a position, does a rubric
#     rule recognise it) and the best ones are kept, without near-duplicates.

SENT = re.compile(r"(?<=[.!?])[\"”’)]*\s+(?=[A-Z\"“(])")
ABBREV = re.compile(r"(?:\b(?:U\.S|U\.K|U\.N|D\.C|Sen|Rep|Gov|Dr|Mr|Mrs|Ms|Jr|Sr|St|Inc|Co|Corp|No|vs|Lt|Gen|Col|Rev|Prof|Pres|Atty|Sgt|Capt|Ft|Mt)|\b[A-Z])\.$")
# Sentences that state a position (preferred when quoting).
STANCE_VERB = re.compile(r"\b(support(s|ed|ing)?|oppos(es|ed|ing)|favou?r(s|ed)?|back(s|ed)|vot(ed|es)|called for|calls for|"
                         r"propos(ed|es)|pledg(ed|es)|wants?|advocat(es|ed)|endors(es|ed)|criticiz(es|ed)|criticis(es|ed)|"
                         r"has said|said (he|she|they)|introduced|sponsored|co-?sponsored|signed|vetoed|believes?|argued|"
                         r"condemned|praised|defended|urged|promised|vowed|rejected|described)\b", re.I)
SAID = re.compile(r"\b(said|says|called|argued|wrote|stated|told|described|declared|announced)\b", re.I)
OTHER_PERSON = re.compile(r"\b[A-Z][a-z]+ (?:[A-Z]\. )?[A-Z][a-z]{2,}")      # "David M. McIntosh", "Bernie Sanders"
# A sentence that leads with what someone else said or did about them ("Critics said…", "Trump has criticized…").
OUTSIDE_VOICE = re.compile(r"^(?:(The|A|An|Some|Many|Several|These|Those|Critics|Opponents|Supporters|Republicans|Democrats|Conservatives|Progressives|Activists)\b[^,.;]{0,60}?|"
                           r"([A-Z][A-Za-z]+) (?:has |had |also |later |repeatedly |again |then |in \d{4} )*)"
                           r"\b(criticiz|criticis|accus|said|argued|claim|mention|call|describ|prais|attack|blam|alleg|characteriz|wrote|sued|"
                           r"threaten|condemn|respond|denounc|mock|suggest|urg|demand|noted|report|found|rated|observ|interpret)\w*")
PRONOUN_START = re.compile(r"^(He|She|They|His|Her|Their|As (a |an |the )?(governor|senator|mayor|congress\w+|representative|secretary|vice president|attorney general|candidate)|"
                           r"(In|On|During|By|After|Since|Following) [^,]{2,40}, (he|she|they))\b")


def split_sentences(text: str) -> list[str]:
    """Sentences of a paragraph, without breaking after "U.S.", "Sen." or an initial."""
    out: list[str] = []
    for part in SENT.split(text):
        part = part.strip()
        if not part:
            continue
        if out and ABBREV.search(out[-1]):
            out[-1] = out[-1] + " " + part
        else:
            out.append(part)
    return out


def _sections(text: str) -> list[dict]:
    """Plain-text extract with == headings == → [{level, heading, text}] (the lead is level 0)."""
    out = [{"level": 0, "heading": "", "text": ""}]
    for line in text.splitlines():
        m = re.match(r"^(=+)\s*(.*?)\s*=+$", line.strip())
        if m:
            out.append({"level": len(m.group(1)) - 1, "heading": m.group(2), "text": ""})
        else:
            out[-1]["text"] += line + "\n"
    for s in out:
        s["text"] = re.sub(r"\s+", " ", s["text"]).strip()
    return out


def _first_sentences(text: str, n: int = 2, max_len: int = 320, prefer_stance: bool = False) -> str:
    parts = [p for p in split_sentences(text) if p.strip()]
    if prefer_stance:
        stated = [p for p in parts if STANCE_VERB.search(p)]
        if stated:
            parts = stated
    out = ""
    for p in parts[:n]:
        if out and len(out) + len(p) > max_len:
            break
        out = (out + " " + p).strip()
    return out[:max_len].rstrip()


def _anchor(heading: str) -> str:
    return heading.replace(" ", "_")


def _page(title: str) -> tuple[str, list[dict]]:
    """(resolved title, sections) of one article; ("", []) if there is no such page."""
    d = _wp({"action": "query", "prop": "extracts", "explaintext": "1", "exsectionformat": "wiki", "redirects": "1",
             "titles": title}, cache_s=7 * 86400)
    page = ((d.get("query") or {}).get("pages") or [{}])[0]
    if page.get("missing") or not page.get("extract"):
        return "", []
    return page.get("title", title).replace(" ", "_"), _sections(page["extract"])


def related_titles(title: str) -> list[str]:
    """Other articles about this person's politics, found by title through Wikipedia's search (nothing is guessed:
    a title is kept only if it fits one of the patterns in content/issues.yaml)."""
    name = re.sub(r"\s*\(.*?\)\s*$", "", title.replace("_", " ")).strip()
    d = _wp({"action": "query", "list": "search", "srsearch": f'intitle:"{name}"', "srlimit": "50", "srnamespace": "0"},
            cache_s=7 * 86400)
    hits = [h["title"] for h in (d.get("query") or {}).get("search", [])]
    out: list[str] = []
    for pat in I.related_patterns(name):
        for h in hits:
            if pat.match(h) and h.replace(" ", "_") not in out and h.replace(" ", "_") != title:
                out.append(h.replace(" ", "_"))
    return out[:int(I.config().get("max_related", 4))]


def wiki_pages(title: str) -> list[dict]:
    """Every article read for one person: [{title, sections, biography}] with the politics articles first."""
    pages = []
    for t in related_titles(title):
        resolved, secs = _page(t)
        if resolved and secs and resolved != title and all(p["title"] != resolved for p in pages):
            pages.append({"title": resolved, "sections": secs, "biography": False})
    resolved, secs = _page(title)
    if secs:
        pages.append({"title": resolved or title, "sections": secs, "biography": True})
    return pages


def _annotate(secs: list[dict], biography: bool) -> list[dict]:
    """Mark each section with the issues its heading (or a parent heading) is about, so subsections count."""
    text_issues = [i for i in I.all_issues() if i.text]
    skip, skip_bio = I.skip_headings(), I.skip_in_biography()
    stack: list[dict] = []
    out = []
    for s in secs:
        while stack and stack[-1]["level"] >= s["level"]:
            stack.pop()
        parent = stack[-1] if stack else None
        h = s["heading"]
        skipped = bool(parent and parent["skip"]) or bool(h and any(skip.match(part.strip()) for part in re.split(r",| and ", h))) or bool(biography and s["level"] == 1 and skip_bio.match(h))
        own = {i.id: i.sub_for(h) for i in text_issues if h and i.headings is not None and i.headings.search(h)}
        if own:
            strong = own
        else:               # no issue named in this heading: it belongs to whatever its parent is about
            strong = dict(parent["strong"]) if parent else {}
            for iid in strong:
                strong[iid] = I.by_id()[iid].sub_for(h) or strong[iid]
        broad = {i.id for i in text_issues if h and i.broad is not None and i.broad.search(h)} | (parent["broad"] if parent else set())
        node = {**s, "skip": skipped, "strong": strong, "broad": broad - set(strong)}
        stack.append(node)
        out.append(node)
    return out


def _clean_quote(x: str) -> Optional[str]:
    """A sentence fit to quote on its own: whole, not a fragment, quotation marks balanced."""
    x = x.strip()
    if not (40 <= len(x) <= 320) or not re.match(r"^[\"“(]?[A-Z0-9]", x) or not re.search(r"[.!?][\"”’)]*$", x):
        return None
    if x.count('"') % 2 or x.count("“") != x.count("”") or "..." in x or "…" in x or x.count("(") != x.count(")"):
        return None
    return x


def _words(x: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", x.lower()))


def quotes_from(pages: list[dict], surname: str = "") -> dict[str, list[dict]]:
    """For each issue, the best sentences to quote, best first: [{kind, text, source, url, sub, rank}]."""
    from .evidence import MAX_QUOTES, text_score
    sur = surname.lower()
    text_issues = [i for i in I.all_issues() if i.text]
    skip_sent = I.skip_sentences()
    found: dict[str, list[dict]] = {i.id: [] for i in text_issues}
    for order, page in enumerate(pages):
        base = f"https://en.wikipedia.org/wiki/{page['title']}"
        for s in _annotate(page["sections"], page["biography"]):
            if s["skip"] or not s["text"]:
                continue
            link = f"{base}#{_anchor(s['heading'])}" if s["heading"] else base
            for raw in split_sentences(s["text"]):
                x = _clean_quote(raw)
                if x is None or skip_sent.search(x):
                    continue
                low = x.lower()
                stated = bool(STANCE_VERB.search(x)) or bool(sur and sur in low and SAID.search(x))
                about = bool(sur and sur in low) or bool(PRONOUN_START.match(x))
                if not about:       # evidence has to be about the person, not about a bill, a rival or the weather
                    continue
                ov = OUTSIDE_VOICE.match(x)
                if ov and (ov.group(1) or (ov.group(2) and ov.group(2).lower() not in (sur, "he", "she", "they"))):
                    continue
                # The candidate as the object of someone's verdict ("groups criticized Whitmer for…") is not their view.
                if sur and re.search(r"\b(criticiz|criticis|accus|attack|blam|sued|condemn|denounc|prais|urg|rebuk|slamm|call(ed|s) on)\w*\s+(?:\w+\s+){0,3}?"
                                     + re.escape(sur) + r"\b", low):
                    continue
                # Someone else named before them ("David McIntosh praised Rubio's plan") is that person's view, not theirs.
                other = OTHER_PERSON.search(x)
                if other and sur and sur in low and other.start() < low.index(sur) and sur not in other.group(0).lower():
                    continue
                for iss in text_issues:
                    kw = bool(iss.sentences is not None and iss.sentences.search(x))
                    single = iss.id in s["strong"] and len(s["strong"]) == 1
                    shared = (iss.id in s["strong"] and not single) or iss.id in s["broad"]
                    if not (single or kw):
                        continue
                    pole, rule_sub = text_score(iss.id, x)
                    rule = pole is not None
                    if single:      # in a section about the issue: it must name the issue or be recognised by a rule
                        ok = kw or rule
                    elif shared:
                        ok = kw and (stated or rule)
                    else:           # a sentence elsewhere in the article: it must name the issue and state a position;
                        ok = kw and stated and (rule or not s["strong"]) and len(x) <= 240   # short and plain, or not at all
                    if not ok:
                        continue
                    # A sentence that is really about a narrower issue is left to that issue.
                    if not kw and any((o := I.by_id().get(y)) is not None and o.sentences is not None and o.sentences.search(x)
                                      for y in iss.yield_to):
                        continue
                    rank = 3 * single + 2 * shared + 2 * stated + 3 * rule + kw + (0 if page["biography"] else 1)
                    sub = rule_sub or s["strong"].get(iss.id) or iss.sub_for(x)
                    found[iss.id].append({"kind": "reported", "text": x, "source": "Wikipedia", "url": link, "sub": sub,
                                          "rank": rank, "_order": order})
    out: dict[str, list[dict]] = {}
    for iid, cands in found.items():
        cands.sort(key=lambda q: (-q["rank"], q["_order"]))
        kept: list[dict] = []
        seen: list[set[str]] = []
        for q in cands:
            w = _words(q["text"])
            if any(len(w & o) / max(1, len(w | o)) > 0.6 for o in seen):
                continue
            seen.append(w)
            kept.append({k: v for k, v in q.items() if k != "_order"})
            if len(kept) >= MAX_QUOTES:
                break
        if kept:
            out[iid] = kept
    return out


# ───────────────────────── build ─────────────────────────

def build(c: Candidate, ident: Optional[dict] = None, f: Optional[dict] = None) -> Optional[dict]:
    ident = ident or resolve_identity(c)
    if not ident:
        return None
    qid, title = ident["wikidata_id"], ident["wikipedia_title"]
    f = f or facts_for([qid]).get(qid) or {"p39": [], "elections": {}, "desc": "", "P856": []}
    desc = f.get("desc", "")
    offs = offices(f)
    current = [o for o in offs if o["end"] is None]
    elections = f.get("elections", {})
    ran_national = any("presidential" in (l or "").lower() for l in elections.values())
    swing = next((o["state"] for o in offs if o["state"] in SWING and re.search(r"senator|governor", o["label"], re.I)), None)
    bio = store.q1("SELECT extract, page_url FROM wiki_bios WHERE candidate_id=?", (c.id,))
    if not bio or not bio["extract"]:
        d = _wp({"action": "query", "prop": "extracts|info", "exintro": "1", "explaintext": "1", "inprop": "url",
                 "redirects": "1", "titles": title}, cache_s=7 * 86400)
        p = ((d.get("query") or {}).get("pages") or [{}])[0]
        bio = {"extract": p.get("extract", ""), "page_url": p.get("fullurl")}
    wp_url = bio["page_url"] or f"https://en.wikipedia.org/wiki/{title}"
    wd_url = f"https://www.wikidata.org/wiki/{qid}"
    surname = normalize_name(c.name).split()[-1] if c.name else ""
    pages = wiki_pages(title)
    quotes = quotes_from(pages, surname)
    site_url = next(iter(f.get("P856") or []), None)
    site_host = None
    if site_url:
        from .scrapers import official_site
        try:                        # an official site that is down, blocks robots or has no issues page adds nothing
            for iid, items in official_site.plans(site_url).items():
                quotes[iid] = items + quotes.get(iid, [])
                site_host = official_site.host(site_url)
        except Exception as e:
            log.info("official site for %s skipped: %s", c.id, e)
    today = date.today().isoformat()
    stances = {iid: {"quotes": q, "as_of": today} for iid, q in quotes.items() if q}
    sources = [{"label": "Wikipedia", "url": wp_url}, {"label": "Wikidata", "url": wd_url}]
    for pg in pages:
        if not pg["biography"]:
            sources.append({"label": "Wikipedia: " + pg["title"].replace("_", " "), "url": f"https://en.wikipedia.org/wiki/{pg['title']}"})
    if site_host:
        sources.append({"label": f"Official website ({site_host})", "url": site_url})
    role = (office_text(current[0]).split(" (")[0] if current else None) or c.role or (desc[:1].upper() + desc[1:] if desc else "")
    record = ("Offices held: " + "; ".join(office_text(o) for o in offs[:5]) + ". [2]") if offs else None
    return {
        "id": c.id, "origin": "automated", "version": PROFILE_VERSION, "generated_at": store.now_iso(),
        "intro": (re.sub(r"\s+", " ", _first_sentences(bio["extract"], 2, 400)).replace(" ,", ",").strip() + " [1]")
                 if bio and bio["extract"] else None,
        "current_role": role, "record": record,
        "beliefs": [],              # no paraphrased "beliefs": only verbatim, linked quotes appear in automated profiles
        "flags": {"never_national_campaign": not ran_national, **({"won_swing_state": swing} if swing else {})},
        "sources": sources, "stances": stances, "wikidata_id": qid, "wikipedia_title": title,
        "pages": [pg["title"] for pg in pages], "official_site": site_url, "description": desc,
    }


def refresh_all(cands: list[Candidate]) -> int:
    """Build profiles in order: identities and Wikidata facts for everyone in a few batched requests, then one or two
    Wikipedia requests per person for the quotes. On a rate limit, stop and leave the rest for the next run (the
    refresh re-triggers this within the hour while anyone is still missing a profile)."""
    if not _BUILD_LOCK.acquire(blocking=False):      # already building (startup and a refresh can both ask)
        return 0
    try:
        return _refresh_all(cands)
    finally:
        _BUILD_LOCK.release()


def is_building() -> bool:
    """True while a background thread is actively building automated profiles."""
    return _BUILD_LOCK.locked()


def stale(cands: list[Candidate]) -> list[Candidate]:
    """Candidates with no automated profile, or one built by an older version of the rules
    (excluding names whose recent identity lookup found no match)."""
    have = {r["candidate_id"]: r["json"] for r in store.q("SELECT candidate_id, json FROM auto_profiles")}
    unmatched = {r["candidate_id"] for r in store.q("SELECT * FROM identities WHERE wikidata_id IS NULL")
                 if _is_recently_unmatched(r)}
    out = []
    for c in cands:
        if c.id in unmatched and not c.wikipedia_title:
            continue
        j = have.get(c.id)
        if j is None or json.loads(j).get("version", 1) < PROFILE_VERSION:
            out.append(c)
    return out


def _refresh_all(cands: list[Candidate]) -> int:
    n = 0
    try:
        idents = resolve_identities(cands)
        facts = facts_for([i["wikidata_id"] for i in idents.values()])
    except Exception as e:
        log.warning("identity/facts batch failed: %s", e)
        return 0
    pauses = 0
    for c in cands:
        if c.id not in idents:
            continue
        p = None
        for attempt in range(2):
            try:
                p = build(c, idents[c.id], facts.get(idents[c.id]["wikidata_id"]))
                break
            except Exception as e:  # one person's page shouldn't stop the rest…
                log.warning("auto profile for %s failed: %s", c.id, e)
                if "429" not in str(e):
                    break
                # …a rate limit means: back off for two minutes, then carry on (up to 3 pauses per run; whatever
                # is left is picked up by the next refresh within the hour).
                pauses += 1
                if pauses > 3:
                    return n
                time.sleep(120)
        if p is None:
            continue
        if p:
            with store.tx() as con:
                con.execute("INSERT OR REPLACE INTO auto_profiles(candidate_id, json, generated_at) VALUES (?,?,?)",
                            (c.id, json.dumps(p), p["generated_at"]))
            n += 1
    return n


def get(cid: str) -> Optional[dict]:
    r = store.q1("SELECT json FROM auto_profiles WHERE candidate_id=?", (cid,))
    return json.loads(r["json"]) if r else None
