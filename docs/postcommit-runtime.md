# Durable postcommit execution

Implemented 2026-12-28. This is a scoped gameplay continuation ledger, not a
background simulation clock or new agent runtime.

## Execution and ownership

```mermaid
flowchart TD
    A["Validated player action / wait / rest / encounter"] --> TX["One canonical SQLite transaction"]
    TX --> W["World changes, action receipt / turn record, revision"]
    TX --> Q["Postcommit jobs: same world, branch, revision and event"]
    Q --> AD["Narrative memory admission"]
    AD --> MP["Stable episode and channel IDs → KG and optional vectors"]
    Q --> G["Governance dispatch"]
    G --> DIST["Committed causal event distribution"]
    DIST --> C["Atomic checkpoint: cognition + selected scheduler batch"]
    C --> P["Persist exact typed proposal before submitting"]
    P --> GW["MAR / authoritative gateway"]
    GW --> R["Atomic gateway receipt + world mutation + outbox entry"]
    R --> E["New causal event snapshots"]
    E --> J["Selected job completed"]
    J -->|Remaining original batch| P
    J -->|Batch complete| DEL["Deliver consequences; no second selection"]
    DEL --> O["KG projection job"]
    Q -.-> D["Diagnostics: status, attempts, dependencies, origin, errors"]
    MP -.-> D
    O -.-> D
    D -->|Explicit retry, scoped and locked| Q
```

All observed gameplay routes serialize writes using the scoped lock. Queue
creation is staged in the same transaction as the canonical action, not
after it. Successful requests run the queue immediately. Failures are
recorded without undoing committed state; a canceled process can leave a
running job which is treated as unfinished during recovery.

| Job | Persisted input/result | Recovery |
| --- | --- | --- |
| Admission | Original turn inputs, complete admission proposal | Resumes independently if unfinished |
| Memory projection | Depends on admitted episode and stable channel IDs | Fills missing KG channels and retries vector upserts; configured but unavailable embeddings leave retryable failure |
| Governance | Original event, tick summary, switch snapshot | Persists cognition and the original selected scheduler batch; resumes the unfinished jobs |
| KG projection | Depends on governance completion, uses existing durable outbox | Replays current-branch outbox entries |

Out-of-character narrative turns do not dispatch world governance. If vector
storage is disabled, the KG episode remains valid with a disabled vector
status; failed/unavailable configured embeddings are separately retryable.
Mechanical chat uses its existing committed receipt and TurnRecord and does
not rerun narrative admission.

## Recovery sequence

```mermaid
sequenceDiagram
    participant P as Player/API
    participant S as Scoped SQLite
    participant G as Governance
    participant M as MAR/gateway
    participant D as Diagnostics
    P->>S: Commit action + pending jobs
    G->>S: Persist selected batch, cognition and exact proposal
    G->>M: Submit proposal
    M->>S: Commit effect and receipt
    Note over G,S: Simulated loss before job completion
    D->>S: POST retry (scope and branch)
    G->>S: Load original batch and proposal receipt
    G->>G: Mark completed without reapplying effect
    G->>M: Execute remaining original batch
    G->>S: Mark dispatch complete
    D->>S: Drain dependent KG projection
    D-->>P: Recovery status
```

While governance is unfinished, new observed gameplay returns 409 rather
than advancing its event to a different simulated time. The operator can
retry from the Architecture inspector; GET polling never executes jobs.
Retry is scoped by active campaign, world and branch. Old unfinished jobs
are marked superseded instead of being replayed into a restored branch.
A job whose original world time no longer matches is blocked, not silently
reinterpreted. The existing KG outbox handles its own branch filtering.

## Diagnostics and boundaries

GET /api/v2/diagnostics/architecture includes postcommit counts and recent
rows plus all unfinished rows. POST /api/v2/diagnostics/postcommit/retry
requires campaign_id, world_id and branch and uses the same diagnostics
access guard. The legacy memory retry endpoint now retries only admission/projection jobs and preserves older entries with insufficient replay data instead of claiming success. The inspector displays kind, event ID, original revision/time,
attempt count, dependencies, errors and projection status. It does not
display private narrative input or proposed agent payloads in the queue.

See [causal event distribution](causal-event-distribution.md) for the fact ledger, recipient boundaries and follow-on event budget.

Scope: one running app process and its local SQLite session. There is no
background worker, multi-process lease, automatic timed retries or wall-clock
simulation. A model may have been called before an interruption and need
another call if its exact output was never persisted. Gateway proposal
effects and replayable projection identities, not external model calls,
are the idempotency boundary. Save/restore intentionally creates a new
branch; pending continuations from the abandoned branch do not execute.
Already-projected data remains subject to the existing KG/vector provenance
and branch limitations; this is not an atomic cross-database rollback.

Source: src/core/postcommit.py, src/api/v2_routes.py,
src/core/governance/integration.py, src/core/governance/scheduler.py,
src/core/memory/hub.py, client/src/components/ArchitectureInspector.jsx.
