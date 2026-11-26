## How the forecast works

ForeSight gives each contender one number: their chance of being sworn in as president. Until the parties have
chosen their nominees, the math has two steps, multiplied together:

**Chance of becoming president = chance of winning the party's nomination × chance that party wins with them as nominee.**

Once a party has a nominee, the first step is settled and only the second remains.

Each step blends independent kinds of evidence, the way a trading desk prices an asset: **markets** (what people with
money at stake think at that moment), **polls** (what voters say, corrected for each pollster's quality and lean), and
**fundamentals** (approval, the economy, endorsements, standing: the slow forces that have decided past races).

## Why it's built this way

- **Blend, don't pick.** Markets react fastest but overprice long shots and can swing wildly. Early polls mostly
  measure name recognition. Fundamentals are steady but blunt. Each is wrong in different ways, so a blend is more
  reliable than any one.
- **Markets never get more than 20%.** They're useful and fast, but capped so a thin or excited market can't run the
  forecast. The presidency-winner market is shown beside the model for comparison and never blended in, so markets
  can't count twice.
- **Weights follow the calendar.** Early in a cycle, endorsements and favorability matter most; once voting starts,
  early states and results take over the nomination; after the conventions, head-to-head polls take over the party race.
- **A range, not a fake-precise number.** The whole model runs 1,000 times with slightly different weights and
  inputs, and you see the middle 80% of results. Ranges narrow as the election nears.
- **"Someone else" is always on the board.** Early leaders often fade, so the top 10 never add up to 100%.
- **Free data and no AI.** Every source is free and public. Summaries come from rules and hand-written sentence
  templates, so nothing is invented and every bullet links back to the number behind it.
- **Never break on a bad source.** If a site is down or changes its layout, the app keeps the last good numbers,
  turns that source's dot amber or red, and carries on.
- **Save everything from the start.** Every refresh stores timestamped raw numbers. History can't be collected later.
- **People decide what the data can't.** New names from the markets are added provisionally; changes in who's
  running wait for you to accept them.

## How the weights shift through a cycle

| Who wins each nomination | Before the primaries | Once primaries start |
|---|---|---|
| National primary polls | 30% | 25% |
| Nomination markets | 20% | 20% |
| Endorsements | 15% | 5% |
| Favorability in own party | 15% | 10% |
| Status (VP, president-backed, former nominee) | 10% | 10% |
| Early states, then results | 5% | 25% |
| Small donors and cash | 5% | 5% |

| Which party wins | Until the conventions | Start of the general election | Final two weeks |
|---|---|---|---|
| Approval and the economy | 30% | 15% | 5% |
| National party mood | 30% | 15% | 0% |
| Party-winner markets | 20% | 20% | 20% |
| 50/50 starting point | 20% | 10% | 0% |
| Head-to-head polls | 0% | 40% | 75% |

Weights move smoothly between these stages; the exact dates for the current cycle are in the engine's config. When a
signal has no data, its weight is spread over the others: the live mix is under "Weights today" on the Forecast page.
