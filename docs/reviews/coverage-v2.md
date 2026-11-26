# Coverage after the Issues and evidence overhaul (Quant v2, workstream A)

Run on November 26, 2026 against a copy of the live database (`~/Library/Application Support/ForeSight/forecast.db`,
copied with `sqlite3 .backup` so the running app was not touched). Everything below came from real fetches through
the app's own code: Voteview's per-Congress files, GovInfo's bill status files, Wikipedia, and official websites.
Reproduce the tables with:

    FORESIGHT_HOME=<copy> engine/.venv/bin/python scripts/issue_coverage.py --before docs/reviews/coverage-v2-before.json --show rubio:war vance:war

## What the run did

| Step | Result |
|---|---|
| Voteview members and anchor votes | 13 vote files read in 139 s. 548 yes, no or present votes (566 rows with absences) by 14 tracked members on the 130 anchor roll calls. All 130 rows matched Voteview on date, bill and tally. |
| Bills (GovInfo bulk, no key) | 16 zip files (116th to 119th Congress, bills and joint resolutions, 63,552 bills) in about 70 s. 14,595 sponsor and cosponsor rows for tracked members, of which 2,205 have a title the rules recognise. |
| Profiles (Wikipedia, Wikidata, official sites) | 34 of 34 rebuilt in one pass of 640 s. 28 related articles found for 12 candidates. A later rebuild from the cache took 3 s. |

## Before and after

- Candidates: 34 (15 with a congressional record). Profiles on the new rules: 34 of 34.
- **Before** (12 issues): 310 of 408 candidate × issue cells had evidence (76%), always exactly one Wikipedia quote, so 310 evidence items in all. 233 cells were scored (57%), all from text rules.
- **After** (14 issues): 337 of 476 cells have evidence (71%); 170 cells (36%) have two or more kinds of evidence. 311 cells are scored (65%): 153 from votes, 21 from bills, 137 from text.
- Evidence found, by kind: 548 voting record, 283 sponsored bill, 1928 cosponsored bill, 13 stated plan, 1393 reported (bills are counted one by one; they are shown as 276 summary lines).
- Admission test (issue listed for a party): Taxes, debt & entitlements: D/R; Health care: D/R; Immigration: D/R; Abortion: D/R; Guns: D/R; Crime & policing: D/R; Climate & energy: D/R; Trade & tariffs: D/R; War & alliances: D/R; Israel & Gaza: D/R; Labor & corporate power: D/R; Religion, gender & schools: D/R; Democracy & civil liberties: D/R; AI & tech: D/R.

Read these with two cautions. Cell coverage dipped from 76% to 71% because the list grew from 12 issues to 14 (AI &
tech takes no quotes at all, by design) and because a quote now has to be about the candidate, complete, and from a
section on the issue, where the old code kept whatever sentence matched first. And the old 57% "scored" figure
included scores from those first-match sentences, many of them wrong.

What changed in substance: a filled cell went from exactly 1 quote to a median of 7 pieces of evidence, and 257 of the
337 filled cells have three or more lines to show; 174 cells are now scored from votes or sponsored bills instead of
text; and 9 of the 15 members of Congress have votes on 13 of the 14 issues (Harris on 7, Walz and DeSantis on 8, Vance
on 4, Emanuel on none, because the anchor list starts in 2013).

## Matrix

Each cell: counts by kind (v = roll-call votes, b = sponsored bills, c = cosponsored bills, p = official-site quotes, q = Wikipedia quotes), then the score on that issue's scale and what it rests on (V votes, B bills, T text). · = nothing found.

| Candidate | Taxes, debt & entitlements | Health care | Immigration | Abortion | Guns | Crime & policing | Climate & energy | Trade & tariffs | War & alliances | Israel & Gaza | Labor & corporate power | Religion, gender & schools | Democracy & civil liberties | AI & tech |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Kamala Harris (D) | 1v 2c 4q **-6.0**V | 1v 7c 6q **-6.0**V | 1b 11c 11q **-5.0**B | 2v 2c 5q **-5.0**V | 11c 5q **-6.0**B | 1v 5c 8q **-6.0**V | 1b 7c 4q **-2.8**B | 1v 2q **-6.0**T | 6v 8c 12q **+2.9**V | 7q **+6.0**T | 1b 6c **-5.0**B | 7c 4q **-5.0**B | 3v 15c 2q **-7.0**V | · |
| Alexandria Ocasio-Cortez (D) | 2v 17c 2p 3q **-4.0**V | 2v 8c 1p 4q **-6.0**V | 3v 26c 5q **-6.0**V | 2v 13c 1q **-5.0**V | 4v 29c 1p **-6.0**V | 5v 10c 1p **-6.0**V | 4v 17c 1p 10q **-6.0**V | 1v | 14v 15c 2p 9q **-1.4**V | 2v 1b 17c 12q **-5.0**V | 6v 1b 24c 2q **-6.0**V | 6v 28c 1q **-6.0**V | 8v 31c 3q **-6.3**V | 3c **-1.7**B |
| Jon Ossoff (D) | 2v 1c 1q **-4.0**V | 1v 1c 5q **-6.0**V | 1v 4c 2q **+6.0**V | 1v 1c 1q **-6.0**V | 1v 5c **-6.0**V | 1v 4c 3q **+6.0**V | 2v 1c 3q **-6.0**V | 2v 1q **-6.0**V | 9v 1b 7c 4q **+0.8**V | 8v 2c 4q **-1.5**V | 3v 6c 1q **-6.0**V | 2v 9c 2q **-6.0**V | 4v 3b 17c 2q **+0.0**V | 1b 3c **-5.0**B |
| Pete Buttigieg (D) ○ | 2q **-4.0**T | 7q **-6.9**T | 3q **-3.0**T | 6q **-5.0**T | 4q **-6.0**T | 12q **-4.5**T | 12q **-4.2**T | · | 8q **+2.5**T | 6q **-3.0**T | 4q **-4.3**T | 3q **-5.0**T | 8q **-4.0**T | · |
| Gavin Newsom (D) ○ | 2q **+5.0**T | 3q **-7.0**T | 3q **-1.3**T | 2q **+0.0**T | 1q **-6.0**T | 12q **-4.3**T | 5q **-4.0**T | · | 3q **-5.0**T | 8q **-1.2**T | · | 11q **+0.0**T | 2q **-7.0**T | · |
| Raphael Warnock (D) | 2v 3c **-4.0**V | 1v 6b 7c 4q **-6.0**V | 1v 3c **+6.0**V | 1v 3c 2q **-6.0**V | 1v 6c 2q **-6.0**V | 1v 3c 2q **-5.0**B | 2v 1q **-6.0**V | 2v 1c **-6.0**V | 8v 2b 12c **+0.8**V | 8v 2c 7q **-4.5**V | 2v 6c 1q **-6.0**V | 1v 10c 3q **-6.0**V | 2v 22c 4q **-6.0**V | 6c **+0.0**B |
| Wes Moore (D) ○ | 8q **+0.0**T | · | 3q | 3q **-5.0**T | · | 3q **-3.3**T | 12q **-3.5**T | · | 1q | 1q **+6.0**T | 4q **-4.5**T | 7q **-2.5**T | 2q **-4.0**T | · |
| Rahm Emanuel (D) | 1q | 4q **-3.0**T | 1q **-4.0**T | · | · | 7q **-6.0**T | 1q **+4.0**T | · | · | · | · | 3q **-5.0**T | · | · |
| Ro Khanna (D) | 4v 1b 15c 1p 1q **-5.3**V | 3v 3b 15c 2q **-6.0**V | 3v 29c 1q **-6.0**V | 3v 15c 1q **-5.3**V | 5v 79c **-6.0**V | 6v 9c **-6.0**V | 4v 18c 6q **-6.0**V | 1v 4c 2q **+2.5**B | 14v 8b 46c 2p 12q **-0.9**V | 2v 9c 3q **-1.0**V | 6v 27c 1p 4q **-6.0**V | 6v 40c **-6.0**V | 9v 6b 46c 2q **-6.3**V | 6c **-3.3**B |
| James Talarico (D) ○ | · | 2q **-7.0**T | 1q **+3.0**T | 1q **-5.0**T | 1q | · | · | · | 3q **-6.0**T | 1q | · | 1p 8q **+0.4**T | 4q **-4.0**T | · |
| Abdul El-Sayed (D) ○ | 2q | 4q **-7.0**T | 1q **-7.0**T | · | · | 1q **-6.0**T | 1q **-5.0**T | · | 9q **-0.2**T | 4q **+0.0**T | 3q **-2.0**T | 2q **-0.5**T | · | · |
| Mark Kelly (D) | 2v 2c **-4.0**V | 1v 4c 1q **-6.0**V | 1v 1c 2q **+6.0**V | 1v 3c 2q **-6.0**V | 1v 4c **-6.0**V | 1v 1b 4c **+6.0**V | 2v 2c 2q **-6.0**V | 2v 1c **-6.0**V | 9v 2b 26c **+1.5**V | 6v 4c 1q **+2.0**V | 3v 4c 1q **-6.0**V | 2v 8c **-6.0**V | 6v 22c 2q **-0.5**V | 1b 3c **-5.0**B |
| Gretchen Whitmer (D) ○ | 5q **+4.0**T | 7q **-2.6**T | 3q | · | 2q | 1q **-4.0**T | 1q **-4.0**T | · | · | · | 1q **-6.0**T | 2q **-3.0**T | 1q **-4.0**T | · |
| Andy Beshear (D) ○ | · | 7q **-2.2**T | 1q | 4q **-5.0**T | 5q **-2.0**T | 5q **-3.0**T | 2q **+0.0**T | 1q **+6.0**T | · | 1q **-6.0**T | 2q **-5.5**T | 7q **-0.6**T | 2q **-4.0**T | · |
| JB Pritzker (D) ○ | 7q | 4q **-5.0**T | 6q **+0.0**T | 3q **-5.0**T | · | 3q **-3.7**T | 1q **-4.0**T | · | · | 2q | 2q **-4.0**T | 2q **-5.0**T | · | · |
| Tim Walz (D) | 1v **-6.0**V | 1v 1q **-6.0**V | · | 2v 1q **-6.0**V | 1v 4q **-6.0**V | 4q **-3.7**T | 2v 2q **+0.0**V | 1v **+6.0**V | 1v **+6.0**V | 4q **-6.0**T | · | 7q **-2.6**T | 1v **-6.0**V | · |
| Josh Shapiro (D) ○ | 3q **-4.0**T | · | 1q | 2q **+0.0**T | · | 5q **-2.4**T | 1q **+4.0**T | · | 1q | 12q **+1.2**T | 1q **-4.0**T | 1q | 1q | · |
| Cory Booker (D) | 3v 8c 8q **-5.0**V | 2v 24c 6q **-6.0**V | 1v 6b 23c 4q **-6.0**V | 4v 3b 11c 3q **-5.5**V | 1v 9b 63c 6q **-6.0**V | 2v 8b 14c 6q **-6.0**V | 4v 4b 20c 5q **-6.0**V | 4v 1c **-2.0**V | 15v 2b 36c 8q **-0.2**V | 8v 2b 4c 10q **+3.0**V | 2v 2b 28c 1q **-6.0**V | 2v 1b 35c 5q **-6.0**V | 7v 2b 51c 5q **-6.5**V | 1b 15c **-4.4**B |
| JD Vance (R) | 2v 2c 5q **-4.0**V | 1c 4q **+0.0**T | 3b 8c 12q **+4.3**B | 5c 10q **+6.0**B | 6c 8q **+1.5**T | 1v 1c **+6.0**V | 1c 6q **+2.0**T | 1c 2q **+6.0**T | 3v 2b 13c 12q **-3.0**V | 4c 6q **+6.0**B | 1v 7q **+6.0**V | 1b 1c 6q **+5.0**B | 7c 4q **-2.0**B | 1c |
| Marco Rubio (R) | 3v 3c 11q **+1.0**V | 1v 2c 5q **+6.0**V | 2v 2b 5c 5q **+0.0**V | 4v 7b 29c 1q **+5.5**V | 3v 2b 13c 9q **+6.0**V | 2v 8c 10q **+6.0**V | 1v 4c 4q **+6.0**V | 2v 5b 2c **-6.0**V | 12v 70b 78c 12q **+6.0**V | 3v 9b 15c 10q **+6.0**V | 3v 5c 1q **+2.0**V | 1v 8c 4q **+6.0**V | 7v 2b 7c 2q **+2.5**V | 8c **-2.5**B |
| Ron DeSantis (R) | 2v 12q **+6.0**V | 1v 6q **+6.0**V | 10q **+3.6**T | 2v 6q **+6.0**V | 1v 5q **+6.0**V | 12q **+1.6**T | 2v 3q **+6.0**V | 1v **-6.0**V | 1v 12q **+3.8**V | 3q **+6.0**T | · | 10q **+2.8**T | 1v 5q **+2.3**V | · |
| Tucker Carlson (R) ○ | 1q | · | 11q **+3.0**T | 3q **+5.0**T | 7q **+3.6**T | 3q **+5.0**T | 4q **+0.0**T | · | 12q **+1.5**T | 11q **-2.0**T | · | 2q | 5q **-1.3**T | · |
| John McEntee (R) ○ | · | · | · | · | · | · | · | · | 1q | · | · | · | · | · |
| Brian Kemp (R) ○ | · | 3q **+3.7**T | · | 1q | 4q **+2.0**T | · | · | 1q **+6.0**T | 1q | · | 1q **+5.0**T | · | 6q **+0.0**T | · |
| Thomas Massie (R) | 4v 8c 3q **-1.3**V | 3v 3c 1q **+2.0**V | 3v 3c **+6.0**V | 4v 1b 17c **+5.5**V | 5v 17c 4q **+3.6**V | 6v 2c 2q **+4.0**V | 6v 2q **+6.0**V | 2v **+6.0**V | 15v 2b 16c 12q **-5.4**V | 2v 1c 8q **-5.0**V | 6v 4c **+6.0**V | 6v 4b 3c **+6.0**V | 8v 1b 8c 2q **-2.3**V | 1c |
| Glenn Youngkin (R) ○ | 12q **+4.0**T | · | · | 10q **-0.6**T | · | 9q **-1.0**T | 8q **-2.0**T | · | · | · | 3q **+5.0**T | 12q **+4.6**T | 4q **-4.0**T | · |
| Donald J. Trump (R) ○ | 9q **+1.3**T | 12q **+2.1**T | 12q **+2.7**T | 4q **+1.3**T | 6q **+2.0**T | 12q **+0.0**T | 12q **+1.7**T | 12q **+6.0**T | 12q **-0.5**T | 4q **+6.0**T | · | 12q **+0.5**T | 12q **-1.3**T | · |
| Stephen Miller (R) ○ | · | · | 12q **+2.4**T | · | · | · | · | · | · | · | · | · | · | · |
| Josh Hawley (R) | 2v 4c 2q **-4.0**V | 1v 3b 1c 2q **-6.0**V | 1v 1b 8c 2q **+6.0**V | 2v 4b 41c 2q **+5.0**V | 1v 1b 18c 3q **+6.0**V | 1v 1b 5c 3q **+6.0**V | 2v 2b 2c **+6.0**V | 3v 1b 2c 1q **+6.0**V | 14v 22b 39c 11q **+1.0**V | 8v 18c 2q **+6.0**V | 3v 3b 3c 5q **-2.0**V | 2v 1b 9c 2q **+6.0**V | 6v 1b 9c 4q **+0.5**V | 6b 10c **-3.2**B |
| Ivanka Trump (R) ○ | 1q **+4.0**T | · | · | · | · | · | · | · | · | · | · | · | · | · |
| Ted Cruz (R) | 3v 6c 5q **+5.0**V | 2v 10q **+6.0**V | 2v 8b 19c 10q **+6.0**V | 4v 30c 2q **+5.5**V | 3v 2b 22c 6q **+6.0**V | 2v 1b 8c 4q **+0.0**V | 4v 5b 7c 12q **+6.0**V | 4v 3q **+2.0**V | 15v 14b 58c 12q **+5.7**V | 8v 4b 15c 5q **+6.0**V | 3v 6c 5q **+2.0**V | 2v 2b 8c 7q **+6.0**V | 7v 2b 13c 7q **+2.5**V | 8b 3c **+0.8**B |
| Sarah Huckabee Sanders (R) ○ | · | · | · | 2q **+5.0**T | · | · | · | · | · | · | · | · | · | · |
| Nikki Haley (R) ○ | 6q **+4.0**T | · | 4q **+3.0**T | 10q **+2.4**T | · | 3q **+0.0**T | 4q **-2.0**T | · | 12q **+5.7**T | 8q | 2q **+0.0**T | 4q **+1.3**T | 4q **+5.5**T | · |
| Donald Trump Jr. (R) ○ | · | · | · | · | · | · | · | · | 1q | · | · | · | 1q | · |

○ = no congressional voting record.

## Acceptance checks

### 1. Marco Rubio, War & alliances: China-hawk evidence

The old profile showed one mangled sentence about PRC media ownership and no score. Now:

Score 6.0 (Restraint −10 … +10 Hawk), from votes.  Sub-scores: Ukraine, Russia & NATO +6.0 (votes); China & Taiwan +5.8 (bills); Iran & Middle East +6.0 (votes); Military force & budget +6.0 (votes).

1. **Voting record** [Iran & Middle East] (+6.0): Voted no on advancing a resolution to withdraw US forces from Syria (Dec 2023). <https://voteview.com/rollcall/RS1180333>
2. **Sponsored bill** [China & Taiwan] (+5.8): Sponsored 56 bills on China and Taiwan, including the Uyghur Human Rights Policy Act (2020), which became law. <https://www.congress.gov/bill/116th-congress/senate-bill/3744>
3. **Reported** [China & Taiwan] (+6.0): Rubio is known for his very hawkish views in regard to China and also strongly supports Taiwan and its independence. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#International_relations_and_security>
4. **Voting record** [Ukraine, Russia & NATO] (+6.0): Voted no on an amendment to limit funding for Ukraine (Jul 2023). <https://voteview.com/rollcall/RS1180195>
5. **Voting record** [Military force & budget] (+6.0): Voted no on repealing the Iraq war authorizations (Mar 2023). <https://voteview.com/rollcall/RS1180077>
6. **Voting record** [Ukraine, Russia & NATO] (+6.0): Voted yes on admitting Finland and Sweden to NATO (Aug 2022). <https://voteview.com/rollcall/RS1170810>
7. **Voting record** [Ukraine, Russia & NATO] (+6.0): Voted yes on an emergency aid package for Ukraine (May 2022). <https://voteview.com/rollcall/RS1170719>
8. **Voting record** [Iran & Middle East] (+6.0): Voted no on advancing a resolution to block an arms sale to Saudi Arabia (Dec 2021). <https://voteview.com/rollcall/RS1170484>
9. **Voting record** [Military force & budget] (+6.0): Voted no on cutting the Pentagon budget by 10 percent (Jul 2020). <https://voteview.com/rollcall/RS1160563>
10. **Voting record** [Iran & Middle East] (+6.0): Voted no on requiring Congress to approve military action against Iran (Feb 2020). <https://voteview.com/rollcall/RS1160480>
11. **Voting record** [Iran & Middle East] (+6.0): Voted no on blocking an arms sale to Saudi Arabia (Jun 2019). <https://voteview.com/rollcall/RS1160177>
12. **Voting record** [Iran & Middle East] (+6.0): Voted no on ending US support for the Saudi-led war in Yemen (Mar 2019). <https://voteview.com/rollcall/RS1160048>
13. **Voting record** [Iran & Middle East] (+6.0): Voted yes on a Senate statement warning against a quick withdrawal from Syria and Afghanistan (Feb 2019). <https://voteview.com/rollcall/RS1160014>
14. **Voting record** [Iran & Middle East] (+6.0): Voted no on ending US support for the Saudi-led war in Yemen (Dec 2018). <https://voteview.com/rollcall/RS1150591>
15. **Sponsored bill** [Ukraine, Russia & NATO] (+6.0): Sponsored 7 bills on Ukraine, Russia and NATO, including the Protecting American Food Producers from Russia’s Market Distortions Act (2023). <https://www.congress.gov/bill/118th-congress/senate-bill/2847>
16. **Sponsored bill** [Iran & Middle East] (+6.0): Sponsored 5 bills on Iran and the Middle East, including the Preventing Terrorist Transfers to Afghanistan Act (2022). <https://www.congress.gov/bill/117th-congress/senate-bill/4491>
17. **Sponsored bill** [Military force & budget] (+6.0): Sponsored 2 bills on military force and the defense budget, including the Restoring Military Focus Act (2023). <https://www.congress.gov/bill/118th-congress/senate-bill/191>
18. **Cosponsored bill** [China & Taiwan] (+6.0): Cosponsored 35 bills on China and Taiwan, including the Promoting a Resolution to the Tibet-China Dispute Act (2023), which became law. <https://www.congress.gov/bill/118th-congress/senate-bill/138>
19. **Cosponsored bill** [Iran & Middle East] (+4.1): Cosponsored 25 bills and resolutions on Iran and the Middle East, including the End Iranian Terrorism Act (2023). <https://www.congress.gov/bill/118th-congress/senate-bill/3235>
20. **Cosponsored bill** [Ukraine, Russia & NATO] (+3.4): Cosponsored 14 bills and resolutions on Ukraine, Russia and NATO, including the Ukraine Democracy Defense Lend-Lease Act (2022), which became law. <https://www.congress.gov/bill/117th-congress/senate-bill/3522>
21. **Cosponsored bill** [Military force & budget] (+6.0): Cosponsored 4 bills on military force and the defense budget, including the STOP MADURO Act (2024). <https://www.congress.gov/bill/118th-congress/senate-bill/5126>
22. **Reported** [Iran & Middle East] (+5.0): He urged that Senate leaders bring "a bi-partisan resolution to the Senate floor authorizing the president's decision to participate in allied military action in Libya". <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#Libya>
23. **Reported** [China & Taiwan] (+5.0): Rubio in 2018 supported the Taiwan Travel Act passed by Congress to improve relations with the Republic of China (ROC, Taiwan), which aggravated the PRC. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#Taiwan_(Republic_of_China)>
24. **Reported** [Iran & Middle East] (+5.0): Rubio supports increased sanctions on Iran and opposed the Iran Nuclear Deal. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio>
25. **Reported** [China & Taiwan] (+6.0): He is very hawkish with China regarding national security and human rights; he supports increased U.S. military presence in that region. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio>
26. **Reported** [Ukraine, Russia & NATO] (unscored): Rubio has called for a more active presence of the United States in global affairs and "a robust American role in confronting" Iran, Russia and North Korea. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#International_relations_and_security>
27. **Reported** [Military force & budget] (unscored): He has opposed efforts by the Obama administration to normalize political relations with Cuba. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#International_relations_and_security>
28. **Reported** [China & Taiwan] (unscored): In 2022, he introduced the Chinese Communist Party Visa Ban Act, which would effectively prohibit any member of the CCP from visiting the United States. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#China>
29. **Reported** [China & Taiwan] (unscored): In March 2023, he voiced support for revoking China's permanent normal trade relations status. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#China>
30. **Reported** [Ukraine, Russia & NATO] (unscored): In 2015, Rubio said he would risk a war with Russia to defend America's NATO ally Turkey. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#NATO>
31. **Reported** [Ukraine, Russia & NATO] (unscored): In 2023, Rubio and Tim Kaine co-sponsored a provision in the annual National Defense Authorization Act that codified that a U.S. president cannot withdraw from NATO without congressional approval. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#NATO>
32. **Reported** [Ukraine, Russia & NATO] (unscored): On 25 March 2014 during a Senate speech Rubio defended US assurances offered in Budapest Memorandum to Ukraine in exchange for its submission of nuclear weapons, calling for their decisive fulfillment following Russia's annexation of Crimea. <https://en.wikipedia.org/wiki/Political_positions_of_Marco_Rubio#Russia>

The first three are what the app shows. The China evidence comes from both sources the plan asked for: 56 sponsored
China bills, and the China section quote.

### 2. JD Vance: restraint evidence

Score -3.0 (Restraint −10 … +10 Hawk), from votes.  Sub-scores: Ukraine, Russia & NATO -6.0 (votes); China & Taiwan +6.0 (bills); Iran & Middle East -6.0 (votes); Military force & budget -6.0 (votes).

1. **Voting record** [Iran & Middle East] (-6.0): Voted yes on advancing a resolution to withdraw US forces from Syria (Dec 2023). <https://voteview.com/rollcall/RS1180333>
2. **Sponsored bill** [Ukraine, Russia & NATO] (-6.0): Sponsored the Ukraine Aid Transparency Act (2024), a bill on Ukraine, Russia and NATO. <https://www.congress.gov/bill/118th-congress/senate-bill/3903>
3. **Reported** [China & Taiwan] (+6.0): Vance has called China "the biggest threat" to the U.S. and has argued that the war in Ukraine is distracting the U.S. from focusing on the threat from China. <https://en.wikipedia.org/wiki/Political_positions_of_JD_Vance#China>
4. **Voting record** [Ukraine, Russia & NATO] (-6.0): Voted yes on an amendment to limit funding for Ukraine (Jul 2023). <https://voteview.com/rollcall/RS1180195>
5. **Voting record** [Military force & budget] (-6.0): Voted yes on repealing the Iraq war authorizations (Mar 2023). <https://voteview.com/rollcall/RS1180077>
6. **Sponsored bill** [China & Taiwan] (+6.0): Sponsored 1 bill on China and Taiwan. <https://www.congress.gov/bill/118th-congress/senate-bill/3945>
7. **Cosponsored bill** [Iran & Middle East] (+0.0): Cosponsored 6 bills and resolutions on Iran and the Middle East, including the Justice for Former American Hostages in Iran Act (2024). <https://www.congress.gov/bill/118th-congress/senate-bill/3647>
8. **Cosponsored bill** [China & Taiwan] (+6.0): Cosponsored 5 bills on China and Taiwan, including the Strengthening Tariffs on Chinese Autos Act (2024). <https://www.congress.gov/bill/118th-congress/senate-bill/3868>
9. **Cosponsored bill** [Military force & budget] (-6.0): Cosponsored the End Endless Wars Act (2023), a bill on military force and the defense budget. <https://www.congress.gov/bill/118th-congress/senate-bill/1872>
10. **Cosponsored bill** [Ukraine, Russia & NATO] (-6.0): Cosponsored the Special Inspector General for Ukraine Assistance Act (2023), a bill on Ukraine, Russia and NATO. <https://www.congress.gov/bill/118th-congress/senate-bill/651>

Vance is the only tracked Republican senator who voted for all three: to limit Ukraine funding, to repeal the Iraq
war authorizations and to pull forces out of Syria. His China score is hawkish, from bills, and it stays separate.

### 3. Israel & Gaza: spread inside the Democratic field

Scores from roll calls (−10 condition or limit aid, +10 back Israel): Ocasio-Cortez −5.0, Warnock −4.5, Ossoff −1.5,
Khanna −1.0, Kelly +2.0, Booker +3.0. From quoted statements only: Walz −6.0, Beshear −6.0, Buttigieg −3.0, Newsom −1.2,
Shapiro +1.2, Harris +6.0, Moore +6.0. The Senate scores move over time in the evidence itself: Booker and Kelly voted
against blocking arms sales in 2024 and 2025 and for it in April 2026.

**Jon Ossoff**

Score -1.5 (Condition or limit aid −10 … +10 Back Israel), from votes.

1. **Voting record** (-6.0): Voted yes on advancing a resolution to block an arms sale to Israel (S.J.Res. 32, Apr 2026). <https://voteview.com/rollcall/RS1190739>
2. **Cosponsored bill** (+0.0): Cosponsored 2 bills on Israel and Gaza, including the West Bank Violence Prevention Act (2025). <https://www.congress.gov/bill/119th-congress/senate-bill/2667>
3. **Reported** (-6.0): Ossoff led a group of 25 Democratic senators who called for an immediate ceasefire in a joint statement during the 2021 Israel–Palestine crisis. <https://en.wikipedia.org/wiki/Jon_Ossoff#Israel>

**Cory Booker**

Score 3.0 (Condition or limit aid −10 … +10 Back Israel), from votes.

1. **Voting record** (-6.0): Voted yes on advancing a resolution to block an arms sale to Israel (S.J.Res. 32, Apr 2026). <https://voteview.com/rollcall/RS1190739>
2. **Sponsored bill** (-6.0): Sponsored 2 bills on Israel and Gaza, including the West Bank Violence Prevention Act (2025). <https://www.congress.gov/bill/119th-congress/senate-bill/2667>
3. **Reported** (+6.0): Booker has described himself as "a supporter of Israel well before I was in the United States Senate". <https://en.wikipedia.org/wiki/Political_positions_of_Cory_Booker#Israel>

**Alexandria Ocasio-Cortez**

Score -5.0 (Condition or limit aid −10 … +10 Back Israel), from votes.

1. **Voting record** (-6.0): Voted no on a standalone military aid bill for Israel (Apr 2024). <https://voteview.com/rollcall/RH1180870>
2. **Sponsored bill** (-6.0): Sponsored 1 bill on Israel and Gaza. <https://www.congress.gov/bill/117th-congress/house-joint-resolution/49>
3. **Reported** (-6.0): She has called Israel's subsequent assault on Gaza and the Gaza Strip famine a genocide and advocates halting weapons transfers to Israel because of it. <https://en.wikipedia.org/wiki/Alexandria_Ocasio-Cortez#Israel–Palestine>

**Mark Kelly**

Score 2.0 (Condition or limit aid −10 … +10 Back Israel), from votes.

1. **Voting record** (-6.0): Voted yes on advancing a resolution to block an arms sale to Israel (S.J.Res. 32, Apr 2026). <https://voteview.com/rollcall/RS1190739>
2. **Cosponsored bill** (+2.0): Cosponsored 4 bills on Israel and Gaza, including the Abraham Accords Cybersecurity Cooperation Act (2023). <https://www.congress.gov/bill/118th-congress/senate-bill/1777>
3. **Reported** (+6.0): They have a right to defend themselves, and I will always support Israel's right to exist as a successful and prosperous nation. <https://en.wikipedia.org/wiki/Mark_Kelly#Israel>

### 4. Spot-check of quotes for wrong tags

Tags now say where an item came from (Voteview, Congress.gov records, official site, Wikipedia), so a tag cannot be
wrong about that. What can go wrong is the filing (a quote under the wrong issue) and the sign of a text score. I
read every quote the app shows for five candidates who depend on quotes: Newsom, Buttigieg, Whitmer, DeSantis and
Trump. That is 139 quotes, 114 of them scored.

| | First pass | After three rounds of rule fixes |
|---|---|---|
| Filed under the wrong issue, or someone else's view, or boilerplate | 5 | 0 |
| Wrong sign on a scored quote | 17 of about 110 | at least 6 of 114 (about 5%) |

Fixed along the way: "sought to end capital punishment" read as support for it; "anti-sanctuary city bill" read as
support for sanctuary cities; "extending the Patriot Act" read as "ending" it; "to endorse" read as "to end"; a
mention of deportation read as support for it; "hawkish response to gerrymandering" filed under War; "Twenty-second
Amendment" read as "Second Amendment"; legal boilerplate from a campaign site quoted as a stated plan; critics'
views quoted as the candidate's. Each is now a regression case in `engine/tests/test_issue_evidence.py`.

Still wrong in that sample, as far as I found (the first pass was a full read; after the fixes I re-read the changed
lines and the scores, not all 139 again). All are text scores on people whose record in Congress is thin or absent:

- Newsom, Religion, gender & schools: "opposed Proposition 8, the ballot initiative to reverse…" scores as opposing
  same-sex marriage (a double negative more than 140 characters apart).
- Newsom, Israel & Gaza: a critic-voiced sentence from his article ("refuses to acknowledge…") scores toward limiting aid.
- Whitmer, Health care: "spoke against single-payer… but supports federal Medicare for All" scores as market-based.
- DeSantis, Crime: "supported moves to end jury unanimity for death penalty cases" scores as reform.
- Trump, Climate: "promised to rescind… regulations… to limit carbon emissions" scores as cutting emissions.
- Trump, Guns: "reversed some of his positions…, calling for the expansion of gun rights" scores as gun limits.

That is the ceiling of phrase rules on long sentences, and it is why votes and bills outrank them. For the 15 members
of Congress these errors do not reach the score on any issue where they have a vote.

## Things the run turned up

- **Wikipedia allows 10 requests a minute per IP** for a client with no contact details in its User-Agent (200 with a
  contact URL or email). The installed app was hitting that limit on its own rebuilds. Wikipedia requests are now
  spaced 7 s apart.
- **The HTTP cache never served Wikipedia API pages.** The shared session kept Wikipedia's cookies, Wikipedia answers
  with `Vary: Cookie`, so each cached page stopped matching and was fetched again on every run. The session now
  refuses cookies. A rebuild of all 34 profiles from cache went from about 19 minutes to 3 seconds.
- **Congress.gov's demo key allows about 10 requests an hour**, so bills come from GovInfo's bulk files instead.

## Known gaps

- 19 of 34 candidates never served in Congress. They show quotes and "No congressional voting record"; 137 cells
  still rest on text rules.
- Bills cover the 116th Congress onward (2019). Walz and DeSantis left the House in 2019, so they have votes but no
  bills. Emanuel left in 2009 and has neither.
- Official websites: 27 candidates list one on Wikidata, but only 3 gave usable quotes (Ocasio-Cortez 8, Khanna 4,
  Talarico 1). Most are campaign front pages with no issues page, some return 403 or 404 to scripts, and all of
  those are skipped quietly. This source helped far less than the plan hoped.
- Vance has anchor votes on only 4 issues (he served one Congress); bills and quotes fill the rest.
- House amendment votes (for example the NDAA topline amendments) are not on the anchor list because Voteview gives
  them no description to check against.
