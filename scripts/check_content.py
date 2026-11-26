"""Check hand-reviewed profiles (content/profiles/*.yaml with status: reviewed) are complete and sourced.
Automated profiles are built and stored by the engine (autoprofile.py), not as files.
Run: engine/.venv/bin/python scripts/check_content.py [ids...]   (default: every profile on disk)"""
import re
import sys
from pathlib import Path

import yaml

C = Path(__file__).resolve().parents[1] / "engine" / "forecast" / "content"
_cfg = yaml.safe_load((C / "issues.yaml").read_text())
ISSUES = [i["id"] for i in _cfg["issues"]]                 # the issue list lives in content/issues.yaml
LEGACY = _cfg.get("legacy_ids") or {}                      # old ids still accepted in reviewed files (foreign → war)
PROSE = ["intro", "record", "path_to_win", "biggest_weakness"]
NOPOS = "No clear public position yet."


def check(cid: str) -> list[str]:
    errs = []
    pf, sf = C / "profiles" / f"{cid}.yaml", C / "stances" / f"{cid}.yaml"
    if not pf.exists():
        return [f"{cid}: no profile"]
    p = yaml.safe_load(pf.read_text()) or {}
    n_src = len(p.get("sources") or [])
    if n_src == 0:
        errs.append(f"{cid}: profile has no sources")
    for f in PROSE:
        text = p.get(f)
        if not text:
            continue
        marks = [int(m) for m in re.findall(r"\[(\d+)\]", text)]
        if not marks:
            errs.append(f"{cid}.{f}: no source marker")
        bad = [m for m in marks if m < 1 or m > n_src]
        if bad:
            errs.append(f"{cid}.{f}: marker(s) {bad} point past the {n_src} sources")
    if p.get("status") not in ("draft", "reviewed"):
        errs.append(f"{cid}: status must be draft or reviewed")
    if not sf.exists():
        return errs + [f"{cid}: no stances"]
    s = {LEGACY.get(k, k): v for k, v in (yaml.safe_load(sf.read_text()) or {}).items()}
    missing = [i for i in ISSUES if i not in s]
    if missing:
        errs.append(f"{cid}: stances missing {missing}")
    scored = 0
    for i in ISSUES:
        st = s.get(i) or {}
        if (st.get("stance") or NOPOS) != NOPOS and not st.get("links"):
            errs.append(f"{cid}.{i}: stance without a link")
        for k in ("econ_score", "social_score"):
            v = st.get(k)
            if v is not None and not -10 <= float(v) <= 10:
                errs.append(f"{cid}.{i}.{k}: {v} outside −10..10")
        if st.get("econ_score") is not None or st.get("social_score") is not None:
            scored += 1
    if scored == 0:
        errs.append(f"{cid}: no scored issues, so no compass position")
    return errs


ids = sys.argv[1:] or sorted(f.stem for f in (C / "profiles").glob("*.yaml"))
problems = [e for cid in ids for e in check(cid)]
print(f"checked {len(ids)} candidates: {'OK' if not problems else f'{len(problems)} problem(s)'}")
for e in problems:
    print("  -", e)
sys.exit(1 if problems else 0)
