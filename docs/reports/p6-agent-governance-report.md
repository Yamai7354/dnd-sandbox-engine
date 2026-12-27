# P6 Agent Governance Foundation Report (DND-039 – DND-047)

- **Date:** 2026-12-27
- **Section:** P6 Agent Governance Foundation (`DND-039` through `DND-047`)
- **Status:** Complete — **6/6** P6 isolated acceptance tests passed (`0` live model calls, live `dnd_state.db` untouched).
- **Audit document:** [p6-agent-governance-audit.md](p6-agent-governance-audit.md)

## Deliverables

| Ticket | Module / Artifact | Key Behavior Verified |
| --- | --- | --- |
| DND-039 | [p6-agent-governance-audit.md](p6-agent-governance-audit.md) | Source-backed audit of MAR (`agent-runtime 0.1.0`), KGK (`../kgk`), and Noesis; single-writer ownership matrix; documented dual-DB atomicity, KGK inheritance, lineage cascade, and cost-tracking gaps. |
| DND-040 | `src/core/governance/contracts.py`, `switches.py` | Immutable `AgentContract`, strict `Proposal` (`extra="forbid"`, rejects forged host keys, missing causal refs, bad versions/IDs), `CrossAgentRequest`, `HostContext`, `ROLE_ALLOWED_COMMANDS`, read-only `NARRATOR`. |
| DND-041 | `src/core/governance/mar_bridge.py` | Thin adapter directly reusing MAR `ToolBus`, `ToolRegistry`, `Tool`, `PolicyEngine`, `PolicyRegistry`, `CapabilitySet(granted=...)`, `RunBudget`, and `CancellationController`; `DeterministicModelSubstitute` and `UsageLedger` (unknown usage stays `None`, never `0`). |
| DND-042 | `src/core/governance/gateway.py`, `src/core/session_store.py` | Single-transaction `WorldTransactionGateway` persisting mutation, monotonic `revision`, `WorldEvent`, `ProposalReceipt`, and `ProjectionOutboxEntry`; idempotent replay, conflict rejection on reused ID, stale revision replan context, pre-commit rollback, `branch_generation` invalidation. |
| DND-043 | `src/core/governance/kgk_bridge.py` | `KGKCapabilityBridge` (never exposes bare `KnowledgeGraphKernel`; blocks parent-namespace read inheritance leaks) and `ProjectionOutboxProcessor` (idempotent, retryable cross-DB outbox). |
| DND-044 | `src/core/governance/scheduler.py` | `BoundedEventDispatcher` (committed events only, dedupe, call/action/token/depth limits, fair aging anti-starvation, visible deferred backlog, disabled/shadow/active switches). |
| DND-045 | `src/core/governance/requests.py` | `CrossAgentRequestBus` (duplicate, cycle, expiry, max-depth checks, independent receiver revalidation) and `DomainWorkingRecord` (plans separate from outcomes). |
| DND-046 | `src/core/governance/domain_agents.py` | Quest & faction vertical slice handlers through host contract, MAR policy, gateway, and projection outbox; resource scarcity prevents double-spend; quest stays private until discovered. |
| DND-047 | `tests/test_p6_agent_governance.py` | 6 isolated acceptance tests covering all negative/fault/recovery paths. |

## Verification

```powershell
e:\ai\dnd\.venv\Scripts\python.exe -m pytest tests/test_p6_agent_governance.py -v --tb=short --basetemp e:\ai\dnd\.pytest_tmp_p6p10
```
- Result: **6 passed** (part of 15 passed in 1.39s across P6–P10).
- Live model calls: `0`.
- Sibling repositories modified: **None**.

## Architectural Deviations & Known Gaps

- MAR `CapabilitySet` requires keyword `granted=frozenset(...)` and `RunContext` requires `run_id` and `agent_id` — fixed directly in `mar_bridge.py` during verification.
- **Follow-up resolved (2026-12-27):** Internal event-sourced statement lineage cascade invalidation was implemented in `e:\ai\kgk` (`retraction/lineage.py`, opt-in `cascade="none" | "flag" | "retract"` on `retract()` / `supersede()`), keeping semantic graph edges clean and respecting namespace boundaries (`6/6` lineage + `27/27` regression tests passed).
- Dual-database atomicity between `dnd_state.db` and `kgk.db` is **not** claimed; projection reconciliation uses the durable outbox.
- These tests verify contract correctness and governance invariants, not emergent intelligence.
