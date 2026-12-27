# World Generator, RuleSets & Character Creation

## World setup routes

```mermaid
flowchart LR
    Idea["Concept / genre"] --> Start["POST /dm/start"]
    Idea --> Gen["POST /world/generate"]
    Idea --> Pitch["POST /dm/session-zero"]
    Start --> Blueprint["Lightweight blueprint"]
    Gen --> Full["GeneratedWorld"]
    Pitch --> Proposal["Session Zero pitch"]
    Blueprint --> Notes["Locations, factions, NPCs, quests, clocks"]
    Full --> Notes
    Full --> Rule["RuleSet"]
    Full --> Lore["Lore and custom equipment/threats"]
    Notes --> DB[("Runtime DB")]
    Notes --> KG[("KGK world scope")]
    Rule --> DB
    Lore --> DB & KG
    Concept["Character concept"] --> Character["POST /character/generate"]
    Character --> Sheet["PlayerCharacter"]
    Sheet --> DB
```

`POST /api/v2/world/generate` accepts concept, style, optional world_id and
apply_ruleset. A helper generates a structured `GeneratedWorld` with
genre-specific rules, notebook, clocks, lore, equipment and threats.
Its `use_srd_catalog` flag signals a preference, but the active turn route
does not enforce it when adding catalog hints. The world generator writes
contracts into the generated world namespace; the running router's scope
remains the configured world, so mismatched IDs can prevent local recall.
Generation is not a full campaign reset.

`POST /api/v2/character/generate` builds a typed character from a concept
(optionally saves it); `GET /character/archetypes`
lists catalog archetypes, and `POST /character` saves a supplied sheet.
Character data is persisted under `active_character`. Main play shows HP,
death and location, not a full sheet/editor.

## Rules and consequences

`RuleSet` supports five presets: `dnd_5e_lite`, `narrative_pbta`,
`gritty_survival`, `mystery_horror`, `freeform`. It defines dice
systems, attributes, meters, difficulty bands, combat style, failure mode,
stakes, rests and voice. Some of these are declarative prompt/configuration
fields rather than implemented mechanical actions. Rule proposals translate
natural language into a patch; applying it is a separate operation.

- `roll_check()` implements server-side checks against the chosen dice system.
- Decision classifies risk, difficulty, rule fit and advantage; if rules do
  not fit and the player did not request a roll, no check is forced.
- Failed/high-risk checks can cause actual randomized damage; `plot_armor`
  bypasses that damage/death path. Zero HP can mark the character dead.
- The turn snapshot contains character vitals, location, gold/equipped
  summary, clocks and recent mechanic events.
- General inventory actions, economy, tactical combat and rest/progression
  are not wired into the active turn route. Defining a meter or a custom item
  does not make it automatically executable.

## Lorebook

`lorebook.py` handles JSON, SillyTavern dictionary and Markdown heading
imports. The standalone semantic recall helper keeps pinned entries then
reranks with threshold/fallback; the live turn route instead builds a merged
candidate pool and reranks it, retaining all pinned entries. Lore creation
and import may also write KG records. Deletion from runtime lore is not a
guarantee that historical graph records are removed.
