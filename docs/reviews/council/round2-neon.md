## 1. Contested votes

- **Israel & Gaza separate: Yes.** Conceding to Fable: Ukraine and Israel votes point opposite ways for many candidates, so one axis averages real primary splits into false centrism; keep it votes-only to avoid text-negation noise.
- **AI & tech: Drop.** Conceding to Opus: once antitrust, surveillance, and TikTok move out, only crypto and a 99–1 AI vote remain; dropping cuts `\bai\b` noise and caps the list at 13 (re-add via `anchor_votes.yaml` if 2027–28 bills split primaries).
- **Housing & cost of living: Reject.** Conceding to Fable and Opus: `Labor & corporate power` has crisp federal roll-call anchors, while zoning/housing is mostly local and lacks congressional vote coverage.
- **Special elections: Phase 3.** Real votes cast are the only behavioral mood check immune to polling non-response bias; pull strictly from Wikipedia + MEDSL (CC BY-SA / CC0) for low effort and clean licensing.
- **Preferred names:** **War & alliances** (pairs cleanly with separate Israel & Gaza); **Democracy & civil liberties** (signals FISA/surveillance lives here); **Faith, gender & schools** (concise, policy-focused).

## 2. Objections

1. **Voteview file & join key (Section A.1):** `HSall_votes.csv` is hundreds of megabytes, and `voteview.py` does not currently read `icpsr`. **Fix:** Fetch per-Congress `H{N}_votes.csv`/`S{N}_votes.csv` and `*_rollcalls.csv` for recent Congresses (116th–119th, per Fable), and add `icpsr` to `voteview.py`'s `HSall_members.csv` `usecols`.
2. **Admission test vs. governors (Sections A.1 & A.3):** Roughly half the 2028 roster are governors/non-Congress figures; a `≥50%` coverage gate over all tracked candidates will hide votes-only categories like `Israel & Gaza`. **Fix:** Evaluate the coverage threshold over candidates with voting records for votes-only categories, and show governors' unscored Wikipedia quotes alongside "no voting record".
3. **FEC Schedule A scope (Section B, Phase 3):** `fec.py` already fetches `<$200` share via `by_size`, and itemized Schedule A omits `<$200` donors while requiring massive pagination. **Fix:** Use openFEC aggregate endpoints (`/by_state/by_candidate/` for early-state breadth plus existing `by_size` and `/totals/`) instead of raw Schedule A pagination.

## 3. Sign-off

I sign off only if the three fixes above (per-Congress Voteview files + `icpsr`, governor/admission-test interaction, and aggregate openFEC endpoints) are applied.
