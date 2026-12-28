# Unified player action integration report

Date: 2026-12-28. Scope: explicit local action commands, scene and travel
transaction sharing, and diagnostic/documentation updates.

## Offline evidence

- 23 tests passed across test_action_intents.py, test_architecture_observer.py,
  test_creature_lifecycle.py, test_p0_foundation.py and test_starter_navigation.py.
- The action test starts Stoneglass in an isolated database; verifies unavailable
  target clarification without revision change, ledger discovery, travel time,
  creature attack, turn records, and replay without a second state mutation.
  Narrative assessment is deliberately disabled for this test.
- Vite production build passed (1,756 modules transformed).
- No live inference calls, no intentional modification of the live save, no
  frontend interactive visual test in this pass.

## Decisions and limitations

Explicit grammar and exact visible targets avoid allowing a model to mint
arbitrary authoritative effects. Unrecognized prose stays with the existing
narrative pipeline. Compound natural language, generic inventory/encounter
actions, and universal action compilation are not implemented by this change.
Clarification is noncommitting, so it is not stored as a canonical turn.
The shared scene and travel transactions persist a chat TurnRecord atomically
with mechanical changes. Governed follow-up remains postcommit and not fully
durable as one retryable job.

Architecture diagnostics now marks the observed action resolution branch.
Current architecture, action, authority/lifecycle and launch diagrams are
updated; historical readiness reports are explicitly labeled.
