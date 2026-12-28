# Autonomous decision authority consolidation

Follow-up to architecture-integration-audit.md, December 28, 2026.

## Root causes

- Every elapsed gameplay tick previously ran the legacy NPC policy and then dispatched a second governed actor decision. Governance overwrote next_action and did not apply the same mechanical consequences.
- Factions could spend resources for a legacy progress step, then advance again through ADVANCE_OPERATION without spending resources or respecting last_tick_time.
- The old wait actor cap did not constrain the separate governance scheduler.

## Runtime contract

- Gameplay selects actor/faction owners independently through GovernanceSwitches.actor_authority and faction_authority (default governed). The existing deterministic policy remains a selectable baseline; no dual mutation. Disabled/shadow governance (or disabled domain coordination for factions) leaves the baseline owning the corresponding simulation phase. Existing non-autonomous story/quest governance remains independent.
- Each positive elapsed-time tick persists its owners and NPC action cap. Changing switches applies on the next elapsed tick. The scheduler and gateway respect the current epoch; an actor may act once per clock value, and a faction may launch or progress at most one operation per clock value. Explicit zero-duration waits cannot clear the cap.
- Shared goal-policy primitive preserves goal-specific zero-cost choices; cognition can override through safety and subjective beliefs. Both policies share mechanical effects, including gathering resources. The governed path remains validated through MAR/gateway; unknown model action labels are rejected.
- Shared faction step charges the operation's resource cost, increments progress by exactly one, or pauses if underfunded. New autonomous launches retain their launch cost and require enough current resources to fund the default two steps. The fixture for the Stoneglass showcase now gives the Lantern Compact three resources so a launch and two paid steps are possible. Direct authorized launch proposals retain their original cost validation: an underfunded operation can pause later.
- A faction cannot mark an operation completed via a status update unless its progress is sufficient; terminal operations cannot be reopened by that handler. Host/player intervention remains distinct.
- The scheduler can defer work rather than silently executing a baseline fallback when governed ownership has been selected and its budget is exhausted.

## Diagnostics

Diagnostics > Execution Inspector shows world-local configured owners and the last elapsed epoch. Its controls use the existing switch endpoint with expected config hash and world identity. The trace shows baseline checkpoint skipped/observed, actual governance authority, scheduler cap, read-only counterfactual predictions on selected governed jobs, governed choices, and gateway outcomes. World Simulation rollups distinguish baseline work from governed actor commits and faction launch/progress/pause counts. Historical traces before consolidation are not rewritten.

The comparison is decision-level, not a second simulated world or a causal effectiveness evaluation; baseline predictions are pure reads over the same pre-action state. When baseline owns a domain no governed action is submitted. Shadow governance remains non-mutating; it is not a second executing simulation.

## Explicit limitations

- The old baseline remains intentionally selectable, not deleted. Baseline autonomous actions are local deterministic simulation, while governed actions use the gateway.
- Off-screen timing is still one opportunity per positive clock advance, not a fixed elapsed-time recurrence; a long wait does not simulate each hour of actor/faction actions. The ecology clock differs.
- Durable postcommit recovery and full branch-safe queued-job recovery remain separate work. Governed motion is not silently backfilled by a baseline on failed dispatch.
- Active creature population materialization, freeform/structured action unification, and independent wall-clock simulation remain open.
- Underfunded paused operations still require an explicit resume policy; no new automatic economic replenishment was invented.
- Tests run with isolated saves and deterministic reasoning; no live inference or active save modifications.

## Verification
- Final suite: 31 passed (authority API and gateway tests, epoch budget and owner guard, living world, governance P6/P7/P9/P10, Stoneglass governed playtest, diagnostics anchors).
- Earlier integration pass: 11 passed (authority API, architecture paths, governance API and vertical slice); final epoch safeguard subsequently exercised in the 31-test suite.
- Frontend production build: passed. Browser rendering on the running instance was not checked.
- One Starlette/AnyIO deprecation warning, unrelated to the implementation.
