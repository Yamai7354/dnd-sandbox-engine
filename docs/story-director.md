# Story Director - Turn-Driven Living World

Implementation: `src/core/story_director.py`, `src/api/v2_routes.py`,
`src/core/dm_pipeline_v2.py` and `src/core/memory/hub.py`.

**F3 checkpoint update:** the Director notebook is a private narrative-planning layer, not the current whole-world simulator. The earlier helper-flow description below is retained as historical behavior; it does not override current scoped world ownership or action execution. See [guided creation](guided-world-creation.md), [living world](living-world-runtime.md) and [causal event distribution](causal-event-distribution.md).

## Current Director boundary

```mermaid
flowchart LR
    Blueprint[Compiled or legacy world context] --> Notes[Private Director notes]
    State[(Canonical living world and player state)] --> Recall[Scoped recall and visible facts]
    KG[(Scoped KG evidence)] --> Recall
    Notes --> Context[Private narrative context]
    Recall --> Context
    Context --> Narrator[DM planning and narration]
    Narrator --> Turn[Validated turn commit]
    Turn --> Tick[Supported time and mechanics]
    Tick --> State
    State --> Events[Committed causal ledger]
    Events --> Story[Governed story and quest proposals]
    Story --> Gateway[Typed gateway]
    Gateway --> State
    Narrator --> Notes
```

The Director can steer narration, track plans and reflect; autonomous actor/quest consequences use the shared living world and governed gateway. The narrative notebook is not player-safe and prose cannot freely invent canonical changes. F2 offline verification and the small causal pilot do not prove long-term coherent emergent plot generation.

## Historical helper flow: genesis and evolution

```mermaid
flowchart TD
    Start["Start Story or Generate World"] --> Blueprint["Helper generates<br/>locations, factions, NPCs, quests, clocks"]
    Blueprint --> Notes[("DirectorNotes in runtime DB")]
    Blueprint --> Graph[("World contracts in KGK")]
    Blueprint --> Clocks[("DynamicClock records")]
    Notes --> Context["Private context for DM"]
    Graph --> Context
    Clocks --> Context
    Context --> Narrate["Player turn / narration"]
    Narrate --> Decide["Local Decision evaluates<br/>location, faction reaction, clock progress"]
    Decide --> Notes
    Decide --> Clocks
    Narrate --> Replan{"Quiet, stalling, shifted,<br/>travel/combat or periodic?"}
    Replan -->|Yes| Reflect["Recall earlier admitted episodes<br/>compact and update plan"]
    Reflect --> Notes
    Replan -->|No| Next["Next player turn"]
    Reflect --> Next
    Next --> Context
```

- `POST /dm/start`: resets character HP/death, generates a blueprint when
  notes are missing or a nonblank world idea is supplied, appends starter
  clocks, sets location and ingests world contracts. Opening narration is
  saved in chat and recorded using the legacy `record_turn` path.
- `POST /world/generate`: builds a full custom ruleset, notes, starter clocks,
  lore and equipment/threat contracts. This differs from the lightweight
  blueprint. It does not recreate the app's existing campaign scope.
- `DirectorNotes` holds premise, arc, locations (including connections),
  factions (goals, secrets, standing), NPCs (location, motives, faction),
  quests (kind, hook, stakes, status), active threads, foreshadowing, beats,
  twists, chapter digests and turn counters.
- During play, KG locality recall adds scene-specific entities to a scratchpad;
  if no local graph context exists, the route falls back to the notebook.
  Chapters can be reranked to four before prompt assembly.
- On every completed narration, local Decision evaluates non-completed
  clocks in parallel; up to two advance one segment. Completion records an
  event; completed clocks are injected as mandatory consequences on later
  turns. There is not yet a separate consumed/resolved flag.
- Location movement is detected only among known notebook locations.
  Mentioned factions can gain or lose standing (bounded -10 to +10) after
  local reaction classification. The updated standing is saved in notes;
  world graph properties are not automatically synchronized by that branch.
- Replan when stalling, quiet, story-shifted, travel/combat or three turns
  since last plan. Reflect on earlier durable episodes, compact eligible
  history, and update threads, foreshadowing, beats and twists. The helper
  returns up to two suggested clock IDs, but the current route discards those
  IDs; the Decision path is the actual ticking mechanism.
- Admission happens after planning, so the latest turn is provided directly
  as text rather than via its newly stored episode.

## Historical boundaries (before living-world governance)

This earlier Director-only implementation was **turn-driven**, not wall-clock autonomous. NPCs had generated
descriptors and could receive distinct speaking-vibe prompts, but did not itself own a per-NPC goal loop. Current NPC/faction authority is documented in the living-world guide above. A planned consequence is narration steering, not a validated general world-state mutation.
The notebook is prompt-private, not inherently player-safe: debug endpoints
may expose it or graph secrets. See [sandbox readiness](sandbox-readiness.md).

Debug endpoints: `GET /api/v2/dm/director`, `/kg/stats`, `/kg/view`,
and `/diagnostics`.
