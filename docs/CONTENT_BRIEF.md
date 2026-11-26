# Content brief for profile and stance writers

Write neutral, factual, sourced content for the ForeSight app. Today is **Nov 25, 2026**. Facts change: verify
every role and claim against a current source (official site, Senate/House bio, Wikipedia with its citations,
major news outlets). Never rely on memory alone. **Every factual claim needs a source link.**

Files go in `engine/forecast/content/profiles/<id>.yaml` and `engine/forecast/content/stances/<id>.yaml`, where `<id>`
is the candidate's ID from `engine/forecast/config/candidates.yaml`. Use the scoring rubric in `docs/RUBRIC.md`.

## Profile (`profiles/<id>.yaml`), about 200 words of prose in total

```yaml
id: ossoff
status: draft                 # always "draft": Samuel reviews before it becomes "reviewed"
intro: "One sentence: who they are. [1]"
current_role: "U.S. Senator, Georgia"
record: "Two or three sentences on their record. [2][3]"
beliefs: ["3 to 5 short phrases, their own priorities as they state them"]
signature_fights: ["1 to 3 named fights or bills"]
path_to_win: "One or two sentences: the plausible route to the nomination and the presidency. [4]"
biggest_weakness: "One sentence. [5]"
compass_why: "One plain-English sentence on where they sit on the compass and why (no numbers)."
flags:
  never_national_campaign: true     # only if true: never ran for president or VP
  won_swing_state: GA               # two-letter code, only if they won statewide in AZ, GA, MI, NV, NC, PA or WI
  former_nominee: false
sources:
  - {label: "Senate biography", url: "https://..."}
  - {label: "...", url: "https://..."}
last_reviewed: 2026-11-25
```

- `[n]` markers point at `sources` entries (1-based). Put at least one marker in every sentence that states a fact.
- Neutral tone: no adjectives of praise or blame. Weaknesses should be ones widely reported, attributed to the source.
- If a reputable source says they have declined or said they won't run, say so plainly in `record`, with the link.

## Stances (`stances/<id>.yaml`): all 12 issues, every time

Issue keys: `tax`, `health`, `immigration`, `abortion`, `climate`, `guns`, `trade`, `foreign`, `tech`, `crime`,
`education`, `democracy`.

```yaml
tax:
  stance: "One line in plain English."
  plan: ["0 to 3 short bullets, only concrete proposals they have made"]
  confidence: stated_plan       # stated_plan | voting_record | inferred
  links: ["https://..."]        # at least one link unless the stance is "No clear public position yet."
  as_of: 2026-11-25
  econ_score: -4                # −10..+10 from docs/RUBRIC.md, or null if this issue says nothing about the axis
  social_score: null            # −10..+10, or null
```

If nothing is known: `stance: "No clear public position yet."`, `plan: []`, `confidence: inferred`, `links: []`,
both scores `null`. Use `voting_record` when the evidence is votes or laws they signed; `stated_plan` for their own
published plans or clear statements; `inferred` otherwise.

Validate YAML before you finish: `engine/.venv/bin/python -c "import yaml,sys; [yaml.safe_load(open(f)) for f in sys.argv[1:]]" <files>`.
