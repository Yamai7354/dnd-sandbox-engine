# MSR — Proposed architecture and contract specification

**Date:** 2026-12-27 | **Revision:** design 0.2 | **Status:** deferred standalone project; proposed, not implemented. NOESIS remains a separate D&D-style game and is not a required consumer. See [audit](audit.md) for evidence and [tickets](tickets.md) for build sequence.

## Goal and non-goals

Given a versioned environment specification and trusted action proposals, compile a bounded world, determine legal effects, advance time, and durably publish consequences. Creativity is upstream; execution is deterministic and typed. An unknown rule is not a permissive default. An LLM can propose laws/content but cannot provide an executable mechanic by writing prose, mint state, or bypass the commit gate.

Standalone Python package, SQLite reference backend, Pydantic or equivalent strict typed contracts, deterministic reference mechanics. Local-first, no mandatory network, model, KG, agent or UI dependencies. No real physics/medical simulator, exhaustive simulation of reality, full universal ontology, online multiplayer, distributed transactions, arbitrary plugin execution supplied by players, or D&D content in the core. A demo must be a discrete simulation abstraction, not a claim of realistic prediction.

## Architecture

```mermaid
flowchart TD
  A[Human or creative agent] --> B[Consumer: guided interview and template catalog]
  B --> C[Draft EnvironmentSpec]
  C --> D[Constitution compiler and diagnostics]
  P[Trusted mechanics registry / pack versions] --> D
  D -->|Valid, approved hash| E[CompiledEnvironment]
  D -->|Conflict or unsupported| B
  E --> F[Initial entity validation and atomic bootstrap]
  F --> G[Canonical environment store]
  I[Player or agent proposal] --> J[Typed action gateway]
  G --> J
  E --> J
  J --> K[Applicability and capability checks]
  K --> L[Deterministic effect resolver]
  L --> M[Staged changes and invariant checks]
  M -->|Commit| G
  M --> N[Receipt, committed event, durable outbox]
  N --> O[Scoped observations and optional adapters]
  N --> Q[Logical schedule and bounded follow-up work]
  Q --> J
```

### Layer hierarchy

1. **Engine invariants:** immutable scope/identity, causality, authorization, transactional integrity, nonnegative constrained quantities, monotonic logical time per branch. No constitution can disable these.
2. **Constitution:** enabled/disabled capabilities, numeric constraints, law scopes and applicability, allowed entity/component schemas, explicit amendment policy, mechanical implementation references. Compile before initialization.
3. **Mechanics:** trusted pack implementations resolve supported actions and environmental processes. They may not change the constitution or write the store directly.
4. **Canonical state and history:** specific entities, observable components, ownership, resource quantities, events. Canon is a consequence, not a rule.
5. **Creative jurisdiction:** author proposes gaps or explicit amendments; an actor performs in-world actions. No arbitrary overwrite. Historical correction uses linked supersession, not erasure.
6. **Presentation and cognition:** outside MSR. Beliefs may contradict reality and never themselves become objective facts.

## Contracts (proposed names, not fixed implementation syntax)

| Record | Minimum fields / behavior |
|---|---|
| `EnvironmentSpec` | `schema_version`, environment ID, seed, logical time unit, selected exact pack versions, law declarations, entity schemas, initial entities/resources/relations, author/provenance, visibility policy and immutable content-template refs. No unresolved required field may compile. |
| `DraftDecision` (consumer interface) | key, explicit/inherited/delegated/excluded/unresolved/discoverable, value, origin, confidence, edited revision; delegated choices must resolve into valid declarations before compilation. Discoverable = hidden from player, not undefined to engine. |
| `LawDefinition` | stable ID, version, scope selector (world/region/entity/typed property), phase/action/process selector, typed predicates/parameters, dependencies/exclusions, permitted effects, handler ID and pinned version, source. Distinguish physical prohibition, unavailable mechanic, and gameplay policy. |
| `CompiledEnvironment` | specification hash, compiled rules and deterministic applicability index, mechanic fingerprints, component schemas, diagnostics, time/tick policy. Immutable version. |
| `EntityRecord` | scoped ID, type/schema, versioned typed components, lifecycle status, containment/ownership references, template snapshot provenance, creation event; distinguish actual object instance and reusable template. |
| `ActionRequest` | ID, expected branch/revision/constitution hash, actor/target IDs, action type, strict params, intent and causal refs. Request values do not confer permissions. |
| `HostGrant` | trusted principal, world/branch, bound actor or author role, action/target scope. Host supplies separately; never accept from untrusted action payload. |
| `EffectPlan` | structured mutations/events, resource debits/credits, scheduled work, rule IDs and evidence; pure staged trial, no committed effect yet. |
| `ActionReceipt` | request hash, scope and caller, status (`committed`, `rejected`, `stale`, `unsupported`, `deferred`, `indeterminate`), pre/post revision, laws applied, event IDs, public/private reason views, trace ref. Duplicate retry returns prior outcome, conflicting ID rejected. |
| `WorldEvent` | deterministic ID, causal parents, branch, committed revision, logical happened/due times, kind, affected entities, typed effects, visibility, law version; distinguish audit wall-clock timestamps from logical time. |
| `ScheduledProcess` | stable occurrence ID, due time, process/pack handler, causal origin, status and budget/defer metadata. No dropped work. |
| `AmendmentPlan` | base constitution hash, proposed changes, dependency and affected-entity report, invalidated processes, migration plan, author confirmation, effective time, explicit fork/forward decision. |
| `ObservationEnvelope` | eligible observer, event ID, scope/branch, happened and observed logical times, allowed evidence, redacted fields, provenance. Not the full internal event by default. |

## Law compilation and applicability

- Mechanics packs register their IDs, versions, typed component schemas, rule/action/process descriptors and validated handlers. No dynamic evaluation of model text, no player-supplied Python. Pinned trusted code may be extended by developers after tests.
- Resolve pack dependency graph; reject missing versions, cycles, incompatible schemas, duplicate handler IDs, unresolved mandatory decisions, missing action resolver, ambiguous overlap and conflicting enabled/disabled capabilities. Allow explicit compositional effects only where declared order/merge semantics and compatible dimensions are proven; do not use last-write-wins.
- Applicability uses action kind, phase, world/region/entity scope, components and typed conditions. More-specific overrides must be explicitly permitted by the broader law and validated at compile time. No hidden precedence based on registration order. Unsupported predicates or unknown applicability produce typed diagnostics, never arbitrary fallback to fantasy.
- All supported actions declare required capabilities and candidate rule families and allowed writes. Rules may permit, prohibit or condition actions; all applicable hard constraints must pass; no applicable required mechanic means unsupported, not permitted. An enabled capability without implementation blocks activation. Explicit disabled capability produces a visible denial.
- Unit-checked bounded quantities, ranges and reference validation on initialization and every effect plan. Use integer/fixed-point simulation quantities; no nondeterministic float/NaN effects. Generic resource ledger supports declared sources/sinks/transformations; cross-entity transfer conserves units, creation requires an authorized source event.
- Compile into immutable hash-pinned output. Record law selection and reason trace at every action. Redact traces for clients without access to hidden conditions. A useful compile report includes path, rule ID, pack version, severity, conflict, and resolution suggestions. Do not silently amend player intent.

### Example (illustrative, not executable schema)

| Decision | Fantasy harbor | Domestic caretaker |
|---|---|---|
| Environment graph | Pier, market, harbor | Kitchen, garden, bedroom |
| Time | Minutes, deterministic | Same engine |
| Resources | Coin, provisions, materials | Household supplies, meals |
| Capabilities | Travel, trade, rest, conflict | Move, prepare meal, provide assistance, rest |
| Combat | Enabled via optional pack | Excluded as gameplay policy, not a claim that harm is physically impossible |
| Magic | Disabled for this demo | Disabled |
| Opportunities | Missing ships (NOESIS only) | Shared routines (no required quest) |

```mermaid
flowchart LR
  A[Common time, entities, location and resource packs] --> B[Harbor constitution]
  A --> C[Household constitution]
  D[Optional trade / conflict packs] --> B
  E[Optional activity / assistance packs] --> C
  B --> F[Same compiled engine and action gateway]
  C --> F
```

## Transaction and deterministic scheduling

1. Validate strict message and host grant, check scope and branch, locate durable receipt with caller+canonical payload hash. Do not let another principal retrieve arbitrary receipts. Under one write transaction re-read active revision and constitution; compare-and-swap or serialize writes with SQLite write lock. No inference or external delivery inside transaction.
2. Select applicable rules, evaluate feasibility on immutable snapshot, compute staged effect plan using named/versioned deterministic RNG streams. Validate all declared permitted writes, conservation, uniqueness, component ranges, capacity and references on staged state. Invalid plans leave state, time, RNG and scheduled jobs unchanged; store bounded rejection receipt separately without bumping gameplay revision.
3. Commit state, revision, event, schedule changes, canonical receipt and outbox atomically. Reconcile ambiguous commit by receipt lookup; use `indeterminate` when genuinely unknown. Never retry an uncertain effect blindly. Unique constraints enforce idempotency across independent connections and restart; no truncation of receipt IDs without an explicit retention protocol. Internal IDs deterministic from scope, branch, causal action, logical sequence and handler/version; enforce collision detection.
4. Logical time advances only via an explicit, recorded driver command (action/wait/step or real-time target); choose a fixed integer quantum in each compiled profile. Schedule chronological occurrences by `(due_time, phase, priority, stable_id)`, with phase order defined in compiler. Equivalent waits without interventions must produce equivalent environment effects and schedule at the same logical time (exclude outer wait receipts/revisions, audit times and budget-chunk metadata from equivalence). Do not jump past unapplied due work; separate requested target from processed-through watermark. An action dependent on time cannot run until due earlier effects resolve. Queued/incomplete advances return `deferred` and checkpoint; resume deterministically. All handlers bounded; reject zero-time recursive cycles; fairness, queue depth and event/actor/work limits measured across every phase. Distinguish environmental jobs from MAR agent inference budget. Each applied occurrence has durable receipt.
5. Snapshot/export includes compiled hash, state, RNG, time/watermark, lifecycle, schedule, receipt lineage and required mechanic versions. Load verifies compatibility; explicit fork has immutable ancestor history and new branch identity; old jobs/grants cannot write new branch. Restore is a new branch or explicit revision boundary; never pretend published external projections were undone atomically. Separate journal/event immutable prefix vs checkpoint compaction. Define canonical state+event serialization and deterministic equivalence tests.

## Continuous world authoring

The consumer runs the adaptive interview: genre/template preview, standard/custom/random, typed text/voice/Markdown, by-type questions with irrelevant type exclusion, review, unresolved/hidden distinction, draft persistence. Convert user intent to an inspectable `EnvironmentSpec`. MSR receives approved exact hash and cannot fill gaps with prose; random inspiration is a consumer operation, but generated specs still compile. Templates are immutable/versioned snapshots (never live linked to shared mutable catalog records).

Three distinct operations:

- **Materialize undefined detail:** host author may add compatible objects/locations through typed command with provenance; validate law, schema, namespace, resource creation authority and referenced scope. World-specific content only by default. Idempotent revisits; no arbitrary rewrite of established identity.
- **In-world creation:** actor follows a supported mechanic (move possessions, build, cook, trade) with inputs/time/capabilities and committed consequences. Same gate as every other action; no author privileges in character mode.
- **Amend constitution:** compile draft against existing state and all affected pending processes; report incompatibilities, required mappings, old/new hashes. Explicit author review; no retroactive historical rewrites; either apply forward with an atomic validated migration and effective event, or fork. Failed amendment leaves old world playable. Preserve historical receipts with law versions. Unknown implementation must be added and tested by developer first.

## Integration boundaries

```mermaid
flowchart LR
  MCR[MCR mind] -->|Intent/proposal| MAR[MAR tool host]
  MAR -->|Trusted action request| MSR[MSR environmental authority]
  MSR -->|Typed receipt| MAR
  MAR -->|Outcome| MCR
  MSR -->|Eligible virtual evidence| MAP[MAP perception/attention]
  MAP -->|Observation| MCR
  MSR -->|Durable outbox / scoped event| KGK[KGK knowledge projection]
  N[Optional independent client] -->|Spec / player request| MSR
  MSR -->|Player-safe projection| N
```

Core runs standalone with test doubles. All adapters are optional future work, not a delivery gate. NOESIS is only a source-audit reference and no integration is presumed. Adapters live outside core; verify actual sibling signatures first. KGK projections can lag, expose retry/failure watermark, isolate branch namespaces, no external success claim prior to acknowledgement. MAR host owns tool permissions/limits. MCR keeps private belief state, observes outcomes via evidence; MAP adapter optional (symbolic synthetic observation rather than pretending pixels/audio were captured). NOESIS remains owner of story, art, catalog, quests and player UI. If a quest reward affects inventory, it submits a declared environmental transfer with provenance. For integration choose sole authority per world and per field; any mirror in old state is read-only. Migration is opt-in, new test worlds first, explicit rollback via pre-cutover backup or branch, no live state change until approved.

## Open decisions requiring review before implementation

- Confirm name/path `MSR`, local Python+SQLite and discrete symbolic time abstraction for V1.
- Choose approved first pack list, integer logical unit and quantum per compiled profile (no universal in-game minute). No implicit general physical realism claims.
- Decide later whether a neutral host-side content service is warranted. Do not make KGK or MSR a universal authored content catalog by default.
- NOESIS migration is out of scope. Only consider a separate adapter proposal after both projects mature; no dual-writer migration planned.
- Establish privacy policy for shared vs private creator worlds at consumer level; MSR provides world/branch scope and authorized observations, not public server auth design.

## Revision 0.2 — portable module switches and multiple clocks

**Priority:** foundation, not an optional feature added after simulation code. The same concept should be independently adoptable by MAR, KGK, MCR, MAP and future modular projects; no shared library dependency is required. Keep four axes separate: constitutional permissions, installed/enabled mechanics, execution driver, and research feature switches. Disabling a runtime module never silently changes the laws or makes an unsupported action legal.

### Module contract

Each manifest declares stable module ID/version, supported modes and configuration schema, dependencies/incompatibilities, owned state/effects, inputs/outputs, determinism/side effects, shutdown/in-flight work behavior, diagnostic counters and migration/restart requirements. Modes: `disabled` (no work, explicitly unavailable), `shadow` (evaluate on isolated snapshot/RNG; no canonical mutations, live outbox, or time), `deterministic` (reproducible implementation), `active` (configured implementation, with explicit bounded input recording if nondeterministic). Modules can support a subset. Validate transitive dependencies, effective mode and required capabilities before start/change. Engine invariants, authorization, identity, causality, commit gate, receipt integrity and isolation cannot be disabled. An enabled mandatory constitutional mechanic without a compatible active resolver blocks activation; experimental shadow/disabled mechanics have an explicit unavailable result for dependent actions. No silent fallback.

Switch config is versioned, hash-pinned, scoped, host-owned, and saved with state, replay, traces and benchmark metadata. Changes occur at committed safe boundaries, record old/new config hashes and impact, handle queued/in-flight jobs explicitly, reject stale proposals, and preserve historical outcomes; incompatible changes require migration/fork/restart. Baseline deterministic full configuration is reference, ablations run only after full system validation.

### Clock driver architecture

```mermaid
flowchart LR
  M[Manual action/wait] --> C[Recorded clock input]
  S[Fixed step driver] --> C
  R[Real-time monotonic driver] --> C
  C --> T[Shared logical scheduler and watermark]
  T --> P[Enabled bounded processes]
  P --> G[Law and action gateway]
  G --> E[Commit event and effects]
```

- Manual: no wall-clock state progression; explicit host request determines advancement. Stepped: host-controlled fixed quantum/count, cancellable. Real-time: opt-in bounded monotonic driver converts elapsed time and rate into logical target inputs; pause/resume and catch-up policy explicit, no hidden background process at import/startup. A simulated clock is not wall-clock truth. External observations and real-time target sequence are persisted before consuming effects; replay consumes same inputs (and recorded nondeterministic plugin outputs if permitted) without sleeping. Never base entity/event identity on wall time.
- Driver switchover requires paused/safe boundary, logged config and logical watermark, no duplicate/skipped occurrence, no elapsed time inferred across downtime unless explicitly requested with bounded catch-up. Backpressure and pending time exposed, rather than quietly skipping. All modes share one scheduler, one state writer and the same law checks. Real-time means bounded best-effort progression, not a hard real-time guarantee.

### Independent V1 acceptance profiles

1. Minimal virtual agent test: two actor proposals contend for a finite resource; manual/stepped execution and exact replay. No notion of RPG class, quest or health required.
2. Domestic routine: rooms, supplies, bounded activities and assistance without mandatory combat or fantasy powers; symbolic, not medical/physical realism.
3. Autonomous environment: real-time driver advances scheduled resource changes/actor-independent processes while unattended in a bounded run; rate, pause, backlog and recorded replay tested with fake monotonic clock. Same engine and shared packs, no hardcoded profile/genre branching. Harbor fixture may remain an optional reference, not a dependency.
