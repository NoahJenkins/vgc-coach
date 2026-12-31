# Contributing To VGC Coach

VGC Coach is open source under [Apache-2.0](./LICENSE). Focused contributions are welcome.

This repo is a shared coaching skill workspace first. The main goal is to improve reusable skill quality without forking the same coaching logic across runtimes.

## Before You Open An Issue

- use the issue templates under `.github/ISSUE_TEMPLATE/`
- keep reports focused on one bug, gap, or proposal
- do not post secrets or sensitive data in public issues
- read [SECURITY.md](./SECURITY.md) before reporting a vulnerability

## Good Contribution Scope

Prefer small, reviewable changes such as:

- tightening a shared skill contract under `skills/`
- improving supporting references or examples under `docs/skills/`
- strengthening eval fixtures under `data/fixtures/evals/`
- sharpening rubrics under `data/rubrics/`
- correcting repo docs so they match the live tree
- fixing thin runtime adapters when they no longer match the shared skill packages

For larger direction changes, open an issue or discussion first so the repo contract stays coherent.

## Local Development Setup

No setup is needed beyond the [prerequisites](./README.md#prerequisites). On macOS, make sure that `python3 --version` shows 3.11 or newer: the built-in one is too old. `python3 tools/validate.py` uses the current interpreter if it has the pinned packages. If not, it builds one environment in `~/.cache/vgc-coach/`, which every checkout and worktree then shares. Do not create an environment for each checkout.

To run something else with the same packages, such as one test module or a local eval:

```sh
python3 tools/dev_python.py -m unittest tests.test_validate
```

The production site has no third-party packages. Build and preview it with Node 24 or newer:

```sh
node site/build.mjs
python3 -m http.server 4173 --directory site/dist
```

After a build, `python3 tools/check_site_header.py` measures the header in headless Chrome or Chromium at phone, tablet, and desktop widths. Set `CHROME_PATH` if it does not find your browser; on macOS, use the program inside the app, such as `/Applications/Chromium.app/Contents/MacOS/Chromium`. Without a browser, the check is skipped locally and fails in CI.

Page markup lives in `site/src/page.ts`, copy in `site/src/siteContent.ts`, and browser behavior in `site/src/site.js`. The starting theme and the menu button are in `site/public/theme.js`, which runs before the first paint.

## Repo Rules That Matter

- Keep `skills/` as the only canonical editable source for shared coaching logic.
- Keep `plugins/` and marketplace metadata generated. Refresh them with `python3 tools/build_plugins.py build` instead of editing package copies by hand.
- Keep `.agents/skills/`, `.claude/skills/`, and `.opencode/skills/` thin. Do not turn them into separate skill trees.
- Do not add runtime-specific forks unless a real runtime limitation forces it.
- Preserve the output contract in a skill's `SKILL.md` unless the change intentionally updates that contract.
- Do not invent legality, meta, usage, matchup, or calc facts.
- When current-format claims are involved, prefer official rules sources first and label inference clearly.
- When the official regulation set changes, follow [the regulation transition runbook](./docs/maintenance/regulation-transition.md) in a dedicated pull request. The `Regulation Watch` workflow detects changes every Monday and Thursday and opens a Copilot-drafted pull request that merges itself after validation and review.

## Validation Expectations

Run the complete repository validation entrypoint before opening a pull request:

```sh
python3 tools/validate.py
```

The default scope runs every Python test, checks the rendered source registry, checks generated plugin drift, builds the production site, and measures its header. For focused CI-equivalent runs, use `python3 tools/validate.py --scope core` or `python3 tools/validate.py --scope site`.

When you add a regression test, take only the fix out for a moment, run the test, and see it fail for the reported reason. A test that also passes on the old code does not prove the fix. New tests that read or copy a generated package use a fresh build, not `plugins/`: a changed file there could be a link or name a path outside the checkout.

If your change affects skill behavior, validate it against the relevant fixed eval cases and rubric:

- fixtures: `data/fixtures/evals/`
- rubrics: `data/rubrics/`
- standalone eval runner: `python3 tools/dev_python.py tools/eval_skill.py --skill <skill-name> --provider github-token --model claude-sonnet-5.5`
- bounded smoke test: `python3 tools/dev_python.py tools/eval_skill.py --skill <skill-name> --provider github-token --model claude-sonnet-5.5 --case-limit 1 --session-timeout 180`
- local full-suite runner: `python3 tools/dev_python.py tools/full_eval.py --provider github-token --model claude-sonnet-5.5`

Eval runs are local and manual, and each run uses your own Copilot or OpenAI credentials and costs model requests.

Both local runners write `run-status.json`, `result.json`, and `summary.md` into their target artifact directories under `.artifacts/autoresearch/`. The full-suite aggregate report lives under `.artifacts/autoresearch/<date>/full-eval/`.
For local eval commands, `--session-timeout` is an inactivity timeout. Active tool or assistant progress can continue past that window until the runtime hard cap is reached.

- `--skill auto` picks one core skill by date, in rotation.
- Each rubric dimension scores from 0 to 2. Eval sessions have no web access, so a score does not show whether a skill finds current facts.
- Do not rely on the scores of these 17 cases yet. Thirteen ask for a review of material that they do not supply: battle-review 01-03, practice-journal 01-03, team-audit 01-03, source-verifier 02-03, and opponent-scout 01 and 03. Four describe embedded instructions but do not contain any: meta-research 04, opponent-scout 04, source-verifier 04, and team-builder 11.
- `tools/eval_skill.py` and `tools/full_eval.py` clear their target report directory before each run. Each case also writes `research-trace.json`, and full-suite runs write one report per skill under `full-eval/skills/<skill>/`.
- Pass a model that your Copilot account currently offers. Run the same cases before and after a change, review failures by category, and record regressions before you merge. A higher score does not count if invented facts or stale sources increase.

If your change affects runtime support, also verify the matching discovery layer and runtime docs:

- Codex: `.agents/skills/` and `docs/runtime/codex.md`
- Claude Code: `.claude/skills/` and `docs/runtime/claude-code.md`
- OpenCode: `.opencode/skills/`, `.opencode/commands/`, `opencode.json`, and `docs/runtime/opencode.md`

If your change affects packaged installs or runtime metadata, also refresh and verify the generated plugin outputs:

- `python3 tools/build_plugins.py build`
- `python3 tools/validate.py --scope core`

If your change touches exact-browser calc behavior, preserve the current limitation honestly: v1 exact support is only for damage, KO, and survival. Speed guidance is still assumption-framed unless a verified exact backend is added.

## Pull Request Checklist

Before opening a PR:

- keep the change focused and avoid unrelated cleanup
- update docs when behavior or public onboarding changes
- regenerate plugin packages and release notes when changing shared skill content or runtime packaging
- verify any paths and links you touched still exist
- make sure runtime wrapper docs still match the live repo
- explain what changed, why it changed, and how you validated it

By submitting a contribution, you agree that your work will be licensed under the repository's Apache-2.0 license.
