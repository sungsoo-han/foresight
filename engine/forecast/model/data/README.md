# Backtest data

Two small hand-built history tables for backtesting the forecast. Data collected 2026-11-25 from free public sources only. Each row has a `source_urls` column (separated by semicolons) and a `notes` column that records the exact poll dates and vote totals used.

## general_history.csv (20 rows, 1948-2024)

| Column | Source / definition |
|---|---|
| `year` | Election year. |
| `in_party` | Party of the sitting president going into the election. |
| `in_party_two_party_share`, `d_two_party_share` | Computed as D / (D + R) from the popular-vote totals in each Wikipedia `YYYY_United_States_presidential_election` infobox. Third-party votes are excluded. Rounded to one decimal place. The raw totals are in `notes`. |
| `winner_party` | Party that won the Electoral College. |
| `net_approval_june` | Gallup approve minus disapprove for the sitting president. I used the last Gallup poll whose field period **ended** in June of the election year, taken from the American Presidency Project's Gallup approval data sheets (Google Sheet linked from presidency.ucsb.edu; its tab is in the URL). The poll dates and the approve/disapprove figures are in `notes`. |
| `gdp_q2_growth` | Real GDP growth in Q2, annualized percent change. BEA NIPA Table 1.1.1 line 1 (FRED A191RL1Q225SBEA), from DBnomics. This is the current vintage: DBnomics indexed it on 2026-11-26. |
| `in_party_two_plus_terms` | 1 if the in-party had held the White House for at least two consecutive terms. |
| `incumbent_running` | 1 if the sitting president was the in-party's nominee. |

Judgment calls:
- **2024 approval:** The UCSB sheet for Biden ends in January 2022. I took the June 3-23, 2024 Gallup poll (38/58, net -20) from Gallup's own release, as tabulated on Wikipedia's "2024-2025 opinion polling on the Biden administration" page.
- **2024 `incumbent_running` = 0:** Biden withdrew on July 21. The June approval figure is still his, and it describes the president Harris served under.
- **1976 Ford** is counted as an incumbent who ran, even though he was never elected. **1964** counts as one term for the Democrats (JFK and then LBJ), so `two_plus_terms` = 0.
- **2012 and 2016:** For these years Gallup published weekly aggregates of its daily tracking poll. I used the last week that ended in June. In 1960, 1968, 1984, 2012 and 2016 a poll spanned the end of June and the start of July. That poll ended in July, so I used the one before it.
- **1960:** The Kennedy total is Wikipedia's conventional figure. It is disputed because of Alabama's unpledged elector slate.
- **Cross-check against Abramowitz** ("Forecasting the 2008 Presidential Election with the Time-for-Change Model", PS 2008, Table 4): my in-party shares match or differ by 0.1 point for 1992 (46.5 vs 46.6), 1996 (54.7 vs 54.6), 2000 (50.3 vs 50.2) and 2004 (51.2 vs 51.2). The small differences come from different vintages of the vote totals. That paper does not list per-year approval or GDP inputs, so I could not cross-check those. Its GDP figures would be an older BEA vintage anyway.

No blanks.

## nomination_history.csv (27 rows)

The races covered are 2008 D, 2008 R, 2012 R, 2016 D, 2016 R, 2020 D and 2024 R. Races with an incumbent running were skipped.

| Column | Source / definition |
|---|---|
| `national_poll_avg_pre_iowa` | RealClearPolitics national average as it stood just before the Iowa caucuses, read from Wayback Machine captures of the RCP pages. The averaging window is in `notes`. |
| `endorsement_points` | FiveThirtyEight "endorsement primary" points accumulated before Iowa (archived 538 pages and data). |
| `won_nomination` | 1 if the candidate won the nomination. |

**Inclusion rule:** a candidate is included if their RCP pre-Iowa average was at least 5.0. Candidates just below the cutoff were left out: 2008 D Biden 3.0, 2008 R Paul 4.2, 2012 R Santorum 4.0 (he went on to win Iowa), 2016 R Bush 4.8, 2020 D Yang 4.7, 2024 R Ramaswamy 4.3.

Judgment calls and caveats:
- **Poll averages:** Wikipedia's current national-polling articles show only end-of-race aggregates, so I read the averages directly from archived RCP pages.
  - **2008 R:** There is no usable archive of the 2008 RCP page from just before Iowa. The values come from RCP's "2008 GOP Race on January 2, 2008" comparison box on the archived 2012 RCP page. The box does not show its poll window.
  - **2008 D:** The capture is from Jan 5, 2008, but its average covers polls from 12/14 to 12/30. That is before Iowa.
- **Endorsement points:**
  - **2008 and 2012:** These are the last cumulative values before Iowa in the historical series embedded in 538's 2016 Endorsement Primary interactive. This is a March 2016 capture of its `bundle.js` file.
  - **2016:** Values are from the 538 page as updated on Jan 31, 2016.
  - **2020:** Values are from the 538 tracker as updated on Jan 28, 2020. That is the last archived capture before Iowa.
  - **2024:** Values are through Jan 14, 2024, as published by 538/ABC on Jan 17, 2024.
- **The scales are not comparable across eras.** 2008-2016 use governor 10, senator 5, representative 1. 2020 and 2024 use a broader scale (former president or VP and party leaders 10, governor 8, senator 6, representative 3, plus other officials). Normalize within each race (for example, as a share of the race's total) before using the points as a feature.
- **Later data files disagree slightly.** The 538 endorsement data files downloaded later do not match the published pages exactly (later edits or rescoring). For 2024, the March 2025 data file gives 666 for Trump and 53 for DeSantis through Jan 14, against the published 660 and 51. For 2020, the March 2020 data file differs noticeably from the Jan 28 page. I used the figures published at the time.
- The zeros for 2016 Trump and Carson are real zeros (no qualifying endorsements), not missing data.

No blanks.

## Calibration set (Quant v2, Phase 1)

Built once by `scripts/build_calibration_data.py` (polite fetching through the engine: at least 3 seconds between
requests to a host, 10 seconds for Wikimedia, a generic User-Agent) and scored by `python -m forecast.model.calibrate`,
which writes the "Calibration gate" section of `docs/BACKTEST.md`.

### FiveThirtyEight poll averages (CC BY 4.0)

Source: FiveThirtyEight, https://github.com/fivethirtyeight/data/tree/master/polls, licensed under the Creative
Commons Attribution 4.0 International licence (https://creativecommons.org/licenses/by/4.0/). FiveThirtyEight
closed in March 2025. The 1968-2016 general-election averages, the 1980-2016 primary averages and the 2020/2024
primary averages come from its GitHub archive. The 2020 and 2024 general-election averages come from the Wayback
Machine copy of its projects site (`presidential_general_averages.csv`, captured Nov 6, 2024). Changes made here:
national rows only, one reading a week, columns trimmed, and the actual result added from `general_history.csv`.

| File | What it holds |
|---|---|
| `538_general_national.csv` | 15 cycles, 1968-2024. Weekly national D and R averages (`pct_estimate`, or `pct_trend_adjusted` where that is the only value), counting back from Election Day to about 250 days out (where the archive starts), with the two-party result and the winner. For 2024, the Democratic line is Biden until 538 switched to Harris. |
| `538_primary_national.csv` | 16 nomination races without an incumbent running (1980 R to 2024 R). Weekly national averages for every candidate 538 tracked, before the first contest, and whether they won the nomination. Most races start about 3 months before the first contest; 2020 D and 2024 R start about a year out. |
| `538_primary_races.csv` | Each race's first contest (the earliest state contest date in 538's file; Iowa for 2020 and 2024) and its nominee. |

### Wikipedia pageviews (CC0)

Source: Wikimedia REST API (`/metrics/pageviews/per-article`, English Wikipedia, all access, human users), data
released under CC0. Per-article data starts July 1, 2015, so only the 2016 D, 2016 R, 2020 D and 2024 R races have it.

| File | What it holds |
|---|---|
| `pageviews_history.csv` | Daily views for each candidate in those four races, from 70 days before 538's first reading to the first contest. Article titles were written out by hand (the historical record), summing old titles where an article was renamed. |
| `pageviews_titles.csv` | The titles used per candidate (blank if none was found). |
| `pageviews_name_recognition.csv` | The candidates with a sourced in-party "no opinion" share in `config/manual_inputs.yaml` (Economist/YouGov), with their median daily views over the 60 days before that poll. Used to map views to name recognition. |

### Settled election markets (Polymarket public API)

`settled_markets_polymarket.csv`: closed Polymarket election events (Gamma API, Elections tag) that were mutually
exclusive, had at least 3 outcomes and $2M+ in volume, resolved to exactly one winner, and closed between July 2023
and November 2026 (the 60 largest by volume). Per event, the outcomes with at least $20,000 (or 0.5% of the event's)
volume, up to 10, plus the winner. Prices come from the public CLOB `/prices-history` endpoint: daily closes 7, 14,
30 and 90 days before the event closed, and for 7 and 14 days also the latest hourly price and the 24-hour
time-weighted average. `cycle` is 2024 for events that closed before Feb 2025, else 2026. Outcomes that had
already resolved "No" before a reading are recorded at 0.
