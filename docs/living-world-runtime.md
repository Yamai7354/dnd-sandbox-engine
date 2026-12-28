# Living world: time, authority and creature lifecycle

Current runtime integration (2026-12-28). Canonical simulation is scoped to a
campaign and world, with the world clock measured in game minutes.

```mermaid
flowchart TD
    ACT["Committed action candidate"] --> T["advance_world_time"]
    T --> E["Due world events and quest/clock consequences"]
    T --> A["Select one actor and faction owner"]
    T --> ECO["Hourly ecology intervals; retain backlog"]
    A -->|Baseline owner| B["Deterministic NPC/faction mechanics"]
    A -->|Governed owner| SLOT["Persist epoch/slot budget"]
    B --> DB[("Living world canonical state")]
    E --> DB
    ECO --> DB
    SLOT --> DB
    DB --> J["Durable postcommit jobs + causal event ledger"]
    J --> DIST["Situated evidence distribution"]
    DIST --> G["Postcommit cognition and one bounded scheduler batch"]
    G --> GW["Gateway: authority, revision and epoch guards"]
    GW --> DB
    G -.-> CMP["Read-only baseline comparison"]
    GW --> OUT["Projection outbox"]
    OUT --> KG["KGK"]
```

The baseline and governed policies do not both mutate the same actor/faction
for the same tick. Baseline ownership is an explicit switch; unavailable,
disabled or shadow governance falls back to baseline. Governed execution
uses the same shared mechanical operations and persisted time-slot limits.
Read-only comparison never applies the hypothetical baseline action.
Diagnostics exposes configured/effective authority, epoch and comparison.

## From population to individual

```mermaid
flowchart LR
    TMP["Compiled species and habitat templates"] --> POP["Canonical aggregate population + food"]
    POP -->|Local presence, bounded| IND["Stable linked NPCActor with species, habitat, HP"]
    IND --> MIND["Individual cognition profile: animal or intelligent"]
    IND --> CARD["Player-visible nearby creature"]
    CARD --> ACT["Validated interaction"]
    ACT --> IND
    ACT --> EVT["Committed typed encounter event"]
    EVT --> MIND
    IND -->|Defeat| POP
    IND -->|Retreat: still counted| POP
    POP -->|Scarcity after anonymous individuals| RET["Linked actor retirement"]
```

Births initially increase anonymous population; local materialization does
not increase that population. Defeat is counted once, retreat retains the
population, and scarcity first consumes anonymous members before retiring
linked individuals. The Stoneglass guardian has stable individual identity;
its legacy progress HP is a compatibility mirror. Read-only scene previews
materialize against disposable loaded state; interaction/travel/tick
persists the actual identity and cognition through canonical state.
Save/restore and undo preserve scene progress and cognition alongside the
living world snapshots.

See [authority remediation](reports/autonomous-authority-remediation.md),
[creature lifecycle evidence](reports/creature-lifecycle-integration.md),
and [architecture audit](reports/architecture-integration-audit.md).

## Remaining boundaries

There is no independent wall-clock driver; diagnostics polling never advances
time. Standalone encounter duration remains undefined. Postcommit governance and narrative memory projection now use the [durable queue](postcommit-runtime.md). The [matched simulation pilot](reports/emergent-simulation-pilot.md) uncovered a missing event propagation path; the [causal event ledger](causal-event-distribution.md) now distributes actual tick and gateway consequences, including local ecology signals, before the continuation completes.
Generic scene affordances are not a complete universal action ontology.
