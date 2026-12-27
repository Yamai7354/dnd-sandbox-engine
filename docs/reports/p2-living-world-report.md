# P2 Living World Detailed Report (DND-013 – DND-018)

- **Date:** 2026-12-26
- **Section:** P2 Living World (`DND-013` through `DND-018`)
- **Scope:** Deterministic world time, bounded simulation scheduler, persistent NPC actors with local knowledge, resource-constrained faction strategies, exactly-once threat clock resolution, event-driven quest transitions, and grounded narration context.
- **Overall Status:** Complete — 11/11 isolated tests passed in `8.22s`.

---

## Executive Summary

Section 3 adds a deterministic, turn/time-driven living-world simulation core with **zero per-entity cloud LLM calls**:
- World time advances deterministically on committed actions (travel, explicit wait) and is idempotent by `action_id`.
- Simulation phases run in strict order with explicit budgets (`max_actors_per_tick`, `max_events_per_tick`) that keep deferred work queued rather than silently dropped.
- NPCs carry goals, resources, relationships, and strictly local `knowledge` (never omniscient notes).
- Factions execute resource-constrained operations off-screen and respond concretely to player intervention.
- Threat clocks now track `active` → `triggered` → `resolved` explicitly so consequences resolve **exactly once** without repeated catastrophe narration.
- Quests enforce validated event-driven state transitions and deterministic deadline expiration.
- Narration receives a grounded context block of committed local events and actor-local NPC knowledge, forbidding text-only mutation of authoritative state.

---

## Files Added / Modified

| File | Action | Purpose |
| --- | --- | --- |
| `src/core/living_world.py` | Added | Deterministic simulation models and engine: `WorldEvent`, `NPCActor`, `FactionOperation`, `FactionState`, `QuestRecord`, `WorldSimulationState`, `grant_npc_knowledge()`, `propose_npc_action()`, `validate_and_apply_npc_proposal()`, `apply_faction_intervention()`, `transition_quest()`, `advance_world_time()`, and `build_grounded_narration_context()`. |
| `src/core/campaign_state.py` | Modified | Extended `DynamicClock` with `status: Literal["active", "triggered", "resolved"]`, `resolved_at_time`, `resolved_event_id`, and `mark_resolved()`; updated `tick()` so resolved clocks never re-trigger. |
| `src/core/session_store.py` | Modified | Added `"living_world"` to `SESSION_STATE_KEYS` for per-campaign scoping and clean reset. |
| `src/api/v2_routes.py` | Modified | Added `GET /api/v2/world/time`, `POST /api/v2/world/wait`, `GET /api/v2/world/actors`, `GET /api/v2/world/factions`, `POST /api/v2/world/factions/{faction_id}/intervene`, `GET /api/v2/world/quests`; wired deterministic `+30 min` world-time advance into `POST /api/v2/travel`; persisted `living_world` in versioned save/load/export/import; injected `build_grounded_narration_context()` into `/dm/turn/stream` and restricted catastrophe directives to unresolved `triggered` clocks only. |
| `tests/test_p2_living_world.py` | Added | 7 isolated acceptance tests covering DND-013 through DND-018 and P2 API integration. |
| `docs/tickets/README.md` | Modified | Updated status for DND-013 through DND-018 from `Planned` to `Done`. |

---

## Per-Ticket Breakdown

### DND-013 — Introduce world time and a bounded simulation scheduler
- `WorldSimulationState` persists `world_time`, `rng_seed`, `rng_state`, `processed_action_ids`, `pending_events`, `resolved_events`, and `last_tick_summary`.
- `advance_world_time()` runs 5 ordered phases: (1) due scheduled events, (2) bounded NPC policies, (3) resource-constrained faction operations, (4) triggered clock resolution, (5) quest expiration.
- Budgets (`max_actors_per_tick`, `max_events_per_tick`) cap work per tick while leaving remaining events queued.
- Duplicate `action_id` retries return `skipped_duplicate: True` without advancing time twice.
- **Evidence:** `test_dnd013_deterministic_replay_and_budget_preservation` (PASSED)

### DND-014 — Model persistent NPC actors, goals and knowledge
- `NPCActor` tracks `location`, `faction`, `goals`, `relationships`, `knowledge` (actor-local only), `resources`, `next_action`, `status`, and `last_acted_time`.
- `propose_npc_action()` produces deterministic utility proposals; `validate_and_apply_npc_proposal()` validates before mutating state and emitting a `WorldEvent`.
- **Evidence:** `test_dnd014_conflicting_npc_goals_and_local_knowledge` (PASSED)

### DND-015 — Implement faction strategies and off-screen action
- `FactionState` and `FactionOperation` progress independently of player presence when `resources >= resource_cost`, never twice on the same `world_time` tick.
- `apply_faction_intervention()` lets players adjust standing/resources or disrupt active operations with contrasting downstream outcomes.
- **Evidence:** `test_dnd015_faction_resources_and_intervention_contrast` (PASSED)

### DND-016 — Resolve threat clocks and delayed consequences exactly once
- `DynamicClock` now distinguishes `active`, `triggered`, and `resolved`.
- `advance_world_time()` creates a single `clock_consequence` `WorldEvent` and calls `mark_resolved()`. Subsequent ticks never re-fire.
- `/dm/turn/stream` only emits consequence directives for unresolved `triggered` clocks.
- **Evidence:** `test_dnd016_clock_resolves_exactly_once` (PASSED), `test_clock_triggers_only_once_on_completion` (PASSED)

### DND-017 — Create event-driven quest and opportunity transitions
- `QuestRecord` enforces valid transitions across `offered`, `discovered`, `active`, `resolved`, `failed`, `expired`, and `superseded` with `cause_event_id`.
- Ignoring time-sensitive quests past `deadline_time` transitions them to `expired` deterministically; terminal states reject further transitions.
- **Evidence:** `test_dnd017_quest_expiration_and_branching` (PASSED)

### DND-018 — Ground AI narration in committed facts and player perception
- `build_grounded_narration_context()` surfaces only discoverable committed events relevant to `current_location` and actor-local `knowledge` for NPCs present there.
- Explicitly omits hidden goals, non-discoverable events, and distant NPCs, and instructs the narrator never to grant items, change HP, teleport, or complete quests by text alone.
- **Evidence:** `test_dnd018_grounded_narration_context_uses_local_perception` (PASSED)

### API Integration
- `test_p2_api_wait_intervene_and_save_roundtrip` verified public quest filtering, idempotent `/world/wait`, save/restore of `world_time`, and faction operation disruption via `/world/factions/{id}/intervene` (PASSED).

---

## Verification Command & Result

```powershell
e:\ai\dnd\.venv\Scripts\python.exe -m pytest tests/test_p2_living_world.py tests/test_ruleset_and_state.py -v --tb=short --basetemp e:\ai\dnd\.pytest_tmp
```

- **Result:** `11 passed, 1 warning in 8.22s` — exit code `0`.

---

## Known Limitations & Notes for Next Section

- **Automatic seeding of `living_world` from `DirectorNotes`:** Genesis currently writes `DirectorNotes` and KG edges; automatic one-way seeding into `NPCActor`/`FactionState`/`QuestRecord` records will be showcased cleanly in `DND-021` (repeatable original sandbox scenario).
- **UI controls for waiting/intervening:** P2 backend routes are ready and tested; frontend time-advance and showcase polish will integrate cleanly during `DND-021` / `DND-022`.
- **Next section:** Ready for **Section 4 — P3 Gameplay Depth (`DND-019` – `DND-022`)**.
