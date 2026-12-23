# Regulation Transition Runbook

Use this runbook when the official Pokemon Champions regulation set changes, or when `python3 tools/check_format_freshness.py` warns that the current window ends within 30 days.

## Automation

`.github/workflows/regulation-watch.yml` runs Monday and Thursday and on manual dispatch.

- The `watch` job runs `python3 tools/regulation_watch.py check`. It reads the official Pokemon HOME news feed (`https://news.pokemon-home.com/en/json/list.json`), keeps the Pokemon Champions `Regulations` entries, and compares them with `data/official-regulation-feed.json`. It makes no model calls. A new or changed entry opens a `regulation-watch` issue. It also opens an issue 3 days before the official source refresh in section 5 is due, and another once the current regulation window ends within 14 days (or has ended).
- The `draft` job waits for the current regulation window to end before it drafts a newly announced regulation; until then only the issue exists. It runs only for a change that has no draft branch yet and whose issue is not labelled `draft-failed`. If the drafter fails, the job comments on the issue and adds that label so scheduled runs stop paying for new Copilot sessions; fix the cause and run the workflow manually to retry. It fetches the official page and its eligible Pokemon list, runs `tools/draft_regulation_update.py` with Copilot (`COPILOT_GITHUB_TOKEN`; model from the `REGULATION_DRAFT_MODEL` variable, default `claude-sonnet-5.5`), records the feed baseline and the official page text (`data/official-evidence/`), regenerates derived files, and opens a pull request. The drafter runs only a few times a year, so it uses the model that passed the M-B to M-C test transition on the first pass. In that test, `claude-haiku-5.5` and `gpt-6-luna` cost far less per draft but always or sometimes needed the repair pass; set the variable to one of them to lower cost.
- The drafter cannot fetch URLs and can write only the format artifacts in step 2. When its draft passes validation, the job starts the required checks and queues the merge; `review-gate` compares each fact with the committed page text (see Review guidelines in `AGENTS.md`). A draft that fails validation after one repair stays a draft pull request for a person.
- This needs the repository setting "Allow GitHub Actions to create and approve pull requests". Without it, the last step fails after the branch is pushed.
- Each run closes `regulation-watch` issues that no longer apply.
- The watcher reads only `news.pokemon-home.com` and `web-view.app.pokemonchampions.jp`. `pokemon.com` serves a bot challenge to scripts, so it is not used.

When you handle a change by hand, also run `python3 tools/regulation_watch.py check --report <path>` and `python3 tools/regulation_watch.py update-baseline --report <path>` so the watcher stops reporting it.

After the current window ends, the freshness check keeps failing for any change that touches a format artifact (the paths in step 2, listed once in `FORMAT_ARTIFACT_PATTERNS` in `tools/check_format_freshness.py`). Other pull requests, such as Dependabot updates, workflow edits, and site changes, pass `plugin-package-check` with a `::warning`, so automation keeps running until the transition lands. Problems that are not time-based, such as a wrapper routing to a historical legality note, fail every change.

CI opts into this scoping through `FORMAT_FRESHNESS_BASE_REF` (on a pull request, `HEAD^1`, the first parent of the tested merge commit; on a push, the `before` sha). The check diffs `<base>...HEAD` and fails closed when the diff cannot be computed. Running `python3 tools/check_format_freshness.py` locally with no base ref stays strict; pass `--base-ref <ref>` to reproduce the CI scoping. The transition pull request touches format artifacts, so it must be complete before it can pass.

## 1. Confirm The Successor Live

- Find the official announcement for the next regulation set on the Pokemon HOME news page (`https://news.pokemon-home.com/en/list`, Pokemon Champions tab), `pokemon.com`, or the Play! Pokemon news surface.
- Record the exact start and end timestamps in UTC, the publication date, and the canonical URL.
- Record only what the page states: added Pokemon, Mega Evolutions, mechanics, item rules, and timers. List anything it does not state as unverified.
- If no official announcement exists yet, stop. Do not create a successor designation from community sources or from an expected schedule.

## 2. Update The Format Artifacts

Replace `<old>` and `<new>` with regulation ids such as `m-c` and `m-d`.

| Artifact | Change |
|---|---|
| `data/snapshots/champions-reg-<new>-<date>.json` | Add the new snapshot with `temporal_status: current`, the official window, and one official source with an exact `fetched_at`. |
| `data/snapshots/champions-reg-<old>-<date>.json` | Set `temporal_status` to `historical`. Keep the file. |
| `docs/skills/shared/references/champions-reg-<new>-legality.md` | Add the new legality note with `temporal_status: current` front matter. |
| `docs/skills/shared/references/champions-reg-<old>-legality.md` | Delete it, or keep it with `temporal_status: historical` if a fixture still needs it. |
| `docs/skills/shared/references/live-source-registry.yaml` | Replace the `official_regulation` entry: id, URL, `regulation_id`, and `active_window`. |
| `data/official-regulation-feed.json` | Run `python3 tools/regulation_watch.py update-baseline` with a fresh report. |
| `data/fixtures/*-request-v1.example.json`, `data/fixtures/battle-state-v1.example.json` | Move the current `format` or `format_provenance` block to the new regulation. |
| `skills/*/SKILL.md` | Update every link to the old legality note. |
| `.opencode/skills/*/SKILL.md` | Update every link to the old legality note. The freshness check rejects wrappers that route to a historical note. |
| `docs/evals/*-live-checklist.md` | Update the regulation name, window, and snapshot and legality paths. |
| `tests/test_format_freshness.py`, `tests/test_source_registry.py`, `tests/test_ingest_battle_state.py` | Update the checked-in regulation ids, windows, and URLs. |

The official pages do not state these values. They are repository conventions, so put them under a "Repository Conventions" heading in the legality note and say so in the snapshot notes, never under a "Verified" heading:

- `battle_mode: doubles`: this repo coaches VGC, which is played in Doubles.
- `rules_version`: the official page's publication or update date.

Take the eligible held items from the page's linked item list, collected as `eligible-held-items-<id>.json`.

Find the remaining references with:

```bash
git grep -n "reg-<old>\|regulation-<old>" -- ':!plugins' ':!data/snapshots'
```

## 3. Regenerate Derived Files

```bash
python3 tools/render_source_registry_docs.py build
python3 tools/build_plugins.py build
python3 tools/generate_site_trust_data.py build
python3 tools/validate.py
```

Do not hand-edit `plugins/`, `docs/skills/shared/references/live-source-map.md`, or `site/src/generated/trustData.ts`.

## 4. Ship The Transition

- Open a dedicated pull request. Do not push format changes onto a Dependabot branch.
- After merge, bump `VERSION`, run `python3 tools/build_plugins.py build` and `python3 tools/build_plugins.py update-release-notes`, and merge that. Then run the `Plugin Release` workflow by hand from `main`; plugin releases never start on their own. Installed plugins update only when the version changes.

## 5. Between Transitions

The official source entry allows 30 days between fetches. When the public trust panel shows the source as stale, recheck the official page, update `fetched_at` and `verified_on` in the current snapshot, and regenerate the trust data.
