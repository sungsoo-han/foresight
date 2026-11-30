"""Orchestrates a refresh (spec 4.3): pick due sources, fetch in parallel (per-host politeness lives in
scrapers/base.py), validate, store, then run the model. A failing source never stops the others: it keeps its
last good values and its dot goes amber/red."""
from __future__ import annotations

import json
import logging
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from .candidates import Registry
from .clean import validate as V
from .config_loader import current_cycle, settings, sources_cfg
from .db import content, store
from .scrapers import (ddhq, fec, fred, gdelt, kalshi, polymarket, status, voteview, wiki_bios, wiki_polls)
from .scrapers import market_micro, pageviews
from .scrapers import bills
from .scrapers.base import LayoutChanged, redact, save_failed
from .scrapers.records import ScrapeResult

MODEL_SOURCES = ["kalshi", "polymarket", "wiki_polls", "approval", "fred", "fec", "status"]
# market_depth and pageviews feed the model (time-weighted prices, ranges, name recognition) but change slowly, so
# the forecast never waits for them: each model run reads their latest stored values.
DISPLAY_SOURCES = ["wiki_bios", "voteview", "gdelt", "market_depth", "pageviews", "bills"]
ALL_SOURCES = MODEL_SOURCES + DISPLAY_SOURCES + ["ddhq"]


@dataclass
class Job:
    id: str
    force: bool
    started_at: str
    only: Optional[list[str]] = None
    sources: dict[str, str] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    done: bool = False
    finished_at: Optional[str] = None
    error: Optional[str] = None
    forecast_ready: bool = False
    timings: dict[str, float] = field(default_factory=dict)
    began: dict[str, str] = field(default_factory=dict)      # when each source started (for the progress screen)
    model: str = "pending"                                     # pending → running → ok | skipped
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def set(self, sid: str, state: str, err: Optional[str] = None) -> None:
        with self.lock:
            self.sources[sid] = state
            if state == "running":
                self.began[sid] = store.now_iso()
            if err:
                self.errors[sid] = err

    def snapshot(self) -> tuple[dict[str, str], dict[str, str]]:
        with self.lock:
            return dict(self.sources), dict(self.errors)


_jobs: dict[str, Job] = {}
_jobs_lock = threading.Lock()
_active: Optional[str] = None
# The model step registers itself here (model/run.py) so refresh doesn't import the model eagerly.
MODEL_HOOK: Optional[Callable[[Job], None]] = None
# Exponential retry backoff (minutes) for non-429 model-source failures (e.g. opened offline / transient 5xx).
_MODEL_RETRY_BACKOFF_MIN = (5, 15, 30, 60, 120, 240)
# Coalesce sources finishing a few minutes apart into the same refresh job once any source crosses its cutoff.
_COALESCE_GRACE_MIN = 5.0


def source_enabled(sid: str) -> bool:
    cfg = sources_cfg()
    key = "wiki_polls" if sid == "approval" else sid
    if sid == "approval":
        return bool(cfg.get("approval", {}).get("enabled", True))
    if sid == "ddhq":
        return ddhq.enabled()
    return bool(cfg.get(key, {}).get("enabled", True))


def is_due(sid: str, force: bool, now: Optional[datetime] = None, grace_minutes: float = 0.0) -> bool:
    if not source_enabled(sid):
        return False
    if sid == "bills":
        # Bills are looked up by the member numbers Voteview supplies. Until those exist there is nothing to read,
        # even on a forced refresh (where both would otherwise start side by side).
        from . import evidence
        evidence.ensure_schema()
        if not store.q1("SELECT 1 FROM voteview_icpsr LIMIT 1"):
            return False
    if force:
        return True
    cfg = settings()
    scfg = cfg["sources"].get(sid, {})
    mins = scfg.get("refresh_min")
    if mins is None:
        return False
    # FEC numbers only exist once someone files (Samuel: "a bit early to turn on FEC filings"): check weekly
    # until a tracked candidate has filed, then on the normal daily schedule.
    if sid == "fec" and scfg.get("refresh_min_before_filing") and not store.q1("SELECT 1 FROM fec_filings LIMIT 1"):
        mins = scfg["refresh_min_before_filing"]
    # Respect auto_refresh_minutes as a cadence floor when raised above a source's own refresh_min.
    cadence_min = int(cfg.get("auto_refresh_minutes") or 0)
    if cadence_min > 0:
        mins = max(int(mins), cadence_min)
    st = store.get_state(sid)
    last = store.parse_iso(st.get("last_success"))
    now = now or datetime.now(timezone.utc)
    # Back off after a rate limit (HTTP 429) on any source, after any failure of a display-only source,
    # and with exponential backoff after transient failures on model sources (e.g. offline startup).
    fails = int(st.get("consecutive_failures") or 0)
    limited = "HTTP 429" in (st.get("last_error") or "")
    if fails > 0:
        tried = store.parse_iso(st.get("last_attempt"))
        if tried:
            if limited or sid in DISPLAY_SOURCES:
                if (now - tried) < timedelta(hours=float(cfg["http"].get("rate_limit_backoff_hours", 6))):
                    return False
            else:
                backoff_m = min(_MODEL_RETRY_BACKOFF_MIN[min(fails - 1, len(_MODEL_RETRY_BACKOFF_MIN) - 1)], int(mins))
                if (now - tried) < timedelta(minutes=backoff_m):
                    return False
    # Voteview rows saved before chamber percentiles existed: fetch once more to fill them in.
    if sid == "voteview" and store.q1("SELECT 1 FROM voteview WHERE chamber_pct IS NULL LIMIT 1"):
        return True
    # Status proposals saved before deep links and auto-status existed: fetch once more to apply/upgrade them.
    if sid == "status" and store.q1("SELECT 1 FROM status_proposals WHERE resolved IS NULL AND source_url LIKE '%#Candidates' LIMIT 1"):
        return True
    if sid in ("voteview", "bills") and _evidence_backfill_due(sid, now):
        return True
    if sid == "bills" and not store.q1("SELECT 1 FROM member_bills_state LIMIT 1"):
        return False              # nothing to read until Voteview has supplied the member list (checked hourly above)
    if sid == "wiki_bios" and last is not None and (now - last) < timedelta(minutes=mins):
        # Profiles are built automatically with the bios: if anyone tracked still lacks one (e.g. a new name from the
        # markets, or a fresh install), run again, at most once an hour.
        try:
            from .db.content import current_registry
            from .autoprofile import stale
            missing = stale(list(current_registry()))
            tried = store.parse_iso(st.get("last_attempt"))
            if missing and (tried is None or (now - tried) >= timedelta(hours=1)):
                return True
        except Exception:
            pass
    effective_mins = max(0.0, float(mins) - max(0.0, float(grace_minutes)))
    return last is None or (now - last) >= timedelta(minutes=effective_mins)


def due_sources(force: bool = False, now: Optional[datetime] = None, grace_minutes: float = 0.0) -> list[str]:
    """Return enabled sources due for refresh at `now`."""
    now = now or datetime.now(timezone.utc)
    return [s for s in ALL_SOURCES if is_due(s, force, now=now, grace_minutes=grace_minutes)]


# ───────────────────────── per-source store functions ─────────────────────────

def _previous_prices() -> dict[tuple, float]:
    rows = store.q("""SELECT venue, market, COALESCE(candidate_id, party) AS who, used_price FROM market_prices m
                      WHERE fetched_at = (SELECT MAX(fetched_at) FROM market_prices m2 WHERE m2.venue = m.venue)""")
    return {(r["venue"], r["market"], r["who"]): r["used_price"] for r in rows}


def store_markets(sid: str, res: ScrapeResult, reg: Registry, job_id: str) -> tuple[int, list[str]]:
    c = V.clean_markets(res.records, reg, _previous_prices())
    t = store.now_iso()
    for row in c.rows:
        row["fetched_at"] = t
        row["job_id"] = job_id
    store.insert_many("market_prices", c.rows)
    for raw, why in c.rejects:
        store.reject(sid, raw, why)
    for n in c.unmatched:
        store.log_unmatched(n, sid)
    for (venue, market), s in c.extra.get("sums", {}).items():
        store.insert_many("market_event_flags", [dict(fetched_at=t, venue=venue, market=market, price_sum=s,
                                                      flag=None if 0.9 <= s <= 1.3 else "prices don't add up")])
    # Samuel's dynamic-roster rule: nomination-market names ≥1% become provisional candidates.
    for p in V.provisional_from_new_names(c.new_names, reg):
        with store.tx() as con:
            con.execute("""INSERT INTO provisional_candidates(id, name, party, first_seen_at, source, max_price)
                           VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET max_price=MAX(max_price, excluded.max_price)""",
                        (p["id"], p["name"], p["party"], t, p["source"], p["max_price"]))
            # Link this fetch's rows to the new ID now, so the model sees their prices in this same refresh.
            con.execute("UPDATE market_prices SET candidate_id=? WHERE candidate_id IS NULL AND raw_name=? AND fetched_at=? AND venue=?",
                        (p["id"], p["name"], t, sid))
    for n in c.new_names:
        if n["party"] is None:     # only in the winner market: no party to model with, so a notice only
            store.log_unmatched(n["name"], f"{sid}:{n['market']}", n["price"], "new name in markets")
    return len(c.rows), c.flags


def store_polls(sid: str, res: ScrapeResult, reg: Registry) -> tuple[int, list[str]]:
    now = datetime.now(timezone.utc)
    c = V.clean_polls(res.records, reg, now)
    t = store.now_iso()
    with store.tx() as con:
        for r in c.rows:
            con.execute("""INSERT INTO polls(poll_key, pollster, start_date, end_date, sample_size, population, geography, race,
                           matchup, candidate_id, share, source_url, wiki_revision, first_seen_at, last_seen_at, version_flag, fetched_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                           ON CONFLICT(poll_key, candidate_id) DO UPDATE SET share=excluded.share, last_seen_at=excluded.last_seen_at,
                             wiki_revision=excluded.wiki_revision, sample_size=excluded.sample_size, population=excluded.population,
                             version_flag=excluded.version_flag, fetched_at=excluded.fetched_at
                           WHERE COALESCE(excluded.wiki_revision,0) >= COALESCE(polls.wiki_revision,0)""",
                        (r["poll_key"], r["pollster"], r["start_date"], r["end_date"], r["sample_size"], r["population"],
                         r["geography"], r["race"], r["matchup"], r["candidate_id"], r["share"], r["source_url"],
                         r["wiki_revision"], t, t, r["version_flag"], t))
    for raw, why in c.rejects:
        store.reject(sid, raw, why)
    for n in c.unmatched:
        store.log_unmatched(n, sid)
    return len(c.rows), c.flags


def store_approval(sid: str, res: ScrapeResult) -> tuple[int, list[str]]:
    c = V.clean_approval(res.records, datetime.now(timezone.utc))
    t = store.now_iso()
    with store.tx() as con:
        for r in c.rows:
            con.execute("""INSERT INTO approval_polls(poll_key, pollster, start_date, end_date, sample_size, population, approve,
                           disapprove, source_url, wiki_revision, first_seen_at, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                           ON CONFLICT(poll_key) DO UPDATE SET approve=excluded.approve, disapprove=excluded.disapprove,
                             wiki_revision=excluded.wiki_revision, fetched_at=excluded.fetched_at
                           WHERE COALESCE(excluded.wiki_revision,0) >= COALESCE(approval_polls.wiki_revision,0)""",
                        (r["poll_key"], r["pollster"], r["start_date"], r["end_date"], r["sample_size"], r["population"],
                         r["approve"], r["disapprove"], r["source_url"], r["wiki_revision"], t, t))
    for raw, why in c.rejects:
        store.reject(sid, raw, why)
    return len(c.rows), c.flags


def store_econ(sid: str, res: ScrapeResult) -> tuple[int, list[str]]:
    c = V.clean_econ(res.records)
    t = store.now_iso()
    n = 0
    with store.tx() as con:
        for r in c.rows:
            # A new vintage only when the value changed (revisions tracked, no daily duplicates).
            last = con.execute("SELECT value FROM econ WHERE series_id=? AND obs_date=? ORDER BY realtime_start DESC LIMIT 1",
                               (r["series_id"], r["obs_date"])).fetchone()
            if last is not None and last["value"] == r["value"]:
                continue
            con.execute("INSERT OR REPLACE INTO econ VALUES (?,?,?,?,?,?)",
                        (r["series_id"], r["obs_date"], r["value"], r["realtime_start"], t, r["source_url"]))
            n += 1
    for raw, why in c.rejects:
        store.reject(sid, raw, why)
    return len(c.rows), c.flags


def store_fec(sid: str, res: ScrapeResult, reg: Registry) -> tuple[int, list[str]]:
    prev = {r["candidate_id"]: r["cash_on_hand"] or 0 for r in store.q(
        "SELECT candidate_id, cash_on_hand FROM fec_totals f WHERE fetched_at=(SELECT MAX(fetched_at) FROM fec_totals f2 WHERE f2.candidate_id=f.candidate_id)")}
    c = V.clean_fec(res.records, prev)
    t = store.now_iso()
    with store.tx() as con:
        for r in c.rows:
            con.execute("INSERT OR REPLACE INTO fec_filings VALUES (?,?,?,?,?,?)",
                        (r["candidate_id"], r["fec_candidate_id"], r["name"], r["party"], r["first_file_date"], t))
            con.execute("""INSERT INTO fec_totals(candidate_id, fec_candidate_id, fetched_at, receipts, cash_on_hand,
                           small_donor_receipts, coverage_end_date, flag) VALUES (?,?,?,?,?,?,?,?)""",
                        (r["candidate_id"], r["fec_candidate_id"], t, r["receipts"], r["cash_on_hand"],
                         r["small_donor_receipts"], r["coverage_end_date"], r["flag"]))
    # Filing with the FEC is official evidence of a declared run: auto-apply unless the user dismissed it.
    yr = current_cycle().year
    proposals = {r["key"]: r["resolved"] for r in store.q("SELECT key, resolved FROM status_proposals")}
    for r in c.rows:
        cand = reg.get(r["candidate_id"])
        if cand and cand.status not in ("declared", "nominee"):
            if proposals.get(f"{cand.id}:declared") == "dismissed":
                continue
            apply_status_auto(
                cand.id, cand.status, "declared",
                f"Filed FEC Form 2 as a {yr} presidential candidate ({r['fec_candidate_id']})",
                f"https://www.fec.gov/data/candidate/{r['fec_candidate_id']}/",
            )
            cand.status = "declared"
    for raw, why in c.rejects:
        store.reject(sid, raw, why)
    return len(c.rows), c.flags


def propose_status(cid: str, current: str, proposed: str, evidence: str, url: str) -> None:
    key = f"{cid}:{proposed}"
    with store.tx() as con:
        con.execute("""INSERT INTO status_proposals(key, candidate_id, current_status, proposed_status, evidence, source_url, first_seen_at)
                       VALUES (?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET evidence=excluded.evidence, current_status=excluded.current_status,
                         source_url=excluded.source_url""",
                    (key, cid, current, proposed, evidence, url, store.now_iso()))


def apply_status_auto(cid: str, current: str, new_status: str, evidence: str, url: str) -> None:
    """Apply a high-confidence status change automatically and mark any matching/stale open notice as auto-resolved."""
    key = f"{cid}:{new_status}"
    now = store.now_iso()
    with store.tx() as con:
        con.execute("INSERT OR REPLACE INTO status_overrides(candidate_id, status, accepted_at) VALUES (?,?,?)",
                    (cid, new_status, now))
        con.execute("""INSERT INTO status_proposals(key, candidate_id, current_status, proposed_status, evidence, source_url, first_seen_at, resolved)
                       VALUES (?,?,?,?,?,?,?, 'auto')
                       ON CONFLICT(key) DO UPDATE SET evidence=excluded.evidence, current_status=excluded.current_status,
                         source_url=excluded.source_url, resolved='auto'
                       WHERE COALESCE(status_proposals.resolved, '') != 'dismissed'""",
                    (key, cid, current, new_status, evidence, url, now))
        con.execute("UPDATE status_proposals SET resolved='auto' WHERE candidate_id=? AND resolved IS NULL", (cid,))


def store_status(sid: str, res: ScrapeResult, reg: Registry) -> tuple[int, list[str]]:
    proposals = {r["key"]: r["resolved"] for r in store.q("SELECT key, resolved FROM status_proposals")}
    seen_status: dict[str, str] = {}
    for r in res.records:
        cand = reg.get(r.candidate_id)
        if cand is None:
            continue
        seen_status[cand.id] = r.status
        if r.status == cand.status:
            continue
        if r.status == "potential" and cand.status in ("potential", "declared"):
            continue
        key = f"{cand.id}:{r.status}"
        if proposals.get(key) == "dismissed":
            continue
        if r.confident:
            apply_status_auto(cand.id, cand.status, r.status, r.evidence, r.source_url)
            proposals[key] = "auto"
            cand.status = r.status
        else:
            ev = f"{r.evidence} — needs review ({r.uncertainty_reason})" if r.uncertainty_reason else f"{r.evidence} — needs review"
            propose_status(cand.id, cand.status, r.status, ev, r.source_url)

    # Auto-restore candidates who were previously auto-marked declined/withdrawn if Wikipedia no longer lists them
    # under Declined to run / Withdrawn (so anyone who re-enters comes back automatically on refresh).
    parsed_parties = set((res.meta or {}).get("parsed_parties") or [])
    if parsed_parties:
        overrides = store.q("SELECT candidate_id, status FROM status_overrides")
        for row in overrides:
            cid, st = row["candidate_id"], row["status"]
            if st not in ("declined", "withdrawn"):
                continue
            cand = reg.get(cid)
            if cand is None or cand.party not in parsed_parties:
                continue
            if proposals.get(f"{cid}:{st}") != "auto":
                continue
            if seen_status.get(cid) not in ("declined", "withdrawn"):
                with store.tx() as con:
                    con.execute("DELETE FROM status_overrides WHERE candidate_id=?", (cid,))
                    con.execute("UPDATE status_proposals SET resolved='auto' WHERE candidate_id=? AND resolved IS NULL", (cid,))
                cand.status = "potential"
    return len(res.records), []


def store_bios(sid: str, res: ScrapeResult) -> tuple[int, list[str]]:
    t = store.now_iso()
    with store.tx() as con:
        old = {r["candidate_id"]: r["thumbnail_url"] for r in con.execute("SELECT candidate_id, thumbnail_url FROM wiki_bios")}
        con.executemany("INSERT OR REPLACE INTO wiki_bios VALUES (?,?,?,?,?,?)",
                        [(r.candidate_id, r.title, r.extract, r.thumbnail_url, r.page_url, t) for r in res.records])
    from . import portraits
    for r in res.records:                       # a new lead image on Wikipedia → re-process that portrait
        if old.get(r.candidate_id) and old[r.candidate_id] != r.thumbnail_url:
            portraits.photo_path(r.candidate_id).unlink(missing_ok=True)
    # Black-and-white portraits: top candidates first, in the background (display only; ~3 s per photo to be
    # polite to Wikimedia, so it must never hold up a refresh).
    top = top_ids(10)
    rest = [r.candidate_id for r in res.records if r.candidate_id not in top]
    from . import autoprofile
    from .db.content import current_registry

    def profiles() -> None:
        reg = current_registry()
        order = [reg.get(i) for i in top + rest if reg.get(i)] + [c for c in reg if c.id not in set(top + rest)]
        autoprofile.refresh_all(order)          # automated, AI-free profiles (weekly, with the bios)

    # Profiles (Wikipedia/Wikidata API) and portraits (upload.wikimedia.org) use different hosts: run side by side.
    threading.Thread(target=profiles, daemon=True, name="profiles").start()
    threading.Thread(target=lambda: portraits.prefetch(top + rest), daemon=True, name="portraits").start()
    return len(res.records), []


def _evidence_backfill_due(sid: str, now: Optional[datetime] = None) -> bool:
    """Issue evidence that has never been filled in: member numbers and anchor votes (voteview), or bills once the
    member numbers exist. Tried at most once an hour until it succeeds."""
    from . import evidence
    evidence.ensure_schema()
    if not store.q1("SELECT 1 FROM voteview LIMIT 1"):
        return False
    if sid == "voteview":
        missing = not store.q1("SELECT 1 FROM voteview_icpsr LIMIT 1") or not store.q1("SELECT 1 FROM anchor_votes_state LIMIT 1")
    else:
        missing = bool(store.q1("SELECT 1 FROM voteview_icpsr LIMIT 1")) and not store.q1("SELECT 1 FROM member_bills_state LIMIT 1")
    st = store.get_state(sid)
    tried = store.parse_iso(st.get("last_attempt"))
    now = now or datetime.now(timezone.utc)
    # A rate limit (HTTP 429) gets the same back-off as every other source, not the hourly retry.
    wait_h = float(settings()["http"].get("rate_limit_backoff_hours", 6)) if "HTTP 429" in (st.get("last_error") or "") else 1.0
    return missing and (tried is None or (now - tried) >= timedelta(hours=wait_h))


def current_congress(now: Optional[datetime] = None) -> int:
    now = now or datetime.now(timezone.utc)
    return (now.year - 1789) // 2 + 1 - (1 if now.year % 2 == 1 and (now.month, now.day) < (1, 3) else 0)


def _tracked_members() -> list[dict]:
    """Tracked members of Congress with their Voteview number, per Congress and chamber."""
    return [dict(r) for r in store.q("SELECT bioguide_id, congress, chamber, icpsr FROM voteview_icpsr")]


def refresh_anchor_votes() -> list[str]:
    """Read the Voteview vote files that are needed (see scrapers/voteview.py) and save how tracked members voted on
    the anchor roll calls. Returns notes about anything that did not check out; failed files keep their last rows."""
    state = {(r["congress"], r["chamber"]): r["roster_key"] for r in store.q("SELECT congress, chamber, roster_key FROM anchor_votes_state")}
    got = voteview.scrape_anchor_votes(_tracked_members(), state, current_congress())
    t = store.now_iso()
    with store.tx() as con:
        for d in got.done:        # replace that file's rows in one go, so a dropped anchor leaves nothing behind
            con.execute("DELETE FROM anchor_votes_cast WHERE congress=? AND chamber=?", (d["congress"], d["chamber"]))
            con.execute("INSERT OR REPLACE INTO anchor_votes_state(congress, chamber, roster_key, fetched_at) VALUES (?,?,?,?)",
                        (d["congress"], d["chamber"], d["roster_key"], t))
        con.executemany("INSERT OR REPLACE INTO anchor_votes_cast(bioguide_id, congress, chamber, rollnumber, vote_cast, vote_date, fetched_at)"
                        " VALUES (?,?,?,?,?,?,?)",
                        [(c["bioguide_id"], c["congress"], c["chamber"], c["rollnumber"], c["cast"], c["vote_date"], t) for c in got.cast])
    return [f"Anchor votes: {p}" for p in got.problems]


def scrape_bills() -> ScrapeResult:
    from . import evidence
    evidence.ensure_schema()
    state = {(r["congress"], r["bill_type"]): dict(r) for r in store.q("SELECT congress, bill_type, roster_key, last_modified FROM member_bills_state")}
    members = _tracked_members()
    got = bills.fetch_member_bills(members, state, current_congress())
    if got.problems and not got.files and not got.unchanged:
        raise RuntimeError("Bill data could not be loaded (" + "; ".join(got.problems)[:200] + "). Showing the last saved bills.")
    res = ScrapeResult(bills.SOURCE_ID, records=got.files, bytes=got.bytes, warnings=[f"Not loaded: {p}" for p in got.problems])
    res.unchanged = not got.files and not got.problems
    return res


def store_bills(sid: str, res: ScrapeResult) -> tuple[int, list[str]]:
    t = store.now_iso()
    n = 0
    with store.tx() as con:
        for f in res.records:     # one zip = one Congress and bill type: swap its rows in a single transaction
            con.execute("DELETE FROM member_bills WHERE congress=? AND bill_type=?", (f["congress"], f["bill_type"].upper()))
            con.executemany("INSERT OR REPLACE INTO member_bills(bioguide_id, role, congress, bill_type, number, title, policy_area,"
                            " introduced, latest_action, became_law, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            [(r["bioguide_id"], r["role"], r["congress"], r["bill_type"], r["number"], r["title"], r["policy_area"],
                              r["introduced"], r["latest_action"], r["became_law"], t) for r in f["rows"]])
            con.execute("INSERT OR REPLACE INTO member_bills_state(congress, bill_type, roster_key, last_modified, bills, fetched_at)"
                        " VALUES (?,?,?,?,?,?)", (f["congress"], f["bill_type"], f["roster_key"], f["last_modified"], f["bills"], t))
            n += len(f["rows"])
    return n, []


def store_voteview(sid: str, res: ScrapeResult) -> tuple[int, list[str]]:
    from . import evidence
    evidence.ensure_schema()
    t = store.now_iso()
    with store.tx() as con:
        con.executemany("INSERT OR REPLACE INTO voteview_icpsr(bioguide_id, congress, chamber, icpsr) VALUES (?,?,?,?)",
                        [(r.bioguide_id, r.congress, r.chamber, r.icpsr) for r in res.records if r.icpsr is not None])
        con.executemany("INSERT OR REPLACE INTO voteview(bioguide_id, congress, chamber, nominate_dim1, nominate_dim2, fetched_at,"
                        " chamber_pct) VALUES (?,?,?,?,?,?,?)",
                        [(r.bioguide_id, r.congress, r.chamber, r.nominate_dim1, r.nominate_dim2, t, r.chamber_pct) for r in res.records])
    try:                          # anchor roll calls for the issue evidence; a failure here never fails the scores above
        notes = refresh_anchor_votes()
    except Exception as e:
        log.warning("anchor votes failed: %s", e)
        notes = ["Anchor votes could not be updated; showing the last saved votes."]
    return len(res.records), notes


def store_market_micro(sid: str, res: ScrapeResult, reg: Registry, job_id: str) -> tuple[int, list[str]]:
    """Order-book spread/depth and the 24-hour time-weighted price per contract (Workstream B1)."""
    t = store.now_iso()
    rows = []
    for r in res.records:
        party = cid = None
        if r.market == "party":
            party = V.party_from_label(r.raw_name)
            if party is None:
                continue
        else:
            cid = V.resolve_market_name(reg, r.venue, r.raw_name)
        spread = (r.ask - r.bid) if r.bid is not None and r.ask is not None and r.ask >= r.bid else None
        micro = None
        if spread is not None and r.bid_size and r.ask_size:
            micro = (r.bid * r.ask_size + r.ask * r.bid_size) / (r.bid_size + r.ask_size)
        rows.append(dict(fetched_at=t, venue=r.venue, market=r.market, candidate_id=cid, party=party, raw_name=r.raw_name,
                         contract=r.contract, bid=r.bid, ask=r.ask, spread=spread, bid_depth=r.bid_depth,
                         ask_depth=r.ask_depth, microprice=micro, twap_24h=r.twap_24h, rv_daily=r.rv_daily,
                         n_points=r.n_points, last_point_at=r.last_point_at, job_id=job_id))
    store.insert_many("market_micro", rows)
    return len(rows), res.warnings


def store_pageviews(sid: str, res: ScrapeResult) -> tuple[int, list[str]]:
    t = store.now_iso()
    with store.tx() as con:
        con.executemany("INSERT OR REPLACE INTO pageviews(candidate_id, date, views, title, fetched_at) VALUES (?,?,?,?,?)",
                        [(r.candidate_id, r.date, r.views, r.title, t) for r in res.records])
    return len(res.records), []


def store_gdelt(sid: str, res: ScrapeResult) -> tuple[int, list[str]]:
    t = store.now_iso()
    with store.tx() as con:
        con.executemany("INSERT OR REPLACE INTO gdelt_buzz VALUES (?,?,?,?)",
                        [(r.candidate_id, r.date, r.value, t) for r in res.records])
    return len(res.records), res.warnings


log = logging.getLogger("foresight.refresh")


def expected_seconds() -> dict[str, float]:
    """Typical time each source takes (median of its last successful pulls), so the progress screen can show how far
    along a running source probably is."""
    out: dict[str, float] = {}
    rows = store.q("SELECT source_id, (julianday(finished_at) - julianday(started_at)) * 86400 AS s FROM fetch_log "
                   "WHERE status IN ('ok','stale') AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 400")
    by: dict[str, list[float]] = {}
    for r in rows:
        if r["s"] is not None and len(by.setdefault(r["source_id"], [])) < 10:
            by[r["source_id"]].append(float(r["s"]))
    for sid, v in by.items():
        v.sort()
        out[sid] = round(max(1.0, v[len(v) // 2]), 1)
    return out


def background_progress() -> dict[str, list[int]]:
    """Work that carries on after the sources are in: automated profiles and black-and-white portraits."""
    from . import autoprofile, portraits
    from .db.content import current_registry
    reg = list(current_registry())
    with_photo = [r["candidate_id"] for r in store.q("SELECT candidate_id FROM wiki_bios WHERE thumbnail_url IS NOT NULL AND thumbnail_url != ''")]
    return {"profiles": [len(reg) - len(autoprofile.stale(reg)), len(reg)],
            "portraits": [sum(1 for c in with_photo if portraits.photo_path(c).exists()), len(with_photo)]}


def build_missing_profiles() -> None:
    """At startup: build any automated profile that is missing or out of date (fresh install, new name from the
    markets, or improved extraction rules), top candidates first. Cached pages make rebuilds cheap."""
    from . import autoprofile
    from .db.content import current_registry
    try:
        reg = current_registry()
        todo = autoprofile.stale(list(reg))
        if todo:
            top = top_ids(10)
            todo.sort(key=lambda c: top.index(c.id) if c.id in top else 99)
            log.info("building %d automated profiles", len(todo))
            autoprofile.refresh_all(todo)
    except Exception as e:  # never take the engine down over display content
        log.warning("startup profile build failed: %s", e)


def top_ids(n: int = 10) -> list[str]:
    row = store.q1("SELECT json FROM forecasts ORDER BY id DESC LIMIT 1")
    if row:
        return [b["id"] for b in json.loads(row["json"]).get("board", [])][:n]
    from .config_loader import load_yaml
    return [c["id"] for c in load_yaml("seed_snapshot.yaml")["candidates"]][:n]


def run_source(sid: str, reg: Registry, force: bool, job_id: str) -> tuple[str, Optional[str], int]:
    """Fetch + validate + store one source. Returns (status, error, records)."""
    started = store.now_iso()
    st = store.get_state(sid)
    try:
        if sid == "kalshi":
            res = kalshi.scrape()
        elif sid == "polymarket":
            res = polymarket.scrape()
        elif sid == "wiki_polls":
            res = wiki_polls.scrape(force=force)
        elif sid == "approval":
            res = wiki_polls.scrape_approval(force=force)
        elif sid == "fred":
            res = fred.scrape()
        elif sid == "fec":
            res = fec.scrape(reg)
        elif sid == "status":
            res = status.scrape(reg)
        elif sid == "wiki_bios":
            from . import autoprofile
            for c in reg:                      # new names from the markets: find their Wikipedia page first
                if not c.wikipedia_title:
                    try:
                        ident = autoprofile.resolve_identity(c)
                        if ident:
                            c.wikipedia_title = ident["wikipedia_title"]
                            c.bioguide_id = c.bioguide_id or ident["bioguide_id"]
                    except Exception:
                        pass
            res = wiki_bios.scrape(list(reg))
        elif sid == "voteview":
            res = voteview.scrape({c.bioguide_id for c in reg if c.bioguide_id})
        elif sid == "gdelt":
            # Rate limits: a few candidates per refresh, oldest data first, rotating through the top 10.
            ids = [i for i in top_ids() if reg.get(i)]
            age = {r["candidate_id"]: r["t"] for r in store.q("SELECT candidate_id, MAX(fetched_at) AS t FROM gdelt_buzz GROUP BY candidate_id")}
            ids.sort(key=lambda i: age.get(i) or "")
            n = int(settings()["sources"]["gdelt"].get("per_refresh", 3))
            res = gdelt.scrape([reg.get(i) for i in ids[:n]])
        elif sid == "market_depth":
            res = market_micro.scrape()
        elif sid == "pageviews":
            seen = {r["candidate_id"]: r["t"] for r in store.q("SELECT candidate_id, MAX(fetched_at) AS t FROM pageviews GROUP BY candidate_id")}
            res = pageviews.scrape(sorted((c for c in reg if c.active), key=lambda c: seen.get(c.id) or ""))
        elif sid == "bills":
            res = scrape_bills()
        elif sid == "ddhq":
            res = ddhq.scrape()
        else:
            raise ValueError(f"unknown source {sid}")

        if res.unchanged:
            store.put_state(sid, last_success=store.now_iso(), last_attempt=started, last_error=None,
                            consecutive_failures=0, flag=None, meta=res.meta or st.get("meta", {}),
                            note="Unchanged since last check")
            _log(sid, started, "ok", None, res, 0, job_id)
            return "ok", None, 0

        # Layout-change guard: per page for Wikipedia (some pages are re-parsed alone), else per source.
        if sid in ("wiki_polls", "approval"):
            for title, info in res.meta.get("pages", {}).items():
                if V.layout_guard(info["records"], info.get("previous")):
                    raise LayoutChanged(f"{title}: {info['records']} rows (was {info.get('previous')})")
        elif sid not in ("status", "fec", "gdelt", "market_depth", "pageviews", "bills") and V.layout_guard(len(res.records), st.get("last_records")):
            raise LayoutChanged(f"{len(res.records)} records (was {st.get('last_records')})")

        if sid in ("kalshi", "polymarket"):
            n, flags = store_markets(sid, res, reg, job_id)
        elif sid == "wiki_polls":
            n, flags = store_polls(sid, res, reg)
        elif sid == "approval":
            n, flags = store_approval(sid, res)
        elif sid == "fred":
            n, flags = store_econ(sid, res)
        elif sid == "fec":
            n, flags = store_fec(sid, res, reg)
        elif sid == "status":
            n, flags = store_status(sid, res, reg)
        elif sid == "wiki_bios":
            n, flags = store_bios(sid, res)
        elif sid == "voteview":
            n, flags = store_voteview(sid, res)
        elif sid == "gdelt":
            n, flags = store_gdelt(sid, res)
        elif sid == "market_depth":
            n, flags = store_market_micro(sid, res, reg, job_id)
        elif sid == "pageviews":
            n, flags = store_pageviews(sid, res)
        elif sid == "bills":
            n, flags = store_bills(sid, res)
        else:
            n, flags = 0, []
        note = "; ".join(dict.fromkeys(res.warnings + flags))[:400] or None
        store.put_state(sid, last_success=store.now_iso(), last_attempt=started, last_error=None, consecutive_failures=0,
                        last_records=len(res.records), flag="amber" if flags else None, note=note,
                        meta=res.meta or st.get("meta", {}))
        _log(sid, started, "ok", None, res, n, job_id)
        return "ok", None, n
    except Exception as e:  # never crash on a bad source (rule 8)
        msg = redact(f"{type(e).__name__}: {e}")[:300]
        if isinstance(e, LayoutChanged):
            raw = locals().get("res")
            payload = "\n\n----\n\n".join(raw.raw) if raw is not None and raw.raw else repr(raw)
            save_failed(sid, sid, payload, msg)
        store.put_state(sid, last_attempt=started, last_error=msg,
                        consecutive_failures=int(st.get("consecutive_failures") or 0) + 1)
        _log(sid, started, "failed", msg, None, 0, job_id, http_status=getattr(e, "status", None))
        if not isinstance(e, (LayoutChanged,)) and "FetchError" not in type(e).__name__:
            logging.getLogger("foresight.refresh").exception("source %s failed", sid)
        return "failed", msg, 0


def _log(sid, started, status, error, res, n, job_id, http_status=None) -> None:
    with store.tx() as c:
        c.execute("""INSERT INTO fetch_log(source_id, started_at, finished_at, status, http_status, error, bytes, records, job_id)
                     VALUES (?,?,?,?,?,?,?,?,?)""",
                  (sid, started, store.now_iso(), status, http_status or (res.http_status if res else None), error,
                   res.bytes if res else None, n, job_id))


# ───────────────────────── jobs ─────────────────────────

def start(force: bool = False, wait: bool = False, only: Optional[list[str]] = None) -> Job:
    """Start a refresh (or return the one already running). `only` re-fetches just those sources (e.g. the ones
    that didn't finish last time), ignoring their schedule and any rate-limit back-off."""
    global _active
    only = [s for s in (only or []) if s in ALL_SOURCES] or None
    with _jobs_lock:
        if _active and not _jobs[_active].done:
            return _jobs[_active]
        job = Job(id=uuid.uuid4().hex[:12], force=force, only=only, started_at=store.now_iso())
        _jobs[job.id] = job
        _active = job.id
    t = threading.Thread(target=_run, args=(job,), daemon=True, name=f"refresh-{job.id}")
    t.start()
    if wait:
        t.join()
    return job


def get(job_id: str) -> Optional[Job]:
    return _jobs.get(job_id)


def active_job() -> Optional[Job]:
    """Return the currently running refresh job, if any."""
    with _jobs_lock:
        if _active and not _jobs[_active].done:
            return _jobs[_active]
        return None


def _run(job: Job) -> None:
    t0 = time.perf_counter()
    try:
        content.sync_yaml_mirrors()
        reg = content.current_registry()
        now = datetime.now(timezone.utc)
        if job.only:
            due = [s for s in job.only if source_enabled(s)]
        elif job.force:
            due = due_sources(force=True, now=now)
        else:
            exact_due = due_sources(force=False, now=now, grace_minutes=0.0)
            # Once at least one source crosses its cutoff, pull sibling sources that are within a few minutes of
            # theirs so one scheduled window never splits into multiple back-to-back jobs.
            due = due_sources(force=False, now=now, grace_minutes=_COALESCE_GRACE_MIN) if exact_due else []
        for s in ALL_SOURCES:
            job.set(s, "pending" if s in due else "skipped")
        workers = int(settings()["http"]["workers"])

        def one(sid: str) -> None:
            job.set(sid, "running")
            st, err, _n = run_source(sid, reg, job.force, job.id)
            job.set(sid, st, err)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            model_futs = [ex.submit(one, s) for s in due if s in MODEL_SOURCES]
            display_futs = [ex.submit(one, s) for s in due if s not in MODEL_SOURCES]
            for f in model_futs:
                f.result()
            job.timings["fetch_model_sources_s"] = round(time.perf_counter() - t0, 2)
            # Model runs as soon as its inputs are in; display-only sources (bios, buzz) may still be loading.
            # If every attempted model source failed (e.g. opened offline), keep the existing forecast so its
            # timestamp stays honest and the scheduler does not treat the failed pull as a fresh run.
            sources_snap, _ = job.snapshot()
            attempted_model = [s for s in due if s in MODEL_SOURCES]
            model_inputs_ok = any(sources_snap.get(s) == "ok" for s in attempted_model)
            all_model_failed = bool(attempted_model) and not model_inputs_ok
            have_forecast = store.q1("SELECT 1 FROM forecasts LIMIT 1") is not None
            should_run_model = (
                MODEL_HOOK is not None
                and not all_model_failed
                and (model_inputs_ok or (job.force and not job.only) or not have_forecast)
            )
            if should_run_model:
                job.model = "running"
                t1 = time.perf_counter()
                # Provisional candidates found in this refresh join the model immediately.
                MODEL_HOOK(job)
                job.timings["model_s"] = round(time.perf_counter() - t1, 2)
                job.model = "ok"
            else:
                job.model = "skipped"
            job.forecast_ready = True
            for f in display_futs:
                f.result()
        keep_h = int(settings().get("retention_hours") or 0)
        if keep_h > 0:
            try:
                store.prune_old_records(hours=keep_h)
            except Exception:
                logging.getLogger("foresight.refresh").warning("local record pruning failed", exc_info=True)
    except Exception as e:
        job.error = f"{type(e).__name__}: {e}"
        logging.getLogger("foresight.refresh").exception("refresh failed")
    finally:
        job.timings["total_s"] = round(time.perf_counter() - t0, 2)
        job.done = True
        job.finished_at = store.now_iso()
