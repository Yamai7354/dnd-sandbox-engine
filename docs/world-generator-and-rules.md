# World Generator, RuleSets & Character Creation

**F3 checkpoint note:** the mounted player-facing creator is now the hash-bound [guided world creator](guided-world-creation.md), with world-specific hero options. The older helper routes below remain mounted and are documented separately; they are not the current primary launch flow.

## Current world setup

```mermaid
flowchart LR
    M[Main menu] --> D[Guided draft or authored starter]
    D --> V[Reviewed or starter-specific blueprint]
    V --> H[Validate world-aware hero or starter equipment]
    H --> DB[(Scoped canonical world)]
    DB --> P[Scene and player projection]
    P --> A[Supported mechanical action or narrative turn]
    A --> R[Rules and authoritative consequences]
    R --> DB
```

## Older world setup routes (helper paths)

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
Character data is persisted under `active_character`. Main play has a Hero panel with sheet and inventory/equipment for the active world; starter and guided creation use different validated setup paths.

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
- Supported scene interactions, trade, equipment, encounter resolution, rest and progression are wired, especially in Stoneglass; see [unified actions](player-action-resolution.md) and [Stoneglass opening](stoneglass-opening.md). The separate standalone encounter endpoint has known time/coverage limitations; legacy generic tactical combat is not a universal scene executor. Defining a meter or a custom item does not make it automatically executable.

## Lorebook

`lorebook.py` handles JSON, SillyTavern dictionary and Markdown heading
imports. The standalone semantic recall helper keeps pinned entries then
reranks with threshold/fallback; the live turn route instead builds a merged
candidate pool and reranks it, retaining all pinned entries. Lore creation
and import may also write KG records. Deletion from runtime lore is not a
guarantee that historical graph records are removed.
