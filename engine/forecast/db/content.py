"""Hand-kept YAML → database mirrors (endorsements, structural, calendar, manual inputs), and the live roster
(base candidates + provisional market names + accepted status changes)."""
from __future__ import annotations

from ..candidates import Candidate, Registry, load_registry
from ..config_loader import _resolve, load_yaml, save_user_yaml
from . import store

MIRRORS = ("endorsements.yaml", "structural.yaml", "calendar.yaml", "manual_inputs.yaml")


def _reload(name: str) -> None:
    data = load_yaml(name)
    with store.tx() as c:
        if name == "endorsements.yaml":
            c.execute("DELETE FROM endorsements")
            c.executemany("INSERT OR REPLACE INTO endorsements(endorser, endorser_type, candidate_id, date, source_url, note) VALUES (?,?,?,?,?,?)",
                          [(e["endorser"], e["endorser_type"], e["candidate_id"], str(e.get("date") or ""), e.get("source_url"), e.get("note"))
                           for e in data or []])
        elif name == "structural.yaml":
            c.execute("DELETE FROM structural")
            c.executemany("INSERT INTO structural VALUES (?,?,?,?,?,?)",
                          [(cid, int(bool(v.get("sitting_vp"))), int(bool(v.get("prior_runner_up"))),
                            int(bool(v.get("backed_by_sitting_president"))), int(bool(v.get("former_nominee"))), v.get("source_url"))
                           for cid, v in (data or {}).items()])
        elif name == "calendar.yaml":
            c.execute("DELETE FROM calendar")
            for party in ("D", "R"):
                c.executemany("INSERT INTO calendar VALUES (?,?,?,?,?,?)",
                              [(party, e["order"], e["state"], str(e["date"]) if e.get("date") else None, e.get("type"), e.get("delegates"))
                               for e in (data or {}).get(party, [])])
        elif name == "manual_inputs.yaml":
            # YAML is the durable record; the DB mirrors it (entries made in the app are written to both).
            c.execute("DELETE FROM manual_inputs")
            for e in (data or {}).get("entries", []) or []:
                c.execute("""INSERT INTO manual_inputs(input_type, candidate_id, party, value, favorable, unfavorable, no_opinion,
                             approve, disapprove, as_of_date, source_url, entered_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (e["input_type"], e.get("candidate_id"), e.get("party"), e.get("value"), e.get("favorable"),
                           e.get("unfavorable"), e.get("no_opinion"), e.get("approve"), e.get("disapprove"),
                           str(e["as_of_date"]), e["source_url"], e.get("entered_at") or store.now_iso()))


def sync_yaml_mirrors(force: bool = False) -> list[str]:
    """Reload any hand-kept YAML whose file (path or modification time) changed since the last load."""
    reloaded = []
    for name in MIRRORS:
        path = _resolve(name)
        stamp = f"{path}|{path.stat().st_mtime if path.exists() else 0.0}"
        row = store.q1("SELECT loaded_at FROM yaml_mirror_state WHERE name=?", (name,))
        if force or row is None or row["loaded_at"] != stamp:
            _reload(name)
            with store.tx() as c:
                c.execute("INSERT OR REPLACE INTO yaml_mirror_state(name, mtime, loaded_at) VALUES (?,?,?)",
                          (name, path.stat().st_mtime if path.exists() else 0.0, stamp))
            reloaded.append(name)
    return reloaded


def add_manual_input(entry: dict) -> None:
    data = load_yaml("manual_inputs.yaml") or {}
    entries = list(data.get("entries") or [])
    clean = {k: v for k, v in entry.items() if v is not None}
    clean["entered_at"] = store.now_iso()
    entries.append(clean)
    data["entries"] = entries
    save_user_yaml("manual_inputs.yaml", data)
    sync_yaml_mirrors()


def provisional_candidates() -> list[Candidate]:
    rows = store.q("SELECT * FROM provisional_candidates WHERE state != 'hidden'")
    return [Candidate(id=r["id"], name=r["name"], short=r["name"].split()[-1], party=r["party"],
                      role="New in the markets", aliases=[r["name"]], kalshi_names=[r["name"]], polymarket_names=[r["name"]],
                      provisional=r["state"] == "active", from_market=True) for r in rows]


def status_overrides() -> dict[str, str]:
    return {r["candidate_id"]: r["status"] for r in store.q("SELECT candidate_id, status FROM status_overrides")}


def party_overrides() -> dict[str, str]:
    try:
        return {r["candidate_id"]: r["party"] for r in store.q("SELECT candidate_id, party FROM party_overrides")}
    except Exception:
        return {}


def current_registry() -> Registry:
    reg = load_registry(extra=provisional_candidates(), status_overrides=status_overrides(),
                        party_overrides=party_overrides())
    # Identities found automatically (Wikipedia/Wikidata) fill in pages and IDs we didn't have, e.g. for new names.
    try:
        for r in store.q("SELECT * FROM identities"):
            c = reg.get(r["candidate_id"])
            if c is not None:
                c.wikipedia_title = c.wikipedia_title or r["wikipedia_title"]
                c.bioguide_id = c.bioguide_id or r["bioguide_id"]
    except Exception:
        pass
    return reg
