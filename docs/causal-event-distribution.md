# NOESIS causal event distribution

Implemented 2026-12-28. This is a game-specific extension to the existing
living world, governance and postcommit runtime; it is not an MSR adapter,
general environment compiler or independent clock.

## Ownership and flow

```mermaid
flowchart TD
    A["Validated player action / elapsed-time request"] --> T["Canonical game tick"]
    T --> SC["Due events, NPC actions, faction operations, clocks, quests, ecology"]
    SC --> L["Branch-scoped causal event ledger"]
    A --> P["Neutral activity opportunity (pulse)"]
    P --> L
    L --> Q["Atomic canonical transaction + durable postcommit job"]
    Q --> D["Initial event distribution"]
    D --> N["Situated NPC perception: local or targeted public evidence"]
    D --> F["Faction: own/targeted operation or witnessing member"]
    D --> S["Quest/story: meaningful discoverable events"]
    D --> B["One shared scheduler selection / action budget"]
    N --> B
    F --> B
    S --> B
    B --> G["MAR / validated mechanics gateway"]
    G --> R["Canonical receipt and child events with parent references"]
    R --> C["Consequence distribution: evidence + deferred follow-on jobs"]
    C -->|Next gameplay opportunity| B
    L -.-> I["Diagnostics > Architecture > Causal event distribution"]
    C -.-> I
```

The world tick captures new resolved facts before trimming the 200-entry
display history. Scene interactions also capture quest transitions made
before the tick; travel, wait, rest, narrative turns, encounters and
faction intervention stage their root event. The transaction gateway
captures both handler-appended events and returned consequences in the
same transaction as the proposal receipt. Generated events carry causal
parents and depth. Private operations remain private; observable
mechanical NPC actions do not expose their internal goals.

Aggregate ecology records one local sign of scarcity or increased activity
per changed habitat per tick (not a separate incident for each anonymous
birth/death). Faction resource exhaustion emits a private pause event.
Narrative action root records the committed player attempt, not proof
of an arbitrary narrated effect. Routine wait/rest and neutral pulses are
activity opportunities, not observed facts and not story incidents.

## Recipient and budget contract

| Recipient | Eligibility / use |
|---|---|
| NPC / individual creature | Discoverable event co-located or explicitly targeted; no posthumous perception unless the existing retreat encounter exception applies |
| Faction | Directly addressed faction or operation, including its own private operation; otherwise a discoverable event witnessed by a member |
| Story | Meaningful discoverable scheduled/clock/faction/quest event, scarcity cue or consequential player interaction; not generic pulses |
| Quest | Meaningful public incident or event related to an offered quest; the domain agent still validates whether a proposal is warranted |

All eligible facts reach cognition; an actor/faction may get at most one
selected autonomous job per elapsed opportunity and only one scheduler
selection runs per gameplay dispatch. Actual relevant evidence is preferred
over a neutral pulse. Faction and actor baseline authority is preserved;
baseline recipients do not get a governed mutation slot. Routine pulses
coalesce when a recipient already has incomplete scheduled work.

Gateway child events are delivered after the original selected batch and
before its checkpoint is finalized. They can update cognition and queue
domain follow-on work, but cannot select a second batch in that same
dispatch. Follow-on domain work waits for a later gameplay request.
Beyond the configured causal depth, evidence still exists and may be
perceived, but does not enqueue new causal proposals. Pending scheduler
work is retained rather than being evicted with terminal history.

## Recovery and knowledge

```mermaid
sequenceDiagram
    participant W as World/gateway transaction
    participant L as Causal ledger
    participant Q as Durable continuation
    participant C as Cognition/scheduler
    W->>L: Persist exact resolved event and branch/revision
    W->>Q: Commit canonical effect + follow-up atomically
    Q->>C: Deliver pending events and select one batch
    C->>L: Commit recipient records with profiles and selection checkpoint
    C->>W: Execute typed proposals with receipts
    W->>L: Persist child events with parent causality
    C->>L: Deliver children, queue follow-on jobs, no new selection
    C->>Q: Finish original continuation
    Note over L,Q: Retrying resumes original batch, not the action or evidence
```

Events are unique within a campaign/world/branch. Conflicting reuse of
an identity fails explicitly. Rollback removes staged events; abandoned
branch pending rows are superseded in the inspector and cannot dispatch.
Disabled governance marks events suppressed rather than replaying them
after re-enabling. Shadow records hypothetical recipients without applying
cognition or gameplay mutations. The subjective-knowledge ablation
bypasses locality for public events only, not internal private intentions.
For players, world-time event prose is restricted to their current
location (or public global events). The hidden inspector shows original
event identity, status, origin, revision, world time, recipients, parents,
depth and whether a row is a neutral pulse.

## Boundaries

The ledger stores actual committed snapshots and uses local SQLite.
There is no new generalized message broker, background worker or
multi-process runtime. Event history is retained for branch dedupe and
causal provenance and can grow over long sessions. The scheduler limits
proposal execution, not observation of valid committed events. There is
no automatic migration of historical events or generic event synthesis
for every inventory/authoring endpoint. Direct research helpers may use
the legacy non-durable single-event path; mounted gameplay uses the
branch-scoped batch path. Story synthesis and consolidation (including
multiple actual scarcity incidents) remain separate from reliable delivery.
The environment does not automatically apply arbitrary event prose as
mechanical effects: the pilot's scheduled flood is a resolved fact, not
a host-authored damage/resource mutation.

Source: src/core/causal_events.py, src/core/governance/causal_distribution.py,
src/core/governance/integration.py, src/core/governance/gateway.py,
src/core/living_world.py, src/core/ecology.py, src/api/v2_routes.py.
