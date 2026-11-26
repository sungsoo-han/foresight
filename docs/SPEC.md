# Build Spec: "Forecast 2028" – a presidential forecast app for Mac

Version 1.0 · written Nov 26, 2026 · owner: Samuel

---

## 0. Read this first (instructions for the building agent)

You are building a desktop app, from scratch, that forecasts who will win the 2028 US presidential election. Think of it as "a quant desk for the presidency": it blends betting markets, polls and fundamentals into one probability per candidate, shows a likely range rather than one fake-precise number, and explains in plain English why each number moved.

Everything you need is in this document. Where this document and your own instincts differ, follow this document. Where this document says **VERIFY**, check the fact live before you depend on it, and if it turns out wrong, pick the closest working alternative and write down what you changed in `docs/DECISIONS.md`.

**Non-negotiable rules**

1. **Mac app first, website later.** Build the Mac app with **Tauri 2** wrapping a web UI. Keep the UI and the engine separable so the same UI can later be served as a website.
2. **Python does all data work.** Scraping, cleaning, storage and model math are Python 3.12. The UI never scrapes anything itself.
3. **No AI API costs, ever.** Do not call OpenAI, Anthropic, Gemini or any paid AI service, at build time or run time. All written summaries come from rules and hand-written sentence templates.
4. **Free data only.** Only free APIs and public pages. If a source needs a paid key, it is optional and switched off by default.
5. **Track the top 10 candidates**, re-ranked on every refresh by their blended chance to win the presidency. A rising name joins automatically; a falling one drops off the board (but its data keeps being stored).
6. **Betting markets never get more than 20% weight**, at any stage, in either half of the model.
7. **Show ranges.** Every headline chance is shown as the middle 80% of 1,000 model runs (for example "12 to 22%"), plus a "someone else" share so the top 10 never add to 100%.
8. **Never crash on a bad source.** If a source fails or its layout changes, keep its last good value, mark it amber or red, and carry on.
9. **Save raw data from day one.** Every refresh stores timestamped snapshots of every raw number. History cannot be collected later.
10. **Be polite to websites.** Cache, rate-limit (at least 3 seconds between requests to the same host), send an honest generic User-Agent (`Forecast2028/1.0 (personal research app)`), and respect each site's terms. Do not scrape RealClearPolling by default.

**How to work**

- Build in the phases in section 12, in order. Finish each phase's acceptance checks before starting the next.
- After each phase, write a short plain-English note in `docs/PROGRESS.md`: what works, what doesn't, what you changed from this spec and why.
- Write tests as you go (section 11). Save real downloaded pages and JSON as test fixtures so parsers can be tested offline.

---

## 1. What the app does (product summary)

The app gives each 2028 contender one number: their chance of being sworn in on January 20, 2029. Because nobody is nominated yet, the math is two steps multiplied together:

> **Chance of becoming president = chance of winning the party's nomination × chance that party wins the White House with that person as nominee.**

Four screens, in a left sidebar like Apple Notes or Mail:

1. **Forecast** – the leaderboard of the top 10, with likely ranges, market prices, poll averages, change since a reference date, "What moved", and today's weights.
2. **Candidates** – one profile page per candidate: verdict, short bio, why they could win, why they could lose, core beliefs, issue stances.
3. **Issues** – pick one of 12 issues and see every candidate's stance side by side.
4. **Compass** – a four-quadrant chart: economic left to right across, libertarian (bottom) to authoritarian (top) up and down. Click a dot to open the profile.

A **Refresh** button sits in the toolbar (also ⌘R), with "Updated 2 min ago" beside it. The app also refreshes itself quietly every 15 minutes while open. A sidebar panel lists every data source with a green, amber or red freshness dot.

---

## 2. Architecture

### 2.1 The big picture

```
┌───────────────────────── Mac app (Tauri 2 window) ─────────────────────────┐
│  Web UI (React + TypeScript + Vite)                                         │
│     talks HTTP/JSON to ─────────────►  Python engine (FastAPI, localhost)   │
│                                         ├─ scrapers/ (one file per source)  │
│                                         ├─ model/ (blend, simulate, ranges) │
│                                         ├─ explain/ (templates)             │
│                                         └─ SQLite database (~/Library/...)  │
└─────────────────────────────────────────────────────────────────────────────┘
```

- **UI:** React 18 + TypeScript + Vite. Plain CSS with CSS variables (section 10). No UI framework that fights the custom look. Charts with hand-written SVG or a small library (visx or d3-scale + SVG). No Tailwind needed.
- **Shell:** Tauri 2. It opens the window, starts the Python engine as a **sidecar** process on launch, stops it on quit, and registers the ⌘R menu shortcut.
- **Engine:** Python 3.12, packaged with PyInstaller into a single binary for the sidecar. It runs a **FastAPI** server on `127.0.0.1` at a random free port; Tauri passes the port to the UI. Using HTTP (instead of Tauri-only calls) means the website version later is just "run the same FastAPI on a server and host the same UI".
- **Storage:** SQLite at `~/Library/Application Support/Forecast2028/forecast.db`. Raw HTTP responses cached on disk next to it in `cache/`.
- **Python libraries:** `requests`, `requests-cache`, `beautifulsoup4`, `lxml`, `pandas`, `numpy`, `scipy`, `fastapi`, `uvicorn`, `pydantic`, `pyyaml`, `fredapi` (optional; plain `requests` works too), `pytest`. Nothing else without a reason written in `docs/DECISIONS.md`.

### 2.2 API between UI and engine

| Method & path | Returns |
|---|---|
| `GET /api/forecast` | The latest forecast: top 10 with ranges, party odds, someone-else share, weights in use, what moved, data-source freshness. |
| `POST /api/refresh` | Starts a refresh; returns `{job_id}`. Only stale sources are re-fetched unless `?force=true`. |
| `GET /api/refresh/{job_id}` | Progress: per-source status (`pending/ok/stale/failed`), done flag. |
| `GET /api/candidates` | All tracked candidates (top 10 plus watch list) with basic facts. |
| `GET /api/candidates/{id}` | Full profile: bio, verdict, win/lose bullets, beliefs, stances, compass position, history series. |
| `GET /api/issues/{issue_id}` | Every candidate's stance on that issue. |
| `GET /api/compass` | Every candidate's x, y, uncertainty radius, quadrant, explanation. |
| `GET /api/history/{id}?days=30` | Daily series for trend lines. |
| `GET /api/sources` | Each source: last success time, status color, last error message. |

All responses are JSON validated by Pydantic models in `engine/api/schemas.py`. The UI's TypeScript types are generated from those (or hand-mirrored in `ui/src/types.ts`).

### 2.3 Folder layout

```
forecast-2028/
├── README.md                    how to run, build, test
├── docs/
│   ├── SPEC.md                  this document
│   ├── DECISIONS.md             every change from the spec, with reasons
│   ├── PROGRESS.md              phase notes
│   └── RUBRIC.md                the compass scoring rubric (shown in the app too)
├── app/                         Tauri 2 shell
│   ├── src-tauri/
│   │   ├── tauri.conf.json      window 1280×820, min 1024×700, title "Forecast 2028"
│   │   ├── src/main.rs          starts/stops sidecar, passes port, ⌘R menu
│   │   └── binaries/            engine sidecar binary goes here at build time
├── ui/                          React + TS + Vite
│   ├── src/
│   │   ├── main.tsx, App.tsx
│   │   ├── api.ts               fetch wrapper, reads port from Tauri or env
│   │   ├── types.ts
│   │   ├── styles/tokens.css    colors, fonts, spacing (section 10)
│   │   ├── components/          Sidebar, Toolbar, RangeBar, PartyBar, SourceDot,
│   │   │                        CandidateRow, WhatMoved, WeightBars, QuadrantChart …
│   │   └── screens/             Forecast.tsx, Candidates.tsx, Issues.tsx, Compass.tsx
├── engine/
│   ├── pyproject.toml
│   ├── forecast/
│   │   ├── config/
│   │   │   ├── settings.yaml        refresh intervals, staleness limits, sim counts
│   │   │   ├── weights.yaml         weight tables and dates (section 6)
│   │   │   ├── sources.yaml         URLs, slugs, tickers, on/off switches
│   │   │   ├── candidates.yaml      canonical IDs, names, aliases, party, IDs in each source
│   │   │   ├── endorsements.yaml    hand-kept endorsement list
│   │   │   ├── structural.yaml      sitting VP, prior runner-up, president-backed
│   │   │   ├── calendar.yaml        2028 primary calendar (editable)
│   │   │   ├── pollsters.csv        pollster ratings and house leans
│   │   │   └── manual_inputs.yaml   hand-entered numbers (favorability, party ID…)
│   │   ├── content/
│   │   │   ├── profiles/<id>.yaml   bio, beliefs, fights, path, weakness, sources
│   │   │   ├── stances/<id>.yaml    12 issues × stance, plan bullets, confidence, links, scores
│   │   │   └── templates.yaml       ~40 sentence templates + verdict rules
│   │   ├── scrapers/
│   │   │   ├── base.py              shared fetch: cache, rate limit, retries, User-Agent
│   │   │   ├── kalshi.py
│   │   │   ├── polymarket.py
│   │   │   ├── wiki_polls.py        primary, early-state, head-to-head, approval tables
│   │   │   ├── fred.py
│   │   │   ├── fec.py
│   │   │   ├── wiki_bios.py
│   │   │   ├── voteview.py
│   │   │   ├── gdelt.py
│   │   │   ├── status.py            running status (FEC filings + Wikipedia + CNN check)
│   │   │   └── ddhq.py              optional, off by default
│   │   ├── clean/                   validation and normalization per source
│   │   ├── db/                      schema.sql, migrations, read/write helpers
│   │   ├── model/
│   │   │   ├── signals.py           raw → standard scores
│   │   │   ├── weights.py           date-based weights, market cap enforcement
│   │   │   ├── nomination.py
│   │   │   ├── general.py           party race, electoral college gap
│   │   │   ├── combine.py           P(pres) = P(nom) × P(party | nominee)
│   │   │   ├── ranges.py            1,000-run range method
│   │   │   └── backtest.py          sanity check vs past races
│   │   ├── explain/                 what-moved, verdicts, win/lose bullets
│   │   ├── compass.py
│   │   ├── refresh.py               orchestrates a refresh
│   │   └── api/                     FastAPI app + schemas
│   └── tests/
│       ├── fixtures/                saved real responses per source
│       └── test_*.py
└── scripts/
    ├── dev.sh                   runs engine + UI + Tauri in dev mode
    └── build_mac.sh             PyInstaller → sidecar → tauri build → .dmg
```

---

## 3. Candidates: identity and the top 10

### 3.1 Canonical identity

Every person gets one canonical ID in `candidates.yaml`, a lowercase slug (`ossoff`, `vance`, `aoc`, `rubio`, `newsom`, `desantis`, `buttigieg`, `harris`, `shapiro`, `warnock`…). Each entry holds:

```yaml
- id: ossoff
  name: Jon Ossoff
  short: Ossoff
  party: D            # D or R (I for independents)
  role: U.S. Senator, Georgia
  aliases: ["Jon Ossoff", "Ossoff", "Jonathan Ossoff"]
  kalshi_names: ["Jon Ossoff"]       # how Kalshi labels the market
  polymarket_names: ["Jon Ossoff"]   # Polymarket groupItemTitle
  fec_candidate_id: null             # fill once they file (format like P80000000)
  bioguide_id: O000174               # for Voteview / Congress; null if not in Congress
  wikipedia_title: Jon_Ossoff
  status: potential   # potential | declared | withdrawn | declined | nominee
```

**Rule:** every name from every source must map to a canonical ID through `aliases` (case-insensitive, accents stripped, punctuation removed). An unmapped name is logged to the sources panel as a warning and stored in an `unmatched_names` table, never silently dropped and never auto-created.

### 3.2 Watch list and the top 10

- The **watch list** is everyone in `candidates.yaml` (start with about 25 names: the 10 below plus anyone priced at 1% or more in any Kalshi or Polymarket 2028 market). The engine collects data for the whole watch list.
- The **top 10** is the 10 watch-list candidates with the highest median chance of becoming president after each refresh. Ties break by market average.
- A candidate who appears in a market at ≥1% but is not in `candidates.yaml` triggers a "New name in markets: X" notice in the sources panel, so Samuel can add them.
- Candidates with status `withdrawn` or `declined` are removed from the race math (their nomination share goes to the others proportionally) but their history is kept.

### 3.3 Seed list (Nov 25, 2026 market snapshot, for the first build and the fixtures)

| Candidate | Party | Kalshi win % | Polymarket win % | Own-party primary poll avg % |
|---|---|---|---|---|
| Jon Ossoff | D | 18 | 16 | 15.0 |
| JD Vance | R | 12 | 13 | 34.0 |
| Alexandria Ocasio-Cortez | D | 12 | 11 | 14.0 |
| Marco Rubio | R | 9.5 | 8.2 | 35.4 |
| Gavin Newsom | D | 7.3 | 6.6 | 11.3 |
| Ron DeSantis | R | 5.1 | 4.1 | not in latest polls |
| Pete Buttigieg | D | 3.0 | 3.2 | 14.0 |
| Kamala Harris | D | 2.9 | 2.8 | 16.5 |
| Josh Shapiro | D | 2.8 | 3.3 | 3.5 |
| Raphael Warnock | D | 2.3 | 2.1 | not in latest polls |

Party odds Nov 5, 2026: Democrats 66% (Kalshi), 68% (Polymarket). These come from news write-ups, not live pulls; the live scrapers replace them on first refresh.

---

## 4. Data sources: where, how, how often

Each source has its own scraper file. Every scraper returns a list of plain records (Python dataclasses) and never writes to the database itself; `refresh.py` validates, then stores. Status legend for the last column: **Verified** = confirmed during spec writing; **VERIFY** = check live before relying on it.

### 4.1 Summary table

| # | Source | What we take | Method | Refresh if older than | Status |
|---|---|---|---|---|---|
| S1 | Kalshi | Presidency winner, party winner, both nomination markets | Free public REST API, no key for market data | 10 min | Endpoint verified; nomination tickers VERIFY |
| S2 | Polymarket (Gamma API) | Same four markets | Free REST API, no key | 10 min | API verified; slugs VERIFY |
| S3 | Wikipedia poll tables | National primary polls (D and R), early-state primary polls, head-to-head general polls | Wikipedia REST HTML + `pandas.read_html` | 6 h | Primary pages verified; general-election page VERIFY |
| S4 | Presidential approval | Net approval of the sitting president | Wikipedia approval-poll tables, averaged by us | 6 h | Gallup ended (verified), page title VERIFY |
| S5 | Manual inputs | In-party favorability, party favorability gap, party trusted on top issue, party ID with leaners | Hand-entered weekly from YouGov / Pew / Emerson releases | 7 days (amber), 21 days (red) | No free API exists |
| S6 | FRED | Real GDP growth, real disposable income per person | Free API, free key | 1 day | Verified (standard API) |
| S7 | FEC (openFEC) | Filing status, cash on hand, small-donor totals | Free API, free key | 1 day | Verified (standard API) |
| S8 | Endorsements | Who endorsed whom | Hand-kept YAML, seeded from Wikipedia endorsement lists | 7 days | Manual |
| S9 | Structural status | Sitting VP, prior runner-up, backed by sitting president | Hand-kept YAML | on change | Manual |
| S10 | Primary calendar | Which states vote first and when | Hand-kept YAML, checked against Wikipedia's 2028 primaries page | 7 days | Calendar not final |
| S11 | Running status | Declared / potential / withdrawn | FEC Form 2 filings + Wikipedia "2028 … presidential primaries" candidates section; CNN page as a cross-check only | 1 day | CNN URL VERIFY |
| S12 | Wikipedia bios | Summary, offices held, photo URL | Wikipedia REST summary API | 7 days | Verified (standard API) |
| S13 | Voteview | DW-NOMINATE scores for members of Congress | Free CSV download | 30 days | Verified (standard download) |
| S14 | GDELT | News volume ("buzz", display only) | Free DOC 2.0 API | 1 day | Standard API |
| S15 | Pollster ratings | Quality grade and house lean per pollster | Hand-kept CSV seeded from 538's archived ratings | 90 days | 538 closed in 2025; archive only |
| S16 | Decision Desk HQ | Polling averages, race calls | Their polling API needs an account; **off by default** | 6 h (if on) | Paid/keyed, optional |
| S17 | RealClearPolling | Poll averages | **Off by default** (brittle, terms). Only a manual "compare" link in the UI | — | Not scraped |

### 4.2 Source details

#### S1. Kalshi

- **Base URL:** `https://api.elections.kalshi.com/trade-api/v2` (serves all Kalshi markets, not only elections). Market data needs no key.
- **Calls:**
  - `GET /events/{event_ticker}?with_nested_markets=true` – returns the event and all its markets (one market per candidate).
  - `GET /markets?event_ticker={ticker}&limit=200` – alternative, with `cursor` paging.
  - Discovery when a ticker is unknown: `GET /events?series_ticker={series}&status=open` or `GET /events?status=open&limit=200` and filter titles containing "2028".
- **Tickers:** presidency winner `KXPRESPERSON-28` (verified from Kalshi's site), party winner `KXPRESPARTY-2028` (seen on Kalshi's site; VERIFY), Democratic and Republican nomination events (VERIFY; discover them by title, e.g. "Democratic nominee for President 2028", and save the tickers in `sources.yaml`).
- **Fields to read per market:** `ticker`, `yes_sub_title` or `subtitle` (candidate name), `yes_bid`, `yes_ask`, `last_price`, `volume`, `volume_24h`, `open_interest`, `status`. Prices are in cents (1–99). Kalshi has been adding dollar-string versions (`yes_bid_dollars` etc.); read whichever exists and convert to a 0–1 float.
- **Price used:** midpoint of bid and ask. If the spread is wider than 10 cents, or there's no bid or ask, use `last_price` and mark the record `wide_spread=true`.
- **Rate limit:** at most 1 request per second; four events per refresh is plenty.

#### S2. Polymarket (Gamma API)

- **Base URL:** `https://gamma-api.polymarket.com`. No key.
- **Calls:** `GET /events?slug={slug}` returns the event with a `markets` array. Discovery: `GET /public-search?q=2028%20presidential` (VERIFY this endpoint name in the docs at docs.polymarket.com; fall back to `GET /events?closed=false&limit=500` and filter titles).
- **Slugs (VERIFY, then save in `sources.yaml`):** likely `presidential-election-winner-2028`, `democratic-presidential-nominee-2028`, `republican-presidential-nominee-2028`, and a party-winner event.
- **Fields per market:** `groupItemTitle` (candidate name), `outcomePrices` (a JSON-encoded string like `"[\"0.16\",\"0.84\"]"`, first = Yes), `bestBid`, `bestAsk`, `volumeNum` or `volume`, `liquidityNum`, `active`, `closed`.
- **Price used:** midpoint of `bestBid` and `bestAsk`; else first value of `outcomePrices`. Same wide-spread rule as Kalshi (10 cents).
- Note: Polymarket has an international site and a US-regulated exchange. Use the public Gamma API's global prices unless it becomes unavailable; record which venue in `sources.yaml`.

#### S3. Wikipedia poll tables

- **Pages (verified to exist):**
  - `Nationwide_opinion_polling_for_the_2028_Democratic_Party_presidential_primaries`
  - `Nationwide_opinion_polling_for_the_2028_Republican_Party_presidential_primaries`
  - `Statewide_opinion_polling_for_the_2028_Republican_Party_presidential_primaries`
  - `Statewide_opinion_polling_for_the_2028_Democratic_Party_presidential_primaries` (VERIFY title)
  - Head-to-head general election: likely `Nationwide_opinion_polling_for_the_2028_United_States_presidential_election` (VERIFY; it may be a section of `2028_United_States_presidential_election` instead).
- **Fetch:** `GET https://en.wikipedia.org/api/rest_v1/page/html/{title}` with the generic User-Agent. Also record the page's revision ID (`ETag` header or `GET https://en.wikipedia.org/w/api.php?action=query&prop=revisions&titles={title}&format=json`) and skip parsing if unchanged.
- **Parse:** `pandas.read_html(html, flavor="lxml")`, then pick tables whose header contains a pollster column ("Poll source" / "Pollster") and a date column ("Date(s) administered" / "Dates"). Use BeautifulSoup to read the section heading above each table (that tells you national vs which state, and which matchup). Columns usually: pollster, dates, sample size (e.g. "1,024 (LV)"), margin of error, then one column per candidate, then "Other"/"Undecided".
- **Clean each poll row into:** `pollster`, `start_date`, `end_date`, `sample_size`, `population` (LV/RV/A, parsed from the sample cell), `candidate_id`, `share` (float 0–100), `geography` (US or state code), `race` (D-primary, R-primary, general), `matchup` (for head-to-heads, e.g. `ossoff-vs-vance`), `source_url`, `wiki_revision`.
- **Handle:** footnote marks like `[a]`, dashes "–" meaning not asked (store as missing, not 0), "<1" (store 0.5), ranges in dates ("Nov 3–6, 2026"; "Oct 30 – Nov 2, 2026"), rowspans (pandas repeats them; dedupe), and polls with several versions (e.g. with/without a candidate: keep the version with the most tracked candidates, flag the others).

#### S4. Presidential approval

- **Verified:** Gallup ended its presidential approval rating in February 2026 after 88 years, so it is **not** a source.
- **Use:** our own average of approval polls from Wikipedia's approval-poll tables for the second Trump presidency (page title VERIFY; search Wikipedia for "Opinion polling on the second Trump presidency" or "Approval rating of Donald Trump"). Same parsing approach as S3. Net approval = approve − disapprove.
- **Average:** same poll-weighting as section 5.4, half-life 14 days.
- **Backups:** individual pollsters' releases (YouGov/Economist weekly, Reuters/Ipsos, Quinnipiac) entered manually in `manual_inputs.yaml` if the Wikipedia table goes stale.

#### S5. Manual inputs (favorability and party mood pieces)

No free, stable API exists for these, so the app has a small **"Enter numbers" form** (hidden behind a "Manual data" button on the sources panel) that writes to `manual_inputs.yaml` and the database, with date and source link required for every entry.

| Input | What to enter | Where to find it | Expected cadence |
|---|---|---|---|
| In-party favorability | For each candidate: % favorable and % unfavorable **among their own party's voters**, plus % "haven't heard enough" (name recognition) | YouGov/Economist crosstabs, Emerson, Pew | Weekly to monthly |
| Party favorability gap | Dem party net favorability − Rep party net favorability, all adults or registered voters | Pew, YouGov, NBC, Quinnipiac | Monthly |
| Party trusted on top issue | % trusting Dems − % trusting Reps on the issue voters rank #1 | YouGov, Gallup issue polling if still published (VERIFY), AP-NORC | Monthly |
| Party ID with leaners | Dem + lean Dem − Rep + lean Rep | Pew NPORS (annual), Gallup party ID (VERIFY whether Gallup still publishes it after its 2026 changes) | Quarterly |
| Generic congressional ballot | D − R margin | Wikipedia generic ballot table if it exists for the 2028 House cycle (VERIFY); otherwise manual | Monthly |

Staleness: amber at 7 days, red at 21 days. A red input still counts, but its uncertainty in the range method doubles.

#### S6. FRED (economy)

- **API:** `GET https://api.stlouisfed.org/fred/series/observations?series_id={id}&api_key={key}&file_type=json`. Free key from fred.stlouisfed.org; stored in macOS Keychain via Tauri, or `~/.forecast2028/keys.env`, never in the repo.
- **Series:** `A191RL1Q225SBEA` (real GDP, % change, quarterly annualized), `A229RX0` (real disposable personal income per capita, monthly; compute annualized growth over the last 6 months).
- Store each observation with its `realtime_start` so revisions are tracked.

#### S7. FEC (openFEC)

- **API base:** `https://api.open.fec.gov/v1`, free key from api.data.gov (the `DEMO_KEY` works for testing but is heavily rate-limited).
- **Calls:** `GET /candidates/search/?election_year=2028&office=P&api_key=…` (who has filed), `GET /candidate/{candidate_id}/totals/?cycle=2028` (receipts, cash on hand), `GET /schedules/schedule_a/by_size/by_candidate/?candidate_id={id}&cycle=2028` (money by donation size; "small" = the $200-and-under bucket).
- **Before a candidate files**, these numbers don't exist: treat the signal as missing (score 0, neutral), not as zero money.
- Use the 2028 cycle once candidates file; leadership PACs are ignored.

#### S8. Endorsements (hand-kept)

`endorsements.yaml`, one row per endorsement: `endorser`, `endorser_type` (`president`, `governor`, `senator`, `house`, `union`, `other`), `candidate_id`, `date`, `source_url`. Seed and update from Wikipedia's endorsement lists for each 2028 primary. Points: **Trump 25 (Republicans only), governor 10, senator 5, House member 1, major national union 5, other 0.** The UI shows the list on each profile.

#### S9. Structural status (hand-kept)

`structural.yaml`: `sitting_vp: true/false` (10 pts), `prior_runner_up: true/false` (4 pts; previous runner-up for that party's nomination), `backed_by_sitting_president: true/false` (8 pts; overlaps the Trump endorsement deliberately, since a formal anointing matters more than a normal endorsement), `former_nominee: true/false` (4 pts).

#### S10. Primary calendar (hand-kept)

`calendar.yaml` lists each party's contests with `state`, `date`, `type` (caucus/primary), `delegates`. The **early states** are the first four contests on each party's calendar, whatever they turn out to be. Do not hard-code Iowa and New Hampshire. Weight each early state's poll average by `1 / position` (first = 1, second = 0.5, …), normalized.

#### S11. Running status

Daily: (a) FEC candidate search for new 2028 presidential filers with a tracked name; (b) Wikipedia `2028_Democratic_Party_presidential_primaries` and `2028_Republican_Party_presidential_primaries` (VERIFY titles; the Republican one may still be a draft) "Candidates" sections: declared / withdrawn / declined lists; (c) optional CNN 2028 candidate page (URL VERIFY) as a cross-check. **Status changes are never automatic**: the app shows "Possible status change: Newsom → declared (source)" and Samuel clicks Accept. Until accepted, the old status stays.

#### S12. Wikipedia bios

`GET https://en.wikipedia.org/api/rest_v1/page/summary/{title}` for `extract`, `thumbnail.source`, `content_urls`. The profile's ~200-word bio is written by hand in `content/profiles/<id>.yaml` (trimmed from this); the API only supplies the photo and a "last checked" date.

#### S13. Voteview

`https://voteview.com/static/data/out/members/HSall_members.csv` (VERIFY path still current). Read `bioguide_id`, `congress`, `nominate_dim1` (economic, −1 left to +1 right), `nominate_dim2`. Use the candidate's most recent Congress.

#### S14. GDELT (display only)

`GET https://api.gdeltproject.org/api/v2/doc/doc?query="{name}"&mode=timelinevol&timespan=30d&format=json`. Shown as a small "buzz" sparkline on the profile. **Never** feeds the forecast.

#### S15. Pollster ratings

FiveThirtyEight was shut down by ABC in March 2025; its last pollster ratings are still in its public GitHub data archive (`fivethirtyeight/data`, pollster-ratings folder; VERIFY). Seed `pollsters.csv` with `pollster`, `aliases`, `grade_weight` (0.4–1.0), `house_lean` (D+ or R+ points, from the archive's mean-reverted bias), `notes`. Unknown pollsters default to `grade_weight=0.5`, `house_lean=0`. Samuel can edit the CSV.

#### S16. Decision Desk HQ (optional)

DDHQ's polling averages and race results are sold through a keyed API (`polling-api-docs.decisiondeskhq.com`). Build the connector behind a switch in `sources.yaml` (`ddhq.enabled: false`). If Samuel gets a key, use DDHQ averages only as a comparison line, and in 2028 for primary results and race calls. Do not scrape DDHQ web pages.

#### S17. RealClearPolling

Not scraped (layout changes often and its terms forbid scraping). The UI shows a "Compare on RealClearPolling" link instead.

### 4.3 What happens on Refresh

1. Read `settings.yaml` staleness limits. Mark each source as due or not (Force refresh ignores this).
2. Fetch due sources in parallel (thread pool, 6 workers), but one at a time per host with ≥3 s between requests to the same host (Kalshi and Polymarket APIs: ≥1 s).
3. Each fetch: 15 s timeout, 3 retries with backoff (2 s, 6 s, 18 s) on network errors or 5xx; no retry on 4xx.
4. Validate records (section 5). Store good ones; quarantine bad ones in `rejected_records` with the reason.
5. Re-run the model (section 6–7) using the latest good value of every input.
6. Compute "what moved" vs the previous forecast and vs the reference date.
7. Save the forecast snapshot. Return.

Target: a normal refresh in under 10 seconds; the model step under 3 seconds.

---

## 5. Data standards and validation rules

### 5.1 General standards (apply everywhere)

- **Times:** store all timestamps in UTC, ISO 8601 (`2026-11-26T00:45:00Z`). Display in the Mac's local time zone.
- **Dates of polls:** store `start_date` and `end_date`; the poll's "date" for weighting is `end_date`.
- **Probabilities:** stored as floats from 0 to 1. Shown as percentages: whole numbers at 10% and above, one decimal below 10%, "<1%" below 1%.
- **Poll shares:** floats 0–100.
- **Every stored number carries:** `source_id`, `fetched_at`, `source_url`, and (where it exists) the source's own timestamp.
- **Never invent a number.** Missing is stored as NULL and treated as "no information" (neutral) in the model.
- **Names** always go through the alias map (section 3.1).

### 5.2 Database tables (SQLite)

| Table | Key columns |
|---|---|
| `fetch_log` | id, source_id, started_at, finished_at, status (`ok/failed/skipped`), http_status, error, bytes |
| `market_prices` | id, fetched_at, venue (`kalshi/polymarket`), market (`pres/party/nom_d/nom_r`), candidate_id or party, bid, ask, last, mid, used_price, volume, volume_24h, wide_spread |
| `polls` | id, pollster, start_date, end_date, sample_size, population, geography, race, matchup, candidate_id, share, source_url, wiki_revision, first_seen_at |
| `approval_polls` | id, pollster, end_date, sample_size, population, approve, disapprove |
| `manual_inputs` | id, input_type, candidate_id or party, value fields, as_of_date, source_url, entered_at |
| `econ` | series_id, obs_date, value, realtime_start, fetched_at |
| `fec_totals` | candidate_id, fetched_at, receipts, cash_on_hand, small_donor_receipts, coverage_end_date |
| `endorsements`, `structural`, `calendar` | mirrors of the YAML files, reloaded on change |
| `forecasts` | id, created_at, json (the full `/api/forecast` payload), model_version, weights_version |
| `candidate_daily` | date, candidate_id, p_pres_median, p_pres_lo, p_pres_hi, p_nom, p_party, market_avg (one row per day, the last forecast of the day) |
| `rejected_records` | id, source_id, fetched_at, raw (JSON), reason |
| `unmatched_names` | name, source_id, first_seen_at, count |

### 5.3 Validation rules by source

**Markets (Kalshi, Polymarket)**
- Each price must be between 0.001 and 0.999; otherwise reject.
- Bid ≤ ask; otherwise reject the market row.
- Spread > 0.10 → use last price, flag `wide_spread`.
- Sum of all "Yes" prices in one event should be 0.90–1.30 (books carry a little overround). Outside that → keep but flag the event amber ("prices don't add up").
- A price that jumps more than 15 points since the last fetch with 24-hour volume under $5,000 → keep the previous value, flag "suspicious move", store the new one in `rejected_records`.
- Market closed or `status` not open → skip.

**Polls (Wikipedia)**
- Must have pollster, end date, and at least two candidate shares; else reject.
- End date not in the future, not more than 3 days after `fetched_at`, start ≤ end.
- Each share 0–100; the sum of shares in one poll ≤ 105 (rounding); else reject.
- Sample size: missing allowed (use 600 as a default for weighting), but if present must be 100–50,000.
- Duplicate check: same pollster + same end date + same race + same geography = same poll; keep the newest wiki revision.
- Polls older than 120 days are kept but ignored by the average (half-life does most of this anyway).
- An unknown candidate column is logged to `unmatched_names`.

**Approval**: approve and disapprove each 20–80, sum ≤ 100.

**Manual inputs**: required `as_of_date` and `source_url`; favorable + unfavorable + haven't heard ≤ 102; party gaps between −40 and +40.

**FRED**: values within ±20 for growth rates; a newer `realtime_start` replaces older vintages.

**FEC**: non-negative money; cash ≤ receipts + previous cash (else flag).

**Layout-change guard (every scraper):** if a scraper that used to return N records now returns fewer than half as many, or zero, treat it as a failed fetch: keep last good values, flag amber, log the raw response to `cache/failed/` for debugging.

### 5.4 Building the poll averages

For each race (D primary national, R primary national, each early state, each head-to-head matchup, approval):

```
weight(poll) = grade_weight(pollster)
             × sqrt(min(sample_size, 3000) / 600)
             × 0.5 ** (days_since_end_date / half_life)
             × (1.0 if LV, 0.9 if RV, 0.8 if A)          # likely voters count more
             × (1 / number_of_polls_by_same_pollster_in_last_30_days)   # no flooding
share_adj(poll, candidate) = share − house_lean_toward(candidate's party)   # general & approval only
average(candidate) = Σ weight × share_adj / Σ weight   (over polls that asked about that candidate)
```

- Half-life: **14 days** until June 30, 2028, **7 days** from July 1, 2028.
- A candidate needs at least 2 polls in the last 60 days for an average; otherwise "not enough polls" (signal missing, neutral).
- Also store the **effective number of polls** (Σw)² / Σw² for the uncertainty in section 8.

### 5.5 Freshness colors

| Source group | Green | Amber | Red |
|---|---|---|---|
| Markets | < 30 min | < 6 h | older, or last fetch failed twice |
| Polls, approval | < 24 h since last successful parse | < 3 days | older |
| Economy, FEC | < 3 days | < 14 days | older |
| Manual inputs | < 7 days | < 21 days | older |
| Content (bios, stances) | < 14 days | < 45 days | older |

Hovering a dot shows: last success time, last error, number of records.

---

## 6. The model, step by step

### 6.1 Market prices → probabilities

1. Per venue and event, take each candidate's used price (midpoint rule above).
2. **Trim the long-shot bias:** cheap contracts are overpriced. Apply `p' = p ** 1.15` to every price, then rescale so the event sums to 1. (1.15 is a starting value; record it in `weights.yaml` as `longshot_exponent`.)
3. **Blend the two venues** by trading volume: `p = (p_k × v_k + p_p × v_p) / (v_k + v_p)`, using 7-day volume where available, else total volume; if one venue is missing, use the other.
4. A Kalshi–Polymarket gap > 5 points for a candidate is a **confidence flag only** (shown as a small warning icon), not a direction.

### 6.2 Part 1: each party's nomination

For each party separately, over that party's watch-list candidates who are not withdrawn:

**The seven signals**

| # | Signal | Raw value | Notes |
|---|---|---|---|
| N1 | National primary poll average | average share (section 5.4) | Then the name-recognition discount below |
| N2 | Nomination market | blended probability (6.1) | Converted with log-odds: `log(p / (1 − p))` before scoring |
| N3 | Endorsements | sum of points | `log(1 + points)` before scoring |
| N4 | In-party favorability | net favorability among own party (fav − unfav) | from manual inputs |
| N5 | Structural status | sum of points (section S9) | |
| N6 | Early states | calendar-weighted early-state poll average; once voting starts, actual vote share and delegates won | |
| N7 | Small donors and cash | `0.7 × log(1 + small-donor $) + 0.3 × log(1 + cash on hand)` | missing before filing |

**Turn each signal into a standard score** (how far above or below the field a candidate is): `z = (x − mean) / sd` over candidates who have a value. If sd is 0 or fewer than 3 candidates have a value, every z for that signal is 0. Clip z to [−3, +3]. A missing value gets z = 0.

**Name-recognition discount (N1 only):** early polls mostly measure fame. Let `r` = share of the candidate's own party who have an opinion of them (from manual inputs; default 0.6 if unknown). Then `z_N1 = z_N1 × (0.4 + 0.6 × r)`. Effect: a poll number from a candidate few people know counts for less, in either direction. The discount fades to nothing by the first contest: from Jan 1, 2028 use `z_N1` as is.

**Weights over time**

| Signal | Now → Dec 31, 2027 | Primaries, from Feb 1, 2028 |
|---|---|---|
| N1 National polls | 30% | 25% |
| N2 Nomination market | 20% | 20% |
| N3 Endorsements | 15% | 5% |
| N4 In-party favorability | 15% | 10% |
| N5 Structural status | 10% | 10% |
| N6 Early states / results | 5% | 25% |
| N7 Small donors and cash | 5% | 5% |
| **Total** | **100%** | **100%** |

Between Jan 1 and Feb 1, 2028, move linearly from the left column to the right. (If the first contest date in `calendar.yaml` is earlier or later than early February, anchor the right column to that date instead.) Once delegates are being won, N6 uses: `0.5 × share of delegates allocated so far + 0.5 × average vote share in contests held`, and a candidate who has clinched a delegate majority (or is the presumptive nominee accepted by Samuel) gets P(nomination) = 1.

If a signal is missing for everyone, its weight is spread over the other signals proportionally. **Then re-apply the market cap:** if the market weight would exceed 20%, set it to 20% and spread the excess over the non-market signals.

**Combine and turn into shares**

```
score_i = Σ_j  w_j × z_ij
share_i = exp(k × score_i) / ( Σ_m exp(k × score_m) + exp(k × s_other) )
someone_else = exp(k × s_other) / ( same denominator )
```

- `k = 1.6` (starting value in `weights.yaml`). Sanity rule: with today's data, the model's leader should land within ±10 points of the market leader's price. If not, adjust `k` once and note it in DECISIONS.md.
- `s_other` sets the "someone else / doesn't run / not yet in the race" share. Choose it so that `someone_else` equals `max(0.10, 1 − Σ market prices of tracked candidates in that party's nomination market)` before Jan 1, 2028, shrinking linearly to 0.02 by the first contest. (Solve for `s_other` numerically.)

Output: `P(nom_i)` for each candidate, plus each party's `someone_else`.

### 6.3 Part 2: which party wins the White House

Work in **Democratic national two-party margin** (D − R, in points). Each signal produces an implied margin `m_j`; blend them; then simulate.

| # | Signal | How to get an implied margin |
|---|---|---|
| G1 | Fundamentals | A "Time for Change"-style formula for the in-party's two-party vote share: `share = 47.3 + 0.107 × net_approval + 0.54 × gdp_growth_annualized − 4.3 × (in_party_has_held_2+_terms)`; margin = `2 × (share − 50)`, signed toward Democrats. These coefficients are **starting values**; during the build, re-fit them on 1948–2024 data (from public sources such as the FRED GDP series and historical approval data) and keep whichever is more stable. Use the latest quarter's GDP growth and the current net approval until 2028 data arrives. |
| G2 | National party mood | Each piece converted to points and averaged: `0.4 × generic_ballot_margin + 0.2 × party_fav_gap + 0.2 × top_issue_trust_gap + 0.2 × party_id_gap`; then multiply by 0.8 (these gaps run bigger than vote margins). If a piece is missing, reweight the rest. |
| G3 | Party-winner market | Blended D probability `p` (6.1). Implied margin = the margin `m` such that the simulation in 6.5 gives D a win chance of `p` (solve by bisection). |
| G4 | 50/50 starting point | margin 0 |
| G5 | Head-to-head general polls | Average D margin across head-to-head matchups between the likely nominees, each matchup weighted by `P(nom_D) × P(nom_R)` of its pair (house-lean adjusted). |

**Weights over time**

| Signal | Now → Jun 30, 2028 | Jul 1, 2028 | Oct 25, 2028 → Election Day (Nov 7, 2028) |
|---|---|---|---|
| G1 Fundamentals | 30% | 15% | 5% |
| G2 National party mood | 30% | 15% | 0% |
| G3 Party-winner market | 20% | 20% | 20% |
| G4 50/50 starting point | 20% | 10% | 0% |
| G5 Head-to-heads | 0% | 40% | 75% |
| **Total** | 100% | 100% | 100% |

Between July 1 and October 25, 2028, interpolate linearly day by day. The 2026 House vote is **not** used (the president's party often loses midterms and then wins the next presidential race, as in 1994→1996 and 2010→2012). Missing-signal rule and 20% market cap as in 6.2.

**Blended margin:** `M = Σ w_j × m_j`.

### 6.4 Candidate electability adjustment

A specific nominee can do better or worse than their party's baseline:

```
e_i = (candidate's head-to-head margin vs the likely opponent) − (party's average head-to-head margin)
e_i_used = clip( (1 − shrink) × e_i, −3, +3 )
```

- `shrink` = 0.9 now, 0.75 on Jan 1, 2028, 0.5 on Jul 1, 2028, 0.25 on Oct 1, 2028 (linear between). "Likely opponent" = the other party's candidates weighted by P(nomination).
- If a candidate has no head-to-head polls, `e_i = 0`.
- Candidate's margin if nominated: `M_i = M + e_i_used` (Dems) or `M − e_i_used` (Reps).

### 6.5 Simulation and the Electoral College

For each candidate's "if nominated" margin `M_i`, the chance their party wins is the share of 20,000 simulated elections where:

```
national_margin = M_i + Normal(0, σ_national(t))
ec_gap         = Normal(mean = 1.0, sd = 2.0)      # points the Electoral College tilts toward Republicans
D wins the presidency if  national_margin − ec_gap > 0   (for D candidates)
R wins the presidency if  national_margin − ec_gap < 0   (for R candidates)
```

- `σ_national(t)` = how uncertain the national margin is. Start: **8.0 points** now, falling linearly with days to the election to **3.0 points** on Election Day. Put both numbers in `weights.yaml`.
- The EC gap was about 3 to 4 points toward Republicans in 2016 and 2020 and under 1 point in 2024, hence mean 1, sd 2.
- **Third party:** reserve a flat 1% chance that neither major party wins (display only as "Third party ~1%"); scale the two parties' chances by 0.99.
- After nominees are set (August 2028), keep this national-plus-gap method for v1. A state-by-state model is a later upgrade (section 13).

`P(party wins | i)` = that share of simulations.

### 6.6 Combine

```
P(pres_i) = P(nom_i) × P(party wins | i nominee)
```

- `someone_else_total` = Σ over both parties of `someone_else_party × P(party wins | generic nominee)`, using margin `M` without an electability adjustment, plus everyone on the watch list outside the top 10.
- **Party odds** shown in the header = Σ over that party's candidates (including its someone-else share) of `P(pres)`. They must equal the party race result (to rounding); test this.
- The presidency **winner market** (Kalshi/Polymarket) is shown **next to** the model as a comparison, never blended in (it would push market weight past 20%). If the model median and the market differ by more than 8 points for a candidate, show a small "Model and markets disagree" note on that row.

### 6.7 Weight configuration format

`weights.yaml` holds every number above so nothing is hard-coded:

```yaml
version: 2026-11-26
market_cap: 0.20
longshot_exponent: 1.15
softmax_k: 1.6
nomination:
  anchors:
    - date: 2026-11-01
      weights: {polls: 0.30, market: 0.20, endorsements: 0.15, favorability: 0.15, structural: 0.10, early_states: 0.05, money: 0.05}
    - date: 2027-12-31
      weights: {polls: 0.30, market: 0.20, endorsements: 0.15, favorability: 0.15, structural: 0.10, early_states: 0.05, money: 0.05}
    - date: 2028-02-01
      weights: {polls: 0.25, market: 0.20, endorsements: 0.05, favorability: 0.10, structural: 0.10, early_states: 0.25, money: 0.05}
general:
  anchors:
    - date: 2026-11-01
      weights: {fundamentals: 0.30, mood: 0.30, market: 0.20, base: 0.20, h2h: 0.00}
    - date: 2028-06-30
      weights: {fundamentals: 0.30, mood: 0.30, market: 0.20, base: 0.20, h2h: 0.00}
    - date: 2028-07-01
      weights: {fundamentals: 0.15, mood: 0.15, market: 0.20, base: 0.10, h2h: 0.40}
    - date: 2028-10-25
      weights: {fundamentals: 0.05, mood: 0.00, market: 0.20, base: 0.00, h2h: 0.75}
electability: {cap: 3.0, shrink_anchors: {2026-11-01: 0.9, 2028-01-01: 0.75, 2028-07-01: 0.5, 2028-10-01: 0.25}}
simulation: {n_central: 20000, n_range_runs: 1000, n_inner: 2000, sigma_now: 8.0, sigma_election_day: 3.0, ec_gap_mean: 1.0, ec_gap_sd: 2.0, third_party: 0.01}
poll_half_life_days: {before_2028-07-01: 14, after: 7}
```

`weights.py` interpolates linearly between anchors by date, checks every row sums to 1.000 (±0.001), and enforces `market ≤ market_cap`. A unit test fails the build if either rule breaks.

---

## 7. Explaining the numbers (no AI)

### 7.1 What moved

On every forecast, compare with (a) the previous forecast and (b) a **reference date** (default: 30 days ago; the column header reads "Since Nov 5" style). For each top-10 candidate, split the change in their median chance into contributions:

```
contribution_j ≈ (change in w_j × z_ij) pushed through the same math, one signal at a time
```

Practical method: recompute the forecast swapping in one signal's new value at a time (old everything else), and take each swap's change. Normalize so the parts add up to the total change.

Show up to 5 movers whose change is ≥ 0.5 points, biggest first, each with one sentence built from the biggest contribution, e.g.:

> **Rubio +1.3 pts.** Polymarket nomination price up 4¢ after a new early-state poll.

If nothing moved ≥ 0.5 points: "No big moves since the last refresh."

### 7.2 Verdicts and "why they could win / lose"

- Rank each candidate's signals by contribution to their score (positive and negative).
- **Why they could win:** the 3 largest positive drivers, each filled into a template.
- **Why they could lose:** the 3 largest negative drivers.
- **Verdict:** pick the first matching rule from an ordered list in `templates.yaml`.

Templates (store about 40 in `templates.yaml`; examples):

```yaml
win:
  market_lead:   "Leads the {party} nomination market at {value}%"
  poll_lead:     "Leads the {party} primary poll average at {value}%"
  endorsements:  "Has {count} major endorsements, including {top_endorser}"
  structural_vp: "Sitting vice president, a position that almost always wins the nomination when it runs"
  swing_state:   "Has won statewide in {state}, a swing state"
  h2h_strong:    "Runs {value} points ahead of the party in head-to-head polls"
  donors:        "Has the most small-dollar donations in the {party} field"
lose:
  name_recog:    "Low name recognition: {value}% of {party} voters have no opinion of them"
  market_drop:   "Fell {change} points in markets since {date}, the largest drop in the field"
  poll_trail:    "Trails {rival} in the {party} poll average, {value}% to {rival_value}%"
  fav_ceiling:   "{value}% of {party} voters view them unfavorably, a hard ceiling"
  h2h_weak:      "Runs {value} points behind the party in head-to-head polls"
  no_national:   "Has never run a national campaign"
verdict_rules:   # first match wins
  - when: "rank == 1 and name_recognition < 0.5"
    text: "The market favorite, but still unknown to most voters."
  - when: "structural.sitting_vp"
    text: "The sitting vice president and the natural heir, but not a lock."
  - when: "poll_rank_in_party == 1 and market_rank_in_party > 3"
    text: "Leads the polls on name recognition, but markets doubt it lasts."
  - when: "true"
    text: "A contender in a wide-open field."
```

Hand-written facts (e.g., "Has never run a national campaign") come from flags in `profiles/<id>.yaml`. Every bullet carries the ID of the input it came from, so the UI can link to the data. A template whose fields are missing is skipped, never filled with blanks.

---

## 8. Probability ranges: the 1,000-run method

The **central number** uses the base weights and 20,000 simulations. The **range** comes from running the whole model 1,000 times with plausible variations:

For each run `r = 1 … 1000` (fixed random seed per refresh so ranges don't jitter between identical refreshes):

1. **Wiggle the weights:** draw each weight table from a Dirichlet distribution centered on the base weights with concentration 60 (i.e. `Dirichlet(60 × base_weights)`), then re-apply the 20% market cap.
2. **Wiggle the inputs**, each within its normal error:
   - Poll averages: add `Normal(0, sqrt(p(100 − p) / n_eff_sample + 2²))` points, where `n_eff_sample` = the effective sample of the average and 2 is a house-effect floor.
   - Market prices: add `Normal(0, half the spread + 0.02)` in probability, clip to [0.001, 0.999].
   - Fundamentals margin: add `Normal(0, 3.0)` points; mood margin: `Normal(0, 3.0)`; double the sd for any red (stale) input.
   - Endorsement and structural points: no noise. Favorability: `Normal(0, 4)` points.
   - Softmax `k`: multiply by `LogNormal(0, 0.15)`.
3. Re-run 6.2–6.6 with 2,000 inner simulations (vectorize with numpy; all 1,000 runs together should take under 3 seconds on an M-series Mac).

From the 1,000 results for each candidate take the **10th and 90th percentiles**: that's the "likely range" (middle 80%). The bar in the UI shows the range; a dot marks the central number. Ranges naturally narrow as σ shrinks and the 50/50 base fades.

Also compute ranges for party odds and for "someone else".

---

## 9. Content: profiles, issues, compass

### 9.1 Profiles (`content/profiles/<id>.yaml`)

```yaml
id: ossoff
intro: "Senator from Georgia since 2021, elected at 33 after a career producing investigative documentaries."
current_role: "U.S. Senator, Georgia"
record: "Built his brand on anti-corruption: banning stock trading by members of Congress and oversight investigations."
beliefs: ["Corruption in Washington is the root problem", "Lower costs for working families", "Bring manufacturing jobs to the South", "Protect voting rights"]
signature_fights: ["Congressional stock-trading ban"]
path_to_win: "..."
biggest_weakness: "..."
flags: {never_national_campaign: true, won_swing_state: GA}
sources: [{label: "Senate bio", url: "..."}]
last_reviewed: 2026-11-26
```

About 200 words total. **Every factual claim needs a source link.** The agent writes first drafts from public sources (Wikipedia, official sites) and marks each profile `status: draft` until Samuel reviews it; the UI shows a small "Draft" tag on unreviewed profiles.

### 9.2 Issues (fixed list of 12)

> **Superseded by Quant v2 (Nov 26, 2026).** The issue list now lives in `engine/forecast/content/issues.yaml` (14
> issues; `foreign` became `war`, `education` folded into `social`, and `israel` and `labor` are new). Each stance
> carries up to three pieces of evidence (roll-call votes, bills, official-site quotes, Wikipedia quotes) and a score
> on that issue's own scale. See `docs/RUBRIC.md`, `docs/DECISIONS.md` and `docs/reviews/coverage-v2.md`. The
> hand-written format below still works for reviewed profiles.

`tax` Taxes & spending · `health` Health care · `immigration` Immigration · `abortion` Abortion · `climate` Climate & energy · `guns` Guns · `trade` Trade & tariffs · `foreign` Foreign policy · `tech` AI & tech · `crime` Crime & policing · `education` Education · `democracy` Democracy & institutions.

Per candidate per issue (`content/stances/<id>.yaml`):

```yaml
tax:
  stance: "Raise taxes on the very rich; ban stock trading by members of Congress."   # one line
  plan: ["...", "..."]                       # 2–3 bullets, may be empty
  confidence: stated_plan | voting_record | inferred
  links: ["https://..."]
  as_of: 2026-11-26
  econ_score: -4        # −10 (left) … +10 (right)
  social_score: 0       # −10 (libertarian) … +10 (authoritarian)
```

If nothing is known, `stance: "No clear public position yet."`, `confidence: inferred`, scores null.

### 9.3 Compass

- **Economic axis (x):** mean of the candidate's non-null `econ_score`s. For members (or former members) of Congress, blend with Voteview: `x = 0.5 × rubric_mean + 0.5 × (nominate_dim1 × 10)`.
- **Social axis (y):** mean of `social_score`s (authoritarian = up, positive).
- **Uncertainty ring:** radius = `base / sqrt(number_of_scored_issues)`, doubled for issues marked `inferred`. More known positions → smaller ring.
- **Quadrant names:** Authoritarian Left (top-left), Authoritarian Right (top-right), Libertarian Left (bottom-left), Libertarian Right (bottom-right).
- `docs/RUBRIC.md` defines the scoring with examples per issue, e.g. economic: "raise top income tax rates" = −4; "single-payer health care" = −7; "across-the-board tariffs" = +2 (protectionism scored mildly right-populist; explain in rubric); "cut corporate tax rate" = +5. Social: "expand surveillance powers" = +5; "federal abortion ban" = +6; "codify Roe" = −4; "decriminalize marijuana" = −4; "mass deportation program" = +6. The rubric is shown in the app via a "How dots are placed" link, and the compass is labeled "Estimate".

---

## 10. Screens and visual style

Match the clickable prototype's look (Design canvas: https://claude.ai/artifact/RigJj4GMmC6TtBszMYhF2G). Muted grey and beige, elegant serif type, calm and editorial, like a well-set newspaper page. No gradients, no emoji, no drop-shadow-heavy cards.

### 10.1 Design tokens (`ui/src/styles/tokens.css`)

```css
:root {
  /* surfaces */
  --bg-window:   #D9D5CD;   /* behind everything */
  --bg-sidebar:  #E6E2DA;
  --bg-content:  #FBFAF7;   /* main reading surface */
  --bg-subtle:   #F7F5F1;   /* panels, table stripes */
  --bg-hover:    #F1EEE8;   /* table row hover */
  --bg-nav-hover:#E6E2DA;
  /* lines */
  --line:        #E3DFD7;
  --line-strong: #CFCAC0;
  /* text */
  --ink:         #1C1B19;   /* headings, numbers */
  --ink-2:       #3A3833;   /* body */
  --ink-3:       #66625A;   /* secondary labels */
  --ink-4:       #8E897F;   /* faded tails, hints (use at 14px+ only, for contrast) */
  /* meaning */
  --dem:         #3F5A7A;   /* muted blue, Democrats, links, focus ring */
  --rep:         #94493C;   /* muted brick red, Republicans */
  --up:          #4A5E45;   /* muted green, gains */
  --down:        #94493C;   /* losses share the brick red */
  --warn:        #B08A3E;   /* amber freshness, warnings */
  /* compass quadrant tints */
  --q-auth-left:  #EFDCD7;   /* top-left, soft rose */
  --q-auth-right: #D9E3EA;   /* top-right, soft blue */
  --q-lib-left:   #DEE6D5;   /* bottom-left, soft sage */
  --q-lib-right:  #EFE9CD;   /* bottom-right, soft wheat */
  /* type */
  --serif: "Newsreader", Georgia, serif;
  --sans:  "Inter", system-ui, sans-serif;
}
```

(Quadrant tints are taken directly from the prototype.) Fonts: Newsreader (400, 500, italic 400, optical sizes 6–72) for almost everything, including headings and numbers; Inter (400/500/600) only for tiny UI labels such as keyboard hints, table headers and source names. Bundle both font files locally in the app (from Google Fonts, both are open-licensed) so it works offline.

**Signature detail:** headlines have a "faded grey tail": the first clause in `--ink`, the rest in `--ink-4`, e.g. "**Jon Ossoff leads the field at 12 to 22%,** but nobody is a favorite yet."

Spacing on an 8 px grid; corner radius 6 px on panels and 999 px on pills; 1 px `--line` borders instead of shadows; focus ring 2 px `--dem` with 2 px offset. Body text 15–16 px serif; table numbers use tabular figures (`font-variant-numeric: tabular-nums`).

Dark mode: not in v1. Note it in DECISIONS.md as a later item.

### 10.2 Window layout

- Window 1280×820 default, min 1024×700, native traffic lights, title bar merged with the toolbar.
- **Toolbar** (top, full width): "Forecast 2028" in serif on the left; on the right "Updated {time ago}" in `--ink-3`, a **Refresh** button (spinner while running, text changes to "Refreshing…"), and a `⌘R` hint chip.
- **Sidebar** (left, 220 px, `--bg-sidebar`): nav items Forecast, Candidates, Issues, Compass (icon + label, active item has `--bg-content` background). Below, a **Data sources** panel: each source name with a freshness dot and its age ("Kalshi · 4 min").
- **Content** (right): scrolls; max reading width ~1100 px.
- On a narrow window (website later, phone), the sidebar becomes a top tab bar.

### 10.3 Forecast screen

- Kicker line (small caps, `--ink-3`): "Who wins the White House in 2028 · as of {date}".
- Headline with faded tail (generated by template from the leader's range).
- **Party bar:** one horizontal bar split blue/brick red with "Democrats 67%" left and "Republicans 33%" right; caption "Which party wins · model range {lo}–{hi}%, markets {x}%".
- **Leaderboard table** columns: `#` · Candidate (name in serif 500; below it "{Party} · {role}" in `--ink-3`) · **Chance to win (likely range)** (a range bar on a shared 0–40% scale with the central dot and "12–22%" text) · Kalshi · Polymarket · Primary poll (own party's average) · Since {reference date} (green ▲ / red ▼ points). Click a row to open the profile.
- Row after the 10: "Someone else · about {x}%".
- Footnote: "Each chance is the middle 80% of 1,000 model runs. Primary poll is the candidate's own party's average of polls listed on Wikipedia, weighted by pollster quality and age. The board shows the top 10, re-ranked on every refresh."
- **Right column** (or below on narrow windows): **What moved** (up to 5 movers, section 7.1) and **Weights today**: horizontal bars for each nomination signal with percentages, and a second small set for the party race, with the caption "Markets are capped at 20%. Polls take over once voting starts."
- A 30-day trend sparkline per row (from `candidate_daily`) can go under the range bar or in a hover card.

### 10.4 Candidates screen

- Top strip of candidate chips (short names) to switch quickly.
- Header: party label (colored), name (large serif), role, then the range in large type with "likely range of chances to be president · #{rank} of 10".
- Verdict sentence (serif italic), then the bio.
- Two columns: **Why they could win** (+ bullets, green marker) and **Why they could lose** (− bullets, brick marker). Each bullet links to its input.
- **What they believe** (3–5 belief pills), key stats (nomination chance, party-win chance if nominated, endorsements count, poll average, market average), a 30-day trend chart, buzz sparkline, and "See {name} on the compass".
- **Where {name} stands:** the 12 issues, one line each with a confidence tag (Stated plan / Voting record / Inferred) and source links.
- Footnote: sources and "last reviewed" date; "Draft" tag if not yet reviewed.

### 10.5 Issues screen

- Heading "Where they stand on {issue}." with faded tail.
- Issue pills (12) across the top; party filter pills (All / Democrats / Republicans).
- One row per top-10 candidate: name and party on the left, stance and plan bullets in the middle, their chance to win on the right (small, `--ink-3`). Sorted by chance to win.

### 10.6 Compass screen

- Square chart (about 560×560) with four tinted quadrants, axis labels "Economic Left" / "Economic Right" and "Authoritarian" (top) / "Libertarian" (bottom), corner labels with the quadrant names, faint grid every 2.5 units from −10 to +10.
- Each candidate: a dot colored by party with a soft translucent uncertainty ring and the short name beside it. Dot size slightly larger for higher chance to win.
- Side panel for the selected candidate: party, name, quadrant name, "Economic (−10 to +10): −2.5", "Social (−10 to +10): −0.5", the plain-English reason, and "Open {name}'s profile".
- Footnote: "Each dot is the average of a candidate's issue scores on a published rubric, cross-checked against voting records where they exist. The soft ring shows uncertainty: bigger means a thinner record. Positions are estimates." Plus a "How dots are placed" link to the rubric.

### 10.7 States the UI must handle

- First launch with an empty database: show "Getting the first numbers…" with per-source progress, then the board.
- A source failing: its dot goes amber/red; affected numbers show a small "using data from {time}" note; never a blank screen.
- Engine not running: a calm full-window message with a "Restart engine" button.
- All interactive elements are real buttons/links, keyboard reachable, with visible focus.

---

## 11. Testing and checks

- **Parser tests:** for each scraper, at least two saved real responses in `tests/fixtures/<source>/` (one normal, one edge case). Tests run offline.
- **Validation tests:** each rule in 5.3 has a test with a bad record that must be rejected or flagged.
- **Model tests:**
  - Every weight table sums to 1.000 on every day from Nov 1, 2026 to Nov 7, 2028; market weight ≤ 0.20 everywhere.
  - Nomination shares + someone else = 1 per party.
  - Σ P(pres) over all candidates + someone else + third party = 1 (±0.005).
  - Party odds from candidates equal the party race result (±0.5 points).
  - Ranges: lo ≤ central ≤ hi for every candidate; the same inputs and seed give the same ranges.
  - Missing-signal handling: deleting any one input source still produces a forecast.
- **Backtest sanity check (`model/backtest.py`):** run the general-election half on 1980–2024 using the fundamentals inputs available at the time (approval and GDP from public archives), and the nomination half on 2008–2024 where poll and endorsement data can be gathered. Report Brier scores in `docs/BACKTEST.md`. **Do not fit the weights to these races** (too few races); only flag anything absurd (e.g., the model gives a winner under 10%).
- **Performance:** full refresh < 10 s with warm cache; model + ranges < 3 s.
- **Manual check per phase:** run the app, press Refresh, screenshot each screen into `docs/screenshots/`.

---

## 12. Build plan, step by step

Each phase ends with acceptance checks. Don't start the next phase until they pass.

**Phase 1. Skeleton (about 1–2 days)**
1. Create the folder layout in 2.3. Set up `engine` with `pyproject.toml`, `pytest`, and a FastAPI app returning a hard-coded `/api/forecast` from the seed data in 3.3.
2. Set up `ui` with Vite + React + TS, `tokens.css`, the local fonts, and the sidebar/toolbar shell.
3. Set up `app` with Tauri 2; start the engine from `scripts/dev.sh` in dev mode.
- ✅ Check: the window opens, shows four empty screens with the right fonts and colors, and the Forecast screen lists the 10 seed candidates from the engine.

**Phase 2. Data layer (about 1 week)**
1. `scrapers/base.py`: caching (`requests-cache`), per-host rate limit, retries, User-Agent, saving failed responses.
2. SQLite schema (5.2) with a simple migration runner.
3. Scrapers in this order: Kalshi, Polymarket, Wikipedia polls (primary national, then early states, then head-to-head), approval, FRED, FEC, Wikipedia bios, Voteview, GDELT, status. Resolve every **VERIFY** item as you meet it and record results in DECISIONS.md.
4. Validation rules (5.3) and the alias map with `unmatched_names`.
5. `refresh.py` orchestration and `/api/refresh`, `/api/sources`.
6. The manual-input form (S5) and YAML loaders for endorsements, structural, calendar, pollsters.
- ✅ Check: a forced refresh fills every table; the sources panel shows real freshness; unplugging the network leaves the app working on last good values with red dots; parser and validation tests pass.

**Phase 3. Model (about 1 week)**
1. `weights.py` with interpolation and the cap; its tests.
2. Poll averages (5.4), market cleaning (6.1).
3. Nomination (6.2), party race (6.3), electability (6.4), simulation (6.5), combine (6.6).
4. Ranges (8).
5. What moved, verdicts, win/lose bullets (7) with `templates.yaml`.
6. Backtest sanity report.
- ✅ Check: all model tests in 11 pass; today's forecast puts the leader within ±10 points of the market leader; ranges look sensible (roughly 5–15 points wide for the leaders today); party odds within a reasonable distance of markets (the model may differ, that is fine, but write down why in PROGRESS.md).

**Phase 4. Content (about 1 week)**
1. Draft profiles for the top 10 (and short stubs for the rest of the watch list), all marked `draft`, all claims sourced.
2. Draft the 12 stances per top-10 candidate with confidence tags and rubric scores.
3. Write `docs/RUBRIC.md`; compute compass positions with the Voteview blend.
- ✅ Check: every top-10 candidate has a profile, 12 stances (some "No clear public position yet" is fine), and a compass position; no claim lacks a link.

**Phase 5. Mac app screens (about 1–2 weeks)**
1. Forecast screen (10.3) with range bars, party bar, what moved, weights.
2. Candidates (10.4), Issues (10.5), Compass (10.6).
3. Refresh button, ⌘R, auto-refresh every 15 min, empty/failed/engine-down states (10.7).
4. Packaging: PyInstaller engine → Tauri sidecar → `tauri build` → signed-or-unsigned `.dmg` (unsigned is fine for personal use; document how to open it via right-click → Open).
- ✅ Check: the built `.dmg` installs and runs on a Mac with no Python installed; a fresh install fetches data and shows all four screens; screenshots saved.

**Phase 6. Website (later, not now)**
Deploy the same FastAPI engine to a small server that refreshes every 15 minutes on a schedule, and host the same UI build as static files pointing at it. Sidebar collapses to a top tab bar under 900 px wide. Nothing in phases 1–5 should block this.

---

## 13. Later upgrades (do not build in v1)

State-by-state Electoral College simulation once nominees exist (with correlated state errors); a menu-bar mini readout of the top three; dark mode; a public "how well past forecasts held up" page; a third-party candidate model if a serious one emerges; DDHQ race calls on primary nights.

---

## 14. Verification notes (checked while writing this spec, Nov 26, 2026)

| Claim | Result |
|---|---|
| Gallup still publishes presidential approval | **False.** Gallup ended its presidential approval rating in February 2026 (reported by Axios, Bloomberg, UPI). Do not use Gallup approval. Whether Gallup still publishes party ID and issue-trust series is unconfirmed: VERIFY before using. |
| Kalshi market data is a free public API | **True.** Base `https://api.elections.kalshi.com/trade-api/v2`, documented at docs.kalshi.com. Presidency event `KXPRESPERSON-28` exists. |
| Polymarket Gamma API is free with no key | **True** per docs.polymarket.com. Exact 2028 event slugs: VERIFY. |
| Wikipedia has 2028 primary poll pages | **True** for the national Democratic and Republican pages and the statewide Republican page. Statewide Democratic and general-election pages: VERIFY. |
| Decision Desk HQ data is free to pull | **No.** Their polling averages are served through an account-based API, so DDHQ is optional and off by default. |
| FiveThirtyEight pollster ratings are live | **No.** 538 closed in March 2025; use its archived ratings as a seed only. |
| CNN has a scrapeable 2028 candidate page | Unconfirmed; it is a cross-check only, so the app works without it. |

The earlier plan's "Build phases" list mentioned PredictIt and RealClearPolling connectors; those were dropped later in the same plan. This spec is the final word: no PredictIt, no RCP scraping.

Sources for the verification: Axios, "Gallup's presidential approval ratings poll is ending after eight decades" (Feb 11, 2026); Bloomberg, "Gallup stops asking presidential approval question after 88 years" (Feb 20, 2026); Kalshi API docs (docs.kalshi.com); Kalshi event page KXPRESPERSON-28; Polymarket docs (docs.polymarket.com); Wikipedia pages listed above; DDHQ polling API docs (polling-api-docs.decisiondeskhq.com).
