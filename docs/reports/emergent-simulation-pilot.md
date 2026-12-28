# Matched emergent simulation pilot

Date: 2026-12-28. Offline, isolated scope; no external model calls.

**Historical baseline:** the propagation gap below was subsequently repaired and the matched experiment rerun. See [causal event distribution evidence](causal-event-distribution.md) for the current results. This is a
small diagnostic experiment, not a statistical validation of cognition.

## Hypothesis and design

Can independent world processes produce meaningful changes without a player
interaction, and can those changes reach cognition and story agents?

Two matched worlds ("baseline" and "governed") have the same seed, two
humanoid actors, one faction with a three-step relief operation and only
two resources, one species in two habitats, one linked creature in the
disrupted habitat, and a scheduled flood at minute 120. Baseline/governed
actor and faction authority are the only changed switches. Both retain
governance story/quest domains. No player action other than three explicit
60-minute wait requests; all runs pass through the actual mounted API,
durable postcommit queue and normal simulation tick. The disrupted habitat
starts with food 1; the protected habitat starts with food 10. The flood is
a separate scheduled event, not an implemented environmental mutation.
The initial resource shortage is a controlled fixture intervention.

## Observed matched outcomes

| Elapsed minutes | Faction supplies | Operation progress / status | Disrupted population | Control population | Linked creature retired | Flood resolved |
|---:|---:|---|---:|---:|---:|---|
| 60 | 1 | 1/3 active | 1 | 3 | 0 | No |
| 120 | 0 | 2/3 active | 0 | 3 | 1 | Yes |
| 180 | 0 | 2/3 paused | 0 | 3 | 1 | Yes |

Both configurations had the same measurements above. In both, the first
tick's guard patrolled, broker gathered resources, and crab foraged; at
minutes 120 and 180 the surviving guard patrolled and broker schemed.
All six gameplay waits finished with zero unfinished postcommit jobs.

```mermaid
flowchart LR
    F["Scheduled flood (120m)"] --> W["Canonical resolved world event"]
    W -.->|"Missing dispatch of actual event"| P["Situated NPC perception"]
    W -.->|"Missing dispatch of actual event"| S["Causal story thread"]
    WAIT["Generic world_wait event"] --> G["Governance"]
    G --> T["One generic story thread per wait"]
    R["Seeded food / faction resource scarcity"] --> E["Ecological decline and paid operation"]
    E --> X["Individual retirement and operation pause"]
```

| Measure (per world, at 180m) | Baseline | Governed |
|---|---:|---:|
| NPCs with flood experience refs | 0 | 0 |
| Story threads specifically about flood | 0 | 0 |
| Total story threads | 3 | 3 |
| Unfinished continuation jobs | 0 | 0 |

## Interpretation

Mechanics and bounded simulation behaved consistently; neither policy
outperformed the other in this minimal matched fixture. The creature
retirement followed materialized identity and population counts. The
simulation does not provide habitat migration here: retreat and scarcity
retirement exist, not a generalized migration system.

The significant failure is event propagation. The scheduled flood appears
in canonical resolved events but gameplay dispatch sends a synthetic wait
event to governance. Not one NPC perceived the actual flood and no story
thread referenced it; generic wait threads were nevertheless created.
The test intentionally records this semantic gap rather than asserting
that it is desired behavior. The current event routing needs to ingest
actual resolved events (including ecology, faction and scheduled events),
while maintaining causal budgets and not allocating a fresh NPC action
budget for every event in a tick. Only then should a larger matched
evaluation judge emergent story quality and policy differences.

## Reproduction

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_emergent_simulation_pilot.py -s -q --basetemp=.pytest_simulation_pilot
```

Result: 1 passed (six measured waits, 30.66 seconds; one deprecation
warning). The test prints the JSON measurement rows. No live save was
intentionally changed. This fixture is small, deterministic, and not a
live visual playthrough; broader causal experiments remain open.
