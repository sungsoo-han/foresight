# Copy Pass Report — Gemini 4 Neon

Editorial pass across all user-facing copy in ForeSight to make the language plain, warm, US-English consistent, future-proof, and clear to non-experts, with no em dashes or unexplained jargon.

## Files changed (32)

### UI (`ui/src/`)
- `ui/src/App.tsx` — toolbar status labels, error/engine-down banners, and recovery message
- `ui/src/format.ts` — replaced em-dash missing-value placeholders with `n/a`
- `ui/src/screens/Forecast.tsx` — tooltips, board footnote, "Current weights" panel, first-launch screen, report button tooltip, missing-value placeholder
- `ui/src/screens/Candidates.tsx` — index headline/empty states/footnote, profile range caption, stats labels, "News coverage (GDELT)", profile footer, missing-value placeholders
- `ui/src/screens/Issues.tsx` — empty filter note and page footnote
- `ui/src/screens/Compass.tsx` — headline, axis/reference intro (removed "Today's"), empty state, Voteview score explanation, scoring-guide footnote, missing-value placeholder
- `ui/src/screens/Settings.tsx` — API key help text, source toggle note, About copy (removed dev jargon), reliability tally, source-card labels
- `ui/src/components/LaunchScreen.tsx` — calmer, editorial launch status lines
- `ui/src/components/RefreshScreen.tsx` — refresh dialog headline/tail, per-source status notes, up-to-date footer
- `ui/src/components/ManualData.tsx` — metric labels, plain-English field help, empty state, save confirmation, replaced en-dash placeholder with `n/a`
- `ui/src/components/Notices.tsx` — notice kind labels, empty state, confirmation and error copy
- `ui/src/components/PartyBar.tsx` — clearer caption ("likely range", "betting markets")
- `ui/src/components/PullHistory.tsx` — renamed "Recent pulls" to "Update history", plain-English statuses and tooltips
- `ui/src/components/RangeBar.tsx` — tooltip ("middle estimate")
- `ui/src/components/Sidebar.tsx` — "Not refreshed yet" and retry button copy
- `ui/src/components/SourceDot.tsx` — tooltip ("Last updated") and replaced em-dash age with `never`
- `ui/src/components/Toolbar.tsx` — plain-English Refresh button tooltip ("hold Option while clicking to refresh all sources")
- `ui/src/styles/app.css` — removed em dash in CSS comment

### Engine (`engine/forecast/`)
- `engine/forecast/content/OVERVIEW.md` — removed finance metaphor ("trading desk prices an asset"), explained fundamentals and caps plainly, aligned with "Current weights"
- `engine/forecast/content/RUBRIC.md` (symlinked at `docs/RUBRIC.md`) — standardized US spelling (`center`, `legalization`, `Labor`, `program`, `defense`), replaced `null` with `blank`, added `Reported` to confidence tags table, removed build-spec and 2017/2025 references, explained Voteview/uncertainty rings plainly
- `engine/forecast/content/templates.yaml` — tightened and warmed all headline, win/lose, move, verdict, and weight-label templates while preserving every key, rule expression, and placeholder
- `engine/forecast/config/source_info.yaml` — plain-English descriptions for all 12 sources (removed "Gamma API", "read with pandas", "14-day half-life", and unexplained "long-shot bias" / "Real GDP")
- `engine/forecast/config/settings.yaml` — renamed sidebar source label `GDELT buzz` to `GDELT news`
- `engine/forecast/config/manual_inputs.yaml` — removed em dash in header comment
- `engine/forecast/report.py` — replaced em-dash placeholders with `n/a`/`0.0`, switched lose bullet from en dash `–` to minus `−`, tightened bottom-line and methodology prose
- `engine/forecast/profiles.py` — US spelling (`center`), explained social axis and Voteview score plainly, removed "this past week" phrasing
- `engine/forecast/explain/verdict.py` — removed em dashes in module docstring
- `engine/forecast/freshness.py` — clearer source status notes and betting-market notice copy
- `engine/forecast/model/run.py` — replaced "race math" with "forecast", tightened fallback move/headline/note copy
- `engine/forecast/seed.py` — removed hardcoded "Nov 25, 2026" date from seed `move_note`
- `engine/forecast/api/app.py` — polished user-visible HTTP error messages for settings and report export

### Tauri Shell (`app/src-tauri/src/`)
- `app/src-tauri/src/lib.rs` — clearer menu item ("Refresh All Sources") and capitalized, plain-English error messages for engine startup, link validation, and report reveal

---

## 10 Representative Before → After Examples

1. **Methodology intro (`engine/forecast/content/OVERVIEW.md`)**
   - *Before:* `Each step blends independent kinds of evidence, the way a trading desk prices an asset: **markets** (what people with money at stake think at that moment), **polls** (what voters say, corrected for each pollster's quality and lean), and **fundamentals** (approval, the economy, endorsements, standing: the slow forces that have decided past races).`
   - *After:* `Each step blends three kinds of evidence: **betting markets** (what traders with money on the line expect), **polls** (what voters say, adjusted for each pollster's quality and lean), and **fundamentals** (presidential approval, the economy, endorsements, and political standing: the slower forces that have shaped past elections).`

2. **Forecast board footnote (`ui/src/screens/Forecast.tsx`)**
   - *Before:* `Each chance is the middle 80% of 1,000 model runs; the dot is the central estimate. Kalshi and Polymarket are each market's price to win the presidency, shown for comparison and not blended in. Primary poll is the candidate's own party's average of polls listed on Wikipedia, weighted by pollster quality and age. The board shows the top 10, re-ranked on every refresh.`
   - *After:* `Each bar shows the middle 80% of 1,000 simulated elections, with a dot at the middle estimate. Kalshi and Polymarket prices are shown for comparison and do not feed the forecast. Primary poll is each candidate's average in their own party's polls on Wikipedia, giving more weight to newer and higher-rated pollsters. The board shows the top 10 and updates on every refresh.`

3. **Compass reference & Voteview readout (`ui/src/screens/Compass.tsx`)**
   - *Before:* `Today's candidates sit much nearer the middle.` / `blended with their congressional voting record (DW-NOMINATE {val})`
   - *After:* `Modern American candidates sit much closer to the center.` / `blended with their congressional voting record (Voteview score {val}, from −1 liberal to +1 conservative)`

4. **Settings About & API keys (`ui/src/screens/Settings.tsx`)**
   - *Before:* `Stored privately on this Mac (never in the app or the repo) and never shown again after saving.` / `The cycle-specific settings (market tickers, poll pages, calendar, dates) live in the engine's config files, so a new cycle is a config change, not a rebuild.`
   - *After:* `Saved privately on this Mac and hidden once stored.` / `Cycle settings such as market tickers, poll pages, and primary dates are stored separately so ForeSight can roll forward to future elections.`

5. **Side panel history (`ui/src/components/PullHistory.tsx`)**
   - *Before:* `Recent pulls` / `Nothing was due` / `Every refresh is logged here, so you can see how often each source delivers. Per-source reliability is in Methodology.`
   - *After:* `Update history` / `Everything was up to date` / `Every refresh is recorded here. You can check each source's track record in Methodology.`

6. **Source descriptions (`engine/forecast/config/source_info.yaml`)**
   - *Before:* `Wikipedia's poll tables, read with pandas; our own weighted average (pollster quality, sample size, recency, likely voters first, no flooding by one pollster).` / `Our average of the national approval polls on Wikipedia, 14-day half-life.`
   - *After:* `Reads Wikipedia's poll tables and builds our own weighted average, factoring in pollster quality, sample size, recency, and likely voters while keeping any single pollster from flooding the average.` / `Our weighted average of national approval polls on Wikipedia, where polls lose half their weight every 14 days.`

7. **Refresh button tooltip (`ui/src/components/Toolbar.tsx`)**
   - *Before:* `Refresh stale sources (⌥-click to force every source)`
   - *After:* `Refresh sources that are due (hold Option while clicking to refresh all sources)`

8. **Candidates header & empty driver copy (`ui/src/screens/Candidates.tsx`)**
   - *Before:* `Everyone the model is watching, by party and chance to win.` / `likely range of chances to be president` / `No strong drivers yet.`
   - *After:* `Every contender we track, grouped by party and chance to win.` / `likely chance to win the presidency` / `No standout strengths in the data yet.`

9. **Dynamic verdict templates (`engine/forecast/content/templates.yaml`)**
   - *Before:* `News coverage of them is up {x}× on last week.` / `Getting more news coverage than anyone else in the field this week.`
   - *After:* `News coverage is up {x}× compared with the week before.` / `Drawing more news coverage than anyone else in the field recently.`

10. **Seed notice & Tauri menu (`engine/forecast/seed.py`, `app/src-tauri/src/lib.rs`)**
    - *Before:* `Seed snapshot from Nov 25, 2026. Press Refresh for live numbers.` / `Refresh Everything` / `engine state channel closed`
    - *After:* `Starting snapshot. Press Refresh to load live numbers.` / `Refresh All Sources` / `Lost contact with the forecast engine.`

---

## Deliberately Left Alone (and Why)

- **`engine/forecast/content/rubric_rules.yaml`** — Contains one em dash in its line-1 comment (`applied by rules — no AI`). Left untouched per rule 5 (do not touch extraction/scoring rules; not user-visible).
- **`engine/forecast/clean/validate.py`** — Rejection reason strings (`"bid above ask"`, `"don't add up"`, `"outside 0–100"`, etc.) are directly asserted on by `engine/tests/test_validation.py`. Left untouched.
- **`ui/index.html`** — Only contains `<title>ForeSight</title>` and boot CSS; already clean.
- **`ui/src/components/QuadrantChart.tsx`** — Quadrant labels (`Authoritarian Left/Right`, `Libertarian Left/Right`), axis labels, and historical reference names follow Samuel's reference layout (`docs/DECISIONS.md` #7). Left untouched.
- **`engine/forecast/profiles.py` (`ISSUES` labels)** — The 12 issue titles (`Taxes & spending`, `Health care`, `AI & tech`, etc.) match the spec and are already clear and concise.
- **Headline + faded grey tail markup** — Every `<h1/h2 className="headline ...">... <span className="tail">...</span></h1/h2>` structure and `report.py`'s `_tail()` newline markup were preserved verbatim.
- **Status proposal template in `engine/forecast/freshness.py`** — Kept `Possible status change: {name} → {proposed_status} ({evidence})` because `test_api_phase2.py` inspects it and it is already concise.
- **Runtime Wikipedia/Wikidata extracted text (`engine/forecast/autoprofile.py`)** — Data, not copy; left untouched per rule 5.

---

## Extraction-Quality Issues Observed (Not Fixed)

Inspecting the 34 stored automated profiles in `~/Library/Application Support/ForeSight/forecast.db` surfaced several recurring extraction problems in `autoprofile.py`:

1. **Hard 320-character mid-word truncation.** `_first_sentences()` slices `out[:max_len]` and the fallback branch slices `x[:320]`, chopping quotes mid-word with no ellipsis across many candidates — for example:
   - `aoc` (`guns`): `"...NARAL Pro-Choice America, and Moms D"`
   - `haley` (`health`): `"...nominated Haley to the post of U.S. ambassado"`
   - `harris` (`crime`): `"...mandatory minimum sentences for nonviolen"`
   - `desantis` (`climate`): `"...signed an executive order that incl"`
   - `khanna` (`trade`): `"...expanding domestic production, targeted tar"`
2. **Biography/early-life leakage into issue stances.** `positions_source()` skips headings matching `early life|education and`, which misses Wikipedia's common `"Early life and education"` heading (where `"education"` comes second). As a result, `aoc`'s `education` stance quotes her birth date and parents' birthplace in the Bronx and Puerto Rico instead of education policy.
3. **Off-topic fallback keyword matches.**
   - `aoc` (`guns`) quotes a paragraph listing 2018 endorsements for Joe Crowley because it ends with `"Moms Demand Action"`.
   - `harris` (`education`) quotes a 2010 California attorney general endorsement by the California Federation of Teachers rather than an education policy position.
   - `haley` (`health`) quotes her 2016 Trump endorsement and UN ambassador nomination because the quote mentions `"Obamacare"` in passing.
   - `moore` (`tech`) pulls in a multi-bill summary sentence that trails off into the Access to Banking Act.
4. **Orphan pronouns from mid-paragraph selection.** When `prefer_stance=True` skips opening context sentences, quotes can start with an unanchored pronoun (e.g., `harris` `climate`: `"She also advocated strong enforcement of environmental protection laws."`).
5. **Chronological bias toward outdated positions.** Picking the first matching sentence in Wikipedia sections can surface decades-old statements ahead of current stances (e.g., `donald_j_trump` `health` quotes his 2000 book supporting single-payer health care).
6. **Minor metadata artifacts.** `harris` `intro` retains Wikipedia's extra leading space inside pronunciation parentheses (`"( KAH-mə-lə DAY-vee; ...)"`), and `moore` `record` includes a generic Wikidata P39 entry (`"Chief executive officer (2017–2021)"`) without the organization name.
