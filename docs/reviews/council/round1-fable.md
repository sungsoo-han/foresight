# Round 1: Claude Fable 5.2

"Verified" = the endpoint returned data on Nov 26, 2026.

## Q1. Issue categories

Regex over Wikipedia sentences is today's main source of wrong tags. Score every change below from roll-call votes (Voteview, already in use) and landmark-bill cosponsorship (Congress.gov). Governors have neither: show "no structured record" and keep their Wikipedia quote unscored.

| # | Change | Poles | Rules-only evidence | Separation within party | Tagging risk |
|---|---|---|---|---|---|
| 1 | Split Foreign policy: **War & alliances** | Hawk (arm allies, higher defence budgets, strikes without Congress) ↔ restraint (war-powers limits, end aid) | Ukraine aid 2024, war-powers resolutions, defence bills, AUMF repeal | R high (House Republicans split 101–112 on Ukraine aid), D medium | Medium. Score votes, never the word "hawk" |
| 2 | Split Foreign policy: **Israel & Palestine** | Unconditional military aid ↔ condition or block arms sales | Senate arms-sale disapproval votes 2024–25, Israel aid bills | D highest of any issue, R growing | High for text ("condemned Hamas" flips the negation rule), low for votes. Score votes only |
| 3 | Add **Labor & corporate power** | Populist (pro-union, antitrust) ↔ pro-business (right-to-work, deregulation) | PRO Act cosponsors, 2022 rail sick-leave vote, minimum-wage votes | R high, D medium | Low to medium |
| 4 | Add **LGBTQ+, religion & schools** (absorbs Education) | Pluralist (Equality Act, church–state separation, public-school funding) ↔ traditionalist (sports and care bans, religious exemptions, vouchers) | Respect for Marriage Act 2022, 2025 sports-ban votes, Equality Act cosponsors | Medium in both | Medium to high: three sub-topics in one |
| 5 | Narrow **AI & tech**; move surveillance to **Crime, policing & surveillance** | Regulate ↔ light-touch; security ↔ civil liberties | TikTok 2024, GENIUS Act 2025; FISA 702 renewal 2024 | Medium; FISA splits both parties | Lowers risk: today's bucket mixes three axes |

- **Why two foreign categories:** one person's Ukraine and Israel positions often point opposite ways, so one averaged axis wrongly reads as "centrist".
- **Renames:** Taxes, spending & entitlements; Democracy & executive power (add Jan 6 certification and tariff-emergency votes).
- **Religion on its own: no.** Wikipedia "religion" text is biography, federal votes are few, and Democrats barely differ. Show faith as an unscored bio fact from Wikidata P140 (verified).
- **Rejected:** housing and cost of living (everyone is against high prices; no single axis).

**Final list (14):** Taxes, spending & entitlements · Health care · Immigration · Abortion · LGBTQ+, religion & schools · Climate & energy · Guns · Trade & tariffs · War & alliances · Israel & Palestine · Labor & corporate power · AI & tech · Crime, policing & surveillance · Democracy & executive power.

**Guard against too many:** an admission test on every refresh. A category shows for a party only if at least half its tracked candidates have evidence and their scores differ.

## Q2. Data sources (ranked by value ÷ effort)

| # | Source | Independent signal → feeds | History | Terms | Effort | Unlocks |
|---|---|---|---|---|---|---|
| 1 | 538 archive: `pres_primary_avgs_1980-2016.csv`, `pres_pollaverages_1968-2016.csv`, 2024 averages (verified) | None at runtime; it is the calibration set → nomination, uncertainty | Daily, 1968–2024 | CC BY 4.0 | Low, offline script | Fit softmax k and the name-recognition discount by days to first contest; set σ(t) from real poll-average error, not 8→3 by judgment. Today's backtest is 7 races at one date |
| 2 | Kalshi candlesticks, trades, order book; Polymarket `prices-history`, `book` (verified, no key) | Liquidity and realised volatility → uncertainty, market quality | Back to listing, so it backfills before the first snapshot | Public APIs, same hosts | Low | Depth-weighted mid; volatility-scaled noise and jump filter; long-shot exponent fitted on settled 2024 markets |
| 3 | Voteview per-Congress `*_votes.csv` and `*_rollcalls.csv`; Congress.gov member sponsored and cosponsored bills with CRS policy area (verified) | Behaviour, not description → stances, compass | 1789– / 1973– | Same host as today; same api.data.gov key as FEC | Medium: a hand-kept `key_votes.yaml` | Everything in Q1; within-party defection scores |
| 4 | MIT Election Lab state returns 1976–2024 (verified) | State structure → Electoral College | 13 elections | CC0 | Data low, model medium | State-level simulation with correlated regional error; the EC gap becomes an output, replacing Normal(1, 2) |
| 5 | More FRED series (payrolls, unemployment, CPI, consumer sentiment) and ALFRED vintages | Broader economy → fundamentals | 1948– | Existing key | Trivial | Equal-weight economic index instead of one GDP quarter; real-time-vintage backtest |
| 6 | Wikimedia pageviews API (verified) | Public attention → name-recognition discount, volatility | July 2015–, three primary cycles | Official API | Low | Replaces the default 0.6 recognition; attention spikes widen ranges; could retire GDELT |
| 7 | VoteHub polls API (verified, no key) | Second poll feed with sponsor, partisan and internal flags → approval, generic ballot | 2024– | CC BY 4.0 | Low to medium | Automates the generic ballot (only a "2026" series so far); partisan-poll discount; live house effects. Its 2028 primary polls stop at Sept 15, so Wikipedia stays primary |

Schedule for late 2027, not now: Wikipedia results and delegate pages (same host). The early-states signal needs them once voting starts.

**Traps**

- **NYT polls CSV:** it loads, but I did not confirm its terms. VoteHub is the explicitly licensed equivalent.
- **538 live poll URLs:** dead; they redirect to ABC News.
- **Manifold, Metaculus, PredictIt:** correlated with Kalshi and Polymarket, and they must share the 20% cap.
- **Interest-group scorecards:** one brittle scraper each, and scores sit near the ceiling within a party. Use their vote lists to curate `key_votes.yaml` by hand.
- **OnTheIssues, VoteSmart:** someone else's editorial summaries, often stale.
- **Leadership-PAC money before filing:** senators have these PACs and governors don't, so it biases against governors.
- **"Law enacted during a governor's term":** veto overrides and ballot measures produce wrong tags (Kentucky's abortion bans passed over Beshear's vetoes).
- **Google Trends:** no open official API that I could find (not checked in depth); unofficial clients get blocked.

## Top 5 categories to add or change

1. Split Foreign policy into **War & alliances** (hawk ↔ restraint)
2. Add **Israel & Palestine** (the other half of that split)
3. Add **Labor & corporate power**
4. Add **LGBTQ+, religion & schools**, absorbing Education; religion is not a category of its own
5. Narrow **AI & tech** and move surveillance into **Crime, policing & surveillance**

## Top 6 sources

1. 538 archive historical poll averages (calibration set)
2. Kalshi and Polymarket history and depth endpoints
3. Voteview roll calls plus Congress.gov cosponsorship
4. MIT Election Lab state returns
5. More FRED series with ALFRED vintages
6. Wikimedia pageviews
