# Story Director - Turn-Driven Living World

Implementation: `src/core/story_director.py`, `src/api/v2_routes.py`,
`src/core/dm_pipeline_v2.py` and `src/core/memory/hub.py`.

## Genesis and evolution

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

## Boundaries

This is **turn-driven**, not wall-clock autonomous. NPCs have generated
descriptors and can receive distinct speaking-vibe prompts, but no per-NPC
goal execution loop is wired. Quest status and NPC locations are not
systematically transitioned after every turn. A planned consequence is
currently narration steering, not a validated general world-state mutation.
The notebook is prompt-private, not inherently player-safe: debug endpoints
may expose it or graph secrets. See [sandbox readiness](sandbox-readiness.md).

Debug endpoints: `GET /api/v2/dm/director`, `/kg/stats`, `/kg/view`,
and `/diagnostics`.
