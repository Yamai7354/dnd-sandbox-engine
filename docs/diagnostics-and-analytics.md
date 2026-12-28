# Diagnostics, Trace Anchors, and Realtime Analytics

NOESIS stores diagnostic observations separately from canonical gameplay. Player responses are projected separately; diagnostic traces may contain private information and should not be treated as public gameplay data. The inspector records instrumented paths, not every possible runtime action.

## Accessing the Hidden Diagnostics Page

Navigate directly to either URL while the server is running (not linked in the player navigation rail):
- `http://localhost:8001/?diagnostics=1`
- `http://localhost:8001/#diagnostics`

The diagnostic route guard accepts direct loopback without forwarding headers and otherwise delegates to the configured invite-token check. The UI route is not a security boundary by itself. Keep diagnostics local; see [launch configuration](noesis-launch-guide.md) for loopback/tunnel settings.

## End-to-End Diagnostic Anchor Pipeline

```mermaid
flowchart LR
    Action["Player action (turn, travel, wait, encounter, scene)"] --> Route["FastAPI v2 route"]
    Route --> Resolve["Explicit action resolution"]
    Resolve -->|"Matched"| Mechanics["Shared mechanical executor"]
    Mechanics --> GameDB
    Resolve -->|"Narrative"| LLM["ModelRouter (generate_text / stream)"]
    LLM -->|"finish_reason, tokens, ttft_ms"| Store["DiagnosticTraceStore"]
    Route -->|"canonical commit"| GameDB["dnd_state.db"]
    GameDB --> Jobs["Durable postcommit jobs"]
    Jobs --> Causal["Situated causal distribution"]
    Causal --> Gov["NoesisGovernanceRuntime"]
    Gov --> Sched["BoundedEventDispatcher"]
    Sched --> Agents["Domain agents & actors via MAR"]
    Agents --> GW["WorldTransactionGateway"]
    GW --> Outbox["governance_outbox"]
    Outbox -.->|"dependent projection / scoped retry"| KGK["kgk.db"]
    Jobs -.->|"job attempts and status"| Store
    Causal -.->|"delivery and recipients"| Store
    Gov -.->|"governance_dispatch anchor"| Store
    Store --> DiagDB["data/diagnostics.db (WAL)"]
    Resolve -.->|"action_resolution checkpoint"| Store
    Mechanics -.->|"action and world tick checkpoints"| Store
    DiagDB --> API["GET /api/v2/diagnostics/analytics"]
    API --> UI["Hidden DiagnosticsPanel (SVG charts)"]
```

## Three-Database Isolation Topology

```mermaid
flowchart TD
    subgraph Canonical["Canonical Gameplay Authority"]
        GameDB["dnd_state.db (sessions, quests, revisions, receipts, outbox)"]
    end
    subgraph Projection["Knowledge Graph Projection"]
        KGK["data/campaigns/id/kgk.db (event log, lineage index)"]
    end
    subgraph Observer["Passive Diagnostics Observer"]
        DiagDB["data/diagnostics.db (traces, LLM calls, time-series)"]
    end
    GameDB -.->|"idempotent outbox replay"| KGK
    GameDB -.->|"read-only trace anchors"| DiagDB
```

Why separate `data/diagnostics.db` from `dnd_state.db`:
- **Separate SQLite file:** avoids sharing the canonical DB's write lock; instrumentation still has synchronous costs and potential failures.
- **Clean saves:** campaign exports/resets never include debug traces or prompt previews.
- **Storage separation:** diagnostic observations are not authoritative. Do not assume a diagnostic exception or deleting live files is operationally harmless.
- **Simple retention:** bounded automatically to the latest `1,000` traces and `2,000` LLM calls.

Override the path with `DND_DIAGNOSTICS_DB` (used by isolated tests to stay in `tmp_path`).

## API Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v2/diagnostics` | Diagnostic access guard | Service health, KGK stats, and LLM routing snapshot |
| `GET` | `/api/v2/diagnostics/analytics` | `X-DND-Token` (if set) | Query params: `limit=60`, `window=24h\|7d\|30d\|all`, `bucket=hour\|day`. Returns `analytics` (including `time_series`), `traces`, `llm_calls`, `governance`, and `diagnostics_db`. |
| `POST` | `/api/v2/diagnostics/clear` | `X-DND-Token` (if set) | Clears in-memory and persisted trace/call tables inside `diagnostics.db`. |
| `GET` | `/api/v2/diagnostics/system` | Diagnostic access guard | Read-only runtime, services, DBs, routes and agents snapshot |
| `GET` | `/api/v2/diagnostics/architecture` | Diagnostic access guard | Scoped execution traces, audit findings, postcommit and causal ledger snapshots |
| `POST` | `/api/v2/diagnostics/postcommit/retry` | Diagnostic access guard + scope/branch check and lock | Explicit continuation retry; not a clock advance |

## What Each Anchor Captures

- **`llm_generate` / `llm_stream`:** `task_type`, `model`, `finish_reason` (`stop`, `length`, `error`), `truncated`, `max_tokens`, `prompt_tokens`, `completion_tokens`, `total_tokens`, `ttft_ms`, `duration_ms`, `error_type`, `error`.
- **`governance_dispatch`:** `mode`, `enqueued`, `selected`, `deferred`, `proposals_committed`, `domain_proposals_committed`, `actor_proposals_committed`, `proposals_rejected`, `rejected`, `shadow_logged`, `actor_decisions`, `projected`, `revision`, `duration_ms`, and exceptions.
- **Player-facing scrubbing:** the postcommit governance summary is allowlisted to `enabled`, `mode`, `revision` and boolean `postcommit_pending`. This is a summary within the gameplay response, not a claim that all routes return only those fields. Internal agent details belong to diagnostic views.

## Current diagnostic navigation

```mermaid
flowchart TB
    D[DiagnosticsPanel] --> O[Overview and Trends]
    D --> W[World Observatory]
    D --> C[Cognition Lab]
    D --> K[Knowledge Graph and DBs]
    D --> G[Agents and Governance]
    D --> T[Traces and LLM Calls]
    D --> R[Runtime and API]
    D --> M[System Map]
    D --> E[Execution Inspector]
    E --> J[Postcommit queue and branch-scoped retry]
    E --> L[Causal ledger and recipients]
```

F2 browser verification observed all nine tabs, responsive topbar wrapping, job counts and 13 delivered causal facts with no pending ones in the isolated custom world. This does not establish live inference quality or long-horizon emergence. The duplicated API prefix in the route table is documented as a cosmetic issue. See [release report](reports/noesis-release-verification.md).

## Architecture execution inspector

GET /api/v2/diagnostics/architecture exposes scoped, branch-aware trace checkpoints, expected paths and reviewed audit gaps. Chat action resolution distinguishes matched mechanics, clarification, and narrative. The inspector also exposes actor/faction ownership switches, counterfactual comparison and the ecology population/linked-individual view. See [player actions](player-action-resolution.md) and [living world](living-world-runtime.md). Polling is read-only; missing anchors are not proof of success or failure.

### Postcommit execution queue

The Architecture inspector shows job statuses, dependencies, attempts, originating events and errors. Retry unfinished jobs uses an explicit branch-scoped POST; diagnostics polling remains read-only. See [durable execution](postcommit-runtime.md) for transaction and recovery diagrams.

### Causal event distribution

Architecture displays committed event snapshots (including private diagnostics-only rows), their recipient IDs, causal parents/depth, branch, origin and pulse distinction. Initial delivery and follow-on consequence anchors show actual work; only one scheduler selection occurs. See [causal event distribution](causal-event-distribution.md).
