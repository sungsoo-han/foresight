# Backlog (queued work, in order)

## 1. Fully automated candidate profiles: no AI, ever (Samuel, Nov 25, 2026) — DONE (see DECISIONS #27)

**Problem.** Written profiles (bio, beliefs, path to win, weakness, 12 issue stances, compass scores) were drafted by
AI research agents during the build. A candidate who appears later (provisional, from the markets) gets no bio, no
stances, no compass dot, and (bug) no photo or Wikipedia summary, because new names are never matched to a Wikipedia
page. Samuel: profile creation must be part of the pipeline, completely automated, never reliant on an AI model.

**Approach: extractive and rule-based only (quote and cite public sources, never generate prose).**
- **Identity:** resolve every candidate (seed list and new market names) to a Wikipedia page and Wikidata item
  automatically (Wikipedia search API + Wikidata `wbsearchentities`, verified by a "politician/person" type and the
  party from Wikidata P102 matching the market's party). Store `wikipedia_title`, `wikidata_id`, `bioguide_id`
  (Wikidata P1157) on the candidate; low-confidence matches become a notice, not a guess.
- **Photo + summary:** the existing black-and-white portrait pipeline and the Wikipedia lead extract (quoted, cited).
- **Role and record:** Wikidata P39 "position held" (current role = an open-ended position; record = offices with
  dates) rendered with fixed sentence templates, e.g. "U.S. Senator from Georgia since 2021." Cited to Wikidata.
- **Issue stances (12):** extract from the person's "Political positions of …" Wikipedia article (or the
  "Political positions" section of their main article): map section headings to the 12 issues by keyword rules, take
  the section's opening sentence(s) verbatim as the stance, link to the section, confidence "inferred" (or
  "voting_record" when the text cites votes). Missing → "No clear public position yet."
- **Votes for members of Congress:** Voteview DW-NOMINATE (already fetched) plus key roll-call votes from a free
  source (GovTrack / Congress.gov API with a free key) mapped to the rubric's anchor positions → compass scores.
- **Compass scores:** a published keyword-to-rubric table (docs/RUBRIC.md) applied to the extracted stance text;
  scores with low confidence count as "inferred" (bigger ring). No model inference.
- **Beliefs, path to win, weakness:** dropped as free text for automated profiles. Show instead the live, rule-based
  verdict and why-win / why-lose bullets (already automated) plus "Key positions" from the extracted stances.
- **Refresh:** re-run weekly (content freshness: amber after 45 days, red after 90); a changed Wikipedia revision
  re-extracts that person.
- **Existing AI-drafted profiles:** replace them with the automated pipeline's output (keep any text Samuel has
  personally reviewed and marked `reviewed`), so nothing in the app is AI-written. Label automated text as
  "From Wikipedia / Wikidata, quoted" with links.
- **Acceptance:** a brand-new name that reaches 1% in a nomination market gets, within one refresh cycle and with no
  human or AI step: photo, summary, role, record, as many of the 12 stances as Wikipedia states, and a compass dot
  (or an explicit "not enough positions yet").

## 2. Neon review of the Fable UX/motion pass and the source-link + pull-history UI.
