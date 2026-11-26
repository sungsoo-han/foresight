# How dots are placed: the scoring guide

Everything here is done by fixed rules. No AI reads, writes, or scores anything.

## Step 1: each issue gets its own scale

There are 14 issues. Each has two ends, and a candidate's position on it is a score from −10 to +10 between them.
The app shows that score as a small marker, for example `Restraint ──●──── Hawk`.

| Issue | −10 end | +10 end |
|---|---|---|
| Taxes, debt & entitlements | Tax the top, protect benefits | Cut taxes and spending |
| Health care | Bigger public role | Market-based, repeal the ACA |
| Immigration | Legal pathways | Enforcement first |
| Abortion | Abortion rights | Restrictions |
| Guns | Gun limits | Gun rights |
| Crime & policing | Reform, less incarceration | Tougher enforcement |
| Climate & energy | Cut emissions | Expand oil and gas |
| Trade & tariffs | Free trade | Tariffs and protection |
| War & alliances | Restraint | Hawk |
| Israel & Gaza | Condition or limit aid | Back Israel |
| Labor & corporate power | Unions and antitrust | Business-friendly |
| Religion, gender & schools | LGBTQ rights, public schools | Traditional values, school choice |
| Democracy & civil liberties | Open access, limits on surveillance | Stricter rules, security powers |
| AI & tech | Regulate | Light touch |

Religion, gender & schools covers policy positions only. A candidate's personal faith is never used, and the
"Personal life" part of a biography is never quoted.

## Step 2: where a score comes from

Three kinds of evidence can set a score. The strongest kind available wins.

1. **Votes.** For members of Congress, the app reads how they voted on a fixed list of roll calls, each chosen
   because it is about one subject and it split people on that issue. A yes or no counts as 6 points toward one end
   (4 for a milder vote, 8 for the objections to the 2020 electoral count). The score is the average of the votes
   cast. Package bills that bundle several subjects are left off the list.
2. **Sponsored bills.** With no votes on an issue, bills the member sponsored or cosponsored set the score, when a
   bill's title clearly points one way (for example a bill to repeal a war authorization, or to sanction a foreign
   government). A sponsored bill counts twice as much as a cosponsored one. It takes one sponsored bill or two
   cosponsored ones.
3. **Quoted statements.** Otherwise the score comes from sentences quoted from Wikipedia or the candidate's
   official website. Each sentence is checked against a list of phrases. "Medicare for All" scores −7 on Health
   care. "Tax cuts" scores +4 on Taxes. A word such as "opposes" or "voted against" just before the phrase flips
   the sign. A sentence that matches no phrase is still shown, but it is not scored.

Statement scoring is the roughest of the three, which is why votes and bills outrank it. AI & tech uses votes and
bills only.

Two issues keep **sub-scores** so that unlike things are never blended blindly:

- War & alliances: Ukraine, Russia & NATO · China & Taiwan · Iran & Middle East · Military force & budget.
- Democracy & civil liberties: Elections & voting · Surveillance & civil liberties.

Each sub-score is worked out on its own by the same order (votes, then bills, then statements) and shown on its own
line. The issue's overall score is the plain average of the sub-scores that exist, so ten Middle East votes cannot
drown out one China score.

## Step 3: from issue scores to the compass

Each issue moves the dot along one axis, by a fixed share of its score:

| Issue | Economic (left to right) | Social (libertarian to authoritarian) |
|---|---|---|
| Taxes, debt & entitlements | full score | none |
| Health care | full score | none |
| Climate & energy | full score | none |
| Labor & corporate power | full score | none |
| AI & tech | 0.6 × score | none |
| Immigration | none | full score |
| Abortion | none | full score |
| Crime & policing | none | full score |
| Religion, gender & schools | none | 0.8 × score |
| Democracy & civil liberties | none | 0.7 × score |
| Guns | none | −0.5 × score |
| War & alliances | none | 0.3 × score |
| Trade & tariffs | none | 0.15 × score |
| Israel & Gaza | none | none |

- **Economic (x):** −10 is far left (larger public programs, heavier taxes on top earners, stronger regulation) and
  +10 is far right (smaller government, deregulation, lower taxes).
- **Social (y):** −10 is libertarian (personal freedom, strict limits on government power) and +10 is authoritarian
  (stronger government authority and order over personal choice).

Guns runs the other way on purpose: gun limits are more government control over personal ownership, so they move a
dot up, and gun rights move it down. Tariffs lean on broad executive power, so they nudge a dot up slightly; trade
has no economic-axis score because free trade and tariffs are both claimed by parts of the right. Israel & Gaza
does not move the dot at all.

**Dot position** is the average of a candidate's issue contributions on each axis. For current and former members
of Congress, the economic average is then blended half and half with their overall voting record from Voteview:
`x = 0.5 × issue average + 0.5 × (DW-NOMINATE dimension 1 × 10)`.

**No double counting.** DW-NOMINATE is built from the same roll calls the vote list draws on. So when that blend
applies, an issue whose score came from votes counts at half weight in the economic average.

**Uncertainty ring:** candidates with fewer scored issues get a wider ring, and issues that rest only on Wikipedia
quotes count a quarter as much as issues backed by a vote, a bill, or a plan stated on the candidate's own website.
A bigger ring simply means a thinner public record.

## Evidence tags

Each stance shows up to three pieces of evidence, strongest first. The tag says where each one came from.

| Tag | Meaning |
|---|---|
| Voting record | A roll-call vote, from Voteview. The line is built from the vote itself: "Voted no on … (Dec 2018)." |
| Sponsored bill | Bills the member introduced, from Congress.gov records: "Sponsored 14 bills on …, including …". |
| Cosponsored bill | Bills the member signed on to, from the same records. |
| Stated plan | A paragraph quoted word for word from the candidate's official website. |
| Reported | A sentence quoted word for word from Wikipedia. |

Candidates who never served in Congress show "No congressional voting record". Their positions come from quoted
statements and their record in other offices, and they are never given a guessed score.

## Which issues are listed

An issue is listed for a party only when at least three of that party's tracked candidates have a scored position
on it and their scores are not all the same. With both parties showing, an issue is listed if either party passes.
Issues that fail this test are hidden until the record fills in. AI & tech, for example, appears only once bills or
votes actually separate the candidates.

## Example phrases for quoted statements

| Issue | Phrase in the quote | Score on that issue's scale |
|---|---|---|
| Taxes | wealth tax, taxes on billionaires | −5 |
| Taxes | tax cuts, balanced budget | +4 |
| Taxes | flat tax, abolish the income tax | +8 |
| Health care | Medicare for All, single-payer | −7 |
| Health care | public option, Medicaid expansion | −4 |
| Health care | repeal the Affordable Care Act | +6 |
| Immigration | path to citizenship, Dreamers | −3 |
| Immigration | border wall, stricter enforcement | +3 |
| Immigration | mass deportation, end birthright citizenship | +6 |
| Abortion | abortion rights, codify Roe | −5 |
| Abortion | leave it to the states | +2 |
| Abortion | national ban, six-week ban | +6 |
| Guns | assault weapons ban, background checks | −6 |
| Guns | Second Amendment, constitutional carry | +6 |
| Crime | criminal justice reform, end cash bail | −4 |
| Crime | tough on crime, death penalty | +5 |
| Climate | Green New Deal | −7 |
| Climate | clean energy, emissions | −4 |
| Climate | expand drilling, oil and gas | +4 |
| Trade | free trade, Trans-Pacific Partnership | −6 |
| Trade | tariffs, protectionism | +6 |
| War & alliances | non-interventionist, end endless wars, cut aid to Ukraine | −6 |
| War & alliances | sanctions, military aid, support for Taiwan or NATO | +5 |
| War & alliances | hawk, deterrence, "human rights abuses", "threat" | +6 |
| Israel & Gaza | condition aid, ceasefire, Palestinian statehood | −6 |
| Israel & Gaza | stand with Israel, Iron Dome, embassy to Jerusalem | +6 |
| Labor | collective bargaining, PRO Act | −5 |
| Labor | higher minimum wage, antitrust | −4 |
| Labor | right-to-work | +6 |
| Religion, gender & schools | same-sex marriage, LGBTQ rights | −5 |
| Religion, gender & schools | school choice, vouchers | +4 |
| Religion, gender & schools | bans on gender-affirming care, "Don't Say Gay" | +5 |
| Democracy | voting rights, campaign finance reform | −4 |
| Democracy | voter ID, proof of citizenship | +4 |
| Democracy | claims the 2020 election was stolen | +7 |
| Democracy | mass surveillance, Patriot Act | +5 |

## Worked example

A senator voted against a bill to limit Ukraine funding (+6 on Ukraine, Russia & NATO), voted to repeal the Iraq
war authorizations (−6 on Military force & budget), and sponsored several bills sanctioning Chinese officials
(+6 on China & Taiwan). Their War & alliances score is the average of the three sub-scores, +2, and each sub-score
shows on its own line. On the compass that moves the dot up by `0.3 × 2 = 0.6`.

The same senator backs raising taxes on top earners in a quoted statement (Taxes −5) and voted to keep the
Affordable Care Act (Health care −6, from a vote). Because their Voteview score is blended in, the vote-based
health score counts half: the economic average is `(−5 × 1 + −6 × 0.5) ÷ 1.5 = −5.3`. With a Voteview score of
−0.46 (scaled to −4.6), the economic coordinate is `0.5 × −5.3 + 0.5 × −4.6 = −4.95`.
