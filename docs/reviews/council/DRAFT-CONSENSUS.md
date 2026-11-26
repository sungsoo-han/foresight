# Draft consensus (moderator synthesis of round 1)

Sources: round1-neon.md, round1-opus.md, round1-fable.md. **[3/3]** means all three proposed it independently; **[2/3]** means two did. Items marked **VOTE** are contested.

## A. Issue categories

### How the categories work (all 3/3)
1. **Score from votes first.** Add `anchor_votes.yaml`, which maps (congress, chamber, roll call or bill) → (issue, pole). It's issue-level config, so the roster stays dynamic. It joins Voteview `HSall_votes.csv` on the ICPSR ID the app already uses, plus Congress.gov cosponsorships. A score from votes overrides a regex score. Governors with no record show "no voting record" and a wider uncertainty ring, never a guess.
2. **Never use personal religion** (Wikidata P140, the "Personal life" section) as a stance. At most show faith as an unscored bio fact.
3. **Admission test** [2/3]: on each build a category shows for a party only if enough tracked candidates have evidence (≥50%) and their scores actually differ. This stops category bloat automatically.

### Proposed list (13)
| # | Category | Poles (− ↔ +) | Change | Support |
|---|---|---|---|---|
| 1 | Taxes, debt & entitlements | Expand ↔ restrain | rename | 3/3 |
| 2 | Health care | | keep | 3/3 |
| 3 | Immigration | | keep | 3/3 |
| 4 | Abortion | | keep | 3/3 |
| 5 | Guns | | keep (Neon proposed merging into Crime) | 2/3 |
| 6 | Crime & policing | | keep | 3/3 |
| 7 | Climate & energy | | keep | 3/3 |
| 8 | Trade & tariffs | Open ↔ protection/decoupling | keep, add China and TikTok votes | 3/3 keep (Opus: rename to Trade & China) |
| 9 | **War & alliances** | Restraint ↔ hawk | replaces Foreign policy, scored from Ukraine aid, war powers, AUMF, NDAA votes | 3/3 (name varies) |
| 10 | **Israel & Gaza** | Condition/block arms ↔ unconditional aid | new; split from War | **VOTE** (Fable for; Opus/Neon folded into War) |
| 11 | **Labor & corporate power** | Pro-labor/antitrust ↔ pro-business | new; takes antitrust from AI & tech | 2/3 (Neon proposed Housing instead) |
| 12 | **Religion, gender & schools** | Pluralist/secular ↔ religious-traditionalist | new; absorbs Education | 3/3 add (absorbing Education 2/3) |
| 13 | Democracy & civil liberties | Checks on power ↔ strong executive/security state | rename; takes FISA/surveillance | 3/3 move surveillance out of AI & tech (destination varies) |
| – | **AI & tech** | | **VOTE**: drop (Opus) vs keep narrowed to AI/crypto under the admission test (Fable, Neon) |
| – | **Housing & cost of living** | | **VOTE**: add (Neon) vs reject, no single axis (Fable) |

## B. Data sources and model upgrades

### Consensus (3/3 unless noted), in proposed build order
| Phase | Source | What it adds | Model upgrade unlocked |
|---|---|---|---|
| 1 | **Kalshi + Polymarket price history, spreads, order books** (same hosts, no key) | Liquidity, realised volatility, backfilled history | Depth/spread-weighted price, time-weighted mid, ranges widen with volatility; long-shot bias fitted on settled 2024 markets |
| 1 | **Historical calibration set**: 538 archive poll averages 1968–2024 + `raw_polls.csv` (CC BY 4.0, offline) [2/3 explicit, Neon implied] | Ground truth for fitting | σ by days-to-election fitted instead of hand-set 8→3; fit softmax k and name-recognition discount; real out-of-sample backtest (today: 7 races, Brier 0.44) |
| 1 | **Wikimedia Pageviews API** (2015–) | Attention | Replaces the 0.6 name-recognition default; attention spikes widen ranges; can demote or retire 429-prone GDELT |
| 2 | **Voteview roll calls + Congress.gov API** (same free api.data.gov key) | Revealed positions | Powers section A; within-party defection scores |
| 2 | **VoteHub polling API** (CC BY 4.0) | Second structured poll feed with partisan/internal flags | Automates generic ballot/approval; live pollster house effects shrunk toward the 538 priors; cross-checks Wikipedia parsing |
| 2 | **More FRED series** (unemployment, CPI, real income, sentiment, Sahm rule; ALFRED vintages) [2/3; Opus warns of overfit] | Broader economy | One composite economic index (equal-weight or PCA), **not** extra regressors, which handles Opus's n≈19 overfit concern; real-time-vintage backtest |
| 3 | **FEC Schedule A donor breadth** [2/3] | Unique donors, share under $200, early-state donors | Better nomination "money" signal than raw dollars |
| 4 | **MIT Election Lab state returns 1976–2024** (CC0) + 2028 statewide polls from Wikipedia | State lean and elasticity, covariance of state swings | **State-by-state Electoral College simulation with correlated errors**, replacing the scalar `ec_gap ~ N(1,2)`. Biggest model upgrade, highest effort |
| – | **Special elections vs partisan baseline** (Neon only) | Real votes, measures the national mood | **VOTE**: include in Phase 3 or skip |

### Agreed traps (do not build)
Google Trends (no API, scraping banned by ToS); Metaculus/Manifold/PredictIt (echo Kalshi and Polymarket, and would leak around the 20% market cap); OpenSecrets (closed), ProPublica Congress API (dead); scraping interest-group scorecards (brittle; use their vote lists by hand to seed anchor_votes instead); Ballotpedia/Cook/Silver Bulletin (ToS/paid); social-media sentiment; leadership-PAC money as a pre-filing signal (biased against governors).
