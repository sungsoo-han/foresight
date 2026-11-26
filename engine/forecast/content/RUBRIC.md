# How dots are placed: the compass scoring rubric

Each candidate's position on the compass is an **estimate**. Every one of the 12 issue stances gets two scores
from −10 to +10:

- **Economic (x):** −10 = far left (state-directed economy, large redistribution) … +10 = far right
  (minimal state, deregulation, low taxes).
- **Social (y):** −10 = libertarian (personal liberty, limits on state power) … +10 = authoritarian
  (state power over personal choices, security over liberty).

A stance that says nothing about an axis scores **0 (centre) on that axis only when the stance is clearly
centrist**; otherwise that axis is left **blank (null)** and does not count. A stance of "No clear public position
yet" scores null on both axes.

**Dot position** = the average of a candidate's non-blank scores on each axis. For people who served in
Congress, the economic position is blended half and half with their voting record:
`x = 0.5 × rubric average + 0.5 × (DW-NOMINATE dimension 1 × 10)` (Voteview; −1 liberal … +1 conservative).

**Uncertainty ring:** radius = `base / sqrt(number of scored issues)`, doubled for stances marked *inferred*
(not a stated plan or a voting record). A thin record gives a big ring.

## Confidence tags

| Tag | Meaning |
|---|---|
| Stated plan | The candidate has published or clearly stated a policy (campaign site, bill they wrote, formal speech). |
| Voting record | Inferred from how they voted or what they signed into law. |
| Inferred | Our reading of their statements, party and record; least certain. |

## Anchor examples per issue

Scores are anchors; similar positions get similar scores. The examples in **bold** come from the build spec.

### Taxes & spending (`tax`)
| Position | Econ | Social |
|---|---|---|
| Wealth tax, sharply higher taxes on billionaires and corporations | −6 | null |
| **Raise top income tax rates** | **−4** | null |
| Raise taxes only on very high earners, expand family credits | −3 | null |
| Keep current rates, target loopholes | 0 | null |
| Extend the 2017/2025 tax cuts | +4 | null |
| **Cut the corporate tax rate** | **+5** | null |
| Flat tax / abolish income tax | +8 | null |

### Health care (`health`)
| Position | Econ | Social |
|---|---|---|
| **Single-payer (Medicare for All)** | **−7** | null |
| Public option alongside private insurance | −4 | null |
| Strengthen the ACA, cap drug and insulin prices | −3 | null |
| Market-based reforms, price transparency | +3 | null |
| Repeal the ACA, block-grant Medicaid | +6 | null |

### Immigration (`immigration`)
| Position | Econ | Social |
|---|---|---|
| Broad legalisation, fewer detentions | null | −5 |
| Path to citizenship with border funding (comprehensive reform) | null | −2 |
| Tougher border enforcement plus legal pathways | null | +2 |
| End automatic birthright citizenship | null | +6 |
| **Mass deportation program** | null | **+6** |
| Military-led mass removals, suspension of asylum | null | +8 |

### Abortion (`abortion`)
| Position | Econ | Social |
|---|---|---|
| Expand access, public funding | null | −6 |
| **Codify Roe** | null | **−4** |
| Leave it to the states | null | +2 |
| Ban after ~15 weeks nationally | null | +4 |
| **Federal abortion ban** | null | **+6** |
| Six-week ban signed into state law | null | +6 |

### Climate & energy (`climate`)
| Position | Econ | Social |
|---|---|---|
| Green New Deal with jobs guarantee | −6 | +1 |
| Large clean-energy subsidies and mandates (e.g. gas-car phase-out) | −4 | +1 |
| All-of-the-above energy, keep clean-energy credits | −1 | null |
| Expand oil and gas, repeal clean-energy credits | +4 | null |
| Withdraw from climate agreements, end EV rules | +5 | null |

### Guns (`guns`)
| Position | Econ | Social |
|---|---|---|
| Assault-weapons ban, licensing | null | +4 |
| Universal background checks, red-flag laws | null | +2 |
| Status quo | null | 0 |
| Constitutional carry, oppose new restrictions | null | −3 |

Gun control is scored *up* (more state control of a personal choice), and gun-rights expansion *down*. This is
the standard political-compass convention, though it cuts across party lines.

### Trade & tariffs (`trade`)
| Position | Econ | Social |
|---|---|---|
| Labour and climate standards in trade deals; oppose blanket tariffs | −2 | null |
| Free trade, oppose tariffs | +3 | null |
| Targeted tariffs on China | +1 | null |
| **Across-the-board tariffs** | **+2** | **+1** |

Protectionism is scored mildly *right-populist*: it is a state intervention (which would read as "left"
on a pure market scale), but in US politics it is part of the national-populist right's programme. Scoring it
+2 keeps the economic axis consistent with how the parties actually divide, and the +1 social score reflects the
executive power it relies on.

### Foreign policy (`foreign`)
| Position | Econ | Social |
|---|---|---|
| Cut military spending, end foreign interventions | −1 | −3 |
| Multilateral alliances, support Ukraine and NATO | null | 0 |
| Peace through strength, higher defence spending | +1 | +3 |
| America First: skeptical of alliances and foreign aid | +1 | +2 |

### AI & tech (`tech`)
| Position | Econ | Social |
|---|---|---|
| Break up big tech, strong AI regulation | −4 | +1 |
| Targeted AI safety rules, privacy law | −2 | 0 |
| Light-touch regulation, pre-empt state laws | +4 | null |
| **Expand surveillance powers** | null | **+5** |
| Strong privacy, limits on government surveillance | null | −4 |

### Crime & policing (`crime`)
| Position | Econ | Social |
|---|---|---|
| Reduce incarceration, end cash bail | null | −4 |
| **Decriminalize marijuana** | null | **−4** |
| Fund police plus reforms | null | +2 |
| Tough on crime, more police, longer sentences | null | +5 |
| Deploy the National Guard to cities | null | +7 |

### Education (`education`)
| Position | Econ | Social |
|---|---|---|
| Free public college, cancel student debt | −5 | null |
| More funding for public schools and teachers | −3 | null |
| School choice / vouchers for every family | +5 | null |
| Abolish the federal Department of Education | +6 | null |
| State limits on curriculum content (e.g. "divisive concepts") | null | +5 |

### Democracy & institutions (`democracy`)
| Position | Econ | Social |
|---|---|---|
| Expand voting access, ban partisan gerrymandering, ethics reform | null | −4 |
| Ban stock trading by members of Congress | null | −1 |
| Voter ID and stricter election rules | null | +3 |
| Expand presidential power over the civil service | null | +6 |

## Worked example

A senator who backs "raise taxes on the very rich" (tax econ −4), "extend ACA subsidies" (health −3), "codify
Roe" (abortion social −4) and "comprehensive immigration reform" (immigration social −2), with no clear position on
guns: econ average −3.5, social average −3.0. If their DW-NOMINATE dimension 1 is −0.46, the economic coordinate is
`0.5 × −3.5 + 0.5 × −4.6 = −4.05`. Four scored issues → ring radius `base / 2`.
