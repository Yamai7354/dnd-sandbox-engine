# Causal event distribution - integration evidence

2026-12-28. Follow-up to [the original matched pilot](emergent-simulation-pilot.md).
The original report remains historical evidence, not a claim about the
repaired runtime. See [current architecture and diagrams](../causal-event-distribution.md).

## Matched experiment

Same two seeded offline worlds, same three 60-minute real API waits,
same baseline/governed authority switches, same initial shortages and
scheduled flood. Updated ecology now emits situated scarcity cues.

| Measure at 180 minutes, per world | Before | After |
|---|---:|---:|
| Flood resolved canonically | yes | yes |
| Local NPCs with actual flood experience refs | 0 | 2 |
| Story threads about actual flood | 0 | 1 |
| Generic wait story threads | 3 | 0 |
| Actual scarcity story threads | 0 | 2 |
| Pending continuation jobs | 0 | 0 |
| Pending causal facts | not tracked | 0 |

Both policies retained the original mechanical results: faction resources
2 -> 1 -> 0 -> 0, operation progress 0 -> 1 -> 2 -> 2 (paused), disrupted
population 2 -> 1 -> 0 -> 0 and protected population 2 -> 3 -> 3 -> 3.
One linked individual retired in each run. The guard, broker and crab
initially patrolled, gathered and foraged, respectively. Neither policy
outperformed the other in this small matched fixture.

The two scarcity threads correspond to separate actual losses, not
routine pulse artifacts. Combining related incidents into a longer
coherent story remains a distinct semantic improvement. The scheduled
flood's descriptive text was not interpreted as a mechanical resource
mutation; scarcity was a seeded fixture intervention.

## Verification

- Focused actual API test: local and distant NPCs; distinct faction
  memberships; private addressed event; actual gateway-generated child
  events; one scheduler selection and budget compliance; local-only
  player event projection; replay without duplicate event or revision.
- Transaction rollback and branch-isolated event identities tested.
- Depth-limit test: evidence retained and perceived, no new proposal beyond
  cap. Display history test captured all 205 resolved events even though
  the display history retained only 200.
- Fault-injection recovery revisited: interrupted committed gateway
  proposal retained its receipt, original batch completed, actual
  causal ledger delivered all pending evidence without duplicate IDs.
- Broad isolated regression selection: 27 passed (272.70s). Tests:
  test_emergent_simulation_pilot.py, test_postcommit_recovery.py,
  test_autonomous_authority.py, test_creature_lifecycle.py,
  test_architecture_observer.py, test_action_intents.py, test_p2_living_world.py.
- Targeted causal validation: 3 passed (93.36s; includes matched pilot).
  Additional bounds/recovery selection: 3 passed (32.19s; includes an
  overlapping recovery test). Four distinct new causal checks and the
  updated pilot verified across these runs.
- Vite production build passed (1,756 modules); existing Starlette/AnyIO
  deprecation warning. No live-model calls, no intentional live-save
  modifications, no interactive browser QA.

## Decisions and limits

Batch receipt is game-specific and single-process. Actual tick and gateway
facts are staged in canonical transactions. One scheduler selection
per dispatch; consequences are delivered immediately as evidence but
follow-on jobs wait for later gameplay. No polling-driven time, no
unrequested general-purpose MSR, no automatic historical event replay.
The causal ledger keeps delivered identities for dedupe and parent lineage;
storage growth is a future scaling consideration. Narrative quality,
generic multi-hop propagation beyond the configured depth, and broad
multi-seed experiments remain unverified.
