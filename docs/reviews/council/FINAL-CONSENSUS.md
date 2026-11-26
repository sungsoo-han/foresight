# Final consensus (for ratification)

Built from DRAFT-CONSENSUS.md plus round2-{neon,opus,fable}.md. Each member's sign-off conditions are resolved below.

## Rules for categories
1. **Votes first.** `anchor_votes.yaml` maps (congress, chamber, roll call or bill) → (issue, pole, sub-score). It takes **single-subject votes only**: omnibus packages are excluded (for example the April 2024 aid package that carried TikTok) (Fable obj. 2). Data comes from **per-Congress Voteview files** (`H/S{116..119}_votes.csv` + `_rollcalls.csv`), not the very large `HSall_votes.csv`. `icpsr` is added to the member columns in `voteview.py` (Neon obj. 1). Congress.gov cosponsorships use the existing free api.data.gov key. A score from votes overrides a regex score.
2. **No personal religion.** Wikidata P140 and the "Personal life" section are never used as a stance.
3. **Admission test, revised** (resolves Opus 1, Neon 2, Fable 1): a category shows for a party when **at least 3 tracked candidates in that party have scored evidence (votes or sourced text) and their scores differ**. Governors with no record show their unscored sourced quote plus "no voting record", never a guess. This replaces the "≥50% coverage" rule.
4. **Compass:** anchor votes and DW-NOMINATE reuse the same roll calls, so they must not both drive the compass x-axis at full weight (Opus advisory, Fable obj. 5).

## Category list (14; any that fail the admission test hide automatically)
Taxes, debt & entitlements · Health care · Immigration · Abortion · Guns · Crime & policing · Climate & energy · Trade & tariffs · **War & alliances** (replaces Foreign policy) · **Israel & Gaza** (new) · **Labor & corporate power** (new) · **Religion, gender & schools** (new, absorbs Education; tooltip says "policy positions, not personal faith") · **Democracy & civil liberties** (rename, takes FISA/surveillance) · **AI & tech** (narrowed: votes only, `\bai\b` regex deleted)

Resolution of the contested items:
- **Israel & Gaza separate: 2–1 yes** (Opus, Neon). Fable's objection was coverage (6 of 17 Democrats); the revised ≥3 admission test resolves it. Inside War & alliances, Ukraine is its own sub-score, never averaged with Israel.
- **AI & tech: 2–1 keep, narrowed** (Opus, Fable). Neon's case for dropping it is covered: with votes-only scoring and the admission test, it hides itself until bills actually split candidates.
- **Housing & cost of living: 3–0 reject.**
- **Names:** War & alliances 3–0; Democracy & civil liberties 3–0; Religion, gender & schools 2–1.

## Data sources and model upgrades (build order)
| Phase | Source | Upgrade |
|---|---|---|
| 1 | Kalshi + Polymarket price history, spreads, order books | Spread/depth-weighted, time-weighted prices; ranges widen with realised volatility; long-shot bias fitted on settled markets |
| 1 | 538 archive calibration set (poll averages 1968–2024, `raw_polls.csv`, CC BY 4.0, offline) | Fit σ by days-to-election, softmax k and the name-recognition discount |
| 1 | Wikimedia Pageviews API | Replaces the 0.6 name-recognition default; attention spikes widen ranges; GDELT is demoted |
| 2 | Voteview per-Congress roll calls + Congress.gov | Powers the category rules above |
| 2 | VoteHub polling API (CC BY 4.0) | Automated generic ballot and approval; live pollster house effects shrunk toward the 538 priors |
| 2 | More FRED series + ALFRED vintages | One **equal-weight z-score** economic composite (no PCA, no extra regressors) (Fable advisory 4) |
| 3 | openFEC **aggregates** (`/schedules/schedule_a/by_state/by_candidate/`, existing `by_size` and `/totals/`), **not** raw Schedule A pagination (Neon 3, Fable 3) | Early-state itemized money (dollars and contribution counts, not unique donors) for the nomination money signal |
| 4 | MIT Election Lab state returns 1976–2024 + 2028 statewide polls | State-by-state Electoral College simulation with correlated errors, replacing `ec_gap ~ N(1,2)` |

**Model-change gate** (Opus 2): a fitted parameter replaces a hand-set one only if it beats it on **leave-one-cycle-out Brier score and log loss**, with the results recorded in docs/BACKTEST.md.

**Skipped:** special elections, 2–1 (licensing and short clean history; Neon dissents and wanted them in Phase 3). **Do not build:** Google Trends, Metaculus/Manifold/PredictIt, OpenSecrets, ProPublica Congress API, scraping interest-group scorecards, Ballotpedia/Cook/Silver Bulletin, social sentiment, leadership-PAC money.
