"""FastAPI app. The same app runs locally (Tauri sidecar) and, later, on a server for the website."""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from . import schemas as S
from .security import allowed_origins, has_admin_password, read_only, require_admin, require_direct_refresh, require_writer
from .. import freshness, refresh
from ..clean.validate import validate_manual
from ..config_loader import current_cycle, settings
from ..cycle import detect_winner
from ..db import content, store
from ..paths import data_dir
from ..seed import seed_forecast
from ..config_loader import weights_cfg  # noqa: F401


def latest_forecast() -> S.Forecast:
    row = store.q1("SELECT json FROM forecasts ORDER BY id DESC LIMIT 1")
    f = S.Forecast(**json.loads(row["json"])) if row else seed_forecast()
    # Freshness, notices and the app/cycle labels are always live, not frozen at model time.
    app_cfg = settings().get("app", {})
    cyc = current_cycle()
    f.app_name = app_cfg.get("name", "ForeSight")
    f.cycle_year = cyc.year
    f.cycle_phase = cyc.phase
    f.election_day = cyc.election_day.isoformat()
    f.inauguration_day = cyc.inauguration_day.isoformat()
    f.next_cycle_year = cyc.next_year
    f.cycle_winner = detect_winner(f.board) if cyc.phase == "post_election" and not f.is_seed else None
    f.sources = freshness.all_sources()
    f.notices = freshness.notices()
    return f


_SCHEDULER_TICK_S = 30.0


def _scheduler_step(now: Optional[datetime] = None) -> Optional[refresh.Job]:
    """Run a single scheduled check against wall-clock source freshness.
    Uses source_state (via due_sources) rather than forecasts.created_at so local recalculations
    and failed/offline pulls never delay catch-up, and manual refreshes reset the next window naturally."""
    if refresh.active_job() is not None:
        return None
    if not refresh.due_sources(force=False, now=now):
        return None
    return refresh.start(force=False, wait=True)


def _scheduler(tick_s: float = _SCHEDULER_TICK_S, stop_event: Optional[threading.Event] = None) -> None:
    """Wall-clock scheduler loop. Wakes on short ticks rather than sleeping a full 4-hour block so missed
    cutoffs (app closed, Mac sleep/wake, offline startup recovery) catch up promptly."""
    while stop_event is None or not stop_event.is_set():
        try:
            _scheduler_step()
        except Exception:  # pragma: no cover
            pass
        if stop_event is not None:
            if stop_event.wait(tick_s):
                break
        else:
            time.sleep(tick_s)


def create_app(schedule: bool = False) -> FastAPI:
    app = FastAPI(title="ForeSight engine", version="1.0.0")
    app.add_middleware(CORSMiddleware, allow_origins=allowed_origins(), allow_methods=["GET", "POST"],
                       allow_headers=["Authorization", "Content-Type"])
    store.conn()          # create / migrate the database
    content.sync_yaml_mirrors()
    try:
        from ..model import run as _model_run  # noqa: F401  (registers refresh.MODEL_HOOK)
    except ImportError:
        pass
    if schedule:
        threading.Thread(target=_scheduler, daemon=True, name="scheduler").start()

    @app.get("/api/health")
    def health() -> dict:
        row = store.q1("SELECT created_at FROM forecasts ORDER BY id DESC LIMIT 1")
        active = refresh.active_job()
        return {
            "ok": True,
            "read_only": read_only(),
            "emergency_refresh": has_admin_password(),
            "auto_refresh_minutes": int(settings().get("auto_refresh_minutes", 240)),
            "scheduler_enabled": schedule,
            "active_job_id": active.id if active else None,
            "latest_forecast_at": row["created_at"] if row else None,
        }

    @app.get("/api/forecast", response_model=S.Forecast)
    def forecast() -> S.Forecast:
        return latest_forecast()

    @app.post("/api/refresh", response_model=S.RefreshStarted, dependencies=[Depends(require_direct_refresh)])
    def start_refresh(force: bool = Query(False), only: str = Query("")) -> S.RefreshStarted:
        ids = [s.strip() for s in only.split(",") if s.strip()]
        return S.RefreshStarted(job_id=refresh.start(force=force, only=ids or None).id)

    @app.post("/api/refresh/emergency", response_model=S.RefreshStarted, dependencies=[Depends(require_admin)])
    def emergency_refresh(force: bool = Query(True), only: str = Query("")) -> S.RefreshStarted:
        """Admin-only password-protected refresh that works even in read-only mode."""
        ids = [s.strip() for s in only.split(",") if s.strip()]
        return S.RefreshStarted(job_id=refresh.start(force=force, only=ids or None).id)

    @app.get("/api/refresh/{job_id}", response_model=S.RefreshProgress)
    def refresh_status(job_id: str) -> S.RefreshProgress:
        j = refresh.get(job_id)
        if j is None:
            raise HTTPException(404, "No such refresh job")
        sources, errors = j.snapshot()
        try:
            bg = refresh.background_progress()
        except Exception:
            bg = {}
        labels = {sid: (cfg.get("label") or sid) for sid, cfg in (settings().get("sources") or {}).items()}
        return S.RefreshProgress(job_id=j.id, done=j.done, started_at=j.started_at, finished_at=j.finished_at,
                                 sources=sources, errors=errors, error=j.error, forecast_ready=j.forecast_ready,
                                 model=j.model, began=dict(j.began), expected_s=refresh.expected_seconds(),
                                 labels=labels, background=bg)

    @app.get("/api/sources", response_model=list[S.SourceStatus])
    def sources() -> list[S.SourceStatus]:
        return freshness.all_sources()

    @app.get("/api/notices", response_model=list[S.Notice])
    def notices() -> list[S.Notice]:
        return freshness.notices()

    @app.post("/api/notices/{key:path}", dependencies=[Depends(require_writer)])
    def resolve_notice(key: str, accept: bool = Query(...), party: Optional[Literal["D", "R", "I"]] = Query(None)) -> dict:
        from ..candidates import normalize_name, slugify
        kind, _, ident = key.partition(":")
        now = store.now_iso()
        with store.tx() as c:
            if kind == "status":
                row = c.execute("SELECT * FROM status_proposals WHERE key=?", (ident,)).fetchone()
                if row is None:
                    raise HTTPException(404, "No such proposal")
                c.execute("UPDATE status_proposals SET resolved=? WHERE key=?", ("accepted" if accept else "dismissed", ident))
                if accept:
                    c.execute("INSERT OR REPLACE INTO status_overrides VALUES (?,?,?)",
                              (row["candidate_id"], row["proposed_status"], now))
            elif kind == "provisional":
                if accept and party:
                    c.execute("UPDATE provisional_candidates SET state='confirmed', party=? WHERE id=?", (party, ident))
                    c.execute("DELETE FROM party_overrides WHERE candidate_id=?", (ident,))
                    if party == "I":
                        c.execute("INSERT OR REPLACE INTO status_overrides VALUES (?,?,?)", (ident, "declared", now))
                else:
                    c.execute("UPDATE provisional_candidates SET state=? WHERE id=?", ("confirmed" if accept else "hidden", ident))
            elif kind == "unmatched":
                if not accept:
                    c.execute("UPDATE unmatched_names SET context='dismissed' WHERE name=?", (ident,))
                else:
                    chosen_party = party or "I"
                    row = c.execute("""SELECT source_id, MAX(max_price) AS max_price FROM unmatched_names
                                       WHERE name=? AND context='new name in markets'""", (ident,)).fetchone()
                    if row is None or row["source_id"] is None:
                        row = c.execute("SELECT source_id, MAX(max_price) AS max_price FROM unmatched_names WHERE name=?",
                                        (ident,)).fetchone()
                    if row is None or row["source_id"] is None:
                        raise HTTPException(404, "No such unmatched name")
                    existing = next((r for r in c.execute("SELECT id, name FROM provisional_candidates").fetchall()
                                     if normalize_name(r["name"]) == normalize_name(ident)), None)
                    if existing is not None:
                        cid = existing["id"]
                        c.execute("""UPDATE provisional_candidates SET party=?, state='confirmed',
                                     max_price=MAX(COALESCE(max_price, 0), COALESCE(?, 0)) WHERE id=?""",
                                  (chosen_party, row["max_price"], cid))
                    else:
                        taken = set(content.current_registry().cands) | {
                            r["id"] for r in c.execute("SELECT id FROM provisional_candidates").fetchall()
                        }
                        cid = slugify(ident)
                        if cid in taken:
                            base, i = cid, 2
                            while cid in taken:
                                cid = f"{base}{i}"
                                i += 1
                        c.execute("""INSERT INTO provisional_candidates(id, name, party, first_seen_at, source, max_price, state)
                                     VALUES (?,?,?,?,?,?,?)""",
                                  (cid, ident, chosen_party, now, row["source_id"], row["max_price"] or 0.0, "confirmed"))
                    c.execute("DELETE FROM party_overrides WHERE candidate_id=?", (cid,))
                    if chosen_party == "I":
                        # Independent / third-party contenders are only tracked once officially declared.
                        c.execute("INSERT OR REPLACE INTO status_overrides VALUES (?,?,?)", (cid, "declared", now))
                    c.execute("UPDATE market_prices SET candidate_id=? WHERE candidate_id IS NULL AND raw_name=?", (cid, ident))
                    c.execute("UPDATE market_micro SET candidate_id=? WHERE candidate_id IS NULL AND raw_name=?", (cid, ident))
                    c.execute("UPDATE unmatched_names SET context='tracked' WHERE name=?", (ident,))
            else:
                raise HTTPException(400, "Unknown notice")
        if ((accept and kind in ("status", "provisional", "unmatched")) or (not accept and kind == "provisional")) and refresh.MODEL_HOOK is not None:
            try:                       # re-run the model on stored data so the board reflects the decision now
                refresh.MODEL_HOOK(None)
            except Exception:
                pass
        return {"ok": True}

    @app.post("/api/candidates/{cid}/party", dependencies=[Depends(require_writer)])
    def set_candidate_party(cid: str, party: Literal["D", "R", "I"] = Query(...), declared: bool = Query(False)) -> dict:
        cand = content.current_registry().get(cid)
        if cand is None:
            raise HTTPException(404, "Unknown candidate")
        if party == "I" and cand.status not in ("declared", "nominee") and not declared:
            raise HTTPException(422, "Independent / third-party candidates can only be listed once they have officially declared.")
        now = store.now_iso()
        with store.tx() as c:
            c.execute("INSERT OR REPLACE INTO party_overrides(candidate_id, party, updated_at) VALUES (?,?,?)",
                      (cid, party, now))
            if party == "I":
                c.execute("UPDATE provisional_candidates SET party=?, state='confirmed' WHERE id=?", (party, cid))
                if cand.status not in ("declared", "nominee"):
                    c.execute("INSERT OR REPLACE INTO status_overrides VALUES (?,?,?)", (cid, "declared", now))
            else:
                c.execute("UPDATE provisional_candidates SET party=? WHERE id=?", (party, cid))
        if refresh.MODEL_HOOK is not None:
            try:
                refresh.MODEL_HOOK(None)
            except Exception:
                pass
        return {"ok": True, "party": party}

    @app.post("/api/candidates/{cid}/remove", dependencies=[Depends(require_writer)])
    def remove_candidate(cid: str) -> dict:
        with store.tx() as c:
            row = c.execute("SELECT id, name FROM provisional_candidates WHERE id=? AND state != 'hidden'", (cid,)).fetchone()
            if row is None:
                raise HTTPException(404, "Only market-added candidates can be removed.")
            c.execute("UPDATE provisional_candidates SET state='hidden' WHERE id=?", (cid,))
            c.execute("DELETE FROM party_overrides WHERE candidate_id=?", (cid,))
            c.execute("DELETE FROM status_overrides WHERE candidate_id=?", (cid,))
            c.execute("UPDATE market_prices SET candidate_id=NULL WHERE candidate_id=?", (cid,))
            c.execute("UPDATE market_micro SET candidate_id=NULL WHERE candidate_id=?", (cid,))
            c.execute("UPDATE unmatched_names SET context='dismissed' WHERE name=?", (row["name"],))
        if refresh.MODEL_HOOK is not None:
            try:
                refresh.MODEL_HOOK(None)
            except Exception:
                pass
        return {"ok": True}

    @app.get("/api/manual", response_model=list[S.ManualInputIn])
    def manual_list() -> list[S.ManualInputIn]:
        rows = store.q("SELECT * FROM manual_inputs ORDER BY as_of_date DESC, id DESC")
        return [S.ManualInputIn(**{k: r[k] for k in S.ManualInputIn.model_fields if k in r.keys()}) for r in rows]

    @app.post("/api/manual", dependencies=[Depends(require_writer)])
    def manual_add(m: S.ManualInputIn) -> dict:
        d = m.model_dump()
        keep = {"in_party_fav": {"candidate_id", "favorable", "unfavorable", "no_opinion"},
                "approval": {"approve", "disapprove"}}.get(d["input_type"], {"value"})
        d = {k: (v if k in keep or k in ("input_type", "as_of_date", "source_url") else None) for k, v in d.items()}
        err = validate_manual(d)
        if err:
            raise HTTPException(422, err)
        content.add_manual_input(d)
        return {"ok": True}

    @app.get("/api/candidates", response_model=list[S.CandidateBasic])
    def candidates() -> list[S.CandidateBasic]:
        from ..candidates import PARTY_NAMES
        f = latest_forecast()
        board = {b.id: b for b in f.board}
        bios = {r["candidate_id"]: r for r in store.q("SELECT candidate_id, thumbnail_url FROM wiki_bios")}
        from .. import profiles as P
        from ..model.run import latest_details
        det = (latest_details().get("details") or {}).get("candidates", {})
        out = []
        for c in content.current_registry():
            if not c.tracked:
                continue
            b = board.get(c.id)
            d = det.get(c.id)
            rng = b.p_pres if b else (S.Range(median=d["p_pres"], lo=d.get("p_pres_lo", d["p_pres"]), hi=d.get("p_pres_hi", d["p_pres"]))
                                      if d else None)
            out.append(S.CandidateBasic(
                id=c.id, name=c.name, short=c.short, party=c.party, party_name=PARTY_NAMES.get(c.party, c.party),
                role=c.role, status=c.status, provisional=c.provisional, from_market=c.from_market, in_top10=b is not None,
                rank=b.rank if b else None, p_pres=rng,
                photo_url=f"/api/photo/{c.id}" if bios.get(c.id) and bios[c.id]["thumbnail_url"] else None,
                has_profile=bool(P.profile(c.id))))
        out.sort(key=lambda x: (x.status in ("declined", "withdrawn"), -(x.p_pres.median if x.p_pres else -1), x.name))
        return out

    def _board() -> dict[str, S.BoardRow]:
        return {b.id: b for b in latest_forecast().board}

    @app.get("/api/candidates/{cid}", response_model=S.Profile)
    def candidate(cid: str) -> S.Profile:
        from .. import profiles as P
        from ..candidates import PARTY_NAMES
        from ..explain.why import bullets
        from ..model.run import latest_details
        reg = content.current_registry()
        cand = reg.get(cid)
        if cand is None:
            raise HTTPException(404, "Unknown candidate")
        board = _board()
        b = board.get(cid)
        ld = latest_details()
        inputs, details = ld.get("inputs") or {}, ld.get("details") or {}
        prof = P.profile(cid) or {}
        bio = store.q1("SELECT * FROM wiki_bios WHERE candidate_id=?", (cid,))
        since_map = {x.id: x.since for x in board.values() if x.since is not None}
        ref_date = latest_forecast().reference_date
        win, lose, verdict = bullets(cid, inputs, details, prof, b.model_dump() if b else None, since_map or None, ref_date)
        nomc = ((inputs.get("nomination") or {}).get(cand.party) or {}).get("candidates", {}).get(cid, {})
        det = (details.get("candidates") or {}).get(cid, {})
        pts_cfg = weights_cfg()["endorsement_points"]
        ends = [S.Endorsement(endorser=r["endorser"], endorser_type=r["endorser_type"], date=r["date"], source_url=r["source_url"],
                              points=0 if (r["endorser_type"] == "president" and cand.party != "R") else pts_cfg.get(r["endorser_type"], 0))
                for r in store.q("SELECT * FROM endorsements WHERE candidate_id=? ORDER BY date DESC", (cid,))]
        hist = [S.HistoryPoint(**dict(r)) for r in store.q(
            "SELECT date, p_pres_median, p_pres_lo, p_pres_hi, p_nom, market_avg FROM candidate_daily WHERE candidate_id=? ORDER BY date DESC LIMIT 30", (cid,))][::-1]
        # Attention: Wikipedia pageviews (daily, every tracked candidate); GDELT news volume only as a fallback.
        buzz = [float(r["views"]) for r in store.q("SELECT views FROM pageviews WHERE candidate_id=? ORDER BY date DESC LIMIT 30", (cid,))][::-1]
        buzz_source = "pageviews"
        if len(buzz) < 7:
            buzz = [r["value"] for r in store.q("SELECT value FROM gdelt_buzz WHERE candidate_id=? ORDER BY date DESC LIMIT 30", (cid,))][::-1]
            buzz_source = "gdelt" if buzz else None
        basic = S.CandidateBasic(id=cid, name=cand.name, short=cand.short, party=cand.party,
                                 party_name=PARTY_NAMES.get(cand.party, cand.party), role=cand.role, status=cand.status,
                                 provisional=cand.provisional, from_market=cand.from_market, in_top10=b is not None, rank=b.rank if b else None,
                                 p_pres=b.p_pres if b else (S.Range(median=det["p_pres"], lo=det.get("p_pres_lo", det["p_pres"]),
                                                                    hi=det.get("p_pres_hi", det["p_pres"])) if det else None),
                                 photo_url=f"/api/photo/{cid}" if bio and bio["thumbnail_url"] else None, has_profile=bool(prof))
        return S.Profile(
            basic=basic, verdict=verdict, intro=prof.get("intro"), bio=prof.get("record"),
            wiki_extract=(bio["extract"] if bio else None), wiki_url=(bio["page_url"] if bio else None), record=prof.get("record"),
            why_win=win, why_lose=lose, beliefs=prof.get("beliefs") or [], signature_fights=prof.get("signature_fights") or [],
            path_to_win=prof.get("path_to_win"), biggest_weakness=prof.get("biggest_weakness"),
            stats={"p_pres": det.get("p_pres"), "p_nom": None if cand.party == "I" else det.get("p_nom"),
                   "p_party_if_nom": det.get("p_win_if_nom"),
                   "endorsements": float(sum(1 for e in ends if e.points > 0)), "poll_avg": (nomc.get("poll") or {}).get("value"),
                   "market_nom": None if cand.party == "I" else nomc.get("market_raw"),
                   "market_pres": ((inputs.get("comparison") or {}).get(cid) or {}).get("avg")},
            endorsements=ends, stances=P.stances(cid, P.admitted(), cand.party), compass=P.compass_point(cand, det.get("p_pres"), b is not None),
            history=hist, buzz=buzz, buzz_source=buzz_source, sources=P.sources(prof), last_reviewed=str(prof.get("last_reviewed") or "") or None,
            draft=False, profile_written=bool(prof), origin=prof.get("origin") if prof else None,
            data_points=P.data_points(cand, inputs, details, current_cycle().year))

    @app.get("/api/issues/{issue_id}", response_model=S.IssueResponse)
    def issue(issue_id: str) -> S.IssueResponse:
        from .. import issues as I
        from .. import profiles as P
        iss = I.get(issue_id)             # old ids (foreign, education) still resolve
        if iss is None:
            raise HTTPException(404, "Unknown issue")
        issue_id = iss.id
        # Each party's leaders in order of chance (same count per party), not just the overall top 10, so a
        # lopsided board still gives both parties a full section.
        per_party = 8
        rows = []
        from ..model.run import latest_details
        inputs = latest_details().get("inputs") or {}
        reg = content.current_registry()
        cands = [c for c in candidates() if c.status not in ("declined", "withdrawn") and c.p_pres is not None]
        for party in ("D", "R", "I"):
            for c in [x for x in cands if x.party == party][:per_party]:
                st = next((s for s in P.stances(c.id) if s.issue_id == issue_id), None)
                rows.append(S.IssueRow(id=c.id, name=c.name, party=c.party, party_name=c.party_name, p_pres=c.p_pres,
                                       rank=c.rank, stance=st, signals=P.signal_line(c.id, c.party, inputs, reg)))
        # Admission test: an issue's pill shows for a party only when enough of that party's tracked candidates
        # have a scored position and the scores differ.
        shown = P.admitted()
        return S.IssueResponse(issue_id=issue_id, issue_label=iss.label,
                               issues=[{"id": i.id, "label": i.label, "inline": i.inline, "parties": shown.get(i.id, []), "minus": i.minus,
                                        "plus": i.plus, "tooltip": i.tooltip} for i in I.all_issues()], rows=rows)

    @app.get("/api/compass", response_model=S.CompassResponse)
    def compass() -> S.CompassResponse:
        from .. import profiles as P
        from ..model.run import latest_details
        board = _board()
        det = (latest_details().get("details") or {}).get("candidates", {})
        pts = []
        for cand in content.current_registry():
            if not cand.tracked:
                continue
            p = P.compass_point(cand, (board[cand.id].p_pres.median if cand.id in board else (det.get(cand.id) or {}).get("p_pres")),
                                cand.id in board)
            if p.x is not None and p.y is not None:
                pts.append(p)
        from ..autoprofile import is_building, stale
        building = len(stale(list(content.current_registry()))) if is_building() else 0
        return S.CompassResponse(points=pts, rubric_md=P.rubric_md(), building=building)

    @app.get("/api/pulls", response_model=list[S.Pull])
    def pulls(limit: int = Query(30, ge=1, le=500)) -> list[S.Pull]:
        """History of data pulls, newest first: what was fetched, what failed, and what the forecast did."""
        labels = {k: v["label"] for k, v in settings()["sources"].items()}
        jobs = store.q("""SELECT job_id, MIN(started_at) AS s, MAX(finished_at) AS f FROM fetch_log
                          WHERE job_id IS NOT NULL AND job_id != 'reparse' GROUP BY job_id ORDER BY s DESC LIMIT ?""", (limit,))
        # Forecasts saved before pulls were linked (job_id NULL): match each to the pull that was running when it was
        # made, so one refresh shows as one row.
        unlinked = [dict(r) for r in store.q("SELECT id, created_at, json FROM forecasts WHERE job_id IS NULL ORDER BY id")]
        used: set[int] = set()
        out: list[S.Pull] = []
        for j in jobs:
            rows = store.q("SELECT source_id, status, error FROM fetch_log WHERE job_id=?", (j["job_id"],))
            fc = store.q1("SELECT json FROM forecasts WHERE job_id=? ORDER BY id DESC LIMIT 1", (j["job_id"],))
            if fc is None and j["s"]:
                end = store.parse_iso(j["f"] or j["s"])
                for r in unlinked:
                    t = store.parse_iso(r["created_at"])
                    if r["id"] not in used and t and store.parse_iso(j["s"]) <= t and (t - end).total_seconds() <= 120:
                        used.add(r["id"])
                        fc = r
                        break
            p = S.Pull(job_id=j["job_id"], started_at=j["s"], finished_at=j["f"],
                       ok=[labels.get(r["source_id"], r["source_id"]) for r in rows if r["status"] == "ok"],
                       failed=[labels.get(r["source_id"], r["source_id"]) for r in rows if r["status"] == "failed"],
                       errors={labels.get(r["source_id"], r["source_id"]): r["error"] for r in rows if r["error"]})
            s0, s1 = store.parse_iso(j["s"]), store.parse_iso(j["f"])
            p.duration_s = round((s1 - s0).total_seconds(), 1) if s0 and s1 else None
            if fc:
                _fill(p, json.loads(fc["json"]))
            out.append(p)
        # Recalculations without fetching (accepting a notice) also change the forecast: list them too.
        for r in [x for x in unlinked if x["id"] not in used][-limit:]:
            p = S.Pull(started_at=r["created_at"], finished_at=r["created_at"], kind="recalc")
            _fill(p, json.loads(r["json"]))
            out.append(p)
        out.sort(key=lambda p: p.finished_at or p.started_at, reverse=True)
        return out[:limit]

    def _fill(p: S.Pull, f: dict) -> None:
        p.forecast = True
        board = f.get("board") or []
        if board:
            p.leader = board[0]["name"]
            p.leader_range = S.Range(**board[0]["p_pres"])
        p.party_D = (f.get("party") or {}).get("D", {}).get("median")
        p.moves = [S.PullMove(name=m["name"], delta=m["delta"]) for m in (f.get("moves") or [])][:3]

    @app.get("/api/reliability", response_model=list[S.SourceReliability])
    def reliability(days: int = Query(30, ge=1, le=3650)) -> list[S.SourceReliability]:
        """Per-source tally of pulls over the last N days: how often each source actually delivered."""
        from datetime import datetime, timedelta, timezone
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat().replace("+00:00", "Z")
        out = []
        for sid, cfg in settings()["sources"].items():
            if sid == "manual":
                continue
            r = store.q1("""SELECT COUNT(*) n, SUM(status='ok') ok, SUM(status='failed') bad FROM fetch_log
                            WHERE source_id=? AND started_at >= ? AND COALESCE(job_id, '') != 'reparse'""", (sid, since))
            last = store.q1("""SELECT started_at, error FROM fetch_log WHERE source_id=? AND status='failed'
                               ORDER BY started_at DESC LIMIT 1""", (sid,))
            n = r["n"] or 0
            out.append(S.SourceReliability(id=sid, label=cfg["label"], attempts=n, ok=r["ok"] or 0, failed=r["bad"] or 0,
                                           success_rate=((r["ok"] or 0) / n) if n else None,
                                           last_failure=last["started_at"] if last else None,
                                           last_error=last["error"] if last else None))
        return out

    @app.get("/api/history/{cid}", response_model=list[S.HistoryPoint])
    def history(cid: str, days: int = Query(30, ge=1, le=800)) -> list[S.HistoryPoint]:
        rows = store.q("""SELECT date, p_pres_median, p_pres_lo, p_pres_hi, p_nom, market_avg FROM candidate_daily
                          WHERE candidate_id=? ORDER BY date DESC LIMIT ?""", (cid, days))
        return [S.HistoryPoint(**dict(r)) for r in rows][::-1]

    @app.get("/api/settings", response_model=S.SettingsOut)
    def get_settings() -> S.SettingsOut:
        from ..config_loader import api_key, load_yaml, sources_cfg
        from ..paths import CONTENT_DIR, data_dir
        from ..refresh import source_enabled
        info = load_yaml("source_info.yaml")
        live = {s.id: s for s in freshness.all_sources()}
        scfg = settings()["sources"]
        out = []
        for sid in info["order"]:
            meta = info["sources"].get(sid, {})
            st = live.get(sid)
            label = (scfg.get(sid) or {}).get("label") or {"realclearpolling": "RealClearPolling", "predictit": "PredictIt"}.get(sid, sid)
            tracked = sid in scfg and sid != "manual"
            enabled = source_enabled(sid) if tracked else (sid == "manual")
            out.append(S.SourceSetting(
                id=sid, label=label, status=st.status if st else "off", enabled=enabled,
                can_toggle=tracked and meta.get("toggle", True) and not (sid == "ddhq" and not api_key("DDHQ_API_KEY")),
                refresh_min=(scfg.get(sid) or {}).get("refresh_min"), provides=meta.get("provides", ""), feeds=meta.get("feeds", ""),
                method=meta.get("method", ""), why=meta.get("why", ""), cost=str(meta.get("cost", "")), url=meta.get("url"),
                last_success=st.last_success if st else None, note=st.note if st else None))
        app_cfg = settings().get("app", {})
        _ = sources_cfg
        return S.SettingsOut(app_name=app_cfg.get("name", "ForeSight"), cycle_year=current_cycle().year,
                             version=app.version, data_dir="" if read_only() else str(data_dir()), read_only=read_only(),
                             overview_md=(CONTENT_DIR / "OVERVIEW.md").read_text() if (CONTENT_DIR / "OVERVIEW.md").exists() else "",
                             sources=out, keys={k: bool(api_key(k)) for k in ("FRED_API_KEY", "FEC_API_KEY", "DDHQ_API_KEY")})

    @app.post("/api/settings/sources/{sid}", dependencies=[Depends(require_writer)])
    def toggle_source(sid: str, enabled: bool = Query(...)) -> dict:
        from ..config_loader import load_yaml, set_source_enabled
        info = load_yaml("source_info.yaml")["sources"].get(sid)
        if info is None or sid not in settings()["sources"] or sid == "manual" or info.get("toggle") is False:
            raise HTTPException(400, "This source cannot be turned off.")
        from ..config_loader import api_key
        if sid == "ddhq" and enabled and not api_key("DDHQ_API_KEY"):
            raise HTTPException(400, "Add a Decision Desk HQ API key first.")
        set_source_enabled(sid, enabled)
        return {"ok": True}

    @app.post("/api/settings/keys", dependencies=[Depends(require_writer)])
    def set_key(k: S.KeyIn) -> dict:
        from ..config_loader import set_api_key
        import re as _re
        if k.value and not _re.fullmatch(r"[A-Za-z0-9._~+/-]{4,200}", k.value.strip()):
            raise HTTPException(422, "That does not look like a valid API key (use letters, numbers, and . _ ~ + / - only).")
        set_api_key(k.name, k.value)
        return {"ok": True, "set": bool(k.value.strip())}

    def _report() -> tuple[bytes, str]:
        """The PDF report for the latest forecast: the board plus each party's front-runner, explained by rules."""
        from .. import report
        from ..explain.why import bullets
        from ..model.run import latest_details
        f = latest_forecast()
        if f.is_seed or not f.board:
            raise HTTPException(409, "No forecast is ready to export yet. Refresh first.")
        ld = latest_details()
        inputs, details = ld.get("inputs") or {}, ld.get("details") or {}
        since_map = {x.id: x.since for x in f.board if x.since is not None}
        leaders = []
        for party in ("D", "R", "I"):
            row = next((r for r in f.board if r.party == party), None)
            if row is None:
                continue
            from .. import profiles as P
            win, lose, verdict = bullets(row.id, inputs, details, P.profile(row.id) or {}, row.model_dump(), since_map or None,
                                         f.reference_date)
            leaders.append((row, verdict, [b.text for b in win], [b.text for b in lose]))
        return report.build_pdf(f, leaders), report.filename(f)

    @app.get("/api/report.pdf")
    def report_pdf() -> Response:
        pdf, name = _report()
        return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/api/report/save", dependencies=[Depends(require_writer)])
    def report_save() -> dict:
        """Mac app: write the report straight into ~/Downloads and say where (the app then shows it in Finder)."""
        from .. import report
        pdf, name = _report()
        return {"path": str(report.save_to_downloads(pdf, name))}

    @app.get("/api/photo/{cid}")
    def photo(cid: str):
        """Black-and-white portrait (see portraits.py), cached on disk so the app works offline."""
        from .. import portraits
        if not cid.replace("_", "").replace("-", "").isalnum():
            raise HTTPException(400, "bad id")
        p = portraits.photo_path(cid)
        if not p.exists():
            # Never download inside the request: a slow download would tie up the web view's few connections to
            # the engine (and stall refresh progress). Queue it and answer at once; the UI retries shortly.
            if store.q1("SELECT 1 FROM wiki_bios WHERE candidate_id=? AND thumbnail_url IS NOT NULL", (cid,)):
                portraits.ensure_later(cid)
                raise HTTPException(404, "Photo is being prepared", headers={"Retry-After": "5", "Cache-Control": "no-store"})
            raise HTTPException(404, "No photo", headers={"Cache-Control": "no-store"})
        return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})

    static_env = os.environ.get("FORECAST_STATIC_DIR")
    if static_env:
        static_root = Path(static_env).resolve()
        index_html = static_root / "index.html"
        if index_html.is_file():
            @app.get("/{full_path:path}")
            def spa(full_path: str):
                if full_path.startswith("api/") or full_path == "api":
                    raise HTTPException(404, "Not found")
                target = (static_root / full_path).resolve()
                if full_path and target.is_file() and static_root in target.parents:
                    return FileResponse(target)
                return FileResponse(index_html, headers={"Cache-Control": "no-store"})

    return app
