"""SQLite access: connection, simple migration runner, and small read/write helpers.

One connection per thread (sqlite3 objects aren't shared across threads); writes are serialized
with a process-wide lock; WAL mode so the API can read while a refresh writes."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from ..paths import db_path

SCHEMA = Path(__file__).with_name("schema.sql")
MIGRATIONS = Path(__file__).with_name("migrations")
_write_lock = threading.RLock()
_local = threading.local()


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _connect(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    return con


_migrated: set[str] = set()


def conn() -> sqlite3.Connection:
    path = db_path()
    c = getattr(_local, "con", None)
    if c is None or getattr(_local, "path", None) != path:
        if c is not None:
            c.close()
        c = _connect(path)
        _local.con, _local.path = c, path
        if str(path) not in _migrated:
            migrate(c)
            _migrated.add(str(path))
    return c


def migrate(c: sqlite3.Connection) -> None:
    with _write_lock:
        c.executescript(SCHEMA.read_text())
        row = c.execute("SELECT version FROM schema_version").fetchone()
        current = row[0] if row else 0
        if row is None:
            c.execute("INSERT INTO schema_version(version) VALUES (0)")
        for f in sorted(MIGRATIONS.glob("*.sql")):
            n = int(f.name.split("_", 1)[0])
            if n > current:
                c.executescript(f.read_text())
                c.execute("UPDATE schema_version SET version=?", (n,))
                current = n
        c.commit()


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    c = conn()
    with _write_lock:
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def q(sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
    return conn().execute(sql, tuple(params)).fetchall()


def q1(sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
    return conn().execute(sql, tuple(params)).fetchone()


def insert_many(table: str, rows: list[dict], or_clause: str = "") -> int:
    if not rows:
        return 0
    cols = list(rows[0].keys())
    sql = f"INSERT {or_clause} INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
    with tx() as c:
        c.executemany(sql, [tuple(r.get(k) for k in cols) for r in rows])
    return len(rows)


def reject(source_id: str, raw: Any, reason: str) -> None:
    with tx() as c:
        c.execute("INSERT INTO rejected_records(source_id, fetched_at, raw, reason) VALUES (?,?,?,?)",
                  (source_id, now_iso(), json.dumps(raw, default=str)[:20000], reason))


def log_unmatched(name: str, source_id: str, price: float | None = None, context: str | None = None) -> None:
    t = now_iso()
    with tx() as c:
        c.execute("""INSERT INTO unmatched_names(name, source_id, first_seen_at, last_seen_at, count, max_price, context)
                     VALUES (?,?,?,?,1,?,?)
                     ON CONFLICT(name, source_id) DO UPDATE SET count=count+1, last_seen_at=excluded.last_seen_at,
                       max_price=MAX(COALESCE(max_price,0), COALESCE(excluded.max_price,0)),
                       context=CASE WHEN context IN ('dismissed', 'tracked') THEN context ELSE COALESCE(excluded.context, context) END""",
                  (name, source_id, t, t, price, context))


def get_state(source_id: str) -> dict:
    r = q1("SELECT * FROM source_state WHERE source_id=?", (source_id,))
    if not r:
        return {"source_id": source_id, "consecutive_failures": 0, "meta": {}}
    d = dict(r)
    d["meta"] = json.loads(d["meta"]) if d.get("meta") else {}
    return d


def put_state(source_id: str, **fields: Any) -> None:
    with _write_lock:          # read-modify-write under the write lock (QC Phase 2 #9)
        _put_state(source_id, **fields)


def _put_state(source_id: str, **fields: Any) -> None:
    cur = get_state(source_id)
    cur.update(fields)
    meta = cur.get("meta")
    cur["meta"] = json.dumps(meta) if isinstance(meta, dict) else meta
    cols = ["source_id", "last_success", "last_attempt", "last_error", "consecutive_failures", "last_records", "flag", "note", "meta"]
    with tx() as c:
        c.execute(f"INSERT OR REPLACE INTO source_state ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                  tuple(cur.get(k) for k in cols))


def prune_old_records(hours: int = 24, now: datetime | None = None) -> dict[str, int]:
    """Keep rolling local pull/snapshot records up to `hours` back (default 24 h / day before),
    always preserving the newest forecast and newest market snapshot per venue+market."""
    if hours <= 0:
        return {}
    ref = now or datetime.now(timezone.utc)
    cutoff_iso = (ref - timedelta(hours=hours)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    cutoff_day = (ref - timedelta(hours=hours)).date().isoformat()
    deleted: dict[str, int] = {}
    with tx() as c:
        deleted["forecasts"] = c.execute(
            "DELETE FROM forecasts WHERE created_at < ? AND id != COALESCE((SELECT MAX(id) FROM forecasts), -1)",
            (cutoff_iso,),
        ).rowcount
        deleted["fetch_log"] = c.execute("DELETE FROM fetch_log WHERE started_at < ?", (cutoff_iso,)).rowcount
        deleted["market_prices"] = c.execute(
            """DELETE FROM market_prices WHERE fetched_at < ?
               AND fetched_at != COALESCE((SELECT MAX(m2.fetched_at) FROM market_prices m2
                                           WHERE m2.venue = market_prices.venue AND m2.market = market_prices.market), '')""",
            (cutoff_iso,),
        ).rowcount
        deleted["market_event_flags"] = c.execute(
            "DELETE FROM market_event_flags WHERE fetched_at < ?", (cutoff_iso,)
        ).rowcount
        deleted["market_micro"] = c.execute(
            """DELETE FROM market_micro WHERE fetched_at < ?
               AND fetched_at != COALESCE((SELECT MAX(m2.fetched_at) FROM market_micro m2
                                           WHERE m2.venue = market_micro.venue AND m2.market = market_micro.market), '')""",
            (cutoff_iso,),
        ).rowcount
        deleted["rejected_records"] = c.execute(
            "DELETE FROM rejected_records WHERE fetched_at < ?", (cutoff_iso,)
        ).rowcount
        deleted["candidate_daily"] = c.execute(
            "DELETE FROM candidate_daily WHERE date < ?", (cutoff_day,)
        ).rowcount
    return deleted
