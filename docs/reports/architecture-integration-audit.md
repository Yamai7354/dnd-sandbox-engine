# Architecture integration audit — execution evidence

## Scope

Local source review plus offline API execution using isolated SQLite worlds and mocked narration. Stoneglass/Open Road is the reference fixture; The Dying Kingdom is the isolation control. No live save edits, no external model calls for this audit. The new Diagnostics > Execution Inspector uses the existing diagnostic trace store and records ordered checkpoints for freeform turns, structured scene interactions, travel, wait, rest and standalone encounter resolution. It distinguishes observed, skipped, warning, rejected, failed and unobserved checkpoints. History is scoped by campaign/world, with current branch shown by default.

## Actual paths

- Freeform: assessment -> scoped recall -> provisional narration -> living-world tick (unless OOC) -> authoritative SQLite commit -> admission/projection -> committed-event governance -> response. Freeform narrative mechanics remain distinct from scene interactions.
- Structured action / travel / wait / rest: resolved deterministic action (where applicable) -> living-world tick -> commit -> governance -> response.
- Tick: clock -> bounded scheduled events -> legacy NPC policy -> direct faction operation progress -> interval ecology -> threat/quest effects.
- Governance: committed-event dispatch -> subjective cognition -> scheduler -> actor/domain reasoning -> MAR/gateway proposal results -> projection outbox. These stages are observed from actual call sites, not inferred from the static module graph.
- Encounter resolution: mechanical rewards/outcome -> commit -> governance; currently no explicit world-time duration.

## Repaired

1. Freeform actions now call the shared clock/tick before committing. Conservative host-owned elapsed time: 2 minutes for combat, 5 for other in-world freeform turns, no elapsed time for OOC. The duration policy is a provisional design choice, not a simulation of real action length.
2. Rest now dispatches governance after its canonical commit; replay does not dispatch twice.
3. Ecology's 24-interval work bound previously marked all elapsed intervals processed. It retains only the actually processed interval; next elapsed tick can drain remaining backlog.
4. Freeform streams reject a stale precommit revision/branch/scope. Canonical turn record now commits atomically with chat/world state; final response revision is retained for idempotent replay even when governance advances additional revisions.

## Remaining integration findings

| Finding | Evidence | Recommended next work |
|---|---|---|
| Dual NPC policy | living_world.advance_world_time runs propose_npc_action / validate_and_apply_npc_proposal before governance.integration actor reasoning | Establish one authoritative action application path; compare legacy and governed decisions via controlled ablation, not silent replacement |
| Dual faction mutation | Tick already consumes resources/progresses operations before governed faction proposal generation | Single canonical operation ledger and causal/idempotency contract |
| Creature cognition gap | ecology populations are separate dictionaries, while governance subscribers come from sim.npc_actors | Define individual actor materialization at encounters and lifecycle/cognition handoff, keep populations aggregated offscreen |
| No independent world clock | World ticks invoked by player actions or wait, not wall-clock scheduled background work | Decide whether deliberate simulated time or optional offline/real-time clock is wanted; do not auto-advance on diagnostics polling |
| Freeform/structured divide | dm_turn_stream uses independent assessment, narrator-driven location detection and director faction reactions; scene_interact is the object-effect resolver | Route validated typed text intents to the same canonical action engine; no arbitrary narrator authority |
| Postcommit recovery | Canonical record now prevents replaying a committed turn, but derived memory/governance continuation is not a single durable retryable job | Durable postcommit queue and branch-safe recovery, including OOC policy |
| Encounter time | Standalone encounter resolution commits vitals/reward/governance without explicit elapsed time | Define encounter duration policy without double ticking |

## Interpretation

A visible execution checkpoint is evidence that the checkpoint ran for a retained request; it is not a proof of semantic correctness, always-on activity, full code coverage, or a guarantee that every agent acted. Zero jobs and rejected proposals are meaningful outcomes. Earlier branches can be inspected separately. Diagnostic trace retention is bounded by the existing store.
## Verification

- Diagnostics anchors, foundation and living-world regression group: 23 initially passed; one replay revision assertion exposed the existing mismatch between canonical and post-governance revisions. After repairing the stored response revision and strengthening the assertion, the targeted regression passed.
- Phase 11–16 integrated acceptance and governance API regression group: all 12 existing tests passed in the combined run.
- New architecture tests: four passed across targeted runs, covering Stoneglass world wait/rest, duplicate suppression, persisted history and world isolation, freeform time/OOC/interruption, ecology backlog, travel/structured purchase, and disabled governance. Narration is deterministic and mocked; this is not live-model evaluation.
- Frontend production build: passed. Browser rendering on the live instance was not inspected; restart the backend and refresh the client to see the inspector.

## Follow-up (December 28, 2026)
The dual NPC/faction authority findings have been remediated in the gameplay routes. See autonomous-authority-remediation.md for the ownership rules, tests and remaining limitations. The historical findings above record the original audit.

## Follow-up: creature lifecycle (December 28, 2026)
The disconnected population individual cognition finding has been remediated for compiled ecology-backed encounters. See creature-lifecycle-integration.md for the canonical model, tests and limits.
