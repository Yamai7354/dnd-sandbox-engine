# Sandbox RPG implementation backlog

Created 2026-12-26. DND-001–038 are marked Done in this index by Agy's reports. DND-039–062 are the next planned phases. See [World Genesis & Emergence](../world-genesis.md) and [Agent Governance & Autonomous Intelligence](../agent-governance.md).
Source: [architecture](../architecture.md) and [sandbox readiness](../sandbox-readiness.md).
Local Markdown backlog; no Jira/Linear issue creation or external calls.

## Product goal

An original, persistent narrative sandbox where free-form player decisions produce validated, observable world changes. Keep existing rules, KGK/MAR and AI routing where useful; do not confuse narrative suggestions with committed state.

## Execution rules

- Start with DND-001; run each acceptance suite against isolated fixtures. Never mutate a live save during tests.
- Keep a single-player, turn/time-driven first release; no always-on simulation or multiplayer networking requirement.
- Reuse configured services; mock inference for automated acceptance, do not add model calls or cost without explicit approval.
- Fail visibly, preserve player data, keep private world details out of player payloads, and update docs as features land.
- P0 priority means required for a trustworthy showcase; P1 means planned game depth or interface work.
- Phase numbering is order of the proposed roadmap. Dependencies are enforceable prerequisites; independent work may overlap only if explicitly chosen.

## Backlog

### P0 Foundation

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-001](DND-001.md) | Isolate runtime storage and test fixtures | P0 | - | Done |
| [DND-002](DND-002.md) | Bind campaign and world identity to the active session | P0 | DND-001 | Done |
| [DND-003](DND-003.md) | Create authoritative action and turn transaction contract | P0 | DND-001, DND-002 | Done |
| [DND-004](DND-004.md) | Bind manual rolls to pending actions | P0 | DND-003 | Done |
| [DND-005](DND-005.md) | Make save, restore, reset and undo coherent | P0 | DND-002, DND-003 | Done |
| [DND-006](DND-006.md) | Synchronize knowledge graph and semantic memory | P0 | DND-003, DND-005 | Done |
| [DND-007](DND-007.md) | Fix integration drift and hide private world data | P0 | DND-001, DND-002 | Done |

### P1 Playable Game Surface

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-008](DND-008.md) | Define player-visible state and discovery projection | P0 | DND-003, DND-006, DND-007 | Done |
| [DND-009](DND-009.md) | Replace chat-first layout with an immersive scene view | P1 | DND-008 | Done |
| [DND-010](DND-010.md) | Build discovered-world map and travel interaction | P1 | DND-008, DND-009 | Done |
| [DND-011](DND-011.md) | Connect character creation, sheet and inventory UI | P1 | DND-008, DND-009 | Done |
| [DND-012](DND-012.md) | Add quest journal and relationship/consequence feedback | P1 | DND-008, DND-009 | Done |

### P2 Living World

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-013](DND-013.md) | Introduce world time and a bounded simulation scheduler | P0 | DND-003, DND-006, DND-008 | Done |
| [DND-014](DND-014.md) | Model persistent NPC actors, goals and knowledge | P0 | DND-006, DND-013 | Done |
| [DND-015](DND-015.md) | Implement faction strategies and off-screen action | P0 | DND-013, DND-014 | Done |
| [DND-016](DND-016.md) | Resolve threat clocks and delayed consequences exactly once | P0 | DND-013, DND-015 | Done |
| [DND-017](DND-017.md) | Create event-driven quest and opportunity transitions | P1 | DND-012, DND-015, DND-016 | Done |
| [DND-018](DND-018.md) | Ground AI narration in committed facts and player perception | P0 | DND-014, DND-015, DND-016, DND-017 | Done |

### P3 Gameplay Depth

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-019](DND-019.md) | Connect exploration, resources and trade to real actions | P1 | DND-010, DND-011, DND-013, DND-018 | Done |
| [DND-020](DND-020.md) | Resolve encounters and progression with shared mechanics | P1 | DND-011, DND-019 | Done |
| [DND-021](DND-021.md) | Build repeatable original sandbox showcase scenario | P0 | DND-005, DND-009, DND-010, DND-011, DND-012, DND-018 | Done |
| [DND-022](DND-022.md) | Verify end-to-end experience and prepare friend-ready launch | P0 | DND-007, DND-020, DND-021 | Done |


### P4 World Genesis

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-023](DND-023.md) | Define versioned world blueprint and identity contracts | P0 | DND-002, DND-006, DND-014, DND-021 | Done |
| [DND-024](DND-024.md) | Build staged, bounded generator orchestration | P0 | DND-023 | Done |
| [DND-025](DND-025.md) | Generate hierarchical geography and resource constraints | P0 | DND-023, DND-024 | Done |
| [DND-026](DND-026.md) | Generate ecology, equipment and creature mechanics | P0 | DND-024, DND-025 | Done |
| [DND-027](DND-027.md) | Generate settlements, economies and factions from resources | P0 | DND-025, DND-026 | Done |
| [DND-028](DND-028.md) | Populate world actors and initial knowledge | P0 | DND-023, DND-025, DND-027, DND-014 | Done |
| [DND-029](DND-029.md) | Compile and atomically seed generated playable worlds | P0 | DND-023, DND-024, DND-025, DND-026, DND-027, DND-028, DND-005, DND-021 | Done |
| [DND-030](DND-030.md) | Expose world creation and launch experience | P1 | DND-029, DND-009, DND-010 | Done |

### P5 World Emergence

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-031](DND-031.md) | Simulate bounded pre-play history | P0 | DND-029, DND-013, DND-015, DND-016 | Done |
| [DND-032](DND-032.md) | Materialize and compress hierarchical detail without rewriting history | P0 | DND-025, DND-029, DND-031 | Done |
| [DND-033](DND-033.md) | Track lifecycle and provenance of world entities | P1 | DND-026, DND-029, DND-032, DND-006 | Done |
| [DND-034](DND-034.md) | Add subjective claims, memory and belief provenance | P0 | DND-028, DND-031, DND-033, DND-014 | Done |
| [DND-035](DND-035.md) | Propagate information and local reputation | P0 | DND-032, DND-034, DND-015 | Done |
| [DND-036](DND-036.md) | Adapt actor simulation depth to relevance and pressure | P1 | DND-032, DND-034, DND-035, DND-013 | Done |
| [DND-037](DND-037.md) | Derive story opportunities and narration from real world events | P0 | DND-031, DND-034, DND-035, DND-036, DND-017, DND-018 | Done |
| [DND-038](DND-038.md) | Verify generation-to-play and divergent emergent histories | P0 | DND-030, DND-031, DND-032, DND-033, DND-034, DND-035, DND-036, DND-037, DND-022 | Done |

### P6 Agent Governance Foundation

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-039](DND-039.md) | Audit runtime reuse and authoritative state ownership | P0 | DND-003, DND-005, DND-006, DND-013, DND-017, DND-018, DND-038 | Done |
| [DND-040](DND-040.md) | Define versioned agent contracts and typed domain proposals | P0 | DND-039 | Done |
| [DND-041](DND-041.md) | Integrate MAR tool policy, model invocation and commit lifecycle | P0 | DND-040 | Done |
| [DND-042](DND-042.md) | Implement revision-aware world transaction gateway and durable receipts | P0 | DND-040, DND-041 | Done |
| [DND-043](DND-043.md) | Integrate KGK capability scopes and durable projection reconciliation | P0 | DND-039, DND-040, DND-042 | Done |
| [DND-044](DND-044.md) | Dispatch committed events with bounded activation and scheduling | P0 | DND-041, DND-042, DND-043 | Done |
| [DND-045](DND-045.md) | Add typed cross-agent requests and domain-local working records | P0 | DND-040, DND-042, DND-044 | Done |
| [DND-046](DND-046.md) | Connect first vertical slice: event-driven quest and faction operation | P0 | DND-042, DND-043, DND-044, DND-045 | Done |
| [DND-047](DND-047.md) | Verify the governed agent foundation as a whole | P0 | DND-039, DND-040, DND-041, DND-042, DND-043, DND-044, DND-045, DND-046 | Done |

### P7 Creative Domain Agents

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-048](DND-048.md) | Implement Quest Agent and causal opportunity contracts | P0 | DND-047, DND-017, DND-037 | Done |
| [DND-049](DND-049.md) | Implement Faction Agent strategic planning and resource competition | P0 | DND-047, DND-015 | Done |
| [DND-050](DND-050.md) | Implement Character Agent and declarative entity bootstrap | P0 | DND-047, DND-028, DND-033 | Done |
| [DND-051](DND-051.md) | Implement Creature Agent and ecology-constrained population management | P0 | DND-047, DND-026, DND-033, DND-050 | Done |
| [DND-052](DND-052.md) | Implement Story Agent and separate grounded Narrator authority | P0 | DND-047, DND-048, DND-049, DND-050, DND-051, DND-018 | Done |

### P8 Individual Intelligence

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-053](DND-053.md) | Define shared actor cognition profiles and individual ownership | P0 | DND-050, DND-051 | Done |
| [DND-054](DND-054.md) | Implement situated perception and subjective evidence boundaries | P0 | DND-043, DND-053, DND-034, DND-035 | Done |
| [DND-055](DND-055.md) | Implement selective individual reasoning and cognition adapter | P0 | DND-044, DND-053, DND-054 | Done |
| [DND-056](DND-056.md) | Implement persistent intentions, off-screen activity and experiential adaptation | P1 | DND-053, DND-054, DND-055 | Done |

### P9 Emergent World Integration

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-057](DND-057.md) | Enforce creative jurisdiction and expandable world materialization | P0 | DND-048, DND-049, DND-050, DND-051, DND-052, DND-054, DND-032, DND-033 | Done |
| [DND-058](DND-058.md) | Integrate governed agent outcomes with actual player actions and mechanics | P0 | DND-048, DND-049, DND-051, DND-052, DND-055, DND-056, DND-057, DND-019, DND-020 | Done |
| [DND-059](DND-059.md) | Build replayable Noesis intelligent-world showcase | P0 | DND-058, DND-038 | Done |

### P10 Evaluation and Playtesting

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-060](DND-060.md) | Evaluate full-system integrity, replay and fault recovery | P0 | DND-047, DND-058, DND-059 | Done |
| [DND-061](DND-061.md) | Run top-down agent and cognition ablations | P1 | DND-060 | Done |
| [DND-062](DND-062.md) | Prepare opt-in live playtest and operating handoff | P1 | DND-060, DND-061 | Done |

## Phase exit gates

- **Foundation:** isolated data/test harness; actions, rolls, restore/reset and memory consistency verified.
- **Game surface:** the player can create a character, navigate a discovered world, see inventory and consequences, and use free-form play.
- **Living world:** time, faction and NPC actions, delayed consequences and quests change authoritative state and remain visible on revisit.
- **Depth and showcase:** meaningful resources/encounters, two diverging showcase paths, and clean save/resume.

- **World Genesis:** a custom world compiles into playable, validated runtime state without manual seeding.
- **World Emergence:** history, expandable regions, subjective NPC knowledge and consequences survive replay and reload.
- **Agent Governance:** governed quest/faction vertical slice with transactional receipts, scoped knowledge, bounded event activation and recovery.
- **Creative Agents:** distinct domain agents maintain causal records without bypassing mechanics or private actor knowledge.
- **Individual Intelligence:** common NPC/creature cognition interface with persistent local knowledge, selective reasoning and independent activities.
- **Emergent Integration:** player actions, world developments and generated opportunities diverge coherently across saves.
- **Evaluation:** integrated test/replay and ablations, with live inference separately authorized and reported.

## Suggested showcase cut

Prioritize DND-001 through DND-018 and DND-021 for the living-world demo. DND-019/020 add broader game mechanics; DND-022 is the full release gate. DND-021 deliberately does not depend on tactical combat or trade so the living-world experience can be evaluated first.

## Dependency flow

```mermaid
flowchart LR
    F[Foundation 001-007] --> G[Game surface 008-012]
    F --> L[Living world 013-018]
    G --> L
    L --> D[Gameplay depth 019-020]
    G --> S[Showcase 021]
    L --> S
    S --> R[Friend-ready release 022]
    D --> R
    R --> G2[World Genesis 023-030]
    G2 --> E2[World Emergence 031-038]
    E2 --> A6[Agent Governance 039-047]
    A6 --> A7[Creative Agents 048-052]
    A7 --> A8[Individual Intelligence 053-056]
    A8 --> A9[Emergent Integration 057-059]
    A9 --> A10[Evaluation 060-062]
```
