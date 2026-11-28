"""Source freshness colours (spec 5.5) and the notices shown in the sources panel."""
from __future__ import annotations

from datetime import date, datetime, timezone
import re
from typing import Optional
from urllib.parse import quote

from .api import schemas as S
from .config_loader import api_key, settings
from .db import store
from .refresh import ALL_SOURCES, source_enabled

ORDER = {"green": 0, "amber": 1, "red": 2}


def _worse(a: str, b: str) -> str:
    return a if ORDER[a] >= ORDER[b] else b


def colour_for_age(minutes: Optional[float], thresholds: list[int]) -> str:
    if minutes is None:
        return "red"
    if minutes < thresholds[0]:
        return "green"
    if minutes < thresholds[1]:
        return "amber"
    return "red"


def source_status(sid: str, now: Optional[datetime] = None) -> S.SourceStatus:
    now = now or datetime.now(timezone.utc)
    cfg = settings()["sources"][sid]
    enabled = source_enabled(sid)
    label = cfg["label"]
    if not enabled:
        return S.SourceStatus(id=sid, label=label, group=cfg["group"], status="off", enabled=False,
                              note="Switched off (requires a paid key)" if sid == "ddhq" else "Switched off")
    st = store.get_state(sid)
    last = store.parse_iso(st.get("last_success"))
    age = (now - last).total_seconds() / 60 if last else None
    thresholds = cfg.get("freshness") or settings()["freshness"][cfg["group"]]
    if sid == "fec" and cfg.get("refresh_min_before_filing") and not store.q1("SELECT 1 FROM fec_filings LIMIT 1"):
        wk = int(cfg["refresh_min_before_filing"])
        thresholds = [wk + 1440, 3 * wk]          # weekly checks stay green between runs
    colour = colour_for_age(age, thresholds)
    fails = int(st.get("consecutive_failures") or 0)
    if fails >= 1:
        colour = _worse(colour, "amber")
    if fails >= 2 and cfg["group"] == "markets":
        colour = "red"
    if st.get("flag") == "amber":
        colour = _worse(colour, "amber")
    note = st.get("note")
    if "HTTP 429" in (st.get("last_error") or "") and st.get("last_attempt"):
        from datetime import timedelta
        retry = store.parse_iso(st["last_attempt"]) + timedelta(hours=float(settings()["http"].get("rate_limit_backoff_hours", 6)))
        note = f"Temporarily paused after a rate limit; will retry after {retry.astimezone().strftime('%-I:%M %p')}."
    if sid == "fec" and not store.q1("SELECT 1 FROM fec_filings LIMIT 1"):
        note = ((note + " ") if note else "") + "Checked weekly until a tracked candidate files with the FEC."
    if sid == "fred" and not api_key("FRED_API_KEY"):
        note = ("Reading official economic data via DBnomics (no key needed). " + (note or "")).strip()
    if sid == "fec" and not api_key("FEC_API_KEY"):
        note = ("Using the shared FEC demo key, which is rate-limited. " + (note or "")).strip()
    records = st.get("last_records")
    return S.SourceStatus(id=sid, label=label, group=cfg["group"], status=colour, last_success=st.get("last_success"),
                          last_attempt=st.get("last_attempt"), last_error=st.get("last_error"), records=records,
                          note=note, enabled=True)


def manual_status(now: Optional[datetime] = None) -> S.SourceStatus:
    now = now or datetime.now(timezone.utc)
    cfg = settings()["sources"]["manual"]
    row = store.q1("SELECT MAX(as_of_date) AS d, COUNT(*) AS n FROM manual_inputs")
    if not row or not row["d"]:
        return S.SourceStatus(id="manual", label=cfg["label"], group="manual", status="red", records=0,
                              note="No manual numbers entered yet. Favorability and national party mood are treated as neutral.")
    d = date.fromisoformat(row["d"])
    age_min = (now.date() - d).days * 1440
    colour = colour_for_age(age_min, settings()["freshness"]["manual"])
    return S.SourceStatus(id="manual", label=cfg["label"], group="manual", status=colour,
                          last_success=f"{row['d']}T12:00:00Z", records=row["n"])


def all_sources() -> list[S.SourceStatus]:
    out = [source_status(s) for s in ALL_SOURCES]
    out.append(manual_status())
    return out


_LISTED_UNDER_RX = re.compile(r"listed under [“\"]([^”\"]+)[”\"]")
_STATUS_SECTION_FALLBACK = {"declined": "Declined_to_run", "withdrawn": "Withdrawn", "declared": "Declared"}


def _upgrade_legacy_status_url(url: Optional[str], evidence: Optional[str], proposed_status: str, name: str) -> Optional[str]:
    """Upgrade old #Candidates links saved before deep links existed so existing notices jump straight to the entry."""
    if not url or not url.endswith("#Candidates"):
        return url
    m = _LISTED_UNDER_RX.search(evidence or "")
    sec = m.group(1).strip().replace(" ", "_") if m else _STATUS_SECTION_FALLBACK.get(proposed_status)
    if not sec:
        return url
    base = url.split("#", 1)[0]
    sec_q = quote(sec, safe="_-.:")
    if name:
        needle = quote(name, safe="").replace("-", "%2D")
        return f"{base}#{sec_q}:~:text={needle}"
    return f"{base}#{sec_q}"


def notices() -> list[S.Notice]:
    from .db.content import current_registry
    reg = current_registry()
    out: list[S.Notice] = []
    for r in store.q("SELECT * FROM status_proposals WHERE resolved IS NULL ORDER BY first_seen_at"):
        cand = reg.get(r["candidate_id"])
        name = cand.name if cand else r["candidate_id"]
        src_url = _upgrade_legacy_status_url(r["source_url"], r["evidence"], r["proposed_status"], name)
        out.append(S.Notice(kind="status_change", candidate_id=r["candidate_id"], proposed_status=r["proposed_status"],
                            source_url=src_url, key=f"status:{r['key']}",
                            text=f"Possible status change: {name} → {r['proposed_status']} ({r['evidence']})"))
    for r in store.q("SELECT * FROM provisional_candidates WHERE state='active' ORDER BY max_price DESC"):
        out.append(S.Notice(kind="new_name", candidate_id=r["id"], key=f"provisional:{r['id']}",
                            text=f"New name in betting markets: {r['name']} ({r['party']}, up to {r['max_price'] * 100:.1f}%). "
                                 "Added provisionally."))
    for r in store.q("""SELECT name, MAX(max_price) AS max_price FROM unmatched_names WHERE context='new name in markets'
                        GROUP BY name ORDER BY max_price DESC"""):
        out.append(S.Notice(kind="new_name", key=f"unmatched:{r['name']}",
                            text=f"New name in betting markets: {r['name']} ({(r['max_price'] or 0) * 100:.1f}% in the presidency market, "
                                 "not yet in a nomination market)."))
    for s in ALL_SOURCES:
        st = store.get_state(s)
        if st.get("flag") == "amber" and st.get("note"):
            out.append(S.Notice(kind="warning", text=f"{settings()['sources'][s]['label']}: {st['note']}"))
    return out
