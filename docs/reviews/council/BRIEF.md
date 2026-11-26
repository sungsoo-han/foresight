# Council brief (round 1)

ForeSight forecasts who wins the next US presidential election (cycle year is a setting, currently 2028). It ships as a Mac app and runs only on free, public data. The owner wants it to act as **a quant for elections**: rigorous, calibrated, many independent signals, transparent about uncertainty.

Model today: P(president) = P(nomination) × P(party wins | nominee). Markets are capped at 20% of the weight. Ranges are the middle 80% of 1,000 simulated runs, plus "someone else". Read: docs/SPEC.md, docs/DECISIONS.md, docs/BACKLOG.md, docs/BACKTEST.md, engine/forecast/config/{sources,weights,structural}.yaml, engine/forecast/model/, engine/forecast/scrapers/, engine/forecast/content/rubric_rules.yaml, engine/forecast/profiles.py, engine/forecast/content/RUBRIC.md.

Current data sources: Kalshi, Polymarket, Wikipedia primary/general polls, Wikipedia approval polls, FRED (GDP, real disposable income per capita), FEC filings, running status (Wikipedia), Wikipedia/Wikidata bios, Voteview DW-NOMINATE, GDELT news volume. Decision Desk HQ is off (paid).

Current issue categories (Issues screen): Taxes & spending, Health care, Immigration, Abortion, Climate & energy, Guns, Trade & tariffs, Foreign policy, AI & tech, Crime & policing, Education, Democracy & institutions.

## Hard constraints (non-negotiable)
- **No AI, ever.** No LLM or AI API at runtime, and no AI-generated content. Stances come from an extractive, rules-only pipeline (keyword/regex rules over source sentences, plus structured data like roll-call votes). Any proposal must be implementable with rules and structured data.
- **Free and public only.** Scraping must be polite: at least 3 s per host (stricter for Wikidata and GDELT), an honest generic User-Agent, and respect for robots.txt and ToS. No RealClearPolling. No paid APIs. A free API key the user registers is fine (FEC and FRED already work this way).
- **Status changes** (who is running) are never applied automatically; the owner accepts them.
- **Roster fully dynamic.** Nothing candidate-specific is hard-coded.
- Keep it maintainable by one person.

## Questions
**Q1. Issue categories.** Which categories should be added, split, merged or renamed? The owner suggests war (hawk vs dove) and religion as examples. For each proposal, define both poles of the axis, where rules-only evidence comes from (roll-call votes, sponsored bills, interest-group scorecards, Wikipedia sections), how well it separates candidates within a party (that's what matters in primaries), and the risk of noisy or wrong tagging. Recommend a final list. Too many categories is also a failure mode.

**Q2. Data sources.** Which additional free, scrapable sources would make the prediction meaningfully more nuanced and better calibrated? Think like a quant: what independent signal does each one add, which model component it feeds (nomination, party-wins, fundamentals, uncertainty and volatility, state-level or Electoral College), its history for backtesting, update cadence, ToS/robots status, and the engineering cost. Also say which modelling upgrades the new data would unlock (for example pollster house effects, state-level simulation, correlated errors, market microstructure). Rank by value ÷ effort. Be honest about sources that look attractive but are traps (ToS, gone stale, leak noise, double counting).

## Output
Write your answer to the file named in your task: at most about 900 words, ranked tables preferred, with no preamble. End with your **top 5 categories to add or change** and your **top 6 sources** in priority order. Read-only: don't edit any file except your output file, and don't commit. You may web-search to verify that sources exist and to check their ToS or robots.txt.
