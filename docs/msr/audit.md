# MSR — read-only source audit

**Date:** 2026-12-27 | **Scope:** NOESIS (`E:\ai\dnd`), MAR, KGK, MCR, MAP | **Method:** local source inspection and read-only catalog SQL; no test suite rerun, no model calls, no state DB writes. Statements below concern the inspected working trees, not a verified release or benchmark.

**Revision note (2026-12-27):** project deferred until NOESIS is finished. The reference audit remains useful evidence, but no migration/integration into NOESIS is assumed or required. Switch contracts, clock drivers and stand-alone evaluation profiles are now primary MSR goals.

## 1. Executive finding

The ecosystem has interfaces for actions, knowledge, cognition and perception, but no independent owner of artificial environmental causality. NOESIS contains candidate mechanisms, coupled to campaign state, RPG rules, quests, discovery, and narration. Reimplement the portable contracts in a standalone runtime; treat NOESIS as a behavioral reference, not a directory to transplant wholesale. Retain the engine's existing playable functionality during development.

## 2. NOESIS source evidence

Paths relative to `E:\ai\dnd`.

| Source and symbol | What exists | MSR disposition |
|---|---|---|
| `src/core/world_blueprint.py:25–43,217–355`, `stable_id`, `WorldLaws`, `WorldBlueprint.validate_integrity` | Versioned stable-ID blueprints, genre, tech/magic, prose custom laws, reference/integrity checks | Reuse concepts; add executable rule compilation, typed parameters and semantic validation. Keep RPG blueprint schema in NOESIS. |
| `src/core/world_genesis.py:46–99,101–360,362+` | Seeded stages, resume state, budgets; keyword genre and small hardcoded content sets | Reference staged orchestration; creative interview and content generation stay consumer-side. |
| `src/core/world_compiler.py:23+`, `compile_blueprint_to_session` | Validates blueprint and translates it to scoped runtime, DirectorNotes, clocks, merchant/discovery state | Reference import transaction, not generic compiler. Replace DirectorNotes coupling with adapters at migration. |
| `src/core/living_world.py:22–98,120–198,280–413` | Typed world events; world time, RNG, pending/resolved events, NPCs, faction operations, quests and tick | Extract time/event/queue algorithms as patterns; move physical state to generic components, goals/beliefs/story to clients. |
| `src/core/world_emergence.py:43,105,150,235,296,336,362` | Preplay history, materialization manifest, entity lifecycle, claims, knowledge spread, tiers, opportunities | Generic lifecycle and bounded materialization useful; subjective claims, tiers and narrative opportunities are not environmental authority. |
| `src/core/gameplay_actions.py:18–177+` | Merchant stock, gold, inventory, equip modifiers, encounter resolution | Conservation/atomic transfer reusable as examples; pricing, gold, D&D damage/XP stay mechanics packs. |
| `src/core/ruleset.py:47,96,191,221,332` | Ruleset schema, checks, patching, prompt formatting, presets | Existing RPG mechanics pack reference, not a universal law engine. |
| `src/core/catalog_db.py:46–198,227+` | SQLite template lookup by category/genre, properties, ID, provenance, KG materialization | Content catalog belongs to NOESIS or future independent content service; MSR accepts validated versioned template snapshots, not DB imports. |
| `src/core/session_store.py:46,108,125,202,222,295,307,464` | World scope, revision/branch generations, locks, scoped keys, reset | Reference isolation and branch semantics; use independent MSR storage and schema. |
| `src/core/governance/contracts.py:56,67,167,181,212,236,403` | Role policies, host context, proposals, causal refs and authority guard | Host-bound action grants, schema and causal refs are patterns; keep creative agent roles and MAR-specific context outside MSR. |
| `src/core/governance/gateway.py:134–341` | Typed gateway, handler result, receipt, event, revision, outbox in local transaction | Reference transaction pattern; make MSR the sole state writer and prove concurrency/fault behavior separately. |
| `src/core/governance/scheduler.py:28,78,84,145` | Deferred agent jobs, dedup, priority aging and caps | Agent scheduling stays MAR/NOESIS; environmental process scheduling uses independent bounded logical time. |
| `src/core/governance/jurisdiction.py:48–130` | Gap filling, established/historical tier and supersession | Adopt semantics with validated existing causal event/authority and atomic transaction, rather than arbitrary dict overwrite. |
| `src/core/governance/cognition.py:33,97,132,157,193,284,314` | Cognition profiles, situated knowledge, reasoner seam, actor activities/adaptation | MCR/NOESIS own internal minds, MSR owns observable activity duration/effects and physical capability. |
| `src/core/governance/domain_agents.py:140–656` | Quest/faction/character/creature/story/actor command handlers | Content/domain logic remains in NOESIS; requests to MSR must use same action interface as player. |
| `src/core/governance/kgk_bridge.py:66,251`, `mar_bridge.py:173`, `integration.py:78,136` | Host-constrained KG and MAR adapters, projection outbox, governance facade | Reuse adapter architecture, do not require either sibling to run MSR. |
| `src/core/player_view.py:24,260,431`, `artwork.py`, `stoneglass.py` | Discovery, player-safe projection, visible route validation, artwork, authored adventure | Entire UI/narration/game presentation remains NOESIS. Generic perception authorization and world snapshot projection are MSR seams, not UI. |

### Catalog reality

The read-only query of `data/catalog.db` returned 1,945 entries, all tagged `fantasy`: Monster 762, Item 357, Magic 318, Weapon 213, Armor 198, Archetype 25, Skill 18, Feat 17, Condition 15, Class 10, Race 9, Background 3. No universal civil, domestic, or sci-fi taxonomy is present in that table. `CatalogDB` can search by genre/category, but staged Genesis does not query it for its fixed ecology templates. Keep genre-specific content, private author catalogs and the guided interview in NOESIS. MSR validates a submitted semantic template; it does not invent or promote catalog entries. A genre is not an executable law.

## 3. Design risks observed in reference code

These are code-inspection findings and test targets, not a claim that the existing acceptance suite is invalid or that a defect was reproduced in production.

1. **Prose laws:** `WorldLaws.custom_laws` is `list[str]`; blueprint integrity checks validate structure and references rather than compile executable truth conditions. MSR must reject unsupported rules before creating a playable environment.
2. **Replay identity:** `living_world.py:23` uses UUID defaults for events even though the state RNG is seeded at lines 120–122. Stable state trajectories do not guarantee identical event IDs. MSR needs deterministic internal IDs and canonical state/event hashes; wall time is audit metadata only.
3. **Idempotency horizon:** `living_world.py:302` retains only 200 action IDs. MSR durable receipt lookup must remain valid across restart and compaction; explicit retention/expiry policy must never allow an old action to silently repeat.
4. **Time semantics:** `advance_world_time` jumps time and processes actor/faction work once per call; two 30-minute calls can cause different results from one 60-minute call. At line 313 the budget applies to scheduled events, not the later actor/faction/clock/quest loops. MSR must establish a logical time quantum and phase/priority semantics; bound all due work or expose explicit backlog, no silent skipped processes. Test partition invariance for equivalent waits without intervening actions.
5. **Concurrency:** gateway stores `self.locks` at line 145, but `submit` at 154+ does not itself acquire it. It reads receipt/revision before handlers. External serialization may protect certain call paths; the local code alone does not prove concurrent safety. MSR commits under transaction-level lock/CAS and tests simultaneous competing submissions in independent connections.
6. **Split writer routes:** `src/api/v2_routes.py:1093–1142,2722–2756,2905–2918,3068–3077` call legacy time/state mutation directly and invoke governance after commit. Preserve those paths pre-migration; post-cutover, require a single MSR writer for owned state (never dual-write MSR and NOESIS representations). Use explicit per-world authority flag and blocked legacy writes.
7. **Provenance:** `jurisdiction.py:77–83,114–130` accepts nonempty event IDs as conditions for mutation and commits independently. MSR must verify the referenced event actually exists in the same branch and authorizes that precise effect, then commit jurisdiction and effects together. A random supplied ID is not authority.
8. **External projection:** KGK and simulation state are distinct stores. Existing durable outbox pattern is a good fit. Do not promise cross-store atomicity or let a knowledge retraction roll back events automatically.

## 4. Sibling audit

Paths below are relative to the named existing project. All are read-only inspection targets.

| Project | Source evidence | Owns / MSR seam |
|---|---|---|
| MAR | `src/agent_runtime/tools/bus.py:29+` (`ToolBus.invoke` validates parameters, capabilities, policies, cancellation, budgets); `policy/engine.py:29`, `budget/run_budget.py:28`, `budget/cancellation.py:31` under that package | Agent run lifecycle, tools, capability grants, delegation, inference cost. Tool adapter offers typed MSR action and receipt query; MAR success means tool invocation succeeded, not necessarily world action accepted. MSR validates effects independently of MAR. |
| KGK | `kernel.py:37,215,245,248,388` (`KnowledgeGraphKernel`, ingest, retract, supersede, scoped query); `retraction/lineage.py:16–86` (`LineageTracker`, premises, dependents) | Knowledge statements, provenance, namespace-visible claims, conflicts and retraction. MSR canonical facts are not inferred from unrestricted KG queries. Project committed events via idempotent outbox to world/branch-scoped namespace; beliefs separately scoped. KGK lineage invalidation can mark derivative statements stale but cannot erase historical environmental events. |
| MCR | `src/mcr/instance.py:128,176,311,426,431` (step, claim, snapshot); `src/mcr/proposals.py:draft, recheck, offer, claim`; `src/mcr/intake.py:receive` | Private cognition, observations, memory, proposals, intentions and outcomes. `proposals.py` explicitly notes that one MCR claim cannot enforce host exactly-once behavior. MSR receipts resolve that external boundary. Feed authorized observations and outcome receipts to each mind; no global state, no forced mental adaptation in MSR. |
| MAP | `src/map_runtime/ports.py:57–107` (source, perception, attention, knowledge and reasoning protocols); `src/map_runtime/contracts.py:91,164,179` (time range, observation, event envelope); `perception.py` | Sensor/media perception and attention, event delivery. Synthetic virtual-world event source can be an optional adapter. MSR determines eligible observation (place, visibility, access, capability); MAP selects/processes observable evidence. Never use MAP attention as canonical reality or pass hidden world metadata. |

## 5. Final ownership matrix

| State or decision | Authoritative owner | Others receive |
|---|---|---|
| Executable environmental laws + versions | MSR | Read-only compatible law metadata |
| Objective existence, location, quantities, time, completed effects | MSR | Scoped events/receipts and authorized projections |
| Intention, subjective belief, desire, private memory | MCR (or client-side deterministic mind) | Actor-approved proposal, never complete private mind |
| Agent permissions, cost and orchestration | MAR/host | Trusted action invocation grant; MSR independently validates action |
| Perception/media processing and attention | MAP / observation client | Eligible sensory evidence, not objective omniscience |
| Knowledge statements, graph search, claim lineage | KGK | Projections sourced from events and observations |
| Genre presets, content, lore, character creator, quests, art, story | NOESIS | Validated templates, action requests, gameplay projection |
| Author permission and private content promotion | Host/NOESIS | Host-bound author command scoped to one environment |

**Boundary clarification:** actual runtime needs/hunger or physical health are observable only according to law and perception rules; subjective sensation, worry or desire belongs to the mind. Social facts (membership, contract or verified interaction) can be environmental; private affinity is cognitive. Generic objectives/deadlines can be a mechanics pack, narrative quest meaning remains NOESIS.

## 6. Verification and limitations

No live services, configurations, credentials, database mutations, external inference or tests were invoked. Existing P0–P10 results (107 tests reported by user) are evidence of NOESIS progress, not proof of MSR properties; all critical properties must be independently tested. Sibling APIs and signatures should be rechecked at adapter implementation and version-pinned then. This audit is a focused source review, not comprehensive security, performance or concurrency certification.
