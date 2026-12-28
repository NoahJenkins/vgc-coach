# VGC Coach Instructions

## Repo Purpose

`vgc-coach` is a shared VGC coaching skill-and-eval workspace for Pokemon Champions.

This repo is for building, testing, and hardening reusable coaching skills, not for shipping a finished end-user app first.

The main product surface is the shared skill layer under `skills/`, supported by fixed eval cases, rubrics, runtime adapters, and thin discovery wrappers for supported runtimes.

## Product Direction

Optimize for:

- current-format research accuracy
- practical team-building help
- matchup and lead planning
- replay-based feedback loops
- disciplined evaluation of skill quality

Do not optimize for:

- verbose but weak advice
- stale meta claims presented as current
- fake legality, usage, or matchup certainty
- runtime-specific rewrites of the same coaching logic

## Design Context

### Users

The website should primarily optimize for VGC players who want practical help preparing for Pokemon Champions: building teams, checking the current meta, planning leads, reviewing games, and understanding whether AI-generated advice is trustworthy. Developers and contributors are a secondary audience; the site can support them, but player clarity comes first.

### Brand Personality

The brand should feel practical, strategic, and competitive. It should communicate confidence through useful specificity, not hype. The interface and copy should make VGC Coach feel like a disciplined prep tool that helps players make better decisions under current-format constraints.

### Aesthetic Direction

Future visual direction is flexible, but it should preserve the established product voice: open-source coaching workspace, shared coaching logic, current format rules, fixed test cases and rubrics, and support tools. The current site uses a warm, tactical light-mode direction with strong headings, compact tool cards, and source-accuracy language; future work may evolve that look while keeping the experience clear, competitive, and grounded. Support both light and dark mode for future site work.

### Design Principles

- Prioritize VGC player tasks over contributor architecture when shaping the public site.
- Make source accuracy, legality, and uncertainty visible without turning the UI into documentation.
- Keep copy practical and repo-aligned; do not over-stylize the language or drift into generic AI-product hype.
- Use bold visual hierarchy for scanning, but keep controls, install paths, and coaching tools easy to compare.
- Design light and dark themes as first-class modes, with accessible contrast and reduced-motion behavior preserved.

## Canonical Source Of Truth

- `skills/` is the only canonical editable source for shared coaching skill behavior.
- `plugins/` contains generated distribution artifacts and is not a hand-edited source tree.
- `.agents/skills/` is the Codex discovery layer and should stay thin.
- `.claude/skills/` is the Claude Code discovery layer and should stay thin.
- `.opencode/skills/` is additive runtime support and should stay thin.
- `.agents/plugins/marketplace.json`, `.claude-plugin/marketplace.json`, and the repo-root `package.json` are generated distribution metadata.
- `docs/runtime/*.md` is where runtime-specific behavior and limitations belong.
- `docs/skills/` holds shared references and examples that support the canonical skill packages.
- `data/fixtures/` and `data/rubrics/` are the validation layer for judging skill quality.

Do not fork shared skill logic into runtime-specific copies unless a real runtime limitation forces it.

## Runtime Support

- Codex is the primary runtime for this repo.
- Claude Code is supported through a thin adapter over the same shared skill packages.
- OpenCode support exists as an additive adapter layer and should not drive the repo structure.
- Runtime-specific wrappers should point back to shared skill packages instead of duplicating them.
- Shared repo rules belong here in `AGENTS.md`; runtime-specific exceptions belong in `docs/runtime/`.

## Skill Change Rules

- Keep shared coaching logic runtime-neutral whenever possible.
- Preserve the output contracts defined in each `SKILL.md` unless the change intentionally updates that contract.
- Regenerate packaged plugin artifacts after shared-skill or runtime-doc changes instead of editing generated plugin copies by hand.
- When a skill depends on current format, legality, or meta state, verify those claims live before presenting them as current.
- Prefer official rules sources over community sources.
- Use community sources for trends, usage, and archetype interpretation only after format truth is locked.
- Label inference clearly when it is not directly sourced.
- Do not invent legality, usage, matchup, or calc facts.

## Validation Expectations

- A skill is not improved just because it reads better.
- Validate skill changes against the relevant fixed eval cases under `data/fixtures/evals/`.
- Use the matching rubric under `data/rubrics/` when judging whether the behavior actually improved.
- If a change affects runtime support, also verify the relevant discovery layer and runtime docs still match reality.
- If exact-browser calc behavior is involved, preserve the current limitation honestly: v1 exact support is only for damage, KO, and survival; speed guidance remains assumption-framed unless a verified exact backend exists.

## Current Priority

The current MVP priority remains:

1. `vgc-meta-research`
2. `vgc-team-builder`
3. `vgc-team-audit`
4. `vgc-lead-planner`
5. `vgc-battle-review`

Support skills and calc tooling should reinforce those core skills rather than pull the repo into separate product directions.

## Working Style In This Repo

- Prefer edits that strengthen the shared skill packages over runtime-local workarounds.
- Keep runtime glue thin and isolated.
- Keep repo docs factual and aligned with the live tree.
- Treat `README.md` as the stable repo overview, not the full operating manual for each skill.
- When documenting current capability, describe what the repo actually supports today and keep future work clearly framed as future work.
- Read GitHub data about many pull requests or runs with one `gh pr list --json` or `gh run list --json` call, or one GraphQL query. Do not loop `gh pr view` or `gh api` over them: each call takes about half a second.

## Review guidelines

- Pull requests from `automation/regulation-watch/*` merge without a person. Compare every date, rule, timer, Pokemon, and Mega Evolution they add with the official page text they commit under `data/official-evidence/`. A fact that text does not state, or states differently, is a P1. `battle_mode: doubles` and `rules_version` are repository conventions; they are a P1 only when presented as verified.
- Pull requests from `automation/regulation-watch/refresh-*` record that the workflow fetched the official pages again and found them identical to `data/official-evidence/`. They may change only `fetched_at` and `verified_on` in the current snapshot, and the dates in `site/src/generated/trustData.ts` that follow from them. Any other change, or dates that do not agree with each other, is a P1. The new fetch time has no other evidence in the diff; that alone is not a finding.

## Agent pull requests

Mode: auto-merge

Finished work in this repository is a merged pull request. Use the `ship`
skill in `docs/maintenance/ship/` for every change. This rule replaces any
general instruction to stop at a local change.

Merge or queue a merge only when the required checks pass and Codex is clean on
the exact head commit. The `ship` skill says how to check.

A merge to `main` deploys the site to production on Vercel. This mode permits
that deploy. It does not release the plugin. Plugin releases start by hand.

Branches named `ci/**` and `dependabot/**` get no Vercel preview, so their pull
requests have no Vercel check. Do not wait for one: `site-build` still builds
the site. On every other branch, the Vercel check must pass before a merge.
Use a `ci/` branch only when the change cannot alter the built site. The build
reads only `site/`, so a change to any file there needs another branch name.
That includes `site/src/generated/trustData.ts`, which changes when the source
registry or the current regulation snapshot does.
