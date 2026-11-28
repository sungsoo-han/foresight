"""Canonical candidate identity and the alias map (spec 3.1).

Nothing in the code names a specific candidate: the roster comes from candidates.yaml plus
provisional entries the refresh discovers in the markets (stored in the database)."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .config_loader import load_yaml

PARTIES = ("D", "R", "I")
PARTY_NAMES = {"D": "Democrat", "R": "Republican", "I": "Independent / Third Party"}


def normalize_name(s: str) -> str:
    """Case-insensitive, accents stripped, punctuation removed, whitespace collapsed."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"\[.*?\]", " ", s)            # footnote marks like [a]
    s = s.replace("\xa0", " ").lower()
    s = re.sub(r"[^a-z0-9 ]+", "", s.replace("-", " "))
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class Candidate:
    id: str
    name: str
    short: str
    party: str
    role: str = ""
    aliases: list[str] = field(default_factory=list)
    kalshi_names: list[str] = field(default_factory=list)
    polymarket_names: list[str] = field(default_factory=list)
    fec_candidate_id: str | None = None
    bioguide_id: str | None = None
    wikipedia_title: str | None = None
    status: str = "potential"
    provisional: bool = False
    from_market: bool = False          # added from the markets (provisional table), confirmed or not

    @property
    def tracked(self) -> bool:
        """Independent / third-party contenders are listed only once officially declared (and confirmed)."""
        if self.party == "I":
            return not self.provisional and self.status in ("declared", "nominee", "withdrawn")
        return True

    @property
    def active(self) -> bool:
        if self.party == "I":
            return not self.provisional and self.status in ("declared", "nominee")
        return self.status not in ("withdrawn", "declined")

    def all_names(self) -> list[str]:
        # Provisional names from the markets match on full names only: a bare surname ("Sanders", "Shapiro")
        # could capture another person's poll columns (QC Phase 2 #3).
        if self.provisional or self.from_market:
            return [self.name, *self.aliases, *self.kalshi_names, *self.polymarket_names]
        return [self.name, self.short, *self.aliases, *self.kalshi_names, *self.polymarket_names]


class Registry:
    def __init__(self, cands: list[Candidate]):
        self.cands = {c.id: c for c in cands}
        self._alias: dict[str, str] = {}
        # Full names first; then short/surname aliases only if unambiguous.
        ambiguous: set[str] = set()
        for c in cands:
            for n in c.all_names():
                k = normalize_name(n)
                if not k:
                    continue
                if k in self._alias and self._alias[k] != c.id:
                    ambiguous.add(k)
                self._alias.setdefault(k, c.id)
        for k in ambiguous:
            self._alias.pop(k, None)

    def resolve(self, name: str) -> str | None:
        k = normalize_name(name)
        if k in self._alias:
            return self._alias[k]
        # "Vance (R)" style head-to-head headers
        k2 = normalize_name(re.sub(r"\((?:[RDI])\)", "", str(name)))
        return self._alias.get(k2)

    def get(self, cid: str) -> Candidate | None:
        return self.cands.get(cid)

    def __iter__(self):
        return iter(self.cands.values())

    def ids(self) -> list[str]:
        return list(self.cands)


def load_base_candidates() -> list[Candidate]:
    raw = load_yaml("candidates.yaml") or []
    out = []
    for r in raw:
        out.append(Candidate(**{k: v for k, v in r.items() if k in Candidate.__dataclass_fields__}))
    return out


def load_registry(extra: list[Candidate] | None = None, status_overrides: dict[str, str] | None = None,
                  party_overrides: dict[str, str] | None = None) -> Registry:
    cands = load_base_candidates()
    have = {c.id for c in cands}
    for c in extra or []:
        if c.id not in have:
            cands.append(c)
            have.add(c.id)
    for c in cands:
        if status_overrides and c.id in status_overrides:
            c.status = status_overrides[c.id]
        if party_overrides and c.id in party_overrides:
            c.party = party_overrides[c.id]
    return Registry(cands)


def slugify(name: str) -> str:
    """Full-name slug ('Donald J. Trump' -> 'donald_j_trump') so people who share a surname never collide.
    Callers add a numeric suffix if the slug is already taken."""
    parts = normalize_name(name).split()
    return ("_".join(parts) or "cand")[:40]
