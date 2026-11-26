# Decisions and changes from the spec

Every deviation from `docs/SPEC.md`, and every **VERIFY** item resolved, with the reason.

## VERIFY results (checked live, Nov 25, 2026)

| Item | Result |
|---|---|
| Kalshi party ticker `KXPRESPARTY-2028` | **Confirmed.** 2 markets (Democratic party / Republican party). |
| Kalshi nomination tickers | **Found:** `KXPRESNOMD-28` (70 markets) and `KXPRESNOMR-28` (66 markets). Saved in `sources.yaml`. |
| Kalshi price fields | Kalshi now returns **only dollar-string fields** (`yes_bid_dollars`, `yes_ask_dollars`, `last_price_dollars`, `volume_fp`, `volume_24h_fp`); the cent integer fields are gone. The scraper reads either form. Status value is `active` (not `open`). |
| Polymarket slugs | **Confirmed:** `presidential-election-winner-2028`, `democratic-presidential-nominee-2028`, `republican-presidential-nominee-2028`, `which-party-wins-2028-us-presidential-election`. |
| Polymarket search endpoint | `GET /public-search?q=…` **works** (returns `events`, `pagination`). Used only for discovery. |
| Polymarket inactive placeholders | Events include inactive placeholder markets ("Party A", RFK Jr. with no book). Skipped via `active == false`. |
| Statewide Democratic primary poll page | **Exists** at the expected title. |
| General-election poll page | `Nationwide_opinion_polling_for_the_2028_United_States_presidential_election` **redirects** to `2028_United_States_presidential_election`; head-to-head tables live there. `sources.yaml` points at the main article. |
| Approval page title | `Opinion_polling_on_the_second_Trump_presidency` (not "…second_Donald_Trump_presidency"). |
| Generic-ballot page for the 2028 House cycle | **Does not exist yet.** Generic ballot is a manual input until it does. |
| Wikipedia primaries pages | Both `2028_Democratic_Party_presidential_primaries` and `2028_Republican_Party_presidential_primaries` exist (the Republican page is no longer a draft). |
| Voteview members CSV path | **Works** (`HSall_members.csv`, 6 MB). |
| 538 pollster ratings archive | **Exists** at `fivethirtyeight/data/pollster-ratings/` (`pollster-ratings-combined.csv`, `raw_polls.csv`). |
| CNN candidate page | Not verified and not needed; left off (`status.cnn_url: null`). |
| GDELT | Returned HTTP 429 on first test call. It rate-limits hard; the scraper waits ≥ 5 s between calls and treats 429 as a soft failure (display-only source). |
| FRED | `fred.stlouisfed.org` CSV download timed out from this network; the keyed API is primary. Without a key the source shows "needs key". |

## Changes from the spec

1. **Provisional candidates are auto-added from the markets (Samuel's instruction, Nov 25).** Spec 3.1/3.2 said unmapped names are never auto-created. Samuel asked for the roster to be fully dynamic with nothing hard-coded. Now any name priced ≥ 1% in any Kalshi/Polymarket 2028 market that is not in `candidates.yaml` is added to the watch list as a *provisional* candidate (party = the nomination market it appears in, or the party of the venue's winner-market label if only there), stored in the `provisional_candidates` table, tagged "New" in the UI, and still announced as "New name in markets: X". Samuel can confirm or hide it. Unmatched names from **polls** are still only logged (`unmatched_names`), since poll columns include junk like "Other".
2. **Pollster house lean computed from `raw_polls.csv`.** The archive's `bias_ppm` is a skill score, not a direction. `scripts/seed_pollsters.py` computes each pollster's directional lean as the mean (poll margin − actual margin) in D-vs-R races since 2016, mean-reverted with weight n/(n+20). `grade_weight` maps 538's numeric grade 0.5–3.0 linearly to 0.4–1.0.
3. **Per-party nomination weight anchor.** The 2028 calendars differ (Democrats: South Carolina Jan 22, 2028; Republicans: Iowa first, date TBD). The "primaries" weight column is anchored to *each party's* first contest date (default Feb 1, 2028 when unset), as spec 6.2 allows.
4. **Endorsement points only for sitting officeholders.** Former officials, members-elect (until sworn in), cabinet members and celebrities are stored as `other` (0 points) but still listed on profiles. (First live model run: two House members-*elect* were the only Democratic endorsement points, and the z-score turned them into the largest single driver in the field. That is what the spec's "House member 1" rule should prevent.)
5. **Editable YAML lives in the data directory.** The packaged app can't write inside its bundle, so hand-kept files the app edits (manual inputs, accepted status changes) are copied to `~/Library/Application Support/Forecast2028/config/` and override the bundled copies.
6. **Black-and-white portraits (Samuel, Nov 25).** Profile photos come from the Wikipedia summary API thumbnail (S12), cached on disk by the engine and served at `/api/photo/{id}`, shown in grayscale with a slight contrast lift (CSS filter), like classic presidential portraits.
7. **Compass layout follows Samuel's reference image.** Four quadrants with arrowed axes, quadrant names centered in each quadrant in a darker shade of its tint, "Authoritarian"/"Libertarian" top and bottom, "Economic-Left"/"Economic-Right" at the axis ends. Tints stay the muted tokens from the prototype so the page matches the beige palette.
8. **Engine readiness handshake.** The sidecar prints `FORECAST_ENGINE_READY` once Uvicorn is listening; the Tauri `engine_port` command waits for it (up to 60 s) so the UI never races a cold PyInstaller start.

9. **Keyless economy data via DBnomics.** `fred.stlouisfed.org` refuses scripted CSV downloads from this network, and the FRED API needs a key. With no `FRED_API_KEY`, the engine reads the same BEA series (real GDP growth `A191RL`, real disposable income per capita `A229RX`) from DBnomics' public mirror of BEA's NIPA tables. With a key it uses FRED, as specified. Revisions: a new vintage row is stored only when a value changes.
10. **Wikipedia bios batched through the Action API** (20 titles per call, `extracts|pageimages|info`) instead of one REST summary call per person: 2 calls instead of 29 under the 3-second per-host rule.
11. **FEC search uses two calls** (`has_raised_funds=true`, plus the 100 most recent filers) instead of paging through every 2028 presidential filer. Most filers are private citizens; only tracked names are kept. Filing is also evidence for a "declared" status proposal.
12. **GDELT fails fast and backs off.** It rate-limits hard (HTTP 429, slow timeouts). It is display-only, so it gets no retries, a 20-second timeout, only the current top 10, and a 6-hour back-off after a failure. It never blocks the forecast: the model runs as soon as the model-input sources finish.
13. **Status proposals from Wikipedia, first run (Nov 25, 2026):** the 2028 primaries pages list **Jon Ossoff, Marco Rubio, James Talarico, Tim Walz, Nikki Haley and Donald Trump Jr. under "Declined to run"**. Per S11 these are proposals only; nothing changes until Samuel accepts. If accepted, those candidates leave the race math (their nomination share is redistributed), which would reshape the board, since markets still price Ossoff and Rubio highly.
14. **General-election polls:** only two-way Democrat-vs-Republican matchups feed G5; three-way tables (with independents) are kept out of the model.
15. **Validation note:** spec 5.3's ±20 bound on GDP growth rejects the real 2020 Q2/Q3 swings (−28, +35). Kept as written (only recent quarters feed the model); the backtest reads its historical inputs separately.

16. **Time-for-Change coefficients re-fitted (spec 6.3 G1).** Spec starting values (47.3 + 0.107·approval + 0.54·GDP − 4.3·two-terms) miss history by 6.0 points of vote share out of sample. My first re-fit (same form, all years) improved that to 4.1 but, as Neon's Phase 3 review showed, it hid a sitting-incumbent bonus in its intercept, wrongly favouring the in-party in an open-seat year, and 2020's −28% COVID quarter distorted its GDP slope. **In use:** Abramowitz's form with a first-term-incumbent dummy, fitted on 1948–2024 excluding 2020: 47.62 + 0.101·approval + 0.573·GDP + 4.01·first-term-incumbent; out-of-sample RMSE 2.06, Brier 0.090. For 2028 (open seat) the dummy is 0. Effect today: fundamentals favour Democrats by about 5 points; the party race is 68% D against 69% in the markets. See docs/BACKTEST.md.
17. **Manual inputs seeded by the builder (Nov 25, 2026).** Party favorability gap D+13 and issue-trust gap D+12 (Economist/YouGov, Nov 4–6), party ID D+4 (Pew NPORS), and in-party favorability for nine candidates (Economist/YouGov, Nov 9–11). Every value is checkable at its source link (`docs/manual_inputs_research.yaml`) and marked `entered_by: builder research`. Without them, the 30% "national party mood" weight had no data and fundamentals carried 48% of the party race. No post-midterm generic-ballot poll exists yet.
18. **App renamed "ForeSight" (Samuel, Nov 25; briefly "Bellwether" before that).** It is reused every cycle, so the election year is one setting (`settings.yaml → app.cycle_year`) shown in the UI from the API. The data folder is `~/Library/Application Support/ForeSight`, keys live in `~/.foresight/keys.env`, and the User-Agent is `ForeSight/1.0 (personal research app)` (the spec's generic, honest UA, renamed).
19. **Pillow added** (for `portraits.py`): every Wikipedia lead image is converted the same way (grayscale, auto-levels, matched brightness, 4:5 head-and-shoulders crop), so the black-and-white portraits look like one set, as Samuel asked.
20. **Settings screen (Samuel, Nov 25):** every data source with what it gives, what it feeds, how it's fetched and why it was chosen (`config/source_info.yaml`), an on/off switch where safe, optional API keys (write-only, stored with mode 0600), and an overview of the approach (`content/OVERVIEW.md`).
21. **Party colour is subtle by design** (Samuel): small dots, hairlines and coloured small type in the palette's muted blue and brick red; never filled blocks. The leaderboard has a "By party" view; Candidates and Issues are split into Democrats and Republicans sections.
22. **Ranges always contain their dot.** When the 1,000-run distribution is skewed, the central estimate can fall just outside the 10th–90th percentile band; the band is widened to include it (spec 11: lo ≤ central ≤ hi).

23. **Signals only count when they can move anyone** (Neon P3 #3): a nomination signal whose central z-scores are all zero (no endorsements yet in a party; fewer than 3 early-state averages) has its weight spread over the others, like a missing signal. In a two-candidate field, two values are enough for z-scores.
24. **FEC switches itself on** (Samuel): checked weekly until any tracked candidate files, then daily. **Rate limits** (HTTP 429) back any source off for 6 hours, and the panel says so in plain words. **GDELT** is fetched three candidates per refresh in rotation (Samuel: "do it sequentially"), every 2 hours, 6 s apart.
25. **First-launch speed:** the board appears as soon as the model has run; portraits download in the background (3 s apart, to be polite to Wikimedia).
26. **The packaged engine exits with the app** via an explicit parent PID (PyInstaller's launcher sits between the app and Python, so watching the direct parent wasn't enough). `engine.log` in the data folder records errors; `FORECAST_LOG_LEVEL=info` adds request lines; `kill -USR1 <engine pid>` dumps thread stacks.

27. **Profiles are fully automated and AI-free (Samuel, Nov 25).** `engine/forecast/autoprofile.py` builds every
    profile by rule: identity via Wikipedia search + Wikidata checks (a human in politics, party matching the market);
    summary = the article's opening sentences, quoted; role and record from Wikidata "position held" with dates;
    flags (ran nationally, won statewide in a swing state) from Wikidata; issue stances quoted verbatim from the
    "Political positions" article or section (or issue-titled sections of the main article), preferring sentences that
    state a position; compass scores from `content/rubric_rules.yaml` (keyword rules with negation handling, published).
    The AI-drafted profiles from the first build are archived in `docs/archive/ai-drafts/` and no longer shipped; a
    hand-checked profile marked `status: reviewed` overrides the automated one. Runs with the weekly bios step, and
    right away whenever a tracked candidate has no profile. Quality is honest-but-imperfect: quotes can be off-topic
    and rule scores can misread a sentence; every stance is tagged "Inferred"/"Voting record" and links to its source.

## Later items (not v1)

- Dark mode (tokens are ready for it).
- State-by-state Electoral College simulation, menu-bar readout, public track-record page, third-party model, DDHQ race calls (spec 13).
