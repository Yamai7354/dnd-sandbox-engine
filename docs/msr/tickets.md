# MSR — Implementation backlog and Gemini handoff

**Date:** 2026-12-27 | **Status:** DEFERRED; all tickets planned, no implementation authorized until the owner restarts MSR after NOESIS. Read [audit](audit.md) and [architecture](architecture.md) first.

## Execution rules

- Build a new standalone `E:\ai\msr` project only after the owner explicitly resumes this deferred project. Do not modify NOESIS or sibling runtimes in phases 0–5. The repository containing these specs is not the target runtime.
- Python package `msr`, local SQLite, Pydantic or equivalent strict schemas, pytest, no live models, no network services, no copied `.env`, no new frontend. Start with standard library + minimal dependencies and record exact versions. Do not import any sibling package in core. Optional adapters are version-pinned extras.
- Preserve fail-fast, transparent behavior. No silent fallbacks, arbitrary executable law text, fake provider calls, broad exception swallowing, raw direct state writers, or assumptions that `unknown` means allowed. No unrequested account/auth/telemetry infrastructure. Host grants are needed for simulation authority, not product RBAC.
- Read reference sources, test behavior; reuse concepts instead of copying game-specific implementation. Report any contract change with rationale and alternatives before silently changing user-approved design. Maintain `docs/INDEX.md`, architecture/ownership diagrams, status by ticket, and phase reports with commands, evidence, decisions and known gaps.
- Build the full reference system before optional research ablations. Unit and acceptance verification during construction is required; do not expand into unrelated experimental features. Zero model calls throughout standalone phases.

## Phase 0 — Contracts and scope

| Ticket | Deliverable | Acceptance evidence |
|---|---|---|
| MSR-001 | Bootstrap repo, package, tests, doc index, supported platform and CLI smoke entry; copy approved spec references. | Fresh install in isolated venv; import core with no MAR/KGK/MCR/MAP or NOESIS installed; CLI exits cleanly. |
| MSR-002 | Finalize ownership matrix and versioned typed `EnvironmentSpec`, `LawDefinition`, `EntityRecord`, `ActionRequest`, host grant, receipt/event/observation contracts. Publish schema examples. | Strict validation denies unknown fields, missing IDs, invalid rates, malformed pointers and self-forged host grant; JSON round trip exact. |
| MSR-003 | Define discrete logical time, canonical serialization, deterministic ID/RNG protocol, supported units and explicit invariants; portable versioned feature-switch manifest, dependencies, modes and non-disableable core integrity. | Cross-process digest stable; invalid units, duplicate identities or references rejected; disabled/shadow/deterministic/active supported-mode validation; missing dependency/incompatible switches blocked; non-disableable commit/identity/authority invariants enforced. |

**Gate:** Proposed architecture choices approved; schema fixtures versioned; no runtime code dependency on siblings.

## Phase 1 — Executable laws and constitution compiler

| Ticket | Deliverable | Acceptance evidence |
|---|---|---|
| MSR-004 | Trusted mechanic-pack registry, switch-aware pack manifests, exact versions, typed property/action/process definitions, handlers with declared writes and dependency/mode diagnostics. | Missing pack/handler, duplicate handler, incompatible component schema, unsupported version blocked; no player-provided executable code. |
| MSR-005 | Constitution compilation, dependency/contradiction resolution, enabled/disabled/conditional capabilities, deterministic applicability index and precedence rules. | Reordered identical input has same canonical digest; missing dependency, cyclic rules, unresolved required decision, conflicting selectors and unsupported capability produce typed diagnostics. Explicit lawful scoped override succeeds. |
| MSR-006 | Compiler coverage report, draft/review hash contract, validated bootstrap plan; consumer-facing API has no LLM dependencies. | Unknown genre text does not imply fantasy; intentionally excluded rules handled; delegated/unknown mandatory mechanics block activation; optional descriptive unknowns do not. Confirm exact compiled hash before bootstrap. |

**Gate:** A world cannot become playable without complete executable support for enabled mandatory mechanics. Authoring ambiguity is reported before state initialization.

## Phase 2 — Canonical state and action gateway

| Ticket | Deliverable | Acceptance evidence |
|---|---|---|
| MSR-007 | SQLite persistence, immutable environment/constitution versions, generic entities/components and lifecycle, storage interface, atomic bootstrap. | Two worlds with same local IDs remain isolated; invalid references/ranges/containment cycles fail atomic bootstrap; restart preserves canonical state. |
| MSR-008 | Host-bound action gate, exact revision/branch/constitution checks, law matching and staged resolver, typed denial and trace. | Forged grants, unauthorized actor, missing handler, forbidden action, stale revision/constitution, invalid references and forbidden component writes rejected without effects. Hidden reasons redacted. |
| MSR-009 | Atomic commit of effects, revision, event, durable receipt, schedule and outbox with unique constraints and ambiguity reconciliation. | Identical retry returns original receipt after restart and after >200 other actions; conflicting payload or principal cannot replay; injected fault before/after commit has correct receipt/effect behavior. Independent connections contend on last resource; only valid winner succeeds. |
| MSR-010 | Generic typed resource ledger (transfer with quantities/units, authorized sources and sinks, capacity), entity ownership/location transfer and lifecycle effects. | No negative stock, invalid unit conversions, double ownership or unauthorized mint. Trade/meal/transfer fixtures use same mechanism. Conservation and referential checks hold on rejected and committed actions. |

**Gate:** Concurrency/fault tests show one canonical writer and exactly-once effects within durable receipt contract. Model/network calls zero.

## Phase 3 — Environmental simulation and replay

| Ticket | Deliverable | Acceptance evidence |
|---|---|---|
| MSR-011 | Deterministic bounded logical scheduler, ordered phases, process occurrence receipts, due backlog and watermark, fair selection and cycle limits. | No silent drops under low budgets; resume after restart; switch boundary handles pending jobs; shadow evaluation has no committed effects, RNG or clock changes; old jobs blocked after fork; no same-time infinite cycle; every phase obeys budget; skipped actor/action proposals do not become consequences. |
| MSR-012 | Manual/stepped/real-time driver interfaces, recorded monotonic real-time target sequence, stepped catch-up, rate/pause/resume, clock switch safety, named deterministic RNG and stable event IDs. | Identical replay byte-equivalent for canonical entities/events for same command stream; equivalent partitioned waits have same environmental effects at same time excluding outer command bookkeeping; action after incomplete catchup is blocked/deferred; fake monotonic clock tests verify pause, rate, backpressure and real-time record/replay without sleeps or wall-clock-derived IDs. |
| MSR-013 | Reference snapshots, export/import integrity, branch/fork, schema/pack and switch/clock configuration hashes; safe switch changes and immutable causal history. | Save/resume midway yields same continuation; invalid digest/pack mismatch fails visibly; new branch has independent state, lineage intact and old pending grants/receipts cannot mutate it. No published event erased by restore. |
| MSR-014 | Causal event subscription/receipt queries and durable, idempotent external outbox with scoped checkpoints. | Fake sink failure/retry succeeds without duplicate effects; ambiguous acknowledgement reconciled by delivery ID; projection lag exposed; unrelated worlds and branches cannot enumerate records. |

**Gate:** Deterministic replay, partition behavior, bounded queue and recovery validated offline; event sources are authoritative and receipt identity durable.

## Phase 4 — Continuous creation and perception

| Ticket | Deliverable | Acceptance evidence |
|---|---|---|
| MSR-015 | Generic template snapshot provenance and materialization jurisdiction (undefined, partial, established, historical) behind same transaction gate. | Valid gap-addition; repeat idempotent; incompatible or cross-world templates denied; established field change requires exact committed event/effect, not merely a nonempty reference; no automatic shared catalog promotion. |
| MSR-016 | Author amendment impact planner, new compiled versions, atomic migration or fork (explicit approved plan hash). | Conflict report lists affected entities/processes and required mappings; missing handler blocked; rejected amendments leave original playable; historical receipts retain original law versions; stale action rejected after successful change. |
| MSR-017 | Scoped observation eligibility and evidence envelopes; redacted receipt/trace/snapshot projections, host-bound observers. | Co-located permitted observers receive only eligible fields; distant or unauthorized observers cannot see private details; hidden predicates do not leak through error text or event metadata. Mind beliefs remain outside canonical state. |

**Gate:** Player/actor and author commands have different grants, yet all effects use one gateway. No silent law rewriting and no omniscient agent access.

## Phase 5 — Full runtime three-profile vertical slice and evaluation

| Ticket | Deliverable | Acceptance evidence |
|---|---|---|
| MSR-018 | Common trusted packs: location/containment, resource transfer, bounded activity, rest and scheduled state change. Optional trade/conflict and domestic assistance packs as deliberately abstract mechanics. | Pack implementations use public resolver contracts only; no core `if genre == ...`; explicit behavior when unsupported/disabled; no claims of medical or realistic physical simulation. |
| MSR-019 | Create three standalone fixture specs: minimal virtual agent resource contention, household routine without forced RPG conventions, and bounded autonomous environment driven by real-time clock. | Same engine and common packs run all three; manual/stepped/recorded real-time replay, resource contention, valid authoring, invalid actions denied; no per-genre core special casing. Art/text not necessary. |
| MSR-020 | Top-down full-system tests and verification report, combined deterministic runs, fault/concurrency/isolation matrices, budget/scale evidence, trace artifacts. | Full suite green; fixture state/event hashes verified across restarts; resource/revision/causal invariants; measure actual time/queue size, not speculative performance. Record limitations and unknowns. No live inference. |

**Gate:** User reviews all three profiles and complete system evidence. Test full engine first; future ablations after architecture is proven. Do not proceed to integration merely because unit tests pass.

## Deferred optional interoperability — not part of the implementation roadmap

| Ticket | Deliverable | Acceptance evidence |
|---|---|---|
| MSR-021 | MAR action tool + receipt lookup adapter with version-pinned host integration. | MAR invoke success and world denial distinguished; cancellation/ambiguous receipt safe; no core dependency. |
| MSR-022 | KGK committed-event projection adapter, branch-scoped namespace and causal provenance. | Durable retry, no duplicate knowledge effects, branch rebuild isolated; graph retraction cannot change MSR reality; no distributed atomicity claim. |
| MSR-023 | MAP synthetic observation adapter and MCR outcome/observation bridge (optional separate interfaces). | Evidence only reaches authorized actor; private MCR beliefs never become facts; duplicate proposal retry/receipt handled once; no mandatory sibling imports or network calls. |

NOESIS migration/integration is explicitly removed from this roadmap. Reconsider only as a separate future project after standalone evidence and explicit owner approval. The optional adapter tickets above may be revisited independently.

## Gemini implementation handoff prompt

> Only when the owner explicitly resumes this deferred project: build **Modular Simulation Runtime (MSR)** as an independent project, not an extension of NOESIS. Read `README.md`, `audit.md` and `architecture.md` in this specification bundle, then implement MSR-001 through MSR-020 in order after the owner approves the proposed location and design choices. Use the existing projects as read-only references, not as dependencies. Do not modify NOESIS, MAR, KGK, MCR, MAP, their data or configs. No live LLM calls. Keep the environment rules executable, explicit, fail closed and versioned. Build common mechanisms once, then test minimal agent-test, household routine and autonomous real-time profiles on the same runtime. Stop and report inconsistencies or unclear rules instead of inventing an unapproved workaround. Record each ticket's acceptance command, actual result, change rationale and remaining limitations. Do not implement optional interoperability until separately authorized. Do not integrate NOESIS. At each phase gate report the evidence; all core behavior must be testable without live agents or sibling services.

## Handoff checklist

- [ ] Owner confirms runtime name, location and V1 time unit/pack set.
- [ ] Gemini receives all four design files and read-only sibling source access.
- [ ] Fresh repo, no imported credentials, standalone environment and deterministic fixtures.
- [ ] Phase 0–5 verification reports and implementation status maintained.
- [ ] User approves standalone evidence; optional adapters require separate approval, no NOESIS migration planned.
