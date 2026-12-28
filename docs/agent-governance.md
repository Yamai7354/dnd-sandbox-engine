# Noesis — Agent Governance and Autonomous Intelligence

Date: 2026-12-27. Status: P6-P10 (`DND-039`-`DND-062`) implemented offline with deterministic substitutes, switches, and isolated verification (`0` live inference calls). Opt-in live-model playtesting remains unexecuted pending cost approval. **F3 closure update:** historical implementation handoff below is not an active backlog; follow the [finish plan](noesis-finish-plan.md). The frozen [release atlas](release-architecture-atlas.md) is the current integration map. See [content ownership](content-authoring.md) for authoring/switch boundaries.

## Goal and handoff

Noesis should showcase intelligent inhabitants (including monsters), independently developing factions and emergent opportunities while keeping game mechanics, causal history and player discovery reliable. Antigravity (agy) should execute the planned tickets in [backlog order](tickets/README.md), starting at DND-039, after checking current source and working tree. Do not reimplement the P0–P5 backlog or overwrite in-progress Stoneglass/frontend work. Reconcile any drift explicitly.

Complete the architecture first with deterministic substitutes and switches; run top-down system evaluation and ablations after the integrated build. Ticket acceptance tests are correctness checks, not independent research experiments. Live inference is opt-in after presenting a cost estimate and obtaining authorization.

## Reuse, don't rebuild

| Responsibility | Reuse / owner |
| --- | --- |
| Agent execution, tools, policy, context, commit lifecycle, cancellation and budgets | MAR; audit current public APIs first |
| Knowledge scopes, evidence provenance, retraction and conflicts | KGK; Noesis owns its domain permissions and projection contract |
| Canonical gameplay state, world events, quests, actor/faction mechanics, discovery | Existing Noesis scoped session/runtime database and simulation |
| Actor-local cognition | Noesis adapter and lightweight baseline; optional future MCR adapter, no hard dependency or changes to MCR |
| Audit / diagnostics | Durable Noesis receipts, MAR run events; optional passive Event Observer/Signal Room integration, never control authority |
| Compute pressure | Adapt MAP/MER research patterns without requiring their services for the game |

The Notion research establishes design patterns and records some implementations, not proof that every API is integrated or all cognition hypotheses are validated. DND-039 must check actual source and report gaps. Never modify sibling repos or services as a side effect.

## Current integration update (2026-12-28)

Actor/faction authority is mutually exclusive per gameplay tick; both policies share mechanical handlers and epoch limits. Linked local creature actors have individual cognition fed by typed interaction events. See [living world runtime](living-world-runtime.md) and [unified actions](player-action-resolution.md). The [durable postcommit queue](postcommit-runtime.md) persists the selected scheduler batch and typed proposals before submission, and completes the dependent projection job separately. The [causal event distribution](causal-event-distribution.md) now delivers resolved world and gateway events to situated recipients and one scheduler batch. The original P6-P10 diagrams and limits below are retained as phase context.

## Architecture

```mermaid
flowchart TD
    E["Committed world events"] --> S["Bounded activation scheduler"]
    S --> D["Domain agents via MAR"]
    S --> A["Individual actors via cognition adapter"]
    D --> P["Typed proposals and requests"]
    A --> P
    P --> G["Host contract and authority gateway"]
    G --> V["Revision, causality and mechanics validation"]
    V -->|"accepted"| T["Canonical runtime transaction (dnd_state.db)"]
    V -->|"rejected or stale"| R["Scoped receipt, replan or defer"]
    T --> E
    T --> O["Durable projection outbox"]
    O -->|"idempotent async replay"| K["KGK scoped graph and lineage index (kgk.db)"]
    T --> F["Player-safe discovery and scene view"]
    F --> N["Read-only narrator"]
    T -.->|"passive only"| L["data/diagnostics.db (hidden analytics)"]
```

See [Diagnostics, Trace Anchors, and Realtime Analytics](diagnostics-and-analytics.md) for the hidden dashboard (`?diagnostics=1` / `#diagnostics`), three-database isolation diagram, and time-series API.

### Agent domains

| Role | Jurisdiction | May not |
| --- | --- | --- |
| World Director | Activate agents, coordinate budget/pacing, route requests | Override game rules or force actor/story outcomes |
| Story | Maintain causal threads, narrative opportunities, pacing proposals | Rewrite canon or force outcomes; request other domains |
| Quest | Maintain opportunities, stakeholders, dependencies and conditions | Invent evidence, force acceptance, grant unvalidated rewards |
| Character | Bootstrap and maintain identity/profile through authorized changes | Dictate established actor beliefs or choices |
| Faction | Collective strategy, valid operations and resource-allocation proposals | Mint resources, dictate personal beliefs |
| Creature | Species capabilities, habitat, populations and valid creature creation | Arbitrary spawning or encounter results |
| Individual actor | Observe, interpret, form intentions and propose actions for self | Access other private minds or god-view state |
| Narrator | Present player-observable facts and authorized actor dialogue | Mutate canonical state or reveal hidden facts |

A management agent is not an inhabitant's mind. Every individual has separate evidence, goals, beliefs, relationships, intentions, capabilities and state. A manager can request changes only through allowed domain operations.

### Contracts and transactions

Host—not model—binds contract version, role/agent ID, campaign, world, branch generation, read capability, write capability, assigned entities, subscriptions, limits and switch state. Proposals carry stable ID, schema version, causal references, expected revision, operation and typed payload; identity and grants cannot be self-assigned. Requests carry explicit destination, expiry and lineage; receiver validates its own authority. No unrestricted patches or raw KG/DB tools.

Runtime commit must atomically persist canonical effects, revision, event, receipt and outbox in the same local transaction; stage then validate against current revision, mechanical constraints and provenance. Existing player writes use compatible serialization. No LLM call while a DB transaction holds locks. Rejected or stale proposals return typed reasons and leave gameplay state unchanged. Match identical retry to existing receipt; conflicting same ID is an error. Preserve stable identity through save/resume; restoring/undoing creates an explicit generation/branch boundary for pending jobs. Reconcile ambiguous commits before retry. KGK projection is idempotent and asynchronous/recoverable across databases, not magically atomic across both.

### Creative jurisdiction

- Undefined region/detail: create within world laws, available capacity and existing references.
- Partially defined: fill only genuine gaps, never contradict established constraints.
- Established: change through valid, committed events (movement, birth, trade, destruction, etc.).
- Historical: preserve; correct explicit errors with recorded supersession and provenance.
- Subjective beliefs can differ from reality. New narrative interpretation is not new evidence.

### World time and cognition

World advances by committed actions/waits and bounded ticks, not unrestricted wall-clock autonomy. Meaningful changes, competing needs, uncertainty and unfinished activity can raise actor relevance. Distinguish actor pressure from compute availability; budget limits defer work visibly and fairly. Persistent lightweight policies cover background actors. Active reasoning is selective and contract-bound; decisions commit through the same mechanics. Avoid global omniscience, per-entity LLM calls each tick and static universal intensity assumptions. Provide explicit deterministic, shadow and active modes, individual/domain switches and configurable thresholds for later research.

### Quest and story semantics

Quests describe unresolved situations and optional opportunities, with stakeholder IDs, causes, desired state, observable predicates, deadlines and legitimate rewards. A third party may resolve a situation; player can ignore it. Dependency changes can revise the opportunity while prior outcomes remain immutable. Stories track and interpret causal threads and may propose new developments through domain contracts; no guaranteed script in sandbox mode. Keep authored starter stories available without giving their narrator unrestricted writes.

## Research anchors

Reference these user-authored papers as design inputs, not validated Noesis features:

- [Namespace Capability Boundaries](https://app.notion.com/p/427d6396254e8145acbae98b1aa75588)
- [Confidence vs Authority Separation](https://app.notion.com/p/427d6396254e8166afecf5267b3b46bb)
- [Commit Gate and Effect-May-Exist Honesty](https://app.notion.com/p/427d6396254e81d483b6d34c350cc68c)
- [Mutation Integrity](https://app.notion.com/p/427d6396254e81479e37e8c0dc06ecd8)
- [Soft Retraction, Supersession, and First-Class Conflicts](https://app.notion.com/p/427d6396254e818fa6f4dd2bb1794226)
- [Derived-Knowledge Lineage Invalidation](https://app.notion.com/p/427d6396254e8182a7f2e97c61682e9f) (event-sourced internal `LineageTracker` + opt-in cascade modes now implemented in `../kgk/retraction/lineage.py`)
- [Cross-System Event Observer and Observer Ledger](https://app.notion.com/p/427d6396254e812c87a3c8d929bc6c75)
- [Recursive Privacy Sanitization of Agent Payloads](https://app.notion.com/p/427d6396254e81a69c3fe2af07ebe5ae)
- [Graded Budget Qualities](https://app.notion.com/p/427d6396254e812786edd3237dd5b7cf)
- [Sensory Attention Debt and Compute Governor](https://app.notion.com/p/427d6396254e81a7b853e2d7b59a7314)
- [Temporal Memory and Epistemic Authority](https://app.notion.com/p/441d6396254e811e869fdc6b2973f00f)
- [Situated Agency and Process Regulation](https://app.notion.com/p/441d6396254e80d3be77e14b768d0297)
- [Autonomous Activity and Cognitive Settling](https://app.notion.com/p/441d6396254e817789bdcfd4a8c45a01)
- [Thought Formation and Selective Language Model Invocation](https://app.notion.com/p/43fd6396254e81268871c5b5888f9cb8)
- [Declarative Character Bootstrap and Seed Authority](https://app.notion.com/p/427d6396254e8141bd8fd44927ba1288)
- [MAR status](https://app.notion.com/p/42ad6396254e81009f85e1eb86b9430b)

## Exit gates

| Phase | Required observable capability |
| --- | --- |
| P6 (039–047) | One integrated quest/faction vertical slice with host-enforced contracts, stale/duplicate protection, durable receipts, KG projection recovery, player-safe output |
| P7 (048–052) | All specialist roles can maintain their domain through authorized tools and causal requests |
| P8 (053–056) | NPCs and creatures have individual knowledge and goal-driven behavior with bounded independent cognition and activity |
| P9 (057–059) | Integrated player actions, materialization and off-screen developments yield distinct replayable story outcomes |
| P10 (060–062) | Whole-system evaluation and logged ablations; opt-in real-model playtest readiness with explicit remaining unknowns |

## Implementation discipline

Use current source as authority over stale docs. Do not add unrequested web auth, telemetry, infrastructure or services for the solo-dev local workflow. Fail visibly with reasons, preserve current data, maintain tight ownership and privacy, and never print secrets or private model reasoning. Write phase reports in docs/reports/ with actual commits/changes, isolated test evidence and model-call count. Unknown usage is unknown. Avoid feature expansion and frontend redesign during these backend tickets. Report blockers instead of silent workarounds. Mark a ticket Done only after evidence supports its acceptance criteria; remaining research hypotheses must retain their uncertainty.
