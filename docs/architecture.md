# System Architecture (v2)

Current runtime architecture, reviewed 2026-12-28 at frozen F3 checkpoint
`4b04195`. See the [release architecture atlas](release-architecture-atlas.md)
for cross-system maps and evidence boundaries. Solid edges show wired control or data paths; dashed edges show
optional or observational paths. This is a turn-driven environment, not a
wall-clock simulation.

## System map

```mermaid
flowchart TB
    P["Player"] --> UI["React Play / Nearby / Map / Creator"]
    UI --> API["FastAPI v2 :8001"]
    API --> AR["Explicit action resolution"]
    API --> GEN["Guided/freeform world creator and starter launch"]
    GEN --> COMP["Hash-bound reviewed blueprint or authored starter + scoped initialization"]
    AR --> MEC["Shared scene and travel executors"]
    AR --> TURN["DM pipeline: checks, recall, narration"]
    API --> MEC
    TURN --> CTX["MAR context pipeline + scoped recall"]
    CTX --> MODELS["Decision / story / helper / embedding / reranker"]
    MEC --> TICK["Shared gameplay-time tick"]
    TURN --> TICK
    TICK --> ECO["Ecology and local creature lifecycle"]
    TICK --> AUTH["Actor/faction authority selection"]
    TICK --> DB[("dnd_state.db: scoped canonical state")]
    TICK --> CAUSE["Causal event ledger: actual facts and neutral pulses"]
    CAUSE --> DB
    COMP --> DB
    DB --> QJ["Atomically staged durable postcommit jobs"]
    QJ --> DIST["Situated causal event distribution"]
    DIST --> GOV["Governance: cognition, one scheduler batch, domain proposals"]
    GOV --> GW["Typed transaction gateway"]
    GW --> DB
    GW -->|"Committed child events"| CAUSE
    GW --> O["Durable KG outbox"]
    O --> KG[("KGK: world and campaign graph")]
    QJ --> MEM["Postcommit narrative memory admission / projection"]
    MEM --> KG
    MEM -.-> Q[("Optional Qdrant")]
    KG --> CTX
    API -.-> OBS["Architecture traces / diagnostics.db"]
    GOV -.-> OBS
    OBS --> DIAG["Hidden Architecture / Ecology / Execution inspectors"]
    API -.-> SPEECH["Optional ElevenLabs speech"]
```

See [causal event distribution](causal-event-distribution.md) for recipient and batch boundaries, [player action resolution](player-action-resolution.md) for action and
travel sequences, [agent governance](agent-governance.md) for proposal
authority and [living world](living-world-runtime.md) for time, ecology and
individuals. [World Genesis](world-genesis.md) describes design and compiler
contracts; its target diagrams are not evidence of every proposed feature.

## Narrative turn sequence

```mermaid
sequenceDiagram
    participant U as Play UI
    participant A as v2 turn route
    participant D as Decision
    participant M as Scoped recall / MAR
    participant S as Runtime SQLite
    participant G as Governance
    U->>A: POST /dm/turn/stream (turn_id, expected_revision)
    A->>S: Validate scope and replay / revision
    A->>A: Resolve explicit local mechanical actions first
    A->>D: Assess narrative intent (if unmatched)
    alt Manual check required
        A->>S: Persist server-owned PendingCheck
        A-->>U: roll_required SSE
        U->>A: POST /checks/id/resolve
        U->>A: Resume with check_id
    end
    A->>M: Recall, rerank and assemble private bounded context
    M-->>A: Narration tokens
    A-->>U: Provisional tokens
    A->>A: Stage damage, story clocks, elapsed tick (non-OOC)
    A->>S: Atomic turn record, world state, revision and pending jobs
    A->>M: Drain admission and dependent memory projection if staged
    A->>G: Independently staged governance job; causal evidence and bounded batch
    A->>G: Dependent KG outbox projection
    A-->>U: done (final revision and projection status)
```

The initial eight gates are intent, needs_roll, difficulty, scene_mood,
rules_fit, story_shifted, advantage and reply_mode. For visible mechanical
actions, explicit affordance resolution bypasses these narrative gates;
the executor owns dice and consequences. A pending check is tied to scope,
revision, ruleset and turn. Client-supplied roll_result without a check_id is
rejected. In a local scene, narration cannot set authoritative location.

## State ownership

| Store | Responsibility |
| --- | --- |
| Runtime SQLite | Scoped character, inventory, sessions, revisions, world blueprint, ecology, local actors, quests, clocks, discovery, receipts, governance profiles/outbox and chat |
| KGK SQLite | World/campaign knowledge contracts and durable projected episodes/events |
| graph.json | Derived debug projection, not gameplay authority |
| Optional Qdrant | Semantic memory search with scoped namespaces |
| catalog.db | Reusable reference content; not runtime world state |
| diagnostics.db | Passive trace and analytics evidence, not gameplay state |
| Browser localStorage | UI preferences, not authoritative simulation |

Named snapshots/undo preserve scoped gameplay state and cognition according to
the session-store contract. Postcommit work is queued atomically and recoverable via scoped retries; derived projections still do not form an atomic cross-database transaction. See [durable execution](postcommit-runtime.md). Do not consider diagnostics
coverage proof of applied mechanics. See [session persistence](session-persistence.md) for resume vs restore and [content ownership](content-authoring.md) for catalog and author authority boundaries.

## Runtime services

| Service | Default/configuration |
| --- | --- |
| Game app | :8001 (DND_APP_PORT) |
| Decision | :8090, DECISION_URL / DECISION_MODEL |
| Embeddings | :8801/v1, EMBED_URL / EMBED_MODEL |
| Reranker | :8804/v1, RERANK_URL / RERANK_MODEL |
| Qdrant | :6335, DND_QDRANT_COLLECTION |
| ModelRouter | Configured story/helper providers (VOICE/HELPER) |
| ElevenLabs | Optional, SPEECH_ENABLED |
| MAR / KGK | Existing local dependencies; no changes to sibling repositories |

F2 verified desktop and mobile viewport gameplay with deterministic inference substitutes; no live inference or remote-device test is implied by these diagrams.
See [diagnostics](diagnostics-and-analytics.md) for observed execution and
[reports](reports/) for phased evidence, remediation and remaining gaps.
