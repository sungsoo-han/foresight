#!/usr/bin/env python3
"""Check every row of engine/forecast/content/anchor_votes.yaml against Voteview's own roll-call files.

For each Congress and chamber in the list it downloads `{H|S}{congress}_rollcalls.csv` (small files, 3 s apart, through
the app's polite fetcher) and compares the roll number's date, bill and yea-nay tally with the row. Exits 1 if any row
does not match. Run it after editing the list:

    engine/.venv/bin/python scripts/verify_anchor_votes.py            # downloads the roll-call files
    engine/.venv/bin/python scripts/verify_anchor_votes.py DIR        # uses files already saved in DIR
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from forecast.scrapers import voteview  # noqa: E402
from forecast.scrapers.base import fetch  # noqa: E402


def main() -> int:
    local = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    anchors = voteview.load_anchors()
    groups: dict[tuple[int, str], list] = {}
    for a in anchors:
        groups.setdefault((a.congress, a.chamber), []).append(a)
    dupes = len(anchors) - len({a.key for a in anchors})
    bad_all: list[str] = [f"{dupes} duplicate roll call(s) in the list"] if dupes else []
    ok_n = 0
    for (congress, ch), group in sorted(groups.items()):
        name = f"{ch}{congress}_rollcalls.csv"
        text = (local / name).read_text() if local else fetch(f"{voteview.FILES_BASE}/rollcalls/{name}", source_id="voteview", cache_s=0, timeout=60).text
        ok, bad = voteview.check_anchors(text, group)
        ok_n += len(ok)
        bad_all.extend(bad)
    print(f"{ok_n} of {len(anchors)} anchor votes match Voteview (date, bill, tally).")
    for b in bad_all:
        print("  MISMATCH", b)
    return 1 if bad_all else 0


if __name__ == "__main__":
    raise SystemExit(main())
