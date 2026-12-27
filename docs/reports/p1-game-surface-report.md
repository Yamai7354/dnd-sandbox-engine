# P1 Playable Game Surface Detailed Report (DND-008 – DND-012)

- **Date:** 2026-12-26
- **Section:** P1 Playable Game Surface (`DND-008` through `DND-012`)
- **Scope:** Player-safe state projection with discovery provenance, game-first scene shell, discovered-world map & travel validation, character sheet & inventory actions, quest journal & observable relationship/consequence feedback.
- **Overall Status:** Complete — 21/21 isolated backend tests passed, React frontend production build succeeded in `313ms`.

---

## Executive Summary

With the P0 Foundation contracts in place, Section 2 builds the player-facing game surface strictly on top of revisioned, privacy-filtered state:
- Omniscient Director notes, NPC motives, faction secrets, hidden clocks, and undiscovered locations/quests never leave the server in player payloads.
- Discovery happens explicitly with provenance (`event_id`, `turn_id`, `source`, `ts`) and persists inside versioned saves.
- The UI is reorganized from a chat-and-rules layout into a game-first scene shell with dedicated **Map**, **Hero**, and **Journal** panels alongside secondary **Rules** and **Dice** tabs.
- Travel, inventory equip/unequip, and journal notes all mutate authoritative backend state, bump session `revision`, and refresh connected UI panels automatically.

---

## Files Added / Modified

| File | Action | Purpose |
| --- | --- | --- |
| `src/core/player_view.py` | Added | Typed `DiscoveryRecord`, `DiscoveryState`, `PlayerJournalEntry`, `PlayerStateView` (and sub-views), `record_discovery()`, `append_journal_entry()`, `build_player_state_view()`, and `get_reachable_destinations()`. |
| `src/core/session_store.py` | Modified | Added `"discovery_state"` and `"player_journal"` to `SESSION_STATE_KEYS` so they scope and reset cleanly per `(campaign_id, world_id)`. |
| `src/api/v2_routes.py` | Modified | Added `GET /api/v2/state/player`, `POST /api/v2/state/discover`, `GET /api/v2/map`, `POST /api/v2/travel`, `GET/POST/DELETE /api/v2/inventory*`, `POST /api/v2/inventory/equip|unequip`, `GET/POST /api/v2/journal`. Wired `discovery_state` and `player_journal` into versioned save/load/export/import and auto-discovery of visited locations/routes on committed turns. |
| `client/src/components/WorldMapPanel.jsx` | Added | Discovered-world map displaying current location, known routes, and reachable travel buttons calling `POST /api/v2/travel`. |
| `client/src/components/CharacterPanel.jsx` | Added | Character sheet summary, hero generator, equipment slots, and inventory CRUD/equip/unequip controls wired to `/api/v2/character*` and `/api/v2/inventory*`. |
| `client/src/components/JournalPanel.jsx` | Added | Known objectives, faction standings (attitude + numeric standing without private causes), discovered leads, observable consequences, and custom journal note form wired to `/api/v2/journal`. |
| `client/src/App.jsx` | Modified | Rebuilt as a game-first scene shell with **Scene** (primary), **Map**, **Hero**, **Journal**, **Rules**, and **Dice** tabs plus cross-panel refresh syncing. |
| `client/src/components/ChatPanel.jsx` | Modified | Accepted `onStateChanged` callback to trigger live refresh of Map/Hero/Journal panels when turns commit a new revision. |
| `tests/test_p1_game_surface.py` | Added | 5 isolated acceptance tests covering DND-008 through DND-012. |
| `docs/tickets/README.md` | Modified | Updated status for DND-008 through DND-012 from `Planned` to `Done`. |

---

## Per-Ticket Breakdown

### DND-008 — Define player-visible state and discovery projection

- **Changes:**
  - `src/core/player_view.py`: Added typed Pydantic projection models (`PlayerLocationView`, `PlayerNPCView`, `PlayerFactionView`, `PlayerQuestView`, `PlayerClockView`, `PlayerStateView`) and `DiscoveryState` provenance tracking.
  - Strictly omitted `secret`, `motive`, `threat_if_ignored`, `hook` (private quest hooks), `secret_twists`, `next_beats`, `foreshadowing`, `hidden=True` clocks, and undiscovered locations/NPCs/factions/quests from all player payloads.
  - Added `GET /api/v2/state/player` (consistent `revision` with `GET /api/v2/dm/session`) and `POST /api/v2/state/discover` (idempotent explicit reveal with `event_id`/`turn_id`/`source` provenance that bumps `revision`).
- **Acceptance evidence:**
  - `test_dnd008_player_projection_hides_secrets_and_undiscovered_entities` (PASSED)

### DND-009 — Replace chat-first layout with an immersive scene view

- **Changes:**
  - `client/src/App.jsx`: Organized the layout around the active **Scene** (`ChatPanel`) with secondary game tabs (**Map**, **Hero**, **Journal**) and utility tabs (**Rules**, **Dice**), working across desktop and mobile navigation bars.
  - Connected `onStateChanged` from `ChatPanel`, `WorldMapPanel`, and `CharacterPanel` via `refreshKey` so committed revisions keep every panel synchronized without opening developer views.
- **Acceptance evidence:**
  - `test_dnd009_frontend_scene_components_present` (PASSED)
  - `npm run build` succeeded in `313ms` (`dist/assets/index-CExWyX2P.js` `257.53 kB`).

### DND-010 — Build discovered-world map and travel interaction

- **Changes:**
  - `src/core/player_view.py`: Added `route_key()` (canonical undirected edge key) and `get_reachable_destinations()` returning only destinations connected via known routes or discovered locations.
  - `src/api/v2_routes.py`: Added `GET /api/v2/map` and `POST /api/v2/travel`. Travel checks `expected_revision` (409 on stale), validates reachability (400 without teleporting on invalid/undiscovered paths), updates `player_location`, records discovery, logs a travel event + journal entry, and bumps `revision`.
  - Wired committed `new_loc` changes in `/dm/turn/stream` to automatically record both locations and their connecting route in `discovery_state`.
  - `client/src/components/WorldMapPanel.jsx`: Renders only discovered areas and known routes with travel buttons for reachable destinations.
- **Acceptance evidence:**
  - `test_dnd010_map_and_travel_validation_and_persistence` (PASSED)

### DND-011 — Connect character creation, sheet and inventory UI

- **Changes:**
  - `src/api/v2_routes.py`: Added `GET /api/v2/inventory`, `POST /api/v2/inventory/items`, `DELETE /api/v2/inventory/items/{item_id}`, `POST /api/v2/inventory/equip`, and `POST /api/v2/inventory/unequip`. All mutations validate slots against `EquipmentSlot.ALL_SLOTS`, enforce carry capacity/slot limits, persist to scoped `inventory_items`, and bump `revision`.
  - `client/src/components/CharacterPanel.jsx`: Displays vitals, AC, XP, narrative goal (labeled as narrative), hero generator form, inventory weight/slot counters, add/remove item controls, and equip/unequip buttons.
- **Acceptance evidence:**
  - `test_dnd011_inventory_equip_unequip_and_validation` (PASSED)

### DND-012 — Add quest journal and relationship/consequence feedback

- **Changes:**
  - `src/core/player_view.py`: Added `PlayerJournalEntry`, `append_journal_entry()` (idempotent by `entry_id` or non-empty `event_id`), and `_standing_to_attitude()` mapping numeric standing to player-readable attitudes (`hostile`, `wary`, `neutral`, `friendly`, `allied`).
  - `src/api/v2_routes.py`: Added `GET /api/v2/journal` and `POST /api/v2/journal`. Returns only player-visible quests, faction standings, known NPCs, discovered facts, and observable consequence summaries (never private causes or raw payloads).
  - `client/src/components/JournalPanel.jsx`: Clean in-game panel for known objectives, standings, recent consequences, discovered leads, and player notes.
- **Acceptance evidence:**
  - `test_dnd012_journal_idempotency_and_privacy` (PASSED)

---

## Verification Commands & Results

1. **Isolated backend suite (P1 + P0 regressions):**
   ```powershell
   e:\ai\dnd\.venv\Scripts\python.exe -m pytest tests/test_p1_game_surface.py tests/test_p0_foundation.py tests/test_v2_routes.py -v --tb=short --basetemp e:\ai\dnd\.pytest_tmp
   ```
   - **Result:** `21 passed, 1 warning in 72.11s (0:01:12)` — exit code `0`.

2. **Frontend production build:**
   ```powershell
   Set-Location "e:\ai\dnd\client"; npm run build
   ```
   - **Result:** `dist/index.html 0.72 kB`, `dist/assets/index-DOU98sSw.css 13.92 kB`, `dist/assets/index-CExWyX2P.js 257.53 kB`, `✓ built in 313ms` — exit code `0`.

---

## Known Limitations & Notes for Next Section

- **Visual graph map vs list map:** `WorldMapPanel.jsx` currently renders a clean interactive list/card map with route connections and travel controls rather than an SVG/canvas node graph. This guarantees zero layout overlap on mobile and desktop while keeping travel authoritative; a spatial graph visualization can be layered on later without changing the API contract.
- **Automated browser visual check:** Frontend acceptance was verified via Vite production build (`npm run build`) and static component/contract tests; live browser visual QA is planned in the end-to-end showcase/verification phase (`DND-021`/`DND-022`).
- **Individual ticket markdown files:** `docs/tickets/README.md` tracks `DND-001` through `DND-012` as `Done`; individual `DND-008.md`–`DND-012.md` checkboxes remain unedited unless synced in a dedicated cleanup pass.
- **Next section:** Ready for **Section 3 — P2 Living World (`DND-013` – `DND-018`)**.
