# Codex Runtime

Codex is the primary runtime for this repo.

## Loading Model

- Prefer repo-root `AGENTS.md` as the shared operating contract.
- Keep canonical skill logic in `skills/` so Codex can share the same core content as future runtimes.
- Expose repo-local Codex skills through `.agents/skills/` as a thin discovery layer that points back to `skills/`.
- Package distributable Codex installs through `plugins/vgc-coach-codex/` and `.agents/plugins/marketplace.json`.
- Use web verification for current meta, rules, and recommendations.

## Expected Behavior

- Verify current format assumptions before giving meta or legality guidance.
- Distinguish sourced facts from inference.
- Use repo fixtures and rubrics when validating skill changes.
- `vgc-team-builder` should stay lightweight by default and only enter `battle-ready` mode when the user explicitly asks for spreads, EVs, ladder-ready, tournament-ready, battle-ready, or export-ready output.

## Runtime-Specific Notes

- Codex can combine local repo artifacts with live web verification cleanly.
- `.agents/skills/` should not become a second editable skill tree; keep it as wrappers or symlinks only.
- Keep Codex-specific behavior in this file, not inside shared skill logic.
- In `battle-ready` mode, `vgc-team-builder` should use live common cores and recent top teams as benchmark inputs, then hand narrow spread questions to `vgc-calcs-assistant`.
- `vgc-calcs-assistant` v1 exact support depends on local `agent-browser` plus `python3 tools/browser_damage_calc.py`.
- The current exact backend is Pikalytics for damage, KO, and survival only; speed checks still stay in assumption-framed guidance.
- `export-ready` output is still blocked when named items or moves are not verified by the build legality ledger.

## Install

Build the generated package, list it in your local Codex marketplace, then install it:

```bash
python3 tools/build_plugins.py build
python3 tools/install_codex_plugin.py
codex plugin add vgc-coach-codex@vgc-coach
```

`install_codex_plugin.py` copies the generated package into `~/plugins/vgc-coach-codex` and lists it in `~/.agents/plugins/marketplace.json`. It keeps other plugins in that file. If the file already has another marketplace name, use the `codex plugin add` command that the installer prints.

## Update

Refresh your checkout, rebuild, then reinstall the local package:

```bash
git pull
python3 tools/build_plugins.py build
python3 tools/install_codex_plugin.py
codex plugin add vgc-coach-codex@vgc-coach
```

Codex runs its own copy of the plugin, which only the last command updates.

Restart Codex after updating so the refreshed package is reloaded cleanly.

## Verify

```bash
codex plugin list
```

The list must show `vgc-coach-codex` as `installed, enabled`.
