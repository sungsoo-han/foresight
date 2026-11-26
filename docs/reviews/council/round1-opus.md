# Round 1: Opus 5.5

## Q1. Issue categories

Rule: a category earns its place only if rules-only evidence separates candidates **within a party**. Education, AI & tech and much of Foreign policy today mostly separate the two parties, which the party label already does. I'd add a build check that flags any category whose within-party score spread or candidate coverage is too low.

| # | Change | − pole / + pole | Rules-only evidence | Within-party separation | Tagging risk |
|---|---|---|---|---|---|
| 1 | Split Foreign policy → **War & military force** | Restraint / Hawk | Roll calls: Ukraine aid (Apr 2024), Senate votes blocking Israel arms sales (2024–25), Iran war-powers resolutions, NDAA topline amendments | **High in both parties** (D: the Israel votes; R: restrainers vs hawks) | Low for members of Congress. Slogans like "peace through strength" aren't evidence |
| 2 | Add **Labor & corporate power** (takes antitrust from AI & tech) | Pro-labor and antitrust / Pro-business | PRO Act cosponsors, minimum-wage votes, AFL-CIO and U.S. Chamber scorecards | **High** (R populists vs the Chamber wing; D progressives vs moderates) | Low. Overlaps DW-NOMINATE, so don't put both on the compass x-axis at full weight |
| 3 | Add **Faith, gender & schools** (the owner's religion idea as policy; absorbs Education) | Secular and pluralist / Religious-traditionalist (school prayer, religious exemptions, vouchers, limits on youth gender care) | Respect for Marriage Act 2022 (12 R senators yes), Equality Act cosponsors, women's sports bills (some D yes), HRC scorecard | High in R, medium in D | **High if built on personal faith.** Never use Wikidata religion (P140): identity is not a position |
| 4 | Democracy & institutions → **Democracy & civil liberties** (takes surveillance from AI & tech) | Checks on power / Strong executive and security state | FISA 702 reauthorization (2024, split both parties), 2021 certification objections, impeachment votes | High in R, medium in D | Low with votes |
| 5 | Trade & tariffs → **Trade & China** | Open trade / Protection and decoupling | 2025 Senate tariff-emergency votes, 2024 TikTok vote | Medium-high in R | Low |
| 6 | **Drop AI & tech** | — | The only major AI vote was 99-1, and Wikipedia rarely has AI sections | ≈ none | High (the `\bai\b` pattern matches noise) |
| 7 | Taxes & spending → **Taxes, debt & entitlements** | Expand / Restrain | 2023 debt-limit vote (split both parties), Club for Growth scores | Medium | Low |

**Final 12:** Taxes, debt & entitlements; Health care; Immigration; Abortion; Climate & energy; Guns; Crime & policing; Trade & China; War & military force; Labor & corporate power; Faith, gender & schools; Democracy & civil liberties.

**Mechanism.** Add `anchor_votes.yaml`, which maps (congress, chamber, roll call) → (issue, pole). It is issue-level config, so the roster stays dynamic. Voteview's `HSall_votes.csv` joins on the ICPSR ID the app already uses. A score from votes overrides a regex score. Governors have no roll calls; show that as a larger uncertainty ring, not a guess.

## Q2. Data sources, ranked by value ÷ effort

| Rank | Source | Independent signal → component | History | ToS | Effort |
|---|---|---|---|---|---|
| 1 | **Polymarket CLOB `/prices-history` + Kalshi candlesticks and order books** | Time-weighted price, spread, realised volatility → market robustness, range width | 2024 cycle onward | Public APIs already in use | Low |
| 2 | **Wikimedia Pageviews API** | Attention → replaces the 0.6 name-recognition default in N1; flags shocks | Jul 2015 onward (backtest 2016–24) | Bots allowed with a UA; reliable, unlike GDELT | Low |
| 3 | **Voteview roll calls + Congress.gov API** (free key) | Revealed positions → stances and compass, not the forecast | 1789 onward | Same Voteview host; free key | Low–medium |
| 4 | **FEC Schedule A itemized receipts** | Unique donors, share under $200, early-state donors → N7 (dollars alone are crude) | 2008 onward | Existing key | Medium |
| 5 | **VoteHub Polling API** (CC BY 4.0, beta) | Generic ballot, approval, favourability → party mood (drops a manual input); live house effects; checks Wikipedia parsing | 2024 onward | Attribution required; verify the free tier holds | Low–medium |
| 6 | **MIT Election Lab state returns + 2028 Wikipedia statewide general polls** | State lean, elasticity, covariance of state swings → state-level Electoral College in place of the scalar `ec_gap` | 1976 onward | CC0 / Wikipedia | High |

Not ranked: BLS, CPI and UMich sentiment. With about 19 elections, extra fundamentals regressors overfit; use them only as a robustness check.

**Upgrades unlocked**
- **Live house effects:** random pollster effects fitted on this cycle's polls, shrunk toward the 538-derived lean the app already has.
- **σ calibrated, not set:** 538's `raw_polls.csv` (already on disk) gives historical poll error by days to election and race type. It replaces the hand-set 8 → 3 schedule.
- **State simulation with correlated errors:** national + regional + state error, with the covariance taken from MIT swings.
- **Market microstructure:** weight venues by inverse spread, use a 24-hour time-weighted price, and widen ranges as realised volatility rises.
- **A nomination model that can be fitted:** today's backtest is 7 races with a mean Brier of 0.44. Pageviews and FEC donor breadth make an out-of-sample fit of `k` and the weights on 2016–2024 possible.

**Traps**
- **Google Trends:** no general API, the ToS bans scraping, and sampled values change between pulls.
- **OpenSecrets API:** closed to new registrations since April 2025.
- **ProPublica Congress API:** discontinued.
- **Ballotpedia, Silver Bulletin, Cook PVI, RCP:** paid or ToS-restricted. Compute partisan lean yourself from MIT data.
- **Metaculus, Manifold, PredictIt:** they echo Kalshi and Polymarket, so they belong inside the 20% market cap or they get around it.
- **X/Reddit sentiment, GDELT tone:** noise, ToS problems, no backtest.
- **Scorecards + DW-NOMINATE, both at full weight:** they double-count the same votes.

---

**Top 5 categories to add or change**
1. Split Foreign policy → **War & military force** (hawk vs restraint, from roll calls)
2. Add **Labor & corporate power**
3. Add **Faith, gender & schools** (absorbs Education; policy only, never personal religion)
4. **Democracy & civil liberties** (absorbs surveillance); drop AI & tech
5. **Trade & China**

**Top 6 sources**
1. Market price history, spreads and order books (Polymarket CLOB, Kalshi)
2. Wikimedia Pageviews API
3. Voteview roll calls + Congress.gov cosponsorships
4. FEC Schedule A donor breadth
5. VoteHub Polling API
6. MIT Election Lab state returns + 2028 statewide polls (state-level Electoral College)
