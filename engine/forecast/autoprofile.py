"""Automated candidate profiles: extractive and rule-based only, never written by an AI model (Samuel, Nov 25, 2026).

For every candidate (seed list and new names from the markets):
- identity: Wikipedia page + Wikidata item, found automatically (search + checks that it's a person in politics);
- summary: the opening sentences of their Wikipedia article, quoted;
- role and record: Wikidata "position held" (P39) with dates, put into fixed sentence templates;
- flags: ran nationally (Wikidata candidacies), won statewide in a swing state (positions held);
- issue stances: sentences quoted verbatim from their "Political positions" article or section, mapped to the 12
  issues by keyword rules; compass scores from content/rubric_rules.yaml (rules, not inference).
Everything carries a link to where it was quoted from."""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import date
from typing import Any, Optional

import yaml

from .candidates import Candidate, normalize_name
from .db import store
from .paths import CONTENT_DIR
from .scrapers.base import get_json
from .scrapers.wikitables import STATES

log = logging.getLogger("foresight.autoprofile")
WP = "https://en.wikipedia.org/w/api.php"
WD = "https://www.wikidata.org/w/api.php"
SOURCE = "wiki_bios"
SWING = {"Arizona", "Georgia", "Michigan", "Nevada", "North Carolina", "Pennsylvania", "Wisconsin"}
PARTY_QID = {"Q29552": "D", "Q29468": "R"}
HUMAN, POLITICIAN = "Q5", "Q82955"
PROFILE_VERSION = 2          # bump when extraction/scoring changes: older stored profiles are rebuilt automatically
_BUILD_LOCK = threading.Lock()

ISSUE_KEYWORDS = {
    "abortion": ["abortion", "reproductive", "roe v"],
    "immigration": ["immigration", "border", "migrant", "deport", "asylum"],
    "guns": ["gun", "firearm", "second amendment"],
    "health": ["health", "medicare", "medicaid", "affordable care", "obamacare", "drug pric", "insulin"],
    "climate": ["climate", "energy", "environment", "fossil", "oil"],
    "trade": ["trade", "tariff"],
    "foreign": ["foreign", "israel", "gaza", "ukraine", "russia", "china", "iran", "nato", "military", "defense", "defence", "venezuela"],
    "tech": ["technology", "artificial intelligence", "internet", "privacy", "social media", "big tech", "tech "],
    "crime": ["crime", "criminal justice", "police", "policing", "drug", "marijuana", "cannabis", "death penalty"],
    "education": ["education", "school", "student", "universit", "college"],
    "democracy": ["democracy", "election", "voting", "campaign finance", "ethics", "judiciary", "supreme court", "january 6", "stock trading"],
    "tax": ["tax", "fiscal", "budget", "spending", "economic polic", "economy", "deficit", "debt"],
}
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
    return get_json(WP, source_id=SOURCE, cache_s=cache_s, params={"format": "json", "formatversion": "2", **params})


def _wd(params: dict, cache_s: float = 86400) -> dict:
    # Wikidata rate-limits bursts: one gentle retry, then give up on this person until the next weekly run.
    return get_json(WD, source_id=SOURCE, cache_s=cache_s, retries=[10], params={"format": "json", **params})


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
    out: dict[str, dict] = {q: {"P31": [], "P106": [], "P102": [], "P1157": [], "elections": {}, "label": "", "desc": "", "p39": []}
                            for q in qids}
    for i in range(0, len(qids), 80):
        chunk = qids[i:i + 80]
        values = " ".join(f"wd:{q}" for q in chunk)
        unions = " UNION ".join(f'{{ ?item wdt:{pp} ?val . BIND("{pp}" AS ?prop) }}' for pp in ("P31", "P106", "P102", "P1157", "P3602"))
        for b in _sparql(f"""SELECT ?item ?prop ?val ?valLabel ?itemLabel ?itemDescription WHERE {{
              VALUES ?item {{ {values} }} {unions}
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
            q, prop, val = _q(b, "item"), (b.get("prop") or {}).get("value"), _q(b, "val")
            f = out.setdefault(q, {"P31": [], "P106": [], "P102": [], "P1157": [], "elections": {}, "label": "", "desc": "", "p39": []})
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

def _accept(c: Candidate, title: str, qid: str, f: dict, seeded: bool) -> bool:
    if HUMAN not in f["P31"]:
        return False
    if seeded:
        return True
    political = POLITICIAN in f["P106"] or f["p39"] or f["elections"]
    raw = f["label"] if f["label"] and not re.fullmatch(r"Q\d+", f["label"]) else title.replace("_", " ")
    label = re.sub(r"\s*\(.*?\)\s*$", "", raw)        # "John McEntee (political aide)" → "John McEntee"
    name_ok = normalize_name(label).split()[-1:] == normalize_name(c.name).split()[-1:]
    parties = {PARTY_QID[p] for p in f["P102"] if p in PARTY_QID}
    return bool(name_ok and political and (not parties or c.party in parties))


def _store_identity(c: Candidate, title: str, qid: str, f: dict, seeded: bool) -> dict:
    row = {"candidate_id": c.id, "wikipedia_title": title, "wikidata_id": qid,
           "bioguide_id": next(iter(f["P1157"]), None), "confidence": "seed" if seeded else "matched",
           "checked_at": store.now_iso()}
    with store.tx() as con:
        con.execute("INSERT OR REPLACE INTO identities VALUES (?,?,?,?,?,?)", tuple(row.values()))
    return row


def resolve_identity(c: Candidate) -> Optional[dict]:
    """Find one candidate's Wikipedia page and Wikidata item (used for new names during the bios step)."""
    cached = store.q1("SELECT * FROM identities WHERE candidate_id=?", (c.id,))
    if cached and cached["wikidata_id"]:
        return dict(cached)
    return resolve_identities([c]).get(c.id)


def resolve_identities(cands: list[Candidate]) -> dict[str, dict]:
    """Identities for many candidates with a handful of requests: one batch of Wikipedia page → Wikidata ids, a
    Wikipedia search only for names without a page, then one batched Wikidata facts query to check them."""
    out: dict[str, dict] = {}
    known = {r["candidate_id"]: dict(r) for r in store.q("SELECT * FROM identities WHERE wikidata_id IS NOT NULL")}
    todo = [c for c in cands if c.id not in known]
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
        for t in options[c.id]:
            q = t2q.get(t)
            if q and q in facts and _accept(c, t, q, facts[q], seeded):
                out[c.id] = _store_identity(c, t, q, facts[q], seeded)
                break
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


# ───────────────────────── Wikipedia text → quoted stances ─────────────────────────

SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(])")
# Sentences that state a position (preferred when quoting).
STANCE_VERB = re.compile(r"\b(support(s|ed)?|oppos(es|ed)|favou?r(s|ed)?|back(s|ed)|vot(ed|es)|called for|calls for|"
                         r"propos(ed|es)|pledg(ed|es)|wants?|advocat(es|ed)|endors(es|ed)|criticiz(es|ed)|criticis(es|ed)|"
                         r"has said|said (he|she|they)|introduced|sponsored|co-?sponsored|signed)\b", re.I)
# Stricter keywords for the fallback search outside issue-titled sections (generic words like "student" or "drug"
# matched unrelated sentences).
FALLBACK_KEYWORDS = {
    "abortion": ["abortion", "roe v"], "immigration": ["immigration", "border wall", "deport", "asylum", "undocumented"],
    "guns": ["gun", "firearm", "second amendment"], "health": ["health care", "healthcare", "medicare", "medicaid", "affordable care", "obamacare"],
    "climate": ["climate", "renewable", "fossil fuel", "clean energy"], "trade": ["tariff", "free trade", "trade deal", "trade agreement"],
    "foreign": ["foreign policy", "nato", "ukraine", "israel"], "tech": ["artificial intelligence", "big tech", "social media", "technology"],
    "crime": ["criminal justice", "policing", "police", "crime", "cannabis", "marijuana"],
    "education": ["education", "public school", "student loan", "student debt", "school choice"],
    "democracy": ["voting rights", "democracy", "campaign finance", "election", "supreme court"],
    "tax": ["tax", "budget", "deficit", "economic policy"],
}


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
    parts = [p for p in SENT.split(text) if p.strip()]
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


def positions_source(title: str) -> tuple[Optional[str], list[dict]]:
    """The positions article, or the main article's positions sections."""
    pos_title = f"Political_positions_of_{title}"
    d = _wp({"action": "query", "prop": "extracts", "explaintext": "1", "exsectionformat": "wiki", "redirects": "1",
             "titles": pos_title}, cache_s=7 * 86400)
    page = ((d.get("query") or {}).get("pages") or [{}])[0]
    if not page.get("missing") and page.get("extract"):
        return page["title"].replace(" ", "_"), [s for s in _sections(page["extract"]) if s["level"] > 0 or s["text"]]
    d = _wp({"action": "query", "prop": "extracts", "explaintext": "1", "exsectionformat": "wiki", "redirects": "1",
             "titles": title}, cache_s=7 * 86400)
    page = ((d.get("query") or {}).get("pages") or [{}])[0]
    secs = _sections(page.get("extract") or "")
    out, inside, level = [], False, 0
    skip = re.compile(r"early life|personal life|education and|electoral history|references|see also|notes|external links|"
                      r"bibliography|publications|awards|honors|further reading|family", re.I)
    for s in secs:
        if re.search(r"political (positions|views|stances)|policy positions|^positions$|^political ideology", s["heading"], re.I):
            inside, level = True, s["level"]
            out.append(s)
            continue
        if inside and s["level"] <= level:
            inside = False
        if inside:
            out.append(s)
    if not out:
        # No positions section: positions often sit under issue-titled headings elsewhere ("Abortion", "Gun policy").
        out = [s for s in secs if s["level"] > 0 and not skip.search(s["heading"])]
    return page.get("title", title).replace(" ", "_"), out


def _main_sections(title: str) -> list[dict]:
    d = _wp({"action": "query", "prop": "extracts", "explaintext": "1", "exsectionformat": "wiki", "redirects": "1",
             "titles": title}, cache_s=7 * 86400)
    page = ((d.get("query") or {}).get("pages") or [{}])[0]
    skip = re.compile(r"early life|personal life|references|see also|notes|external links|bibliography|awards|honors|"
                      r"further reading|family|electoral history|works|filmography", re.I)
    return [s for s in _sections(page.get("extract") or "") if s["text"] and not skip.search(s["heading"])]


def _issue_hits(issue: str, sentence: str) -> bool:
    low = sentence.lower()
    return any(k in low for k in FALLBACK_KEYWORDS[issue])


def stances_from(page_title: str, secs: list[dict], main_title: str = "", main_secs: Optional[list[dict]] = None,
                 surname: str = "") -> dict[str, dict]:
    """For each issue: a quote to show and every sentence that bears on it (used for scoring).
    Order of preference: a positions section titled with the issue → any positions sentence about the issue that
    states a position → the same in the main article."""
    url = f"https://en.wikipedia.org/wiki/{page_title}"
    murl = f"https://en.wikipedia.org/wiki/{main_title or page_title}"
    sur = surname.lower()

    def stated(x: str) -> bool:
        return bool(STANCE_VERB.search(x)) or (sur and sur in x.lower() and re.search(r"\b(said|says|called|argued|wrote)\b", x, re.I))

    found: dict[str, dict] = {}
    pools = [(url, secs)] + ([(murl, main_secs)] if main_secs else [])
    for base, pool in pools:
        for s in pool:
            h = s["heading"].lower()
            if not h or not s["text"]:
                continue
            for issue, kws in ISSUE_KEYWORDS.items():
                if issue not in found and any(k in h for k in kws):
                    sents = [x for x in SENT.split(s["text"]) if len(x) > 30]
                    found[issue] = {"stance": _first_sentences(s["text"], prefer_stance=True), "link": f"{base}#{_anchor(s['heading'])}",
                                    "heading": s["heading"], "evidence": [x for x in sents if stated(x)] or sents[:4]}
                    break
        sentences = [(s["heading"], x) for s in pool for x in SENT.split(s["text"]) if 40 < len(x) < 600]
        for issue in FALLBACK_KEYWORDS:
            hits = [(hd, x) for hd, x in sentences if _issue_hits(issue, x) and stated(x)]
            if not hits:
                continue
            if issue not in found:
                hd, x = hits[0]
                found[issue] = {"stance": x[:320], "link": f"{base}#{_anchor(hd)}" if hd else base, "heading": hd, "evidence": []}
            ev = found[issue]["evidence"]
            ev.extend(x for _, x in hits[:8] if x not in ev)
    return found


def score(issue: str, text: str, rules: dict) -> tuple[Optional[float], Optional[float]]:
    """Scores for one sentence: the first rule that matches; a negation shortly before the match flips the sign."""
    low = text.lower()
    for r in rules["rules"].get(issue, []):
        m = re.search(r["pattern"], low)
        if not m:
            continue
        window = low[max(0, m.start() - 60):m.start()]
        neg = any(n in window for n in rules["negations"])
        sign = -1 if neg else 1
        e, s = r.get("econ"), r.get("social")
        return (None if e is None else sign * e), (None if s is None else sign * s)
    return None, None


def score_all(issue: str, sentences: list[str], rules: dict) -> tuple[Optional[float], Optional[float], int]:
    """Average of the per-sentence scores across every sentence quoted as evidence (rules only, no inference)."""
    es, ss = [], []
    for x in sentences:
        e, s = score(issue, x, rules)
        if e is not None:
            es.append(e)
        if s is not None:
            ss.append(s)
    avg = lambda v: round(sum(v) / len(v), 1) if v else None   # noqa: E731
    return avg(es), avg(ss), max(len(es), len(ss))


# ───────────────────────── build ─────────────────────────

def build(c: Candidate, ident: Optional[dict] = None, f: Optional[dict] = None) -> Optional[dict]:
    ident = ident or resolve_identity(c)
    if not ident:
        return None
    qid, title = ident["wikidata_id"], ident["wikipedia_title"]
    f = f or facts_for([qid]).get(qid) or {"p39": [], "elections": {}, "desc": ""}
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
    pos_title, secs = positions_source(title)
    main = _main_sections(title) if pos_title != title else []
    st = stances_from(pos_title, secs, title, main, normalize_name(c.name).split()[-1] if c.name else "")
    rules = yaml.safe_load((CONTENT_DIR / "rubric_rules.yaml").read_text())
    stances = {}
    for issue in ISSUE_KEYWORDS:
        if issue in st:
            ev = [st[issue]["stance"]] + [x for x in st[issue]["evidence"] if x not in st[issue]["stance"]]
            econ, social, n_ev = score_all(issue, ev, rules)
            voted = re.search(r"\bvot(ed|es|ing)\b", st[issue]["stance"], re.I)
            stances[issue] = {"stance": st[issue]["stance"], "plan": [], "links": [st[issue]["link"]],
                              "confidence": "voting_record" if voted else "inferred", "as_of": date.today().isoformat(),
                              "econ_score": econ, "social_score": social, "evidence_scored": n_ev, "quoted": True}
    sources = [{"label": "Wikipedia", "url": wp_url}, {"label": "Wikidata", "url": wd_url}]
    if pos_title != title:
        sources.append({"label": "Wikipedia: political positions", "url": f"https://en.wikipedia.org/wiki/{pos_title}"})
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
        "positions_page": pos_title, "description": desc,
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


def stale(cands: list[Candidate]) -> list[Candidate]:
    """Candidates with no automated profile, or one built by an older version of the rules."""
    have = {r["candidate_id"]: r["json"] for r in store.q("SELECT candidate_id, json FROM auto_profiles")}
    out = []
    for c in cands:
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
