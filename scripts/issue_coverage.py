#!/usr/bin/env python3
"""Coverage matrix for issue evidence: candidates × issues, with evidence counts by kind and the score's basis.

Reads whatever database FORESIGHT_HOME points at (the live one by default; nothing is written or fetched) and prints
Markdown. With --before FILE it adds the before/after comparison against a snapshot taken before the rebuild.

    FORESIGHT_HOME=/path/to/copy engine/.venv/bin/python scripts/issue_coverage.py --before docs/reviews/coverage-v2-before.json
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
os.environ.setdefault("FORECAST_READ_ONLY", "1")

from forecast import evidence as E  # noqa: E402
from forecast import issues as I  # noqa: E402
from forecast import profiles as P  # noqa: E402
from forecast.db import content, store  # noqa: E402

SHORT = {"voting_record": "v", "sponsored_bill": "b", "cosponsored_bill": "c", "stated_plan": "p", "reported": "q", "inferred": "i"}


def cell(counts: dict) -> str:
    return " ".join(f"{counts[k]}{SHORT[k]}" for k in E.KINDS if counts.get(k)) or "·"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before")
    ap.add_argument("--show", nargs="*", default=[], help="candidate:issue pairs to print in full, e.g. rubio:war")
    a = ap.parse_args()
    reg = content.current_registry()
    order = {r["candidate_id"]: i for i, r in enumerate(store.q(
        "SELECT candidate_id FROM candidate_daily WHERE date=(SELECT MAX(date) FROM candidate_daily) ORDER BY p_pres_median DESC"))}
    cands = sorted(reg, key=lambda c: (c.party, order.get(c.id, 999), c.name))
    issues = I.all_issues()
    ev = {c.id: E.for_candidate(c.id, P._bioguide(c.id)) for c in cands}
    built = {r["candidate_id"]: json.loads(r["json"]).get("version") for r in store.q("SELECT candidate_id, json FROM auto_profiles")}

    n_cells = len(cands) * len(issues)
    with_ev = sum(1 for c in cands for i in issues if ev[c.id][i.id].items)
    scored = sum(1 for c in cands for i in issues if ev[c.id][i.id].pole is not None)
    multi = sum(1 for c in cands for i in issues if len({x["kind"] for x in ev[c.id][i.id].items}) >= 2)
    totals: dict[str, int] = {}
    lines: dict[str, int] = {}
    basis: dict[str, int] = {}
    for c in cands:
        for i in issues:
            e = ev[c.id][i.id]
            for k, n in e.counts.items():
                totals[k] = totals.get(k, 0) + n
            for x in e.items:
                lines[x["kind"]] = lines.get(x["kind"], 0) + 1
            if e.source:
                basis[e.source] = basis.get(e.source, 0) + 1
    print("## Summary\n")
    print(f"- Candidates: {len(cands)} ({sum(1 for c in cands if P._bioguide(c.id))} with a congressional record). "
          f"Profiles on the new rules: {sum(1 for c in cands if built.get(c.id) == 3)} of {len(cands)}.")
    if a.before:
        b = json.loads(Path(a.before).read_text())
        bc = b["cells"]
        b_cells = len(bc) * len(b["issues"])
        b_ev = sum(len(v) for v in bc.values())
        b_sc = sum(x["scored"] for v in bc.values() for x in v.values())
        print(f"- **Before** ({len(b['issues'])} issues): {b_ev} of {b_cells} candidate × issue cells had evidence ({b_ev / b_cells:.0%}), "
              f"always exactly one Wikipedia quote, so {b_ev} evidence items in all. {b_sc} cells were scored ({b_sc / b_cells:.0%}), all from text rules.")
    print(f"- **After** ({len(issues)} issues): {with_ev} of {n_cells} cells have evidence ({with_ev / n_cells:.0%}); "
          f"{multi} cells ({multi / n_cells:.0%}) have two or more kinds of evidence. {scored} cells are scored ({scored / n_cells:.0%}): "
          + ", ".join(f"{basis.get(k, 0)} from {k}" for k in ("votes", "bills", "text")) + ".")
    print("- Evidence found, by kind: " + ", ".join(f"{totals.get(k, 0)} {E.KIND_LABEL[k].lower()}" for k in E.KINDS if totals.get(k))
          + f" (bills are counted one by one; they are shown as {lines.get('sponsored_bill', 0) + lines.get('cosponsored_bill', 0)} summary lines).")
    shown = E.admitted(list(reg))
    print("- Admission test (issue listed for a party): " + "; ".join(f"{i.label}: {'/'.join(shown[i.id]) or 'hidden'}" for i in issues) + ".\n")

    print("## Matrix\n")
    print("Each cell: counts by kind (v = roll-call votes, b = sponsored bills, c = cosponsored bills, p = official-site quotes, "
          "q = Wikipedia quotes), then the score on that issue's scale and what it rests on (V votes, B bills, T text). · = nothing found.\n")
    print("| Candidate | " + " | ".join(i.label for i in issues) + " |")
    print("|---|" + "---|" * len(issues))
    for c in cands:
        row = []
        for i in issues:
            e = ev[c.id][i.id]
            sc = f" **{e.pole:+.1f}**{e.source[0].upper()}" if e.pole is not None else ""
            row.append(cell(e.counts) + sc)
        tag = "" if P._bioguide(c.id) else " ○"
        print(f"| {c.name} ({c.party}){tag} | " + " | ".join(row) + " |")
    print("\n○ = no congressional voting record.\n")

    for pair in a.show:
        cid, iid = pair.split(":")
        e = ev[cid][I.canonical(iid)]
        iss = I.by_id()[I.canonical(iid)]
        print(f"### {reg.get(cid).name}: {iss.label}\n")
        print(f"Score {e.pole if e.pole is not None else 'none'} ({iss.minus} −10 … +10 {iss.plus}), from {e.source or 'nothing'}. "
              + (" Sub-scores: " + "; ".join(f"{s['label']} {s['score']:+.1f} ({s['source']})" for s in e.subs) + "." if e.subs else ""))
        print(f"\nCounts: {cell(e.counts)}. Shown in the app (first three), then the rest:\n")
        for n, x in enumerate(e.items):
            sub = f" [{iss.sub(x['sub']).label}]" if x.get("sub") and iss.sub(x["sub"]) else ""
            pole = f"{x['pole']:+.1f}" if x.get("pole") is not None else "unscored"
            print(f"{n + 1}. **{E.KIND_LABEL[x['kind']]}**{sub} ({pole}): {x['text']} <{x.get('url') or x.get('source')}>")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
