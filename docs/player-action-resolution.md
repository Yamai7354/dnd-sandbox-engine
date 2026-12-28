# Unified player actions

Implemented 2026-12-28. See [system architecture](architecture.md) and
[Stoneglass opening](stoneglass-opening.md).

## Execution contract

Chat commands and Nearby scene buttons share one local mechanical executor.
Known-route chat travel and map travel likewise share one travel executor.
This is a bounded affordance resolver, not unrestricted natural-language
simulation. It does not send player prose to a model to authorize mechanics.

```mermaid
flowchart TD
    CHAT["Chat /dm/turn/stream"] --> S["Scope, turn replay, revision guard"]
    BTN["Nearby /scene/interact"] --> B["Scope, UUID, revision guard"]
    MAP["Map /travel"] --> L["Scope and revision guard"]
    S --> R["Resolve against visible entities, actions, destinations"]
    R -->|Matched scene action| E["Shared scene executor"]
    R -->|Matched known destination| T["Shared travel executor"]
    R -->|Unavailable or ambiguous| C["Clarification; no world mutation"]
    R -->|Unrecognized prose or check resume| N["Narrative turn / server-owned checks"]
    B --> E
    L --> T
    E --> W["Shared elapsed-time tick"]
    T --> W
    N -->|"Non-OOC"| W
    W --> DB[("Canonical SQLite transaction + postcommit jobs")]
    N -->|"OOC: no elapsed time"| DB
    DB --> G["Governed committed-event follow-up"]
    G --> P["KG outbox / discovery-safe scene"]
    G --> RESP["JSON or SSE done"]
    N -.->|"Narrative-only admission and indexing"| M["Episode memory"]
    C --> RESP
    R -.-> D["Architecture inspector: action_resolution"]
    E -.-> D
    G -.-> D
```

| Player input | Behavior |
| --- | --- |
| I examine the shipping ledger. | Current visible ledger's inspect action |
| Attack Brinecrawler | Current individual's attack action if offered |
| Present evidence to Mara Kell | Report action only when available |
| Buy Knife from Old Bram | Exact stocked listing, if available |
| Learn recipe for a named recipe / craft a named recipe | Current workbench action |
| Travel to Tidewatch Pier | Known route, same 30-minute travel transaction |
| A recognized command with no available target or several matches | Clarification, no canonical commit |
| Questions, ordinary dialogue, unsupported prose | Existing narrative pipeline; no authority over local scripted milestones |

Names are case-insensitive and allow leading articles, first-person phrasing
and terminal punctuation. Actions must be advertised by the current scene.
Only simple explicit commands are supported. Compound intents and indirect
phrasing are not reliably resolved; they do not constitute mechanical
authorization. The narrative pipeline cannot change location for a world
with a local scene; use known-route travel. Narrative rolls, clocks and other
existing story mechanics remain distinct. Standalone rest, wait, generic
encounter, and inventory endpoints are not parsed as arbitrary chat commands.

## Transaction and retry sequence

```mermaid
sequenceDiagram
    participant U as Chat or Nearby
    participant A as Route and world lock
    participant R as Visible action resolution
    participant E as Shared executor
    participant S as Scoped SQLite
    participant G as Governance
    U->>A: Action ID or turn ID and expected revision
    A->>S: Check committed receipt / turn
    alt Committed retry
        A-->>U: Prior result; no tick
    else New action
        A->>R: Read current affordances
        R->>E: Entity ID + action ID or destination
        E->>E: Mechanics, time, ecology, discovery
        E->>S: State + receipt/turn record + revision atomically
        E->>G: Dispatch committed event
        G-->>E: Final revision
        E-->>U: Result and authoritative state
    end
```

Chat uses a branch-scoped deterministic UUID for scene receipts and commits
the original player prose and a TurnRecord alongside mechanics. Replaying
the same turn ID with its original expected revision is safe; reusing the ID
for different text is rejected. A pending dice check blocks both mechanical
entry points. The structured scene route's UUID receipt is separate from
the chat turn ID; two intentionally separate requests are separate actions.
Governance runs after the canonical transaction via the [durable postcommit ledger](postcommit-runtime.md). A persisted original batch and typed proposal receipts support scoped recovery after interruption.

## Diagnostics

Open the hidden diagnostics Architecture inspector. The action_resolution
checkpoint distinguishes matched, clarify and narrative; the selected path
expects mechanical/tick/commit/governance checkpoints for matched commands
and no commit for clarification. Narrative runs retain their original
recall/narration/admission checkpoints. Missing observations are not proof
of wiring or execution. See [diagnostics](diagnostics-and-analytics.md).

Source: src/core/action_intents.py, src/api/v2_routes.py (scene/travel
executors and dm_turn_stream), src/core/architecture_observer.py,
client/src/components/ArchitectureInspector.jsx.
