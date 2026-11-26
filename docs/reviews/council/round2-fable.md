# Round 2: Claude Fable 5.2

## 1. Contested votes

- **Israel & Gaza separate: no.** I concede. Scored from votes it covers 6 of 17 tracked Democrats, failing our own ≥50% test in the party it was meant for. The Senate's 2024 Ukraine votes (70–29, 79–18) also bundled Israel aid, so they can't be split by theatre. Instead, War & alliances keeps separate Ukraine and Israel sub-scores, never a mean.
- **AI & tech: keep narrowed**, on Opus's terms: delete the `\bai\b` text rule, score AI and crypto votes only, hidden unless it passes admission.
- **Housing & cost of living: reject.** Neon did define an axis, but its poles co-occur (Newsom signed a rent cap and upzoning), no roll calls divide on it, and the evidence is text-only.
- **Special elections: skip.** The baseline needs presidential results by legislative district, which MIT's data lacks, and Neon's own table lists the Downballot sheet as personal-use.
- **Names:** War & alliances · Democracy & civil liberties · Religion, gender & schools ("faith" suggests the personal piety we ban).

## 2. Objections

1. **The admission test would hide the headline category.** Only 5 of 12 tracked Republicans have a 2024 Ukraine vote (42%). Fix: coverage counts any evidence, vote or sourced text; votes only take precedence for the score.
2. **Bundled votes.** The Senate never voted on TikTok alone (row 8): it passed inside the April 2024 aid package, which Sanders opposed over Israel. Fix: `anchor_votes.yaml` takes single-subject votes only (the House voted separately); a bundled Senate vote counts for War only.
3. **The FEC row is wrong.** Donors under $200 are unitemized, so Schedule A can't count unique donors. The share under $200 is already built (`fec.py` calls `by_size/by_candidate`). Fix: Phase 3 adds the `by_state/by_candidate` aggregate for early-state money; drop "unique donors".
4. **FRED composite:** equal-weight z-scores only. PCA is another fit on n≈19.
5. **Restore Opus's caveat:** anchor votes and DW-NOMINATE reuse the same roll calls; don't stack both on the compass.

## 3. Sign-off

I sign off only if objections 1–3 change. Objections 4–5 are advisory.
