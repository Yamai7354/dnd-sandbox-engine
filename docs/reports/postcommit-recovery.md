# Postcommit recovery integration report

Date: 2026-12-28. Implemented in the NOESIS repository, using isolated
databases and deterministic test doubles. See [runtime contract and diagrams](../postcommit-runtime.md).

## Verified evidence

| Run | Outcome |
| --- | --- |
| Prior regression selection: action intents, architecture observer, creature lifecycle, P0 foundation, autonomous authority, Stoneglass governed playtest | 28 passed (211.67s) |
| Recovery fault tests: atomic rollback, interruption after a gateway commit, branch isolation, partial episode repair, unavailable embedding retry | 5 passed (31.26s) |
| Final targeted legacy memory retry and embedding retry | 2 passed (15.44s; one overlaps recovery run) |
| Matched no-player simulation pilot | 1 passed, six measured waits (30.66s) |
| Vite production build | Passed, 1,756 modules transformed |

One test-only import path error occurred in an earlier targeted run, fixed
before the successful recovery run. Starlette/AnyIO emitted an existing
deprecation warning. No full unsafe live-app suite or interactive browser
QA was run; no external inference calls or intentional live save changes.
The broader regression selection ran before the final memory-retry and
diagnostic refinements; the final targeted tests covered the recovery and
memory-retry changes.

Fault injection verified that a successfully committed gateway proposal
survives an exception before the dispatcher records completion; original
batch and receipt are recovered, remaining jobs complete, repeat retry
does not increment the revision, and world time and player effects are
not replayed. A partial KG episode is repaired without duplicate channels;
embedding retry reuses the original admitted episode. Legacy projection
entries without replay inputs are retained and reported, not removed.

## Remaining limits

- Recovery is explicit through the hidden inspector, not a background
  worker. Unfinished governance blocks subsequent observed gameplay rather
  than silently advancing time. Single-process scope; external model
  invocations are not exactly-once.
- Scope and branch safety prevent old jobs from applying after restore.
  Already-projected cross-database data retains existing provenance and
  rollback limitations.
- The matched pilot uncovered a causal propagation gap: the scheduled
  flood resolved in both canonical worlds, but neither NPC cognition nor
  story agents received it; generic wait threads appeared instead. This
  was an open architecture finding at the time of this report, separate from queue reliability. It was subsequently remediated; see [causal event distribution evidence](causal-event-distribution.md).
  See [pilot report](emergent-simulation-pilot.md).

No migration of older incomplete episode queue entries was invented;
their records lack sufficient replay inputs.
