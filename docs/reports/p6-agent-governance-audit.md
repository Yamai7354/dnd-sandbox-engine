# DND-039 — Runtime Reuse and Authoritative State Ownership Audit

- **Date:** 2026-12-27
- **Ticket:** DND-039 (P6 Agent Governance Foundation)
- **Scope:** Read-only inspection of Noesis (`e:\ai\dnd`), MAR (`e:\ai\mar`), and KGK (`e:\ai\kgk`). No sibling repositories modified.

## 1. Reusable APIs (Source-Backed)

### MAR (`agent-runtime` 0.1.0, editable from `../mar`)

| API / Class | Source Anchor | Actual Behavior Verified | Gap / Note |
| --- | --- | --- | --- |
| `AgentRuntime`, `RunHandle`, `RunRequest`, `RunResult`, `RunContext` | `../mar/src/agent_runtime/kernel/runtime.py` | Task-based run execution, `serialize_sessions=True`, live event streaming, commit-aware cancellation (`RunControl.begin_commit`) | Noesis previously only imported `ContextPipeline`; full `AgentRuntime` + `ToolBus` + `PolicyEngine` are unused today. |
| `AgentDefinition`, `AgentRegistry` | `../mar/src/agent_runtime/agents/` | Declarative agent registration satisfying `AgentResolver` | Thin wrapper needed in Noesis to bind host-owned `AgentContract`. |
| `ToolBus`, `ToolRegistry`, `Tool`, `ToolCall`, `ToolResult` | `../mar/src/agent_runtime/tools/bus.py` | Fixed pipeline: resolve → validate args → `required_capability` → `PolicyGate` → cancellation → `max_calls` → handler → events | Noesis registers host-owned typed mutation tools here; never exposes raw SQL/KG tools. |
| `PolicyEngine`, `PolicyRegistry`, `CapabilitySet` | `../mar/src/agent_runtime/policy/engine.py` | Deny-overrides policy gate reading `context.granted_capabilities` | Must attach Noesis `CapabilitySet` from host contract (never from model output). |
| `RunBudget`, `with_run_budget`, `CancellationController` | `../mar/src/agent_runtime/budget/` | Immutable resource limits (`max_model_calls`, `max_tool_calls`, `max_child_runs`, `max_tokens`, `timeout_seconds`) + hierarchical parent→child cancellation | Does not track monetary cost or "unknown token usage vs zero" natively; Noesis adds `UsageLedger`. |
| `ContextPipeline`, `ContextProviderRegistry`, `ContextFragment` | `../mar/src/agent_runtime/context/` | Already wired in `src/core/dm_context_pipeline.py` | DM providers currently include `director_notes` globally; Narrator must use a player-safe provider set. |

### KGK (`knowledge-graph-kernel`, editable from `../kgk`)

| API / Class | Source Anchor | Actual Behavior Verified | Gap / Note |
| --- | --- | --- | --- |
| `KnowledgeGraphKernel` | `../kgk/kernel.py` | Event-sourced graph + `AtomicMutation` for single-SQLite compositions, `persistent(db_path)`, `scope(namespace, actor=...)` | Single-DB atomicity applies only inside KGK's SQLite DB, **not** across Noesis `dnd_state.db` + `kgk.db`. Cross-DB projection must use a durable idempotent outbox. |
| `Namespace`, `NamespaceScope`, `NamespaceManager` | `../kgk/namespaces/models.py` | Isolated namespace hierarchy; `resolve_read_scope()` inherits parent read scope | **Critical privacy risk:** If `dnd:npc:*` has `parent_id = dnd:campaign:*` and `dnd:campaign:*` has `parent_id = dnd:world:*`, inherited read scopes could expose world secrets! Noesis `KGKCapabilityBridge` must enforce explicit actor allowlists and never expose bare `KnowledgeGraphKernel`. |
| `RetractionService` (`retract`, `supersede`) | `../kgk/retraction/service.py` | Soft retraction & supersession preserving audit events, blocks cross-namespace supersession | **Known gap (per Notion research & source):** Derived-knowledge lineage cascade invalidation is **not** implemented in KGK. Noesis records premise invalidation locally and flags it explicitly. |
| `ConflictManager`, `ConflictDetector`, `AuthorityResolver` | `../kgk/conflicts/`, `../kgk/epistemic/` | First-class conflict tracking and epistemic status filtering | Confidence does not grant write authority; Noesis gateway enforces authority separately. |

### Noesis (`e:\ai\dnd`)

| Module | Source Anchor | Current Role |
| --- | --- | --- |
| `session_store.py` | `src/core/session_store.py` | Scoped SQLite KV (`session::<cid>::<wid>::<key>`), `SessionRecord` (`revision`, `world_time`), `TurnRecord`, `PendingCheck`, `CampaignLockRegistry`, `reset_session_state`. |
| `living_world.py` | `src/core/living_world.py` | `WorldSimulationState`, `WorldEvent`, `NPCActor`, `FactionState`, `FactionOperation`, `QuestRecord`, deterministic `rng_seed`/`rng_state`, quest transitions. |
| `world_emergence.py` | `src/core/world_emergence.py` | `HistoryEvent`, `MaterializationManifest`, `EntityLifecycleLog`, `SubjectiveClaim`/`BeliefStore`, rumor propagation, simulation tiers, opportunity derivation. |
| `story_director.py` | `src/core/story_director.py` | Conflates genesis, narrative thread tracking, private notes, and prompt formatting in `DirectorNotes`. P7 splits this via `StoryAgent` + read-only `NarratorGuard`. |
| `memory/hub.py` | `src/core/memory/hub.py` | Sole owner of bare `KnowledgeGraphKernel`; enforces `dnd:` namespaces and `dnd_` Qdrant collections. |
| `player_view.py` | `src/core/player_view.py` | `DiscoveryState` and player-safe projections. |
| `gameplay_actions.py` | `src/core/gameplay_actions.py` | Atomic trade (`execute_purchase`, `execute_sale`), rest, encounter mechanics. |

## 2. Authoritative State Ownership Matrix (One Writer Per Entity/Field)

| Entity / Field | Canonical Store | Single Authorized Writer | Projection / Read Mirror |
| --- | --- | --- | --- |
| Session identity, `revision`, `branch_generation`, `world_time` | `session_store` (`session_registry`) | Host / `WorldTransactionGateway` | `SessionRecord` |
| Player character, inventory, gold, location, HP | `session_store` (`active_character`, `inventory_items`, `player_gold`, `player_location`) | Gameplay action handlers via gateway | `player_view.py` |
| Discovery state & player journal | `session_store` (`discovery_state`, `player_journal`) | Host discovery projector (from committed events) | `player_view.py` (Narrator read-only) |
| Committed world events & monotonic order | `session_store` (`living_world.resolved_events`) | `WorldTransactionGateway` | KGK outbox (`dnd:campaign:*`), EventDispatcher |
| Quest lifecycle, predicates, rewards | `session_store` (`living_world.quest_records`) | `QuestAgent` proposals validated by gateway | Private until discovered; then `player_view.py` |
| Faction goals, resources, operations | `session_store` (`living_world.faction_states`) | `FactionAgent` proposals validated by gateway | Private strategy; observable outcomes only |
| Entity identity, lifecycle, provenance | `session_store` (`living_world.npc_actors` + `EntityLifecycleLog`) | `CharacterAgent` / `CreatureAgent` proposals validated by gateway | KGK `dnd:world:*` (public metadata only) |
| Actor beliefs, perceptions, intentions, activities | `session_store` (`governance_cognition`, `governance_activities`, `BeliefStore`) | Individual `Actor` (scoped to own `actor_id`) via gateway | Actor's own `dnd:npc:<cid>:<aid>` scope only |
| Story threads, themes, pacing proposals | `session_store` (`governance_story_threads`) | `StoryAgent` proposals validated by gateway | Private working state; never mutates canon |
| Proposal receipts & outbox entries | `session_store` (`governance_receipts`, `governance_outbox`) | `WorldTransactionGateway` (same local SQLite tx) | Reconciled into KGK asynchronously |
| Cross-agent requests & domain working records | `session_store` (`governance_requests`, `governance_working_records`) | `CrossAgentRequestBus` | Never confers authority |
| Legacy `dm_director_notes` | `session_store` (`dm_director_notes`) | Preserved read-compatible when governance disabled | Superseded by `StoryAgent` when governance active |

## 3. Migration & Compatibility Strategy

- All P6–P10 state lives under new scoped `SESSION_STATE_KEYS` (`governance_*`) plus an additive `branch_generation: int = 0` field on `SessionRecord` (defaults to `0` for existing saves).
- Existing live `dnd_state.db`, Stoneglass scenario, P0–P5 APIs, and React frontend remain untouched and functional.
- Default `GovernanceSwitches.mode` preserves backward compatibility when disabled; `deterministic` and `active` modes run cleanly without live LLM calls.
- Undo / restore / reset calls `bump_branch_generation()`, explicitly invalidating pending proposals, queued jobs, and stale cross-agent requests from prior branches.
- No sibling repository (`../mar`, `../kgk`, `../crs`) is modified.

## 4. Blocking Gaps & Risks

1. **Dual-DB atomicity**: Noesis `dnd_state.db` and KGK `kgk.db` are separate SQLite files. Resolved via durable outbox + idempotent replay (never claimed atomic across both).
2. **KGK namespace read inheritance**: `NamespaceManager.resolve_read_scope()` walks parent namespaces. Mitigated by `KGKCapabilityBridge` enforcing role/actor explicit allowlists before returning any statement or fragment.
3. **KGK derived-knowledge lineage cascade**: **Resolved (2026-12-27)** — internal event-sourced `LineageTracker` and opt-in `cascade="none" | "flag" | "retract"` added to `../kgk` (`retraction/lineage.py`, `retraction/service.py`) without adding semantic `derived_from` graph edges. Cross-namespace dependents are skipped (`boundary_skipped`).
4. **MAR cost tracking**: `UsageRecord` tracks calls/tokens, not dollar cost or unknown-vs-zero semantics. Mitigated by `UsageLedger` in `src/core/governance/mar_bridge.py`.
