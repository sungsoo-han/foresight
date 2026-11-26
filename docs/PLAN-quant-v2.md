# Plan: Quant v2 (approved by Samuel, Nov 26 2026)

Basis: docs/reviews/council/FINAL-CONSENSUS.md (ratified 3–0). Two workstreams run in parallel in the **same checkout**. Standing rules: no AI anywhere; free/public data only; polite scraping (≥3 s per host, honest generic UA, robots.txt/ToS respected); roster fully dynamic (nothing candidate-specific in code or config); status changes never automatic; no commits; don't run scripts/install_local.sh (the coordinator does). Copy must be plain, human and future-proof, with **no em dashes**.

**Shared files** (settings.yaml, sources.yaml, source_info.yaml, schema.sql/migrations, refresh.py, api/schemas.py, api/app.py, OVERVIEW.md, Sidebar.tsx, Settings.tsx, types.ts): make small additive edits only, re-read the file right before editing, and never revert or reformat the other workstream's changes. Number new migrations to avoid collisions: workstream A uses `01x_*`, workstream B uses `02x_*`. The worktree already contains an uncommitted copy pass; keep it.

---

## Workstream A: Issues and evidence (comprehensive coverage)

Goal: every candidate × issue shows the **strongest, most specific evidence available**, not whatever sentence a regex happened to hit first. Test case from Samuel: Marco Rubio is a well-known China hawk, but today he only shows a China *trade* quote. The new pipeline must surface that from structured and verbatim sources.

**A1. Taxonomy (14), defined in config, not in code.** Create `engine/forecast/content/issues.yaml` with: id, label, minus pole label, plus pole label, Wikipedia heading keywords, sentence keywords, and compass contribution (econ/social weights). Issues: `tax` Taxes, debt & entitlements · `health` Health care · `immigration` · `abortion` · `guns` · `crime` Crime & policing · `climate` Climate & energy · `trade` Trade & tariffs · `war` War & alliances (replaces `foreign`; sub-scores for Ukraine/Russia, China/Taiwan, Iran/Middle East and military force/budget, never one blind average) · `israel` Israel & Gaza · `labor` Labor & corporate power (takes antitrust) · `social` Religion, gender & schools (absorbs `education`; tooltip "Policy positions, not personal faith") · `democracy` Democracy & civil liberties (takes FISA/surveillance) · `tech` AI & tech (votes and bills only; delete the `\bai\b` regex). Map old ids (foreign→war, education→social) for reviewed profile YAMLs.

**A2. Evidence sources, per candidate × issue.** Each evidence item stores kind, text (verbatim quote, or a templated factual line from structured data), source label, url, date, and pole score.
1. **Wikipedia, done properly.** (a) When a heading matches, aggregate its **subsections** too. (b) Map topic/country headings to issues (China, Taiwan, Russia, Ukraine, Iran, North Korea, Venezuela, Cuba, NATO, military → war; Israel, Gaza, Hamas, Palestine → israel; China trade/tariffs → trade too). (c) Discover **related articles dynamically** via the Wikipedia search API using the person's name plus title patterns (Political positions of …, Governorship of …, Tenure of … as …, Vice presidency of …, Senate career of …, … presidential campaign). (d) Keep up to **3 best quotes per issue**, ranked by stance verbs and rule hits, de-duplicated.
2. **Congress.gov API v3** (`/member/{bioguideId}/sponsored-legislation` and `/cosponsored-legislation`): map the CRS `policyArea` plus title keywords → issue. Templated factual lines, for example "Sponsored 14 bills on China, including the Uyghur Forced Labor Prevention Act (2021)." Key: one api.data.gov key shared with FEC (env `DATA_GOV_API_KEY`, falling back to `FEC_API_KEY`, then `DEMO_KEY`); cache weekly and trickle under DEMO_KEY limits. New sidebar source "Bills (Congress.gov)".
3. **Voteview anchor votes:** `content/anchor_votes.yaml` maps (congress, chamber, rollnumber) → (issue, sub-score, which vote is the plus pole, a plain description). **Single-subject votes only, no omnibus packages.** Use per-Congress `H/S{116..119}_votes.csv` + `_rollcalls.csv` (not HSall_votes) and add `icpsr` to voteview.py. Line: "Voted yes on ending US support for the Saudi-led war in Yemen (Dec 2018)." A score from votes overrides a text score. Seed it with well-known splitting votes for each issue (Ukraine aid, war powers/AUMF repeal, arms-sale disapprovals for Israel, NDAA topline amendments, Respect for Marriage Act, PRO Act-related votes, FISA 702 reauthorization, 2021 certification objections, tariff-emergency votes, the debt-limit deal, and so on). Verify each roll call number against Voteview data, never from memory.
4. **Official website** (Wikidata P856): fetch its issues/priorities page, respecting robots.txt, and quote matched paragraphs verbatim as "Stated plan". This mainly helps governors and non-politicians. Fail quietly.

**A3. Scoring:** a per-issue pole score from −10 to +10. Votes win over bills, bills over text rules. Keep the evidence count. Per council rule 4, anchor votes and DW-NOMINATE must not both drive the compass x-axis at full weight.

**A4. Admission test:** for each party, an issue shows only if ≥3 tracked candidates have scored evidence and their scores differ. Otherwise the chip is hidden for that party. With "Everyone" selected, it shows if either party passes.

**A5. UI** (Issues screen and the profile Issues rows): up to 3 evidence items per candidate per issue, each with its own tag (Voting record · Sponsored bill · Stated plan · Reported) and source link, plus a small pole marker (e.g. "Restraint ○──●── Hawk"). Candidates without a congressional record show "No congressional voting record". Keep the design rules (beige editorial look, serif headline with a grey tail on a new line, subtle party colours).

**A6.** Bump PROFILE_VERSION so profiles rebuild. Write rubric rules for the new issues. Update RUBRIC.md and the Methodology copy.

**A7. Acceptance (live):** a coverage matrix of candidates × issues with evidence counts by kind, before and after, written to docs/reviews/coverage-v2.md. Rubio's War & alliances must show China-hawk evidence (a China-section quote and/or sponsored China bills). Vance should show restraint evidence. Israel & Gaza should show real within-Democrat spread. Spot-check 5 candidates' quotes for wrong tags.

## Workstream B: Phase 1 calibration (quant core)

**B1. Market microstructure:** Kalshi order book and candlesticks; Polymarket CLOB `/prices-history` and `/book` (same hosts, no key). Store spread, depth, 24 h time-weighted price and realised volatility. Use spread/depth-weighted prices and the time-weighted price in the market inputs. Ranges widen with realised volatility. The 20% market cap is unchanged. Fit the long-shot bias on settled 2024 markets (subject to the gate).

**B2. Calibration set:** the 538 archive (CC BY 4.0) downloaded once offline into `engine/forecast/model/data/` with a licence note. Fit σ by days to election, softmax k, and the name-recognition discount.

**B3. Wikimedia Pageviews API:** a new data source (sidebar entry "Wikipedia pageviews"), daily per candidate. It replaces the 0.6 name-recognition default with a pageview-based value, and attention spikes widen ranges. GDELT gets demoted.

**Gate (mandatory):** a fitted or new-data value replaces a hand-set one only if it beats it on **leave-one-cycle-out Brier score and log loss**. Record every comparison, including losers, in docs/BACKTEST.md.

**B4.** Source descriptions in source_info.yaml and Methodology copy for the new sources.

## Coordinator (after both finish)
Gemini 4 Neon QC review of both workstreams, fixes, `scripts/install_local.sh`, then a live check in the app.
