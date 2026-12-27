# P3 Gameplay Depth & Showcase Detailed Report (DND-019 – DND-022)

- **Date:** 2026-12-26
- **Section:** P3 Gameplay Depth (`DND-019` through `DND-022`)
- **Scope:** Atomic trade & rest actions, shared narrative/structured encounter resolution, repeatable Saltwind Crossing showcase scenario with two diverging branches, end-to-end isolated verification, and friend-ready launch checklist.
- **Overall Status:** Complete — **47/47** isolated backend tests passed, React frontend production build succeeded in `298ms`.

---

## Executive Summary

With Section 4 complete, all **22 backlog tickets (`DND-001` – `DND-022`)** are implemented and tracked as `Done` in `docs/tickets/README.md`:
- Trade (`buy`/`sell`) and `rest` mutate gold, stock, inventory, HP, and deterministic world time atomically with `action_id` idempotency.
- Encounters resolve in both `narrative` and `structured` modes with equipment bonus calculation, explicit `victory`/`flee`/`defeat` outcomes, and exactly-once XP/gold rewards.
- The original **Saltwind Crossing** sandbox scenario (`POST /api/v2/showcase/seed`) demonstrates two materially different causal branches from the same initial save while keeping private secrets out of player payloads.
- Offline automated verification made **0 live model calls** and left the live `dnd_state.db` and sibling CRS/MAR/KGK services untouched.

---

## Files Added / Modified

| File | Action | Purpose |
| --- | --- | --- |
| `src/core/gameplay_actions.py` | Added | `Merchant`, `MerchantListing`, `execute_purchase()`, `execute_sale()`, `compute_equipment_bonus()`, `EncounterOutcomeResult`, and `resolve_encounter()`. |
| `src/core/showcase.py` | Added | Repeatable original showcase scenario `seed_saltwind_showcase()` (**Saltwind Crossing**: 3 locations, 2 competing factions, 2 persistent NPCs, merchant `Old Bram`, time-sensitive quest `Repair the Breakwater`, threat clock `Breakwater Breach`). |
| `src/core/session_store.py` | Modified | Added `"merchants"` and `"resolved_encounters"` to `SESSION_STATE_KEYS`. |
| `src/api/v2_routes.py` | Modified | Added `GET /api/v2/trade/merchants`, `POST /api/v2/trade/buy`, `POST /api/v2/trade/sell`, `POST /api/v2/rest`, `POST /api/v2/encounters/resolve`, `POST /api/v2/showcase/seed`; persisted `merchants` and `resolved_encounters` in versioned save/load/export/import. |
| `tests/test_p3_gameplay_and_showcase.py` | Added | 3 isolated end-to-end tests covering DND-019, DND-020, and DND-021 two-branch showcase replay. |
| `docs/tickets/README.md` | Modified | Updated status for DND-019 through DND-022 from `Planned` to `Done` (all 22/22 tickets done). |

---

## Per-Ticket Breakdown

### DND-019 — Connect exploration, resources and trade to real actions
- `execute_purchase()` atomically checks `action_id` idempotency, merchant existence, stock, funds, and inventory capacity before deducting gold, decrementing stock, and adding the item.
- `execute_sale()` validates ownership and merchant funds before transferring gold and removing the item.
- `POST /api/v2/rest` supports `short` (+60 min, +5 HP) and `long` (+480 min, full HP) rests idempotently via `action_id`.
- **Evidence:** `test_dnd019_atomic_trade_double_spend_and_rest` (PASSED)

### DND-020 — Resolve encounters and progression with shared mechanics
- `resolve_encounter()` supports both `narrative` and `structured` modes, respects `plot_armor` stakes, sums equipped item modifiers (`compute_equipment_bonus`), handles explicit `victory`, `flee`, and `defeat` outcomes, and prevents double-awarding XP/gold via `resolved_encounter_ids`.
- **Evidence:** `test_dnd020_encounter_equipment_bonus_and_exactly_once_rewards` (PASSED)

### DND-021 — Build repeatable original sandbox showcase scenario
- `POST /api/v2/showcase/seed` seeds **Saltwind Crossing** (`Saltwind Square`, `Tidewatch Pier`, `Lantern Foundry`; `Harbor Guild` vs `Foundry Keepers`; `Mara Kell` & `Tomas Vorn`; `Old Bram`).
- **Branch A:** Travel to `Tidewatch Pier`, disrupt `Harbor Guild`, wait 120m → `QST-BREAKWATER` expires and `FAC-GUILD` operation is `disrupted`.
- **Branch B:** Restore initial save, reinforce `Harbor Guild`, wait two ticks → `FAC-GUILD` operation reaches `completed`.
- Player view omits smuggler cellar, saboteur secret, and undiscovered `Foundry Keepers`.
- **Evidence:** `test_dnd021_saltwind_showcase_two_diverging_branches` (PASSED)

### DND-022 — Verify end-to-end experience and prepare friend-ready launch
- Verified full isolated backend suite (`47 passed`) and frontend production build (`298ms`).
- Confirmed zero live DB writes, zero sibling service modifications, and `0` live LLM/API calls during automated verification.

---

## Verification Commands & Results

1. **Full isolated backend suite (P0 + P1 + P2 + P3 + existing core unit tests):**
   ```powershell
   e:\ai\dnd\.venv\Scripts\python.exe -m pytest tests/test_p3_gameplay_and_showcase.py tests/test_p2_living_world.py tests/test_p1_game_surface.py tests/test_p0_foundation.py tests/test_v2_routes.py tests/test_ruleset_and_state.py tests/test_phase1_isolation_and_speech.py -v --tb=short --basetemp e:\ai\dnd\.pytest_tmp
   ```
   - **Result:** `47 passed, 1 warning in 95.86s (0:01:35)` — exit code `0`.
   - **Live model calls:** `0` (all tests used `MockLLMRouter`, `MockVectorStore`, `OfflineClientDouble`).

2. **Frontend production build:**
   ```powershell
   Set-Location "e:\ai\dnd\client"; npm run build
   ```
   - **Result:** `dist/index.html 0.72 kB`, `dist/assets/index-DOU98sSw.css 13.92 kB`, `dist/assets/index-CExWyX2P.js 257.53 kB`, `✓ built in 298ms` — exit code `0`.

---

## Friend-Ready Launch Checklist

### Offline Automated Verification (Completed)
- [x] Isolated storage/fixtures & CWD-independent path resolution (`DND-001`)
- [x] Session/world scoping, resume safety, turn idempotency, server-owned pending checks (`DND-002` – `DND-004`)
- [x] Versioned save/load/export/import, scoped reset, full undo (`DND-005`)
- [x] Idempotent KG/vector sync with provenance filtering & status visibility (`DND-006`)
- [x] Vite `:8001` proxy, dead combat code removed, hidden clocks & debug endpoints gated (`DND-007`)
- [x] Player-safe projection, scene shell, discovered map/travel, hero/inventory, journal (`DND-008` – `DND-012`)
- [x] Deterministic world time, NPC actors, faction ops, exactly-once clocks, quest transitions, grounded context (`DND-013` – `DND-018`)
- [x] Atomic trade/rest, encounter resolution, Saltwind Crossing two-branch showcase (`DND-019` – `DND-021`)
- [x] Production frontend bundle builds cleanly (`298ms`)

### Optional Live-Inference & Remote-Friend Smoke Tests (Manual, Opt-In)
- [ ] Back up `e:\ai\dnd\dnd_state.db` before launching against an existing campaign.
- [ ] Verify configured `.env` values (`DND_APP_PORT=8001`, `DND_INVITE_TOKEN` if exposing via tunnel, `LLM_PROFILE`, `VOICE_MODEL`).
- [ ] Launch via `start.bat` and verify `GET http://127.0.0.1:8001/api/health`.
- [ ] Seed **Saltwind Crossing** (`POST /api/v2/showcase/seed`) in a dedicated showcase campaign ID and play 5–10 minutes to smoke-test live DM streaming narration, dice check prompts, travel, and save/resume.
- [ ] If sharing remotely via Cloudflare Tunnel, confirm `DND_INVITE_TOKEN` blocks unauthenticated requests to `/api/v2/kg/*`, `/api/v2/dm/director`, `/api/v2/diagnostics`, and `?include_hidden=true`.
- [ ] Keep individual `DND-001.md`–`DND-022.md` markdown checkboxes synced in a separate docs cleanup if desired (`docs/tickets/README.md` is already updated to `Done` for all 22 tickets).
