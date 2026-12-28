# Browser Exactness

## Exact Browser Path

Use the repo-local wrapper for fully specified damage, KO, and survival questions:

`python3 <package root>/tools/browser_damage_calc.py --request-file <json>`

The package root is two levels above the skill folder (`../../` from `SKILL.md`). It is not the user's working directory.

Current v1 backend:

- `agent-browser`
- Pikalytics as the first supported site

The browser path is a support tool, not the user-facing output. Final answers still need to stay decision-first.

## Exact Eligibility

Attempt exact browser execution only when all of these are true:

- the question is about damage, KO odds, or survival
- attacker species is known
- defender species is known
- move is known
- level, nature, item, ability, and spread assumptions are explicit enough to encode honestly
- the spread is legal for the active ruleset

If any of those fail, stay in benchmark-framing mode.

## Request Payload

```json
{
  "calc_type": "damage",
  "move": "Hurricane",
  "attacker": {
    "species": "Pelipper", "ability": "Drizzle", "item": "", "nature": "Modest",
    "evs": {"spa": 32, "spe": 32}, "boosts": {"spa": 1}
  },
  "defender": {
    "species": "Charizard", "ability": "Blaze", "item": "Sitrus Berry", "nature": "Timid",
    "evs": {"hp": 32}, "current_hp_percent": 75
  },
  "field": {"weather": "Rain", "terrain": "None", "format": "Doubles"}
}
```

- `calc_type` is `damage`, `ko`, or `survival`.
- Each side needs `species`, `ability`, `item` (`""` for none), `nature`, and `evs` in Champions stat points.
- Each side may add `level` (default 50), `ivs` (default 31), `boosts` for `atk`, `def`, `spa`, and `spd`, `current_hp_percent`, `status`, `tera_type`, `terastallized`, and `moves`.
- Stat names are `hp`, `atk`, `def`, `spa`, `spd`, and `spe`.
- The tool returns `blocked` and names the input when it cannot use one as given, such as a screen, Helping Hand, or a critical hit. Do not remove such an input to get a number; use benchmark framing.

## Fallback Rules

If the browser path returns `fallback` or `blocked`:

- say exact external verification did not complete
- keep the assumptions list explicit
- continue with the smallest honest benchmark answer that still helps the decision
- do not restate stale or guessed numbers as exact

## Scope Boundary

v1 exact browser support covers:

- damage ranges
- KO odds
- survival thresholds

v1 exact browser support does not cover:

- speed tiers
- browser screenshots in normal responses
- unsupported field mechanics that the wrapper cannot encode safely

For `vgc-team-builder` handoffs:

- exact browser evidence can justify damage, KO, or survival benchmarks inside the final spread notes
- speed benchmarks still stay assumption-framed in v1
- the calc response should stay narrow enough for the builder to synthesize into one final team output
