"""The issue list and everything that hangs off it, read from content/issues.yaml (nothing is hard-coded here)."""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field
from typing import Optional

import yaml

from .paths import CONTENT_DIR


def _rx(words: list[str]) -> Optional[re.Pattern]:
    """Keywords → one pattern. Each keyword is a regular-expression fragment that must start at a word boundary."""
    words = [w for w in words or [] if w]
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(words) + ")", re.I) if words else None


@dataclass
class BillRule:
    pattern: re.Pattern
    pole: float


@dataclass
class Sub:
    id: str
    label: str
    keywords: Optional[re.Pattern]
    bill_topic: str = ""
    bill_rules: list[BillRule] = field(default_factory=list)
    any_area: bool = False
    by_keyword: bool = False       # the title naming this topic is enough for a bill to count


@dataclass
class Issue:
    id: str
    label: str
    minus: str
    plus: str
    tooltip: str = ""
    inline: str = ""              # the label as it reads mid-sentence ("war & alliances", "Israel & Gaza")
    econ: Optional[float] = None
    social: Optional[float] = None
    text: bool = True
    headings: Optional[re.Pattern] = None
    broad: Optional[re.Pattern] = None
    sentences: Optional[re.Pattern] = None
    subs: list[Sub] = field(default_factory=list)
    bill_topic: str = ""
    bill_areas: set[str] = field(default_factory=set)
    bill_title: Optional[re.Pattern] = None
    bill_rules: list[BillRule] = field(default_factory=list)
    bill_by_keyword: bool = False
    bill_skip: Optional[re.Pattern] = None
    yield_to: list[str] = field(default_factory=list)

    def sub(self, sid: Optional[str]) -> Optional[Sub]:
        return next((s for s in self.subs if s.id == sid), None)

    def sub_for(self, text: str) -> Optional[str]:
        """Which sub-score a heading or sentence belongs to (first sub whose keywords appear), if any."""
        for s in self.subs:
            if s.keywords is not None and s.keywords.search(text):
                return s.id
        return None


def _rules(raw: list[dict]) -> list[BillRule]:
    # Matched from the start of a word: "nato" must not fire on "Senator", nor "riot" on "Patriotic".
    return [BillRule(re.compile(r"(?<![a-z])(?:" + r["pattern"] + ")", re.I), float(r["pole"])) for r in raw or []]


@functools.lru_cache(maxsize=1)
def config() -> dict:
    return yaml.safe_load((CONTENT_DIR / "issues.yaml").read_text())


@functools.lru_cache(maxsize=1)
def all_issues() -> list[Issue]:
    out = []
    for r in config()["issues"]:
        b = r.get("bills") or {}
        comp = r.get("compass") or {}
        out.append(Issue(
            id=r["id"], label=r["label"], minus=r["minus"], plus=r["plus"], tooltip=r.get("tooltip", ""),
            inline=r.get("inline") or (r["label"][:1].lower() + r["label"][1:]),
            econ=comp.get("econ"), social=comp.get("social"), text=r.get("text", True),
            headings=_rx(r.get("headings")), broad=_rx(r.get("broad")), sentences=_rx(r.get("sentences")),
            subs=[Sub(id=s["id"], label=s["label"], keywords=_rx(s.get("keywords")), bill_topic=s.get("bill_topic", ""),
                      bill_rules=_rules(s.get("bill_rules")), any_area=bool(s.get("any_area")),
                      by_keyword=s.get("member") == "keyword") for s in r.get("subs") or []],
            bill_topic=b.get("topic", ""), bill_areas=set(b.get("policy_areas") or []), bill_title=_rx(b.get("title")),
            bill_rules=_rules(b.get("rules")), bill_by_keyword=b.get("member") == "keyword",
            bill_skip=re.compile(b["skip"], re.I) if b.get("skip") else None, yield_to=list(r.get("yield_to") or [])))
    return out


def by_id() -> dict[str, Issue]:
    return {i.id: i for i in all_issues()}


def get(issue_id: str) -> Optional[Issue]:
    return by_id().get(canonical(issue_id))


def canonical(issue_id: str) -> str:
    """Current id for an issue id, mapping the old ones used by reviewed profile files (foreign → war…)."""
    return (config().get("legacy_ids") or {}).get(issue_id, issue_id)


def ids() -> list[str]:
    return [i.id for i in all_issues()]


def labels() -> dict[str, str]:
    return {i.id: i.label for i in all_issues()}


def admission() -> tuple[int, float]:
    a = config().get("admission") or {}
    return int(a.get("min_candidates", 3)), float(a.get("min_spread", 1.0))


@functools.lru_cache(maxsize=1)
def skip_headings() -> re.Pattern:
    return re.compile(config()["skip_headings"], re.I)


@functools.lru_cache(maxsize=1)
def skip_sentences() -> re.Pattern:
    return re.compile(config()["skip_sentences"], re.I)


def related_patterns(name: str) -> list[re.Pattern]:
    return [re.compile("^" + p.replace("{name}", re.escape(name)) + "$", re.I) for p in config().get("related_articles") or []]


@functools.lru_cache(maxsize=1)
def skip_in_biography() -> re.Pattern:
    return re.compile(config().get("skip_in_biography") or "$^", re.I)


def bill_order() -> list[Issue]:
    """Issues in the order they get to claim a bill."""
    known = by_id()
    order = [known[i] for i in config().get("bill_order") or [] if i in known]
    return order + [i for i in all_issues() if i not in order]


@functools.lru_cache(maxsize=1)
def bill_skip() -> re.Pattern:
    return re.compile(config().get("bill_skip") or "$^", re.I)


def classify_bill(title: str, policy_area: str) -> list[tuple[str, Optional[str], Optional[float]]]:
    """Which issue (and sub-score) a bill belongs to, and its direction on that issue's scale.

    Precision first: a bill counts only when its title is recognised. Either a title rule gives it a direction (and
    the bill sits in one of the issue's policy areas, where the issue lists any), or the issue or sub-score is one
    where naming the topic is enough (China, Ukraine, the Middle East, Israel, abortion, guns). A bill belongs to one
    issue; a China bill that is also about trade counts for Trade & tariffs too."""
    title, area = title or "", policy_area or ""
    if not title or bill_skip().search(title):
        return []

    def direction(rules: list[BillRule]) -> Optional[float]:
        return next((r.pole for r in rules if r.pattern.search(title)), None)

    found: Optional[tuple[str, Optional[str], Optional[float]]] = None
    for iss in bill_order():
        if iss.bill_skip is not None and iss.bill_skip.search(title):
            continue
        in_title = bool(iss.bill_title and iss.bill_title.search(title))
        guard = not iss.bill_areas or area in iss.bill_areas or in_title
        if iss.subs:
            for s in iss.subs:
                pole = direction(s.bill_rules)
                named = bool(s.keywords is not None and s.keywords.search(title))
                if named if s.by_keyword else (pole is not None and (guard or s.any_area)):
                    found = (iss.id, s.id, pole)
                    break
        else:
            pole = direction(iss.bill_rules)
            if in_title if iss.bill_by_keyword else (pole is not None and guard):
                found = (iss.id, None, pole)
        if found:
            break
    if found is None:
        return []
    out = [found]
    trade = by_id().get("trade")
    if trade and found[0] != "trade" and found[1] == "china" and direction(trade.bill_rules) is not None:
        out.append(("trade", None, direction(trade.bill_rules)))
    return out
