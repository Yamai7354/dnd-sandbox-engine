# NOESIS — Fantasy sandbox release roadmap (P11–P16)

**Date:** 2026-12-27 | **Status:** proposed implementation backlog for AGY (DND-063–DND-090). P0–P10 remain recorded as done in the existing backlog based on prior phase reports; live narration and device playtesting are still unverified. MSR is a separately deferred research project and is not a dependency, integration deliverable, or prerequisite.

**2026-12-28 execution proposal:** [NOESIS finish plan and MSR research handoff](noesis-finish-plan.md) defines the proposed remaining gates, feature freeze and stop conditions. The original phase plan below is preserved as historical scope; do not treat it as an instruction to rebuild completed phases or expand beyond the finish plan once approved.

## Product decision

NOESIS is an original D&D-style fantasy RPG for the player's friend, not a universal environment simulator. Support varied fantasy subgenres, player-authored lore, living worlds, intelligent humanoids and creatures, equipment, trade and exploration. Preserve the existing Stoneglass opening, visual assets, main menu, campaign saves and the optional suggestions button. The game should feel compelling to someone who has no programming knowledge. Do not require every other starter world to be completed to ship the first polished adventure.

## Architecture direction

```mermaid
flowchart TD
    C[Shared fantasy catalog] --> I[Guided creation interview]
    T[Genre templates and fantasy variants] --> I
    U[Player lore / text / optional speech] --> I
    I --> D[Versioned world draft: defined inherited delegated excluded hidden unresolved]
    D --> R[Review and validate constraints]
    R -->|Approved| G[Existing staged World Genesis]
    C --> G
    G --> B[Validated World Blueprint]
    B --> W[Existing world compiler / session store]
    W --> L[Existing living world and governed agents]
    L --> E[Committed events and discovery]
    E --> P[Player-safe projection and visual entities]
    P --> X[Scene reader, map, hero, journal]
    U2[Player action or explicit author request] --> A[Typed authority / validation gateway]
    A --> L
    L --> N[Read-only grounded narrator]
    N --> X
```

**Important:** keep the existing deterministic simulator and use the current mechanical rules. Do not build a universal law compiler, generic real-time runtime, new cognition engine, or MSR adapter. Relevant constraints of a fantasy world (magic presence, technology bounds, species, allowed items, encounter mechanics) should become structured references to supported NOESIS rules and validated at world creation/materialization/runtime. A user can invent content inside those constraints freely; an unsupported new mechanic must be flagged and reviewed, not improvised by narration. No forced archetypes or mandatory plot; random inspiration and delegated completion are supported with an approved spec.

## Data boundaries

- Existing fantasy `catalog.db` is shared reference templates with stable IDs and source provenance; actual node types checked during previous audit: Monster, Item, Weapon, Armor, Magic, Class, Race, Skill, Feat, Condition, Background, Archetype (1,945 entries at audit time). Recheck counts/read-only schema before changes. Expand curated original fantasy vocabulary: material, biome/habitat, culture, profession, settlement, behavior, faction archetype, recipe/magic tradition as appropriate. Avoid bulk invented nonsense, copied protected game assets or lore. Make import/migration isolated, non-destructive, documented. Catalog is not canonical mutable gameplay state.
- Private creator templates may be explicitly reused; world-specific templates and physical instances are isolated. No automatic global promotion, no cross-world mutations by matching names. Template versions pinned for existing worlds; optional updates are explicit. Art registry should use stable entity/type/template provenance rather than prompt text/name alone. Public player projection never enumerates secret content; authoring access distinct from normal player mode.
- `WorldCreationDraft` stores decision status and origins: defined, inherited, delegated, excluded, hidden/discoverable, unresolved. Hidden is known to engine, not displayed to player. Required unresolved decisions block compilation; delegated content validates against rule contracts; excluded fields do not reappear later. Review public summary and explicitly separate private author preview. Never compile an incomplete invalid world by silently switching to fantasy defaults; preserve currently active save on failure.
- Existing NPC cognition and Creature Agent remain distinct from Story/Faction/Quest agents. Keep actor-local knowledge; intelligence profiles adapt perception, goals and activities to species (animal, intelligent creature, humanoid). Do not force a monster attack when it would reasonably flee, defend territory or seek resources. Resolve behavior via shared server-owned mechanics. Never equate narrative text with canonical state.
- Preserve `GovernanceSwitches`, deterministic defaults and role/domain modes. Validate supported switches/dependencies, ensure shadow cannot commit, persist config with save/replay; no switching off revision/inventory/privacy integrity. Live model use opt-in and cost uncertainty visible. No changes to MAR/KGK/MCR/MAP configuration or databases.

## Phase plan

| Phase | Scope | Exit evidence |
|---|---|---|
| P11 DND-063–067 | Runtime baseline, catalog taxonomy and inheritance, fantasy constraints, Genesis compiler expansion | Existing Stoneglass preserved; same seed/spec/catalog snapshot replay; no invalid mixed content; explicit failure on unsupported mechanics |
| P12 DND-068–072 | Adaptive world interview, lore import, review, character creator | Standard/custom/random/novel fantasy flow; questions dynamically derived; missing and excluded distinguished; player can enter valid world with a coherent hero |
| P13 DND-073–077 | Intelligent inhabitants, ecology, activities, resource/faction and encounter depth | Demonstrate persistent ecological/behavior consequences and two legitimate routes in Stoneglass without omniscience or per-entity calls |
| P14 DND-078–080 | Continuous creative authoring, canon validation, switch discipline | Authorized new world objects appear with stable identity; illegal author/actor changes rejected; save/branch consistency and explicit amendments |
| P15 DND-081–086 | Visual polish, asset identity, scene reader, interaction UI, ambience, accessibility and browser QA | First release candidate: complete Stoneglass player journey on desktop/mobile in offline browser fixture; readable short narration and optional suggestions |
| P16 DND-087–090 | Follow-on starter world, data-driven reusable content, regressions and friend handoff | Separate playable starter(s) as capacity permits; truthful launch checklist and opt-in live quality/cost/remote test; first release need not await every expansion |

## Scope discipline and friend-ready milestone

AGY should work through dependencies; after P11–P14 baseline is reliable, prioritize P15 before building five additional story settings. P16 adds one independent additional starter as reuse proof; remaining starters stay clearly labeled previews until individually playable. The user may release Stoneglass alone after its P15 browser gate plus DND-089/090 release verification. Optional live narration and remote play are not checked off until actually performed, authorized and reported. No live model calls or production writes in automated tests; any proposed sound provider/cost must be approved, and no copyrighted content. Use original supplied art; placeholders are acceptable when clearly labeled, including hero portrait at user's preference. Preserve source originals and alternates.

## AGY handoff

Read this document, `docs/tickets/README.md`, individual DND-063–090 ticket files, `docs/agent-governance.md`, `docs/world-genesis.md`, `docs/stoneglass-opening.md` and `docs/artwork-workshop.md`. Read existing source/tests first; implement changes in `E:\ai\dnd` only. Do not start MSR, change sibling repos, redesign into a generic simulator or silently replace established interfaces. Update each ticket, index, phase report, tests and relevant architecture docs with actual commands and results; no invented status. Keep existing uncommitted work. If an assumption or unsupported mechanic blocks safe implementation, record it and ask; do not paper over with prose. Keep phase gates and feature switches; build/verify full systems before optional top-down ablation work. Run isolated full backend suite and production build before final handoff, plus isolated browser tests or explicitly report what could not be visually verified.
