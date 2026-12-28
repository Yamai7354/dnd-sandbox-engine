# Sandbox Readiness & Game Direction

**Historical assessment:** the table and proposed loop below predate P0-P16.
F3 is closed at `4b04195`; the [release atlas](release-architecture-atlas.md) and [release report](reports/noesis-release-verification.md) supersede this readiness assessment. Do not reopen target milestones on the basis of this historical document.
Do not use them to determine current implementation status. The current
system map is [architecture](architecture.md), action execution is
[player actions](player-action-resolution.md), and the actual living-world
ownership and limits are in [living world](living-world-runtime.md).
The [integration remediation report](reports/p11-p16-integration-remediation.md)
and Architecture diagnostics supersede the older gap list. Independent
wall-clock time, generic scene affordances, full live QA and wider causal story evaluation still need work. The [causal event distribution](causal-event-distribution.md) closes the identified resolved-event propagation gap. See [durable postcommit execution](postcommit-runtime.md) for the recovery implementation.

This is a code review, not a gameplay benchmark. Status means **wired**
(connected in the current route/UI), **partial** (some code available but
missing an end-to-end guarantee), or **proposed** (not implemented).

| Capability | Status | Evidence / boundary |
| --- | --- | --- |
| Free-form story actions and streamed narration | Wired | ChatPanel and v2 turn route |
| Genre and custom world generation | Wired | start/world generate; namespace mismatch risk |
| Real checks, HP, death | Wired | ruleset and turn route; manual result trust gap |
| Named locations and local context | Partial | graph connections and known-location detection; no navigable player map |
| Factions and consequences | Partial | notes standing and threat clocks; no independent faction simulation |
| NPC motives and dialogue | Partial | generated records and narrator voice steering; no individual acting loop |
| Persistent campaign memory | Partial | three-state episodes, Qdrant and compaction; consistency gaps |
| Quests and journal | Partial | generated hooks/status and standalone journal; no systematic objective transitions |
| Character creation | Partial | API and persistence; no complete player-facing creator |
| Equipment, economy, tactical combat | Partial | engines exist; current routes do not expose full mechanics |
| Save / load / reset / export | Partial | runtime subset, not coherent full world restoration |
| Multiple players / worlds | Partial | player IDs and namespace helpers; one active runtime/character and no multiplayer synchronization |
| Always-running world / NPCs | Proposed | no scheduler or independent simulation loop |
| World map, quest log, inventory HUD | Proposed | player-facing game surfaces not implemented |

## Priority findings before extending the game

| ID | Source finding | Effect |
| --- | --- | --- |
| G1 | `v2_routes.py` save/reset uses "character", import writes "character_data", while persistence uses "active_character". Slots omit inventory, KG and vectors. | A save/load/reset may not restore the actual character or world. |
| G2 | `dm/undo` restores only selected rules/clocks, not chat, HP, location, graph or vectors. Damage is persisted before narration finishes. | A failed or undone turn can leave real state behind. |
| G3 | `ChatPanel.jsx` clears loading on the first token, before post-turn work and done. Manual roll result is supplied by client. | Concurrent submissions or repeated checks can produce inconsistent turns. |
| G4 | `world_generate` creates world IDs but the router scope is fixed at startup; `start` can append clocks and world notes without reset. | Switching worlds or restarting can mix content or miss locality recall. |
| G5 | `reset_campaign_and_world` deletes graph rows but does not explicitly clear Qdrant; admission reports the proposal regardless of KG write result. | Stale memory or false saved indicators. |
| G6 | Completed clocks stay in mandatory consequence prompt; faction standings saved in notes but not refreshed into KG. | Repeated catastrophes or contradictory scene state. |
| G7 | DiceRoller calls retired `/api/combat/start`; Vite proxy targets sibling port 8000. | Combat button/dev-mode requests can fail or hit wrong service. |
| G8 | KG view includes secrets, graph routes are unguarded by invite checks, clocks/session also have unguarded reads. | A shared public link is not a player-safe boundary. |
| G9 | Tests importing app use hardcoded live DB; relative data path may resolve differently from launcher vs repo root. | Tests or alternate launch paths risk touching campaign data. |

No runtime fixes were made in this documentation pass. These are observed
source-level issues; severity and actual reproduction still need isolated tests.

See the [implementation backlog](tickets/README.md) for sequenced tickets and acceptance criteria.

## Proposed direction: a world that changes because of player decisions

```mermaid
flowchart TD
    A["Player explores / talks / fights / waits"] --> B["Interpret intent"]
    B --> C["Validate game action<br/>rules + current world state"]
    C --> D["Commit structured consequences<br/>time, resources, relationships, quests"]
    D --> E["Advance interested NPCs and factions<br/>bounded turn/time budget"]
    E --> F["Update world and discovered knowledge"]
    F --> G["Narrate what the player perceives"]
    G --> H["Show playable scene, map, goals, inventory"]
    H --> A
    F --> I["Persistent event history / memory"]
    I --> B
```

Everything in this diagram is a proposed target loop; the current turn
pipeline is documented separately. Keep AI responsible for interpretation,
dialogue, worldbuilding and planning, with validated state transitions
responsible for what actually happens.

Suggested milestones:

1. **Trustworthy foundation:** isolate campaigns, validate roll ownership,
   serialize turn commits, make save/reset/undo coherent. Add regression
   fixtures independent of the live database.
2. **Game surface:** a scene view, discovered location map, character sheet,
   inventory, quest log and relationship feedback that respond to the same
   state as narration. Preserve free-form actions as the central affordance.
3. **Living world:** turn/time-based faction and NPC goals, bounded simulation
   of nearby entities, delayed consequences and a way to observe changes.
   Reuse Director plans, clocks and existing KG locality rather than adding
   an LLM call for every NPC on every turn.
4. **Depth:** meaningful resource use, exploration, progression, trade and
   risk; optional tactical encounters using existing engines where appropriate.

### Demonstration acceptance scenario (proposed)

A friend enters an original generated town, ignores an NPC's request,
travels elsewhere, helps a competing faction, then returns. Their choices
should change the threat clock, faction standing, NPC behavior and reachable
opportunities. The UI should make those changes visible, and save/reload
should preserve them. Replaying from the same save with a different decision
should lead to a different, causally understandable outcome.

This is the proposed milestone that turns convincing prose into a convincing
sandbox game: consequences are inspectable, persistent and playable.
