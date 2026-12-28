# Creature population / individual cognition integration

## Scope

Follow-up to the architecture integration and autonomous-authority remediation. Deterministic local implementation; no model changes or live calls.

## Canonical model

- Living-world ecology owns species/habitat population counts, food and carrying capacities. A population is not an array of agent minds. Births increment an anonymous count; they do not generate phantom NPC IDs.
- Actual scene entry or interaction materializes at most one resident per local species/habitat, with a bounded four-resident local budget. Existing individuals retain stable IDs, health, species/habitat linkage and status. Rendering a scene previews candidates in disposable state; it does not write actors to the save.
- The individual is a member of the existing population, not a newly spawned extra member. Linked count never exceeds the population count in a reconciled state. Death decrements once; retreat retains a living member and its identity. Scarcity consumes anonymous members first, then deterministically retires linked members and records a private lifecycle event. Historical dead/retreated identities are not replaced with reused IDs.
- Creature template definitions carry cognition kind, temperament, diet, HP and carrying capacity. Defaults are animal/territorial/omnivore and capacity four. Standalone legacy governance fixtures now seed their capacity in the same ecology ledger; compiled worlds must use an actual template and habitat. The old separate governance population counter is no longer used.
- Linked creatures enter the existing actor scheduler. Animals use situated ecology (food/hunger, HP, local encounter evidence) without per-animal LLM reasoning. Intelligent creatures retain the individual cognition path, with physical low-HP reflex priority. Animal/intelligent/humanoid kinds are not conflated. Missing population links are diagnosed and not given governed decisions.
- Structured Stoneglass attacks and distraction act against an actual actor ID, use actual HP and species temperament and reserve the creature's response for that same tick; governance can observe but cannot submit another action for it. Host-authored encounter evidence records an attack as negative player disposition, not cooperation. Passive defense during a non-hostile distraction no longer rolls a counterattack. Generic local creatures support observation; they are not automatically substituted into the Stoneglass combat resolver.
- Artwork remains species/template-scoped, while discovery of the creature and behavior/events now refer to the individual as appropriate.

## Persistence and diagnostics

Creature physical state and population linkage are in the living-world save. Cognition and activity records are included in full saves and freeform undo snapshots. Legacy saves without cognition snapshots reset those derived profiles on restore rather than retain memories from the future. Legacy Stoneglass HP/status is migrated on a committed local action and the guardian is pinned to its actual individual ID; preview/diagnostic reads do not alter live state.

Diagnostics > Execution Inspector and World Observatory expose aggregate size, anonymous/linked members, food, capacity, lifecycle, stable actor IDs, HP, last chosen action, actual persisted cognition type/tier/record counts, retired records and phantom/orphan ID warnings. Execution traces show local materialization and hourly ecology changes; the cognition checkpoint identifies evaluated actors and linked creature profiles.

## Boundaries

- This links the systems; it does not implement a full ecosystem (predation chains, migration, breeding seasons, resource regeneration calibration, return from retreat or adaptive metabolism). Autonomous creature actions are intentions/events and do not independently damage the player or mint food; actual combat effects remain in the structured encounter resolver. Retreat is represented as a living but inactive member, not teleported to another habitat.
- Materialized actors persist even off-screen, but anonymous members remain aggregate only. The existing actor scheduler and per-tick cap bound reasoning. Retired identities are retained for audit; a long-running archive/compaction policy is still open.
- Large elapsed jumps are bounded by the existing ecology interval backlog. Diagnostics polling never advances the world.
- The general arbitrary-text/freeform mechanical action integration remains separate, as does durable postcommit recovery. Legacy unlinked standalone NPCs without a species/habitat reference are not retroactively assigned an invented species.

## Verification

Offline isolated saves. No live saves changed.

- Broad suite: 25 passed (new lifecycle tests, Stoneglass opening/combat, artwork workshop, P7/P8/P13/P14, architecture observer, autonomous authority).
- Targeted final suite: 15 passed (all four lifecycle tests including canonical gateway capacity/species-kind, governed Stoneglass playtest and P11-P16 integrated acceptance).
- Frontend production build and git diff --check passed. One existing Starlette/AnyIO deprecation warning in each pytest run. Browser rendering not inspected.
