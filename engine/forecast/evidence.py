"""Evidence for every candidate × issue, and the score it adds up to. Rules and templates only, never an AI model.

Four kinds of evidence, strongest first:
- voting_record     how a member voted on the anchor roll calls (Voteview), one templated line per vote;
- sponsored_bill /  bills they sponsored or cosponsored on the issue (Library of Congress bill status data), one
  cosponsored_bill  templated line per topic;
- stated_plan       a paragraph quoted from their official website;
- reported          a sentence quoted from Wikipedia.

Scoring, per issue (and per sub-score where the issue has them): votes win over bills, bills win over text. An issue
with sub-scores takes the plain mean of the sub-scores that exist, so five Ukraine votes cannot drown out one China
bill; the sub-scores are also shown on their own.

Votes and bills are read from the database each time, so they stay current between weekly profile rebuilds, and a
source that is down simply leaves its last good rows in place."""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional

import yaml

from . import issues as I
from .db import store
from .paths import CONTENT_DIR

KINDS = ["voting_record", "sponsored_bill", "cosponsored_bill", "stated_plan", "reported", "inferred"]
KIND_LABEL = {"voting_record": "Voting record", "sponsored_bill": "Sponsored bill", "cosponsored_bill": "Cosponsored bill",
              "stated_plan": "Stated plan", "reported": "Reported", "inferred": "Inferred"}
SHOWN = 3                      # evidence items shown per candidate per issue
MAX_QUOTES = 12                # quotes kept per issue for scoring
_MIGRATION = Path(__file__).with_name("db") / "migrations" / "022_issue_evidence.sql"
_schema_ok: set[str] = set()
_lock = threading.Lock()


def ensure_schema() -> None:
    """Create the evidence tables if a database somehow skipped migration 022 (it was briefly numbered 010, which a
    database already past 010 would never run). The file is all CREATE … IF NOT EXISTS, so running it again is harmless."""
    from .paths import db_path
    key = str(db_path())
    if key in _schema_ok:
        return
    with _lock:
        if key not in _schema_ok:
            with store.tx() as con:
                con.executescript(_MIGRATION.read_text())
            _schema_ok.add(key)


# ───────────────────────── text rules ─────────────────────────

_rules_cache: dict[str, Any] = {}


def rules() -> dict:
    p = CONTENT_DIR / "rubric_rules.yaml"
    m = p.stat().st_mtime
    if _rules_cache.get("mtime") != m:
        raw = yaml.safe_load(p.read_text())
        neg = lambda words: re.compile(r"(?<![a-z])(?:" + "|".join(words) + ")") if words else None  # noqa: E731  (regex fragments)
        _rules_cache.update(mtime=m, neg=neg(raw.get("negations") or []), neg_after=neg(raw.get("negations_after") or []),
                            rules={k: [{**r, "rx": re.compile(r["pattern"]), "neg_rx": neg(r.get("neg") or [])} for r in v]
                                   for k, v in (raw.get("rules") or {}).items()})
    return _rules_cache


_CLAUSE_BREAK = re.compile(
    r'[;:\u2014\u2013]|"\s*,\s*|'
    r",\s*(?=(?:(?:and|but|while)\s+)?(?:(?:also|later|now|then|instead)\s+)?"
    r"(?:(?:he|she|they|his|her|[a-z]+)\s+)?"
    r"(?:signed|expanded|expanding|supported|supports|supporting|expressed|backed|backs|called|calling|voted|"
    r"proposed|introduced|pushed|pledged|promised|vowed|favored|advocated|defended|stated|said|passed|enacted|"
    r"increased|increasing|cut|cutting|repealed|repealing|opposed|opposing|criticized|rejected|vetoed|blocked|"
    r"ended|ending|stopped|banned|lifted|abolished)\b)|"
    r"\b(?:and|but|while)\s+(?=(?:(?:also|later|now)\s+)?"
    r"(?:expressed|signed|supported|supports|supporting|backed|called|calling|voted|proposed|pushed|pledged|"
    r"promised|favored|advocated|defended|defend|passed|enacted|increased|increasing|expanding|expanded)\b)|"
    r"\bto\s+(?:better\s+)?(?=(?:defend|protect|pass|expand|support|strengthen)\b)"
)
_NEG_JOIN = re.compile(r"^[a-z]*\s*(?:,\s*(?:and|or)?\s*|\b(?:and|or)\s+)(?:also\s+)?(?:voted\s+)?$")


def _clause_start(low: str, start: int, end: int) -> int:
    """Start of the clause containing low[end:]: prevents negations in an earlier clause from bleeding across."""
    cut = start
    for sep in _CLAUSE_BREAK.finditer(low, start, end):
        cut = max(cut, sep.end())
    return cut


def _count_negations(low: str, matches: list[re.Match]) -> int:
    """Count distinct negation levels, collapsing coordinated synonyms like 'opposed and voted against' into one."""
    if not matches:
        return 0
    ordered = sorted(matches, key=lambda x: x.start())
    n = 1
    prev = ordered[0]
    for cur in ordered[1:]:
        if cur.start() < prev.end() or _NEG_JOIN.match(low[prev.end():cur.start()]):
            if cur.end() > prev.end():
                prev = cur
            continue
        n += 1
        prev = cur
    return n


def text_score(issue_id: str, text: str) -> tuple[Optional[float], Optional[str]]:
    """(score on the issue's own scale, sub-score id) for one quoted sentence: the first rule that matches, with its
    sign flipped by a negation nearby unless the rule turns that off. Negations match from the start of a word, so
    "extending" is not read as "ending"."""
    rs = rules()
    low = text.lower()
    for r in rs["rules"].get(issue_id, []):
        m = r["rx"].search(low)
        if not m:
            continue
        pole = float(r["pole"])
        if r.get("flip", True):
            # Negation words before the match (within the same clause): the general list within 80 characters (or
            # the rule's own `window`), the rule's extra words within 140. Two distinct negation levels cancel out
            # ("opposed the bid to repeal…"), while coordinated synonyms ("opposed and voted against") count once.
            near = _clause_start(low, max(0, m.start() - int(r.get("window", 80))), m.start())
            far = _clause_start(low, max(0, m.start() - 140), m.start())
            own_matches = list(r["neg_rx"].finditer(low, far, m.start())) if r["neg_rx"] else []
            # If a rule-specific negation sits further back than `near`, scan general negations from there too so
            # an intervening negation (e.g. "opposed Prop 8 … to reverse … same-sex marriage") isn't missed.
            scan_from = min(near, own_matches[0].start()) if own_matches else near
            hits = list(rs["neg"].finditer(low, scan_from, m.start())) if rs["neg"] else []
            own_only = [x for x in own_matches if not any(x.start() < h.end() and h.start() < x.end() for h in hits)]
            n = _count_negations(low, hits) + (1 if own_only else 0)
            after_end = min(len(low), m.end() + 90)
            for sep in re.finditer(r"[;:\u2014\u2013]", low[m.end():after_end]):
                after_end = m.end() + sep.start()
                break
            if rs["neg_after"] and rs["neg_after"].search(low[m.end():after_end]):
                n += 1
            if n % 2:
                pole = float(r["neg_pole"]) if "neg_pole" in r else -pole
        return pole, r.get("sub")
    return None, None


# ───────────────────────── votes ─────────────────────────

_anchor_cache: dict[str, Any] = {}


def anchors() -> dict[tuple[int, str, int], Any]:
    from .scrapers.voteview import load_anchors
    p = CONTENT_DIR / "anchor_votes.yaml"
    m = p.stat().st_mtime
    if _anchor_cache.get("mtime") != m:
        _anchor_cache.update(mtime=m, by_key={a.key: a for a in load_anchors(p)})
    return _anchor_cache["by_key"]


def _month(iso: Optional[str]) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return ""
    return f"{d.strftime('%b')} {d.year}"


def _dated(text: str, when: str) -> str:
    """"… war in Yemen (Dec 2018)"; a text that already ends in brackets shares them: "… (S.J.Res. 32, Apr 2026)"."""
    if not when:
        return text
    return f"{text[:-1]}, {when})" if text.endswith(")") else f"{text} ({when})"


def vote_items(bioguide: Optional[str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    if not bioguide:
        return out
    known = anchors()
    for r in store.q("SELECT congress, chamber, rollnumber, vote_cast, vote_date FROM anchor_votes_cast WHERE bioguide_id=?", (bioguide,)):
        a = known.get((r["congress"], r["chamber"], r["rollnumber"]))
        if a is None or r["vote_cast"] not in ("yea", "nay", "present"):
            continue
        how = {"yea": "yes", "nay": "no", "present": "present"}[r["vote_cast"]]
        pole = None
        if a.plus in ("yea", "nay") and r["vote_cast"] in ("yea", "nay"):
            pole = a.strength if r["vote_cast"] == a.plus else -a.strength
        when = _month(a.date)
        out.setdefault(I.canonical(a.issue), []).append({
            "kind": "voting_record", "text": f"Voted {how} on {_dated(a.text, when)}.", "source": "Voteview",
            "url": a.url, "date": a.date, "pole": pole, "sub": a.sub, "n": 1})
    for items in out.values():
        items.sort(key=lambda x: x["date"] or "", reverse=True)
    return out


# ───────────────────────── bills ─────────────────────────

_NOT_A_NAME = re.compile(r"^(a bill|a joint resolution|a resolution|to |providing |proposing |expressing |making |disapproving |"
                         r"relating |directing |approving |recognizing |supporting )", re.I)


def _bill_name(title: str) -> Optional[str]:
    """A short title fit to print ("Uyghur Forced Labor Prevention Act"), or None for a long official title."""
    t = (title or "").strip().rstrip(".")
    if not t or len(t) > 90 or _NOT_A_NAME.match(t):
        return None
    t = re.sub(r"(\s+of|,)\s+(19|20)\d\d$", "", t)
    return t


def bill_items(bioguide: Optional[str]) -> dict[str, list[dict]]:
    """One line per (issue, sub-score, role): "Sponsored 14 bills on China and Taiwan, including the … Act (2021)."""
    from .scrapers.bills import bill_url
    out: dict[str, list[dict]] = {}
    if not bioguide:
        return out
    groups: dict[tuple[str, Optional[str], str], list[dict]] = {}
    for r in store.q("SELECT role, congress, bill_type, number, title, policy_area, introduced, became_law FROM member_bills "
                     "WHERE bioguide_id=?", (bioguide,)):
        for issue_id, sub, pole in I.classify_bill(r["title"], r["policy_area"]):
            groups.setdefault((issue_id, sub, r["role"]), []).append({**dict(r), "pole": pole})
    for (issue_id, sub, role), bills in groups.items():
        iss = I.by_id()[issue_id]
        s = iss.sub(sub)
        topic = (s.bill_topic if s else "") or iss.bill_topic or iss.label
        named = [b for b in bills if _bill_name(b["title"])]
        # The example named in the line: one that became law first, then one with a clear direction, then the newest.
        # A bill whose own direction runs against the group's is never the example.
        lean = sum(b["pole"] for b in bills if b["pole"] is not None)
        named.sort(key=lambda b: (b["pole"] is None or b["pole"] * lean >= 0, b["became_law"], b["pole"] is not None, b["introduced"] or ""),
                   reverse=True)
        ex = named[0] if named else None
        n = len(bills)
        verb = "Sponsored" if role == "sponsor" else "Cosponsored"
        noun = "bills" if all(b["bill_type"] in ("S", "HR") for b in bills) else "bills and resolutions"
        if ex is not None:
            name = _bill_name(ex["title"])
            the = "" if re.match(r"^(the|a|an)\s", name, re.I) else "the "
            year = (ex["introduced"] or "")[:4]
            tail = f"{the}{name}{f' ({year})' if year else ''}{', which became law' if ex['became_law'] else ''}"
            if n == 1:
                tail = f"{the}{name}{f' ({year})' if year else ''}"
                text = f"{verb} {tail}, a bill on {topic}{' that became law' if ex['became_law'] else ''}."
            else:
                text = f"{verb} {n} {noun} on {topic}, including {tail}."
        else:
            text = f"{verb} {n} {'bill' if n == 1 else noun} on {topic}."
        poles = [b["pole"] for b in bills if b["pole"] is not None]
        pick = ex or max(bills, key=lambda b: b["introduced"] or "")
        out.setdefault(issue_id, []).append({
            "kind": "sponsored_bill" if role == "sponsor" else "cosponsored_bill", "text": text, "source": "Congress.gov",
            "url": bill_url(pick["congress"], pick["bill_type"], pick["number"]), "date": pick["introduced"] or None,
            "pole": round(sum(poles) / len(poles), 2) if poles else None, "sub": sub, "n": n, "n_dir": len(poles),
            "named": ex is not None})
    for items in out.values():       # sponsored before cosponsored, a line that names a bill before one that cannot, then by size
        items.sort(key=lambda x: (x["kind"] == "sponsored_bill", x["named"], x["n"]), reverse=True)
    return out


# ───────────────────────── quotes (Wikipedia, official site) ─────────────────────────

def quote_items(stances: dict) -> dict[str, list[dict]]:
    """Quotes stored in an automated profile. Profiles built before evidence lists existed held one quote per issue:
    those still show (as a single Wikipedia quote) until the next rebuild, so nothing goes blank in between."""
    out: dict[str, list[dict]] = {}
    for key, st in (stances or {}).items():
        issue_id = I.canonical(key)
        iss = I.by_id().get(issue_id)
        if iss is None or not iss.text or not isinstance(st, dict):
            continue
        quotes = st.get("quotes")
        if quotes is None and st.get("stance"):
            quotes = [{"kind": "reported", "text": st["stance"], "source": "Wikipedia", "url": (st.get("links") or [None])[0],
                       "date": st.get("as_of")}]
        for q in quotes or []:
            if not q.get("text"):
                continue
            pole, rule_sub = text_score(issue_id, q["text"])
            out.setdefault(issue_id, []).append({
                "kind": q.get("kind") or "reported", "text": q["text"], "source": q.get("source") or "Wikipedia",
                "url": q.get("url"), "date": q.get("date"), "pole": pole, "sub": rule_sub or q.get("sub"), "n": 1})
    return out


# ───────────────────────── putting it together ─────────────────────────

@dataclass
class IssueEvidence:
    issue_id: str
    items: list[dict] = field(default_factory=list)          # every item, best first (the first SHOWN are displayed)
    pole: Optional[float] = None
    source: Optional[str] = None                             # votes | bills | text: what the score rests on
    subs: list[dict] = field(default_factory=list)           # [{id, label, score, source}]
    counts: dict[str, int] = field(default_factory=dict)     # evidence count by kind


def _mean(v: list[float]) -> Optional[float]:
    return sum(v) / len(v) if v else None


def _bucket_score(items: list[dict]) -> tuple[Optional[float], Optional[str]]:
    votes = [i["pole"] for i in items if i["kind"] == "voting_record" and i["pole"] is not None]
    if votes:
        return _mean(votes), "votes"
    num = den = 0.0
    for i in items:
        if i["kind"] in ("sponsored_bill", "cosponsored_bill") and i["pole"] is not None:
            w = i.get("n_dir", 1) * (1.0 if i["kind"] == "sponsored_bill" else 0.5)
            num, den = num + w * i["pole"], den + w
    if den >= 1.0:           # one sponsored bill, or two cosponsored ones, with a clear direction
        return num / den, "bills"
    text = [i["pole"] for i in items if i["kind"] in ("stated_plan", "reported", "inferred") and i["pole"] is not None]
    if text:
        return _mean(text), "text"
    return None, None


def _order(items: list[dict]) -> list[dict]:
    """Display order: the most recent vote, then a bill line (from a different sub-score when there is a choice),
    then the best-ranked quote; after that whatever is left, strongest kind first."""
    left = list(items)
    out: list[dict] = []
    seen_subs: set = set()

    def take(kinds: tuple[str, ...], vary: bool = True) -> None:
        pool = [i for i in left if i["kind"] in kinds]
        if not pool:
            return
        fresh = ([i for i in pool if i.get("sub") not in seen_subs] if vary else []) or pool
        best = fresh[0]
        out.append(best)
        left.remove(best)
        seen_subs.add(best.get("sub"))

    take(("voting_record",))
    take(("sponsored_bill", "cosponsored_bill"))
    take(("stated_plan", "reported", "inferred"), vary=False)     # the strongest quote, whatever its sub-score
    left.sort(key=lambda i: KINDS.index(i["kind"]) if i["kind"] in KINDS else 99)
    while left and len(out) < SHOWN:      # fill the remaining shown slots, still preferring a new sub-score
        pick = ([i for i in left if i.get("sub") not in seen_subs] or left)[0]
        out.append(pick)
        left.remove(pick)
        seen_subs.add(pick.get("sub"))
    return out + left


def assemble(issue: I.Issue, items: list[dict]) -> IssueEvidence:
    ev = IssueEvidence(issue_id=issue.id)
    if not items:
        return ev
    for i in items:
        ev.counts[i["kind"]] = ev.counts.get(i["kind"], 0) + int(i.get("n", 1))
    if issue.subs:
        scored = []
        for s in issue.subs:
            sc, src = _bucket_score([i for i in items if i.get("sub") == s.id])
            if sc is not None:
                ev.subs.append({"id": s.id, "label": s.label, "score": round(max(-10.0, min(10.0, sc)), 1), "source": src})
                scored.append((sc, src))
        if scored:
            ev.pole = _mean([sc for sc, _ in scored])
            ev.source = next(k for k in ("votes", "bills", "text") if any(src == k for _, src in scored))
        else:
            ev.pole, ev.source = _bucket_score([i for i in items if not i.get("sub")])
    else:
        ev.pole, ev.source = _bucket_score(items)
    if ev.pole is not None:
        ev.pole = round(max(-10.0, min(10.0, ev.pole)), 1)
    ev.items = _order(items)
    return ev


_memo: dict[str, tuple[tuple, dict[str, IssueEvidence]]] = {}


def _stamp(cid: str) -> tuple:
    """Changes whenever anything this candidate's evidence is built from changes."""
    a = store.q1("SELECT generated_at FROM auto_profiles WHERE candidate_id=?", (cid,))
    v = store.q1("SELECT MAX(fetched_at) t, COUNT(*) n FROM anchor_votes_cast")
    b = store.q1("SELECT MAX(fetched_at) t, COUNT(*) n FROM member_bills_state")
    files = tuple((CONTENT_DIR / f).stat().st_mtime for f in ("issues.yaml", "rubric_rules.yaml", "anchor_votes.yaml"))
    return (a["generated_at"] if a else None, v["t"], v["n"], b["t"], b["n"], files)


def for_candidate(cid: str, bioguide: Optional[str], stances: Optional[dict] = None) -> dict[str, IssueEvidence]:
    """Evidence and score for every issue. `stances` is the automated profile's stored quotes (looked up if omitted)."""
    ensure_schema()
    from .paths import db_path
    memo = stances is None          # only results built from the stored profile are cached
    stamp = (str(db_path()), _stamp(cid), bioguide)
    hit = _memo.get(cid)
    if memo and hit and hit[0] == stamp:
        return hit[1]
    if stances is None:
        r = store.q1("SELECT json FROM auto_profiles WHERE candidate_id=?", (cid,))
        stances = (json.loads(r["json"]).get("stances") if r else None) or {}
    votes, bills, quotes = vote_items(bioguide), bill_items(bioguide), quote_items(stances)
    out = {iss.id: assemble(iss, votes.get(iss.id, []) + bills.get(iss.id, []) + quotes.get(iss.id, [])) for iss in I.all_issues()}
    if memo:
        _memo[cid] = (stamp, out)
    return out


def admitted(cands: list) -> dict[str, list[str]]:
    """Admission test: an issue shows for a party when enough of its tracked candidates have a scored position and the
    scores differ. Returns {issue id: [parties it shows for]}."""
    need, spread = I.admission()
    scores: dict[tuple[str, str], list[float]] = {}
    for c in cands:
        if not getattr(c, "active", getattr(c, "status", "") not in ("declined", "withdrawn")):
            continue
        for issue_id, ev in for_candidate(c.id, c.bioguide_id).items():
            if ev.pole is not None:
                scores.setdefault((issue_id, c.party), []).append(ev.pole)
    out: dict[str, list[str]] = {}
    for iss in I.all_issues():
        out[iss.id] = [p for p in ("D", "R", "I") if len(scores.get((iss.id, p), [])) >= need
                       and max(scores[(iss.id, p)]) - min(scores[(iss.id, p)]) >= spread]
    return out
