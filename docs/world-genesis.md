# World Genesis & Emergence

Approved direction: evolve the existing genre-agnostic generator into a
world authoring and initialization subsystem; connect it to the existing
living-world simulation. Keep the DM focused on dialogue, adjudication
presentation and narration, not inventing authoritative world state.

## Current integration update (2026-12-28)

P11-P16 add fantasy constraints, guided creation drafts, world-aware heroes, authoring modes, ecology and template inheritance. The generator/launch fixes and acceptance evidence are documented in [P11-P16 remediation](reports/p11-p16-integration-remediation.md). The actual mounted creation and review sequence is in [guided world creation](guided-world-creation.md); template and author authority are in [content ownership](content-authoring.md). The [living world runtime](living-world-runtime.md) is the actual integrated simulation path; the target architecture below remains a design history. The F3 release is frozen; broad historical generation and new universal mechanics are not release follow-up work.

## Historical baseline (P0-P3)

DND-001–022 are marked Done in the existing backlog. The Phase 3 report
records 47 isolated passing tests and a successful client build; this is
reported evidence, not an independently verified live playthrough.

- `world_generator.py` generates a single JSON package containing rules,
  DirectorNotes, clocks, lore and small custom equipment/threat catalogs.
- `showcase.py` manually constructs a playable Saltwind Crossing using
  DirectorNotes, WorldSimulationState, NPCActor, FactionState,
  FactionOperation, QuestRecord, Merchant, MerchantListing, DynamicClock and
  DiscoveryState. This is the integration reference for generated worlds.
- `living_world.py` has deterministic time, actor policies, event budgets,
  faction operations and quest transitions. Current actor knowledge is a
  list of strings; goal policies largely classify textual goals and emit
  general events. The next stage enriches these contracts, not a replacement
  runtime.
- `gameplay_actions.py` handles inventory/trade/rest/encounter primitives.
  Generated items and creatures must be mechanically consumable by those
  systems, rather than just descriptive entries.
- KGK provides durable graph and reference catalog; SQLite owns committed
  gameplay state. Graph and vector views should be derived from that state
  and history, not competing sources of mutable truth.

## Target architecture

```mermaid
flowchart TD
    U["User concept and world scale"] --> A["World design proposal<br/>genre, natural laws, rules"]
    A --> B["Hierarchical geography<br/>environment, routes, resources"]
    B --> C["Ecology, settlements, cultures, trade"]
    C --> D["Factions, population, templates"]
    D --> E["Bounded historical simulation"]
    E --> V["World compiler<br/>validate stable IDs and references"]
    V --> P["Persist immutable genesis snapshot"]
    P --> S[("Authoritative campaign runtime")]
    S --> M["Existing living-world scheduler"]
    M --> S
    M --> H[("Versioned event history / KG projection")]
    H --> K["Actor-local observation and memory"]
    K --> M
    S --> X["Discovery-filtered player view"]
    S --> Y["Director detects opportunities"]
    X --> N["DM narrates committed consequences"]
    Y --> N
    N --> U2["Player acts"]
    U2 --> M
```

AI proposes creative content. The compiler checks and stages it. Valid
mechanics and simulation transitions decide what actually happens. The DM
may suggest an expansion or event; it does not create canon merely by
mentioning it. Reuse the existing action, revision, save and discovery
contracts. No additional sibling dependency or mandatory paid model calls.

## Hierarchical resolution

```mermaid
flowchart LR
    W["World: laws, large regions"] --> R["Region: ecology, trade and territory"]
    R --> L["Settlement: population, services and politics"]
    L --> D["Local: buildings, item instances, NPCs"]
    D -->|Depart / lower interest| C["Compressed working set<br/>durable identity + history retained"]
    C -->|Revisit / new consequence| D
```

All parent entities and macro facts are established before play. Fine
resolution can be generated in advance, or materialized only when required,
from stable parent IDs, world constraints, local facts, deterministic stage
seeds and prior history. An unmaterialized child is not a claim that it
already has a specific unseen layout. Once materialized and committed its
identity and observable facts cannot be silently regenerated. Adjust
simulation detail, not historical truth. Off-screen groups summarize
non-prominent populations; important entities remain identifiable.

## World formation and historical phases

Use a hybrid: the model establishes imaginative conditions, cultural
premises and lawful constraints; deterministic bounded simulation evolves
selected historical state. The pre-play historical simulation may operate
on abstract intervals, not individual turns for every person across
centuries. Store its committed events and resulting state; generated
background lore must not contradict those events. The starting player
encounters tensions that already exist, rather than requiring a prescribed
main plot. Simulation schedules and historical summaries are separate from
active campaign elapsed time.

Proposed illustrative profiles, not hard requirements: local (1 region,
3 settlements), regional (5 regions, 20 settlements), continental (20
regions, 80 settlements). All profiles require explicit finite generation,
work, call and entity budgets; implement small test profiles first.

## Entity templates and instances

```mermaid
flowchart LR
    T["World-scoped template<br/>species, item, actor archetype"] -->|instantiate| I["Stable individual instance"]
    I --> E["Ownership, location, status"]
    E --> H["Versioned lifecycle events"]
    H --> I
    H --> K["Derived knowledge graph"]
```

Equipment and creatures have compatible typed mechanics, not prose-only
stats. Creatures have habitats and constrained population groups; individual
encounters use concrete stable instances. Items can be owned, transferred,
damaged, modified or retired through events. Cultures and industry influence
local templates. Do not force medieval equipment or an SRD catalog onto a
non-fantasy world. Reference catalog may be explicitly opted in.

## Subjective world knowledge

Separate objective facts from the information available to each observer.
Retain actor-local claims, their source/evidence, acquisition time,
confidence and revision; distinguish direct observation, testimony,
interpretation and contradiction. A belief can be wrong without mutating
objective world state. Information can travel if actors interact, share it
and have the opportunity. Interpretations can use a lightweight adaptation
of content/experience/perspective where it helps, not a full MCR runtime for
every person. Keep provenance and physical travel/contact constraints.
Reputation emerges locally through relationships and reports; consolidate
only where a faction actually learns about the event.

## Scope and priorities

First prove a generated world can be compiled, seeded, played, saved and
replayed in the existing engine with no manually scripted scenario. Then
extend history, hierarchical generation and social emergence. No new
always-running background service, real-time multiplayer, or photorealistic
map art requirement. Any live model call needs separate explicit approval
and uses the user's existing configured routing. Do not overwrite a live
campaign or Agy's completed tickets.

See [backlog](tickets/README.md) for implementation stages and acceptance
criteria.
