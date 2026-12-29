# Plugin Eval Workflow

Use `plugin-eval` to measure whether skill changes actually improve output quality.

## What To Evaluate

- format correctness
- current-meta accuracy
- practical usefulness
- coherence of recommendations
- failure handling

## Repo Inputs

- `data/fixtures/evals/`
- `data/rubrics/`
- target `skills/*/SKILL.md`

## Recommended Loop

1. Pick one skill to change.
2. Run the fixed eval cases for that skill with `python3 tools/dev_python.py tools/eval_skill.py --skill <skill-name> --provider github-token --model claude-sonnet-5.5`.
3. Review failures by category, not just by score.
4. Update the skill instructions or examples.
5. Re-run the same eval cases.
6. Record regressions before merging changes.

For a bounded smoke test, add `--case-limit 1 --session-timeout 180`. Here `--session-timeout` means inactivity timeout, not total wall-clock time. Pass a model that the Copilot account currently offers; `gpt-5.4` and `gpt-5.4-mini` are no longer available. The examples use `claude-sonnet-5.5`.

## Local Reports

- `python3 tools/eval_skill.py` writes `run-status.json`, `result.json`, `summary.md`, and per-case `research-trace.json` files under `.artifacts/autoresearch/<date>/<skill>/standalone-eval/`.
- `python3 tools/full_eval.py` runs the whole configured local suite by default and writes the aggregate `run-status.json`, `result.json`, and `summary.md` under `.artifacts/autoresearch/<date>/full-eval/`.
- Full-suite runs also write one per-skill report directory under `.artifacts/autoresearch/<date>/full-eval/skills/<skill>/`.
- Both local runners clear their target artifact directory before each run so stale case folders or old success reports do not survive a rerun.
- Each score dimension uses a fixed `0..2` scale, and a grader total that does not match is rejected.
- Evals have no live web access, so a case that needs current facts reports `inconclusive`, not clean.
- `result.json` includes `verification_state`, `research_trace_summary`, and the fixed score scale descriptor so a run can be judged on evidence quality instead of score alone.

## Rule

A skill is not better just because it sounds smoother. It is better when it scores better against fixed cases without increasing hallucination or stale-source risk.
