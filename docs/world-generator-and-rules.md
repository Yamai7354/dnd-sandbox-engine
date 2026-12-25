# World Generator, RuleSets & Rule Flexibility

Implementations:
- [`src/core/world_generator.py`](../src/core/world_generator.py)
- [`src/core/ruleset.py`](../src/core/ruleset.py)
- [`src/core/lorebook.py`](../src/core/lorebook.py)
- [`src/core/dm_pipeline_v2.py`](../src/core/dm_pipeline_v2.py)

## Genre-Agnostic World Generator (`POST /api/v2/world/generate`)

Build a complete, playable world from *any* concept — high fantasy, hard
sci-fi station, cyberpunk heist, western horror, or cozy mystery — without
defaulting to medieval swords and goblins.

Request body:
```json
{
  "concept": "Drifting orbital research station with a dead signal",
  "style": "clipped, claustrophobic, tactile",
  "world_id": null,
  "apply_ruleset": true
}
```

One structured `HELPER_MODEL` pass creates and persists:
- A tailored **`RuleSet`** (custom `core_roll`, `combat_style`, `failure_mode`,
  `stakes`, custom **attributes** like `PILOT`/`TECH`, custom **meters** like
  `O2`/`HULL`, and `voice` style) — applied automatically when
  `apply_ruleset=true`.
- **`DirectorNotes`** (starting hub, nearby locations, factions, NPCs, secrets,
  main `story` arc, `side`/`faction` hooks).
- Starter off-screen **`DynamicClock`s**.
- Bespoke **`LoreEntry`** records (world rules, tech/magic, secrets).
- **Custom equipment & threats** projected into `dnd:world:<world_id>`.
- `use_srd_catalog` flag (defaults to `false` for non-fantasy genres).

## Declarative RuleSets (`src/core/ruleset.py`)

5 built-in presets: `dnd_5e_lite`, `narrative_pbta`, `gritty_survival`,
`mystery_horror`, `freeform`. All dice rolls run server-side via
`roll_check()`; players can also propose natural-language rule patches via
`POST /api/v2/ruleset/propose`.

## Decision-Gated Rule Flexibility

Every turn runs a 5th parallel local Decision gate (`rules_fit` on `:8090`,
zero extra cloud tokens). When `rules_fit` returns `False` (pure emotional
beat, narrative transition, or an out-of-genre rule that no longer applies):

- Forced dice rolls are skipped (unless the player explicitly requested one).
- A `RULE FLEXIBILITY` note is injected into the DM's private context so it
  prioritizes natural story flow and player agency over robotic DC checks.
- Defaults to `True` when `:8090` is offline so normal rules stay intact.

## Dynamic World Lorebook (`src/core/lorebook.py`)

Replaces the retired static Obsidian vault. Supports JSON, SillyTavern dict,
and Markdown `## Heading` imports via `/api/v2/lore*`. Recall always includes
`pinned` entries, then semantically reranks the rest via `:8804`
(`min_score=0.25`, falling back to keyword matching only if offline).
