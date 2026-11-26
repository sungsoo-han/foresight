## How the forecast works

ForeSight gives each contender one number: their chance of being sworn in as president. Until the parties choose
their nominees, the math has two steps, multiplied together:

**Chance of becoming president = chance of winning the party's nomination × chance that party wins with them as nominee.**

Once a party selects a nominee, the first step is settled and only the second remains.

Each step blends three kinds of evidence: **betting markets** (what traders with money on the line expect), **polls**
(what voters say, adjusted for each pollster's quality and lean), and **fundamentals** (presidential approval, the
economy, endorsements, and political standing: the slower forces that have shaped past elections).

## Why it's built this way

- **Blend instead of picking one.** Betting markets react quickly, but they overprice long shots and can swing on thin
  news. Early polls mostly reflect who voters already know. Fundamentals move slowly and miss sudden shifts. Blending
  all three balances out their blind spots.
- **Betting markets never exceed 20%.** Markets move fast and carry useful information, so they belong in the mix, but
  a cap keeps excited trading from taking over the forecast. Presidency-winner market prices are shown beside the model
  for comparison and are never blended in, so markets cannot count twice.
- **Weights follow the election calendar.** Early on, endorsements and favorability carry more weight. Once primaries
  begin, early-state polls and actual votes take the lead. After the party conventions, head-to-head general-election
  polls do most of the work.
- **A range instead of fake precision.** The model runs 1,000 simulated elections with slightly varied weights and
  inputs, then shows the middle 80% of outcomes. Those ranges narrow naturally as Election Day gets closer, and widen
  for a candidate whose market price has been swinging or who is suddenly drawing far more Wikipedia readers.
- **"Someone else" stays on the board.** Early front-runners often fade and late entrants emerge, so the top 10 never
  add up to 100%.
- **Free public data and no AI.** Every source is free and public. Explanations come from fixed rules and hand-written
  templates, so nothing is made up and every point traces back to real data.
- **Built to keep going when a source fails.** If a site goes down or changes its layout, ForeSight keeps the last
  saved numbers, marks that source amber or red, and keeps working.
- **History saved from the start.** Every refresh stores timestamped raw data so trends can be tracked over time.
- **People make the judgment calls.** New names from the betting markets are added provisionally, and changes to who is
  running wait for you to confirm them in Notices.

## Where candidates stand

The Issues and Compass pages are separate from the forecast and never feed it. For each candidate and issue,
ForeSight gathers the strongest evidence it can find and shows up to three items, each tagged with its source:

- **Voting record:** how members of Congress voted on about 130 chosen roll calls, from Voteview.
- **Sponsored and cosponsored bills:** from the Library of Congress records behind Congress.gov.
- **Stated plan:** quoted from the candidate's official website.
- **Reported:** quoted from Wikipedia, including related articles about their positions and time in office.

Votes decide an issue's score when they exist, then sponsored bills, then quoted statements. War & alliances keeps
separate scores for Ukraine, China, the Middle East, and military force instead of blending them. An issue is listed
for a party only when at least three of its candidates have a scored position and they differ. The full scoring
guide is under "How dots are placed" on the Compass page.

## How the weights shift through a cycle

| Who wins each nomination | Before the primaries | Once primaries start |
|---|---|---|
| National primary polls | 30% | 25% |
| Nomination markets | 20% | 20% |
| Endorsements | 15% | 5% |
| Own-party favorability | 15% | 10% |
| Political standing (VP, president-backed, former nominee) | 10% | 10% |
| Early states and results | 5% | 25% |
| Small donors and cash | 5% | 5% |

| Which party wins | Until the conventions | Start of the general election | Final two weeks |
|---|---|---|---|
| Approval and the economy | 30% | 15% | 5% |
| National party mood | 30% | 15% | 0% |
| Party-winner markets | 20% | 20% | 20% |
| 50/50 starting point | 20% | 10% | 0% |
| Head-to-head polls | 0% | 40% | 75% |

Weights shift gradually between these stages using the dates set for the current election cycle. When a signal has no
data yet, its share is split across the remaining signals. You can see the live mix under "Current weights" on the
Forecast page.

## How the settings were tested

Every setting that past elections can test was tested. A value fitted to history replaces the one set by judgment
only if it predicts the elections it was not fitted on better, measured two standard ways (Brier score and log
loss), holding out one election cycle at a time. The data: FiveThirtyEight's poll averages back to 1968, 16 past
nomination races, 60 settled election betting markets, and Wikipedia pageviews since 2015. As of November 2026, none
of the fitted values passed, so the judgment-set values stay:

- **How uncertain the national margin is.** A curve fitted to poll averages since 1968 did better on those averages
  but worse on the model's own early reading. Fitted on 2000 to 2024 alone, it lands close to the current setting.
- **How sharply scores turn into nomination odds.** The fitted value did worse on races it had not seen.
- **How much markets overprice long shots.** The two cycles of settled markets disagreed, so the fitted value did
  worse out of sample.
- **A 24-hour average market price.** The latest price predicted better; averaging over a day mostly lags the news.
- **Name recognition from Wikipedia pageviews.** Pageviews did not match survey measures of who voters know, so a
  survey number, where one exists, or the default still sets how much early polls count.

Two newer sources shape the ranges only and never move a central number: **market depth** (order books and hourly
prices on Kalshi and Polymarket) and **Wikipedia pageviews** (how many people read each candidate's article each
day). The full results, including the settings that failed, are in the project's backtest notes.
