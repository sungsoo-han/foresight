## Q1. Issue categories

The current 12 categories blur core 2028 primary divides (`foreign` scores both "America First" and "Peace through strength" at +2/+3 in `rubric_rules.yaml`) while giving a standalone slot to a low-primary-variance issue (`guns`). Because half the 2028 roster are governors/non-Congress figures (`bioguide_id: null`), rules-only tagging must combine Wikipedia policy sections with Voteview (`H119`/`S119` roll calls) and Congress.gov v3 bills—not brittle advocacy scorecards.

| Rank | Change | Category & poles (− ↔ +) | Rules-only evidence | Primary separation | Noise risk |
|---:|---|---|---|---|---|
| 1 | **Rename & re-anchor** | **War & foreign policy** (`foreign`): Restraint/dove (cut defense, condition/halt arms, non-intervention) ↔ Hawk/interventionist (higher defense, strikes, unconditional aid) | Voteview/Congress.gov roll calls (NDAA, Ukraine/Israel aid, AUMF, War Powers); Wikipedia `Foreign`/`Military` | **Very high (D & R).** Vance/Massie/Carlson vs. Rubio/Haley/Cruz; AOC/Khanna vs. Shapiro/Kelly/Emanuel | **Low–Med.** Distinguish "opposes aid" vs. "opposes ceasefire" |
| 2 | **Add** | **Housing & cost of living** (`housing`): Rent/price controls & public housing ↔ YIMBY supply deregulation & permitting | Wikipedia `Housing`/`Economy`; Congress.gov housing/permitting bills; gubernatorial zoning laws | **High (D), Med (R).** Abundance Dems (Shapiro, Newsom) vs. rent-control left (AOC); GOP localists vs. supply-siders | **Low.** Crisp terms (`zoning`, `rent control`, `YIMBY`) |
| 3 | **Add (scoped)** | **Church, state & social policy** (`religion_culture`; refines "religion"): Secularism & LGBTQ+/DEI protections ↔ Religious exemptions, school prayer & traditionalism | Wikipedia policy sections *only* (ban `Personal life` & Wikidata `P140`); Respect for Marriage, RFRA, school-prayer bills | **Med–High (D & R).** Captures religious-liberty, trans, IVF & DEI splits absent today | **High if naive; Med if scoped.** Ban biographical faith (Warnock/Talarico/Vance) |
| 4 | **Expand** | **Taxes, debt & entitlements** (`tax`): Redistribution & entitlement expansion ↔ Austerity, entitlement reform & tax cuts | Voteview/Congress.gov debt-ceiling, reconciliation & entitlement votes; Wikipedia `Fiscal`/`Tax` | **High (R), Med (D).** GOP fiscal hawks (Massie, Haley, Kemp) vs. populists (Vance, Hawley) | **Low.** Clear bill anchors |
| 5 | **Merge** | **Crime, policing & guns** (`crime` + `guns`): Decarceration & gun rights (libertarian) ↔ Tough-on-crime & gun control (authoritarian) | Wikipedia `Crime`/`Gun policy`; sentencing & Safer Communities roll calls | **Low for `guns` alone** (near-uniform within each party); avoids UI bloat | **Med.** Keep gun vs. policing sub-rules separate so opposite signs don't cancel |

Move government surveillance (`FISA 702`) from `AI & tech` to `Democracy & institutions`, focusing `AI & tech` on AI safety, antitrust, and crypto.

**Final list (13):** Taxes, debt & entitlements · Health care · Housing & cost of living · Immigration · Abortion · Church, state & social policy · Climate & energy · Trade & tariffs · War & foreign policy · AI & tech · Crime, policing & guns · Education · Democracy & institutions.

## Q2. Data sources

Ranked by **value ÷ effort** (free, public, polite, no AI):

| Rank | Source | Independent signal | Model component | History | Cadence | ToS / robots | Effort |
|---:|---|---|---|---|---|---|---|
| 1 | **VoteHub API** (`api.votehub.com`) | Structured generic ballot, approval, party fav, partisan/internal tags | `G2` mood, `G1` check, pollster weights | 2024–26 (+538 1994–2024) | Daily | CC BY 4.0 REST | Low |
| 2 | **Special Elections** (Wikipedia + Downballot sheet vs. MEDSL baseline) | Actual votes cast; zero polling non-response bias | `G2` mood & `σ` calibration (poll-vs-votes gap) | 1998–2024 | Weekly / event | CC BY-SA / personal-use | Low–Med |
| 3 | **Expanded FRED / DBnomics** (wire unused `A229RX0` RDPI + `UMCSENT`, `CPIAUCSL`, `SAHMREALTIME`) | Inflation pain, real income trend, recession onset beyond noisy 1Q GDP | `G1` fundamentals + recession `σ` widening | 1948–2024 | Monthly / Qtr | Official free API (existing) | Very Low |
| 4 | **MEDSL Returns (Dataverse) + Census ACS API** | State partisan lean, elasticity, demographic covariance | 51-state EC sim (replaces `ec_gap ~ N(1,2)`) | 1976–2024 states; 2000–24 counties | Annual | CC0 / US Gov (free key) | Med |
| 5 | **Kalshi & Polymarket Orderbooks (CLOB) + State/Conditional Events** | Book depth, VWAP, realized vol, implied EC gap & conditional electability | Range noise, venue weights, EC check (≤20% cap) | Forward-only (2025+) | 10 min | Public no-key REST | Low |
| 6 | **Wikimedia Pageviews REST API** | Organic curiosity (replaces 429-prone GDELT) | Name-recognition `r` decay & volatility (not raw vote share) | Daily since Jul 2015 | Daily | CC0, polite UA | Low |

*Existing-connector extensions:* **openFEC Leadership PACs, Schedule E & unique small-donor counts** (fixes pre-filing `N7` gap; separates grassroots breadth from self-funding); **Voteview `H119`/`S119` roll calls + Congress.gov v3** (Q1 stances + ideological-distance electability prior).

**Modelling upgrades unlocked:**
- **Empirical house effects:** Rolling pollster-vs-consensus estimation replaces frozen March 2025 538 ratings.
- **Correlated state EC simulation:** Cholesky demographic shocks over MEDSL+Census priors replace `Normal(1, 2)` and capture home-state effects.
- **Regularized macro index:** Ridge/PCA over RDPI, GDP, CPI & `UMCSENT` damps 1Q GDP whipsaw without overfitting `n=19` cycles.
- **Microstructure ranges:** Depth-weighted midprices and realized vol replace the flat `+0.02` market noise floor.

**Traps to avoid:** **Metaculus API** (restricted tier nulls community aggregates); **FiftyPlusOne** (paid $100–$150/mo, no-redistribution ToS); **Google Trends** (brittle scrapers, ToS-hostile, drifting scale, attention ≠ support); **PredictIt/Manifold** (fees/caps, play-money noise, double-counting within 20% cap); **social media & advocacy scorecards** (anti-bot ToS, selection bias, Congress-only blind spots).

## Priority lists

**Top 5 categories to add or change**
1. Rename & re-anchor `Foreign policy` → `War & foreign policy` (dove/restraint ↔ hawk).
2. Add `Housing & cost of living` (rent/price controls ↔ YIMBY supply deregulation).
3. Add `Church, state & social policy` (secularism & LGBTQ+/DEI ↔ religious exemptions & traditionalism; ban biographical faith).
4. Expand `Taxes & spending` → `Taxes, debt & entitlements`.
5. Merge `Guns` into `Crime, policing & guns` (keeps total at 13).

**Top 6 data sources**
1. VoteHub Polling API (`api.votehub.com`)
2. Special Election Results vs. Partisan Baseline (Wikipedia + Downballot + MEDSL)
3. Expanded FRED / DBnomics Macro Bundle (wire unused `A229RX0` + `UMCSENT`, `CPIAUCSL`, `SAHMREALTIME`)
4. MEDSL Presidential Returns (Dataverse) + U.S. Census ACS API
5. Kalshi & Polymarket Public Orderbooks (CLOB) & State/Conditional Markets
6. Wikimedia Pageviews REST API
