"""Validation and normalization per source (spec 5.3) plus the alias map. Pure functions where possible:
they take scraper records and return (good rows, rejects, notices). refresh.py does the storing."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from ..candidates import Registry, normalize_name, slugify
from ..config_loader import settings
from ..scrapers.records import ApprovalRecord, EconRecord, FecRecord, MarketRecord, PollRecord


@dataclass
class Clean:
    rows: list[dict] = field(default_factory=list)
    rejects: list[tuple[Any, str]] = field(default_factory=list)
    unmatched: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)          # amber-worthy warnings for the sources panel
    new_names: list[dict] = field(default_factory=list)     # market names ≥1% not on the roster
    extra: dict[str, Any] = field(default_factory=dict)


def _v() -> dict:
    return settings()["validation"]


# ───────────────────────── markets ─────────────────────────

PARTY_WORDS = {"D": ("democrat",), "R": ("republican", "gop")}


def party_from_label(name: str) -> Optional[str]:
    n = normalize_name(name)
    for p, words in PARTY_WORDS.items():
        if any(w in n for w in words):
            return p
    return None


def resolve_market_name(reg: Registry, venue: str, name: str) -> Optional[str]:
    key = normalize_name(name)
    for c in reg:
        names = c.kalshi_names if venue == "kalshi" else c.polymarket_names
        if any(normalize_name(n) == key for n in names):
            return c.id
    return reg.resolve(name)


def clean_markets(recs: list[MarketRecord], reg: Registry, previous: dict[tuple, float]) -> Clean:
    """previous: (venue, market, candidate_id|party) -> last used price, for the suspicious-move rule."""
    v = _v()
    out = Clean()
    by_event: dict[tuple[str, str], list[dict]] = {}
    for r in recs:
        if not r.active:
            continue
        bid = r.bid if r.bid and r.bid > 0 else None
        ask = r.ask if r.ask and r.ask < 1 else None
        if bid is not None and ask is not None and bid > ask:
            out.rejects.append((r.__dict__, "bid above ask"))
            continue
        mid = (bid + ask) / 2 if bid is not None and ask is not None else None
        wide = mid is None or (ask - bid) > v["wide_spread"]
        used = r.last if wide else mid
        if used is None:
            used = mid
        if used is None or not (0.001 <= used <= 0.999):
            # Long-shot rows priced at 0.1¢ or blank are normal in these books; only log real anomalies.
            if used is not None and used > 0.999:
                out.rejects.append((r.__dict__, f"price {used} outside 0.001–0.999"))
            continue
        row = dict(fetched_at=None, venue=r.venue, market=r.market, candidate_id=None, party=None, raw_name=r.raw_name,
                   bid=bid, ask=ask, last=r.last, mid=mid, used_price=used, volume=r.volume, volume_24h=r.volume_24h,
                   volume_7d=r.volume_7d, wide_spread=int(wide), source_url=r.source_url, source_ts=r.source_ts)
        if r.market == "party":
            row["party"] = party_from_label(r.raw_name)
            if row["party"] is None:
                continue
            key = (r.venue, r.market, row["party"])
        else:
            cid = resolve_market_name(reg, r.venue, r.raw_name)
            if cid is None:
                if used >= 0.01:
                    party = {"nom_d": "D", "nom_r": "R"}.get(r.market)
                    out.new_names.append({"name": r.raw_name, "venue": r.venue, "market": r.market, "price": used, "party": party})
                else:
                    out.unmatched.append(r.raw_name)
                # Still stored (candidate_id NULL): raw history, and the event total the model rescales by.
                by_event.setdefault((r.venue, r.market), []).append(row)
                out.rows.append(row)
                continue
            row["candidate_id"] = cid
            key = (r.venue, r.market, cid)
        prev = previous.get(key)
        if prev is not None and abs(used - prev) > v["market_jump_points"] and (r.volume_24h or 0) < v["market_jump_min_volume_24h"]:
            out.rejects.append(({**row, "new_price": used}, f"suspicious move {prev:.3f}→{used:.3f} on thin volume"))
            row["used_price"] = prev
            out.flags.append(f"{r.venue} {r.market}: suspicious move for {r.raw_name}")
        by_event.setdefault((r.venue, r.market), []).append(row)
        out.rows.append(row)
    lo, hi = v["market_sum_range"]
    sums = {}
    for (venue, market), rows in by_event.items():
        s = sum(x["used_price"] for x in rows)
        sums[(venue, market)] = s
        if market != "party" and not (lo <= s <= hi):
            out.flags.append(f"{venue} {market}: prices don't add up ({s:.2f})")
        if market == "party" and not (lo <= s <= hi):
            out.flags.append(f"{venue} party: prices don't add up ({s:.2f})")
    out.extra["sums"] = sums
    return out


def provisional_from_new_names(new_names: list[dict], reg: Registry) -> list[dict]:
    """Samuel's 'fully dynamic' rule: a name ≥1% in a nomination market becomes a provisional candidate."""
    seen: dict[str, dict] = {}
    for n in new_names:
        if n["party"] is None:
            continue
        cid = slugify(n["name"])
        if cid in reg.cands or cid in seen:
            base = cid
            i = 2
            while cid in reg.cands or cid in seen:
                cid = f"{base}{i}"
                i += 1
        key = normalize_name(n["name"])
        if any(normalize_name(s["name"]) == key for s in seen.values()):
            continue
        seen[cid] = {"id": cid, "name": n["name"], "party": n["party"], "max_price": n["price"], "source": f"{n['venue']}:{n['market']}"}
    return list(seen.values())


# ───────────────────────── polls ─────────────────────────

def poll_key(pollster: str, end: str, race: str, geo: str, matchup: Optional[str]) -> str:
    raw = "|".join([normalize_name(pollster), end, race, geo, matchup or ""])
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def matchup_id(cids: list[str]) -> str:
    return "-vs-".join(sorted(cids))


def clean_polls(recs: list[PollRecord], reg: Registry, fetched_at: datetime) -> Clean:
    v = _v()
    out = Clean()
    limit = (fetched_at + timedelta(days=3)).date()
    unmatched: set[str] = set()
    # Group consecutive versions of the same poll (same table, pollster, dates): keep the one with most tracked names.
    groups: dict[tuple, list[tuple[PollRecord, dict[str, float]]]] = {}
    for r in recs:
        if not r.pollster or not r.end_date:
            out.rejects.append((r.__dict__, "missing pollster or end date"))
            continue
        numeric = {k: s for k, s in r.shares.items() if s is not None}
        if len(numeric) < 2:
            out.rejects.append((r.__dict__, "fewer than two candidate shares"))
            continue
        end = date.fromisoformat(r.end_date)
        if end > limit:
            out.rejects.append((r.__dict__, "end date in the future"))
            continue
        if r.start_date and date.fromisoformat(r.start_date) > end:
            out.rejects.append((r.__dict__, "start after end"))
            continue
        if any(not (0 <= s <= 100) for s in numeric.values()):
            out.rejects.append((r.__dict__, "share outside 0–100"))
            continue
        if sum(numeric.values()) > 105:
            out.rejects.append((r.__dict__, f"shares sum to {sum(numeric.values()):.0f}"))
            continue
        if r.sample_size is not None and not (100 <= r.sample_size <= 50000):
            out.rejects.append((r.__dict__, f"sample size {r.sample_size}"))
            continue
        mapped: dict[str, float] = {}
        for col, s in numeric.items():
            cid = reg.resolve(col)
            if cid is None:
                unmatched.add(col)
                continue
            mapped[cid] = s
        if r.race == "general":
            parties = {reg.get(c).party for c in mapped}
            # Only clean two-way D-vs-R questions feed G5. A three-way poll with an untracked independent must not
            # pass as (and overwrite) the two-way question from the same survey (QC Phase 2 #2).
            if len(numeric) != 2 or len(mapped) != 2 or parties != {"D", "R"}:
                continue
        if not mapped:
            continue
        mu = matchup_id(list(mapped)) if r.race == "general" else None
        gkey = (r.source_url, r.table_index, normalize_name(r.pollster), r.start_date, r.end_date, mu)
        groups.setdefault(gkey, []).append((r, mapped))
    for gkey, versions in groups.items():
        versions.sort(key=lambda t: (-len(t[1]), t[0].row_index))
        for vi, (r, mapped) in enumerate(versions):
            mu = matchup_id(list(mapped)) if r.race == "general" else None
            key = poll_key(r.pollster, r.end_date, r.race, r.geography, mu)
            flag = None if vi == 0 else "alt_version"
            if flag:
                key = f"{key}-v{vi}"
            for cid, s in mapped.items():
                out.rows.append(dict(poll_key=key, pollster=r.pollster, start_date=r.start_date, end_date=r.end_date,
                                     sample_size=r.sample_size, population=r.population, geography=r.geography,
                                     race=r.race, matchup=mu, candidate_id=cid, share=s, source_url=r.source_url,
                                     wiki_revision=r.wiki_revision, version_flag=flag))
    # Same pollster + end date + race + geography across tables/pages = same poll: keep newest revision.
    best: dict[tuple, dict] = {}
    for row in out.rows:
        k = (row["poll_key"], row["candidate_id"])
        if k not in best or (row["wiki_revision"] or 0) >= (best[k]["wiki_revision"] or 0):
            best[k] = row
    out.rows = list(best.values())
    out.unmatched = sorted(unmatched)
    return out


def clean_approval(recs: list[ApprovalRecord], fetched_at: datetime) -> Clean:
    out = Clean()
    limit = (fetched_at + timedelta(days=3)).date()
    for r in recs:
        if not r.pollster or not r.end_date or r.approve is None or r.disapprove is None:
            out.rejects.append((r.__dict__, "missing pollster, date or numbers"))
            continue
        if not (20 <= r.approve <= 80 and 20 <= r.disapprove <= 80) or r.approve + r.disapprove > 100:
            out.rejects.append((r.__dict__, "approve/disapprove out of range"))
            continue
        if date.fromisoformat(r.end_date) > limit:
            out.rejects.append((r.__dict__, "end date in the future"))
            continue
        if r.start_date and date.fromisoformat(r.start_date) > date.fromisoformat(r.end_date):
            out.rejects.append((r.__dict__, "start after end"))
            continue
        if r.sample_size is not None and not (100 <= r.sample_size <= 50000):
            out.rejects.append((r.__dict__, f"sample size {r.sample_size}"))
            continue
        key = poll_key(r.pollster, r.end_date, "approval", "US", None)
        out.rows.append(dict(poll_key=key, pollster=r.pollster, start_date=r.start_date, end_date=r.end_date,
                             sample_size=r.sample_size, population=r.population, approve=r.approve, disapprove=r.disapprove,
                             source_url=r.source_url, wiki_revision=r.wiki_revision))
    dedup = {}
    for row in out.rows:
        dedup[row["poll_key"]] = row
    out.rows = list(dedup.values())
    return out


GROWTH_SERIES = {"A191RL1Q225SBEA"}


def clean_econ(recs: list[EconRecord]) -> Clean:
    out = Clean()
    for r in recs:
        if r.value is None:
            continue
        if r.series_id in GROWTH_SERIES and not (-20 <= r.value <= 20):
            out.rejects.append((r.__dict__, "growth rate outside ±20"))
            continue
        if r.series_id not in GROWTH_SERIES and r.value <= 0:
            out.rejects.append((r.__dict__, "non-positive level"))
            continue
        out.rows.append(dict(series_id=r.series_id, obs_date=r.obs_date, value=r.value, realtime_start=r.realtime_start,
                             source_url=r.source_url))
    return out


def clean_fec(recs: list[FecRecord], previous_cash: dict[str, float]) -> Clean:
    out = Clean()
    for r in recs:
        vals = [r.receipts, r.cash_on_hand, r.small_donor_receipts]
        if any(x is not None and x < 0 for x in vals):
            out.rejects.append((r.__dict__, "negative money"))
            continue
        flag = None
        prev = previous_cash.get(r.candidate_id, 0.0)
        if r.cash_on_hand is not None and r.receipts is not None and r.cash_on_hand > r.receipts + prev + 1:
            flag = "cash exceeds receipts plus previous cash"
            out.flags.append(f"FEC {r.candidate_id}: {flag}")
        out.rows.append(dict(candidate_id=r.candidate_id, fec_candidate_id=r.fec_candidate_id, receipts=r.receipts,
                             cash_on_hand=r.cash_on_hand, small_donor_receipts=r.small_donor_receipts,
                             coverage_end_date=r.coverage_end_date, flag=flag, name=r.name, party=r.party,
                             first_file_date=r.first_file_date))
    return out


def validate_manual(m: dict) -> Optional[str]:
    """Returns an error message, or None if the manual entry is acceptable (spec 5.3)."""
    if not m.get("as_of_date") or not m.get("source_url"):
        return "as_of_date and source_url are required"
    try:
        d = date.fromisoformat(str(m["as_of_date"]))
    except ValueError:
        return "as_of_date must be YYYY-MM-DD"
    if d > datetime.now(timezone.utc).date() + timedelta(days=1):
        return "as_of_date is in the future"
    if not str(m["source_url"]).startswith(("http://", "https://")):
        return "source_url must be a link"
    t = m.get("input_type")
    if t == "in_party_fav":
        if not m.get("candidate_id"):
            return "candidate_id is required"
        parts = [m.get("favorable"), m.get("unfavorable"), m.get("no_opinion")]
        if any(p is None for p in parts[:2]):
            return "favorable and unfavorable are required"
        if any(p is not None and not (0 <= p <= 100) for p in parts):
            return "percentages must be 0–100"
        if sum(p or 0 for p in parts) > 102:
            return "favorable + unfavorable + haven't heard must be ≤ 102"
    elif t in ("party_fav_gap", "top_issue_trust_gap", "party_id_gap", "generic_ballot"):
        if m.get("value") is None or not (-40 <= m["value"] <= 40):
            return "value must be between −40 and +40"
    elif t == "approval":
        a, dis = m.get("approve"), m.get("disapprove")
        if a is None or dis is None or not (20 <= a <= 80 and 20 <= dis <= 80) or a + dis > 100:
            return "approve and disapprove must each be 20–80 and sum to ≤ 100"
    else:
        return f"unknown input_type {t}"
    return None


def layout_guard(n_now: int, n_before: Optional[int]) -> bool:
    """True if the result looks like a layout change: zero records, or fewer than half the last count."""
    if n_now == 0:
        return True
    return n_before is not None and n_before > 0 and n_now < n_before * settings()["validation"]["layout_guard_ratio"]
