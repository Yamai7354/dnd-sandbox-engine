# Sandbox RPG implementation backlog

Created 2026-12-26; updated 2026-12-27. DND-001–062 are marked Done in this index based on prior reports. DND-063–090 are planned fantasy sandbox release phases. See [Fantasy sandbox release roadmap](../noesis-fantasy-roadmap.md), [World Genesis & Emergence](../world-genesis.md) and [Agent Governance & Autonomous Intelligence](../agent-governance.md). MSR is deferred and not a dependency.
Source: [architecture](../architecture.md) and [sandbox readiness](../sandbox-readiness.md).
Local Markdown backlog; no Jira/Linear issue creation or external calls.

**Current execution proposal (2026-12-28):** [NOESIS finish plan](../noesis-finish-plan.md) orders the remaining release verification, bounded research and handoff. Once approved by the owner, follow its gates rather than restarting the historical phase sequence; do not mark any ticket done without acceptance evidence.

## Product goal

An original, persistent narrative sandbox where free-form player decisions produce validated, observable world changes. Keep existing rules, KGK/MAR and AI routing where useful; do not confuse narrative suggestions with committed state.

## Execution rules

- Resume with DND-063 for new work; run each acceptance suite against isolated fixtures. Prior Done tickets are historical, not new implementation requests. Never mutate a live save during tests.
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

### P11 Fantasy Content and Genesis

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-063](DND-063.md) | Establish fantasy release baseline and mutation audit | P0 | DND-060, DND-062 | In progress |
| [DND-064](DND-064.md) | Extend shared fantasy catalog and typed question taxonomy | P0 | DND-063 | In progress |
| [DND-065](DND-065.md) | Implement world-specific template inheritance and isolated content instances | P0 | DND-064 | In progress |
| [DND-066](DND-066.md) | Define structured fantasy world constraints and genre templates | P0 | DND-063, DND-065 | In progress |
| [DND-067](DND-067.md) | Connect catalog selection and approved world specs to staged Genesis | P0 | DND-065, DND-066 | In progress |

### P12 Guided World and Character Creation

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-068](DND-068.md) | Create persistent adaptive creation draft and genre branch flow | P0 | DND-066, DND-067 | In progress |
| [DND-069](DND-069.md) | Implement catalog-driven question selection and creative assistance | P0 | DND-064, DND-068 | In progress |
| [DND-070](DND-070.md) | Accept lore Markdown, typed descriptions and optional existing speech input | P1 | DND-068, DND-069 | In progress |
| [DND-071](DND-071.md) | Review approved world plan and create atomically | P0 | DND-067, DND-069, DND-070 | In progress |
| [DND-072](DND-072.md) | Guide world-aware hero creation and launch | P0 | DND-071 | In progress |

### P13 Intelligent Living World

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-073](DND-073.md) | Give creatures ecological identity and population constraints | P0 | DND-065, DND-067 | In progress |
| [DND-074](DND-074.md) | Integrate persistent intelligent NPC and creature behavior into play | P0 | DND-063, DND-073 | In progress |
| [DND-075](DND-075.md) | Unify activities, encounter actions and conditional interactions | P0 | DND-074 | In progress |
| [DND-076](DND-076.md) | Connect regional resources, factions, equipment and crafting | P1 | DND-065, DND-073, DND-075 | In progress |
| [DND-077](DND-077.md) | Prove living Stoneglass ecological and social divergence | P0 | DND-074, DND-075, DND-076 | In progress |

### P14 Continuous World Authoring

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-078](DND-078.md) | Add explicit player versus world-author creation modes | P0 | DND-065, DND-067, DND-074 | In progress |
| [DND-079](DND-079.md) | Harden canon materialization and validated historical supersession | P0 | DND-078 | In progress |
| [DND-080](DND-080.md) | Consolidate host-owned feature-switch manifests and branch-safe changes | P0 | DND-063, DND-079 | In progress |

### P15 Stoneglass Presentation and Gameplay Polish

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-081](DND-081.md) | Bind art to canonical location, NPC, creature and inventory identities | P0 | DND-065, DND-072 | In progress |
| [DND-082](DND-082.md) | Polish immersive short-form scene reader and optional guidance | P0 | DND-072, DND-077, DND-081 | In progress |
| [DND-083](DND-083.md) | Polish tangible inventory, shop and encounter interaction panels | P0 | DND-075, DND-076, DND-081 | In progress |
| [DND-084](DND-084.md) | Add optional original ambient sound and restrained transitions | P1 | DND-081, DND-082 | In progress |
| [DND-085](DND-085.md) | Verify accessible mobile and desktop game navigation | P0 | DND-082, DND-083, DND-084 | In progress |
| [DND-086](DND-086.md) | Deliver isolated Stoneglass release-candidate gameplay run | P0 | DND-077, DND-080, DND-085 | Done (offline RC) |

### P16 Starter Expansion and Friend-ready Release

| Ticket | Title | Priority | Dependencies | Status |
| --- | --- | --- | --- | --- |
| [DND-087](DND-087.md) | Build reusable starter adventure registry and one additional fantasy starter | P1 | DND-067, DND-072, DND-086 | Done (offline RC) |
| [DND-088](DND-088.md) | Plan and progressively enable remaining starter adventures | P1 | DND-087 | Deferred |
| [DND-089](DND-089.md) | Run full release regressions and top-down verification | P0 | DND-086 | Done |
| [DND-090](DND-090.md) | Prepare friend-ready launch and opt-in live playtest | P0 | DND-089 | Offline RC Ready |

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

- **P11:** fantasy catalog constraints, inherited templates and deterministic compile verified.
- **P12:** guided standard/custom/random creation and hero validation complete.
- **P13:** intelligent inhabitants and resource/ecological consequences verified in Stoneglass.
- **P14:** authoring, canon and switch boundaries enforced.
- **P15:** polished Stoneglass playable release candidate with browser validation.
- **P16:** follow-on starter expansion and friend-ready handoff; DND-089/090 may run after DND-086 before optional DND-087/088.

## Suggested showcase cut

Prioritize the existing Stoneglass opening and DND-063–086 plus DND-089/090 for the friend-ready release; additional starters DND-087/088 are expansion, not a blocker. Live inference is optional and remains unverified until explicitly authorized and performed.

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
    A10 --> P11[Fantasy content 063-067]
    P11 --> P12[Guided creation 068-072]
    P12 --> P13[Intelligent world 073-077]
    P13 --> P14[Authoring 078-080]
    P14 --> P15[Stoneglass polish 081-086]
    P15 --> P16[Optional starter expansion 087-088]
    P15 --> REL[Release verification 089-090]
```
