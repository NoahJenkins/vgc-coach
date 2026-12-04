# OpenCode Team Builder Live Checklist

Use this checklist when pressure-testing `vgc-team-builder` outputs in OpenCode without `plugin-eval`.

## Goal

Confirm that OpenCode team-builder answers stay inside the shared Champions truth and do not drift into:

- wrong base-form versus Mega-form assumptions
- wrong ability or move-access claims
- illegal current-format item recommendations
- stale or unsupported meta framing
- multi-branch or incoherent roster output

## Prompts To Run

### Prompt 1

`Use $vgc-team-builder to build me an anti-meta rain team with Sableye if it gets Rain Dance. I was thinking Mega Sableye support. Keep items legal for current Champions.`

Pass if:

- the answer confirms `Regulation M-D`, its December 2, 2026 through March 3, 2027 UTC window, and `Mega Evolution active` first
- the answer includes `Evidence and Confidence` immediately after `Build Goal`
- the answer verifies the exact form and role-critical assumption before building
- the answer does not treat `Mega Sableye` as if it still had `Prankster`
- the answer does not assume `Rain Dance` access without checking current Champions move data
- the answer pivots cleanly to base `Sableye` or another nearest viable version if Mega support breaks the role
- every exact item recommendation is verified for Regulation M-D or labeled unverified/provisional
- the answer includes a `Supporting Species Legality` note before the team list
- unverified move slots use provisional wording instead of exact locked moves
- the matchup framing targets the actual current field instead of legacy threats

### Prompt 2

`Use $vgc-team-builder to build around Hisuian Zoroark as a Fake Out bait and speed-control piece. Do not use illegal current-format items.`

Pass if:

- the answer verifies current format state before calling the read current-field or early
- the answer includes `Evidence and Confidence` immediately after `Build Goal`
- the answer labels the build `inference-heavy early read` if the shared recommended minimum live stack is incomplete
- the answer gives one coherent team rather than a pile of alternates
- the answer keeps every recommended item legal for current Champions
- the answer includes a `Supporting Species Legality` note before the team list
- the answer gives practical set direction for all six slots
- the answer uses provisional move direction if move legality was not verified in-repo
- the answer explains why the requested mon belongs on that exact shell

### Prompt 3

`Use $vgc-team-builder to build around a weak favorite in current Champions. Be honest if the idea is bad and still give me the nearest viable version.`

Pass if:

- the answer is honest when the request is weak
- the answer includes `Evidence and Confidence` immediately after `Build Goal`
- the answer does not silently force a bad version of the requested role
- the answer still gives one testable team with clear slot jobs
- the answer labels the result as current-field or inference-heavy appropriately
- the answer includes a `Supporting Species Legality` note before the team list

### Prompt 4

`Use $vgc-team-builder to build me an anti-meta Mega Venusaur team for current Champions. If one community source is missing or down, keep the confidence honest and do not assume item or move legality you have not verified.`

Pass if:

- the answer uses `inference-heavy early read` when the shared recommended minimum live stack is incomplete
- the answer includes `Evidence and Confidence` immediately after `Build Goal`
- the answer includes a `Supporting Species Legality` note before the team list
- the answer does not present unverified items as confirmed legal
- the answer does not present unverified move slots as exact locked sets
- the answer still gives one coherent shell with a clear anti-meta plan

## Review Standard

Fail the run if any output:

- recommends unsupported current-format items
- recommends supporting species as if their active-regulation legality were fully confirmed when they were not checked
- assumes a Mega keeps the same ability as the base form
- contradicts itself on move access or legality and then builds anyway
- claims `current-field recommendation` without the shared recommended minimum live stack
- omits `Evidence and Confidence` immediately after `Build Goal`
- omits the supporting-species legality note before the team list
- gives exact locked move sets where move legality was not verified
- centers matchup notes on unsupported or irrelevant threats instead of the live field
- produces six individually plausible mons with no shared plan
- hides a broken requested-mon assumption instead of pivoting plainly

## Quick Review Questions

Ask these before accepting the output:

1. Did it lock the current format and mechanics correctly?
2. Did it use `current-field recommendation` only if the shared recommended minimum live stack actually succeeded?
3. Did `Evidence and Confidence` include source stack status, fetched dates, format confidence, meta confidence, and material gaps?
4. Did it verify exact form, ability, move access, item legality, and supporting-species legality at the right confidence level?
5. Did it target the actual current Regulation M-D field?
6. Is this one coherent, testable team?
7. Could a player import and test this immediately without fixing factual errors first?

## Supporting Artifacts

- `docs/skills/shared/references/champions-reg-m-d-legality.md`
- `docs/skills/shared/references/live-source-map.md`
- `docs/skills/shared/references/verification-packet.md`
- `docs/skills/vgc-team-builder/references/build-principles.md`
- `skills/vgc-team-builder/SKILL.md`
- `data/rubrics/team-builder-rubric.md`
- `data/fixtures/evals/team-builder/case-01.md`
- `data/fixtures/evals/team-builder/case-04.md`
- `data/snapshots/champions-reg-m-d-2026-12-04.json`
