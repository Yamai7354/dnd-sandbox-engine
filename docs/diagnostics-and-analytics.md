# Diagnostics, Trace Anchors, and Realtime Analytics

Noesis keeps observability strictly separate from canonical gameplay state so players never see internal agent diagnostics, errors, or prompt details—while the developer can inspect every turn, cut-off, failure, and governance decision end to end.

## Accessing the Hidden Diagnostics Page

Navigate directly to either URL while the server is running (not linked in the player navigation rail):
- `http://localhost:8001/?diagnostics=1`
- `http://localhost:8001/#diagnostics`

When `DND_INVITE_TOKEN` is configured, both the UI and API endpoints require the matching `X-DND-Token` header.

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
    Route --> Gov["NoesisGovernanceRuntime"]
    Gov --> Sched["BoundedEventDispatcher"]
    Sched --> Agents["Domain agents & actors via MAR"]
    Agents --> GW["WorldTransactionGateway"]
    GW --> Outbox["governance_outbox"]
    Outbox -.->|"idempotent async replay"| KGK["kgk.db"]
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
- **No lock contention:** diagnostic writes never block turn commits or rolls.
- **Clean saves:** campaign exports/resets never include debug traces or prompt previews.
- **Fault isolation:** deleting or locking `diagnostics.db` never affects gameplay or `kgk.db`.
- **Simple retention:** bounded automatically to the latest `1,000` traces and `2,000` LLM calls.

Override the path with `DND_DIAGNOSTICS_DB` (used by isolated tests to stay in `tmp_path`).

## API Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v2/diagnostics` | `X-DND-Token` (if set) | Service health, KGK stats, and LLM routing snapshot |
| `GET` | `/api/v2/diagnostics/analytics` | `X-DND-Token` (if set) | Query params: `limit=60`, `window=24h\|7d\|30d\|all`, `bucket=hour\|day`. Returns `analytics` (including `time_series`), `traces`, `llm_calls`, `governance`, and `diagnostics_db`. |
| `POST` | `/api/v2/diagnostics/clear` | `X-DND-Token` (if set) | Clears in-memory and persisted trace/call tables inside `diagnostics.db`. |

## What Each Anchor Captures

- **`llm_generate` / `llm_stream`:** `task_type`, `model`, `finish_reason` (`stop`, `length`, `error`), `truncated`, `max_tokens`, `prompt_tokens`, `completion_tokens`, `total_tokens`, `ttft_ms`, `duration_ms`, `error_type`, `error`.
- **`governance_dispatch`:** `mode`, `enqueued`, `selected`, `deferred`, `proposals_committed`, `domain_proposals_committed`, `actor_proposals_committed`, `proposals_rejected`, `rejected`, `shadow_logged`, `actor_decisions`, `projected`, `revision`, `duration_ms`, and exceptions.
- **Player-facing scrubbing:** Gameplay routes (`POST /dm/turn/stream`, `/travel`, `/world/wait`, `/encounters/resolve`, `/scene/interact`) return **only** `{"enabled", "mode", "revision"}`—never internal diagnostics, errors, or actor intentions.

## Architecture execution inspector

GET /api/v2/diagnostics/architecture exposes scoped, branch-aware trace checkpoints, expected paths and reviewed audit gaps. Chat action resolution distinguishes matched mechanics, clarification, and narrative. The inspector also exposes actor/faction ownership switches, counterfactual comparison and the ecology population/linked-individual view. See [player actions](player-action-resolution.md) and [living world](living-world-runtime.md). Polling is read-only; missing anchors are not proof of success or failure.

### Postcommit execution queue

The Architecture inspector shows job statuses, dependencies, attempts, originating events and errors. Retry unfinished jobs uses an explicit branch-scoped POST; diagnostics polling remains read-only. See [durable execution](postcommit-runtime.md) for transaction and recovery diagrams.

### Causal event distribution

Architecture displays committed event snapshots (including private diagnostics-only rows), their recipient IDs, causal parents/depth, branch, origin and pulse distinction. Initial delivery and follow-on consequence anchors show actual work; only one scheduler selection occurs. See [causal event distribution](causal-event-distribution.md).
