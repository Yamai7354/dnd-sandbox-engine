# P0 Foundation Detailed Report (DND-001 – DND-007)

- **Date:** 2026-12-26
- **Section:** P0 Foundation (`DND-001` through `DND-007`)
- **Scope:** Local-first, single-player runtime; isolated temporary SQLite/KG/vector fixtures; mocked inference; zero mutation of live `dnd_state.db` or sibling CRS/MAR/KGK services.
- **Overall Status:** Complete — 32/32 isolated backend tests passed, React frontend production build succeeded.

---

## Executive Summary

Before these changes, the v2 prototype had several structural risks that undermined trustworthy state persistence:
- Runtime SQLite was hardcoded to `sqlite:///e:/ai/dnd/dnd_state.db` and `CampaignMemoryHub` resolved `"data"` relative to CWD.
- Importing `api.app` immediately opened the live database.
- Runtime keys were global rather than scoped to `(campaign_id, world_id)`.
- Resuming a story via `/api/v2/dm/start` healed dead characters and appended duplicate starter clocks.
- Turn execution lacked `turn_id` idempotency, revision concurrency checks, per-campaign locking, and atomic post-stream commits.
- Manual dice outcomes were accepted directly from client payloads (`body.roll_result`).
- Save/load/import used inconsistent character keys (`character`, `character_data`, `active_character`), lacked schema versioning, and `/dm/undo` only restored ruleset/clocks.
- KG/vector writes lacked idempotency, revision/world provenance filtering, and separate `admitted` vs `committed` vs `indexed` reporting.
- Vite proxied to `:8000` (sibling CRS) instead of `:8001`, `DiceRoller.jsx` retained dead `/api/combat/start` code, and hidden clocks / KG debug endpoints lacked consistent player/developer separation.

All seven P0 Foundation tickets address these gaps cleanly with targeted modules and isolated regression tests.

---

## Files Added / Modified

| File | Action | Purpose |
| --- | --- | --- |
| `src/core/database.py` | Modified | Added `PROJECT_ROOT`, `resolve_data_dir()`, `resolve_database_url()`; updated `init_db()`. |
| `src/core/memory/hub.py` | Modified | Resolved default `data_root` via `resolve_data_dir()`; added `qdrant_store` DI override; made `record_episode()` and `record_lore()` idempotent; stamped provenance (`campaign_id`, `world_id`, `revision`, `is_current`) on vectors; filtered stale/retired/superseded hits in `search_semantic()`; preserved `dnd:hub`/`dnd:catalog` on graph export; resolved `recall_local_world_context()` to latest authoritative statement; added `last_error` tracking. |
| `src/core/session_store.py` | Added | Centralized module for `SessionRecord`, `TurnRecord`, `PendingCheck`, `CampaignLockRegistry`, `(campaign_id, world_id)`-scoped state helpers, chat message scoping, projection queue, and `reset_session_state()`. |
| `src/api/app.py` | Modified | Added `create_app(...)` factory supporting isolated DI overrides; replaced eager module-level `app` instantiation with lazy `__getattr__("app")`. |
| `src/api/v2_routes.py` | Modified | Added optional DI parameters to `build_v2_router()`; wired session scoping, `/sessions*`, `/checks*`, `/memory/*`, turn transactions, revision/idempotency guards, versioned save/load/export/import, full undo, scoped reset, hidden-clock filtering, and invite-token enforcement. |
| `client/vite.config.js` | Modified | Changed dev proxy target from `:8000` to `:8001` (configurable via `DND_APP_PORT` / `DND_API_TARGET`). |
| `client/src/components/DiceRoller.jsx` | Modified | Removed unused `Swords` import, `combatStatus` state, and dead `startCombat()` calling retired `/api/combat/start`. |
| `client/src/components/ChatPanel.jsx` | Modified | Tracked `revision`, generated `turn_id` per submission, sent `expected_revision`, locked `loading` until terminal `done`/`error` SSE event, and updated `handleRollPending()` to resolve server-owned `check_id` via `POST /api/v2/checks/{check_id}/resolve`. |
| `tests/conftest.py` | Modified | Replaced minimal `sys.path` stub with isolated fixtures (`isolated_data_dir`, `isolated_db`, `isolated_memory_hub`, `isolated_app`, `isolated_client`) and doubles (`MockLLMRouter`, `MockVectorStore`, `OfflineClientDouble`). |
| `tests/test_v2_routes.py` | Modified | Switched from live `src.api.app.app` to `isolated_client`; added CWD-independence and live-DB-isolation regression tests. |
| `tests/test_p0_foundation.py` | Added | 12 focused acceptance tests covering DND-002 through DND-007. |
| `docs/tickets/README.md` | Modified | Updated status for DND-001 through DND-007 from `Planned` to `Done`. |

---

## Per-Ticket Breakdown

### DND-001 — Isolate runtime storage and test fixtures

- **Goal:** Eliminate hardcoded live SQLite paths and CWD-relative KG data paths; add an app/router factory for isolated testing with mocked inference and vector stores.
- **Changes:**
  - `src/core/database.py`: Added `PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent`, `resolve_data_dir()` (resolving `DND_DATA_DIR` relative to `PROJECT_ROOT`), and `resolve_database_url()` (honoring explicit argument → `DND_DATABASE_URL` → `PROJECT_ROOT/dnd_state.db`).
  - `src/core/memory/hub.py`: Replaced `Path(os.getenv("DND_DATA_DIR", "data"))` with `resolve_data_dir(data_root)` and added optional `qdrant_store` override so tests inject `MockVectorStore` directly.
  - `src/api/app.py`: Introduced `create_app(...)` accepting `db`, `database_url`, `data_root`, `campaign_id`, `world_id`, `llm_router`, `inventory_engine`, `memory_hub`, `pipeline`, `speech`, `qdrant_url`, `qdrant_store`, `use_memory_only`, and `mount_frontend`. Made module-level `app` lazy via `__getattr__` so importing `create_app` never opens live stores.
  - `src/api/v2_routes.py`: Extended `build_v2_router()` with the same optional DI parameters.
  - `tests/conftest.py`: Provided `isolated_data_dir`, `isolated_db`, `isolated_memory_hub`, `mock_llm_router`, `mock_vector_store`, `isolated_app`, and `isolated_client`. Added `generate_text()` to `MockLLMRouter`.
  - `tests/test_v2_routes.py`: Removed live `app` import; used `isolated_client`.
- **Acceptance evidence:**
  - `test_paths_resolve_identically_from_repo_root_and_src` (PASSED)
  - `test_isolated_app_does_not_open_live_db` (PASSED)
  - `test_v2_ruleset_roll_and_clock_flow` (PASSED)
  - `test_v2_invite_token_blocks_when_configured` (PASSED)

### DND-002 — Bind campaign and world identity to the active session

- **Goal:** Establish one authoritative `(campaign_id, world_id)` session identity with explicit create/switch/resume, isolated runtime state, and no silent healing or duplicate starter clocks on resume.
- **Changes:**
  - `src/core/session_store.py`: Implemented `SessionRecord`, `normalize_id()`, `load_registry()`, `get_active_session()`, `set_active_session()`, `list_sessions()`, and `scoped_get()` / `scoped_set()` keyed by `session::<campaign_id>::<world_id>::<key>` (with `legacy_fallback=True` only on the initial default session so existing campaigns open unchanged).
  - `src/api/v2_routes.py`: Added:
    - `GET /api/v2/sessions`
    - `POST /api/v2/sessions` (validates IDs, creates, optionally switches)
    - `POST /api/v2/sessions/switch` (updates active session, switches KG scope, tracks `retired_world_ids` when switching worlds)
    - `POST /api/v2/sessions/resume` (resumes without healing or duplicating clocks)
  - `/api/v2/world/generate`: Added `adopt_world: bool = False`. Rejects requested or generated `world_id` mismatches with HTTP 409 unless `adopt_world=true`.
  - `/api/v2/dm/start`: Added `new_run: bool = False`. When resuming an existing story (`notes is not None`, empty `world_idea`, `new_run=False`), skips healing dead characters and deduplicates starter clocks by lowercase label.
- **Acceptance evidence:**
  - `test_dnd002_switch_worlds_isolates_state` (PASSED)
  - `test_dnd002_invalid_world_id_rejected` (PASSED)
  - `test_dnd002_resume_does_not_heal_dead_character_or_duplicate_clocks` (PASSED)
  - `test_dnd002_world_generate_rejects_mismatched_world_id` (PASSED)

### DND-003 — Create authoritative action and turn transaction contract

- **Goal:** Prevent overlapping overwrites, duplicate turn application, and partial mutations on failed generation; distinguish provisional streaming tokens from committed state.
- **Changes:**
  - `src/core/session_store.py`: Added `TurnRecord` (`status`: `pending` | `awaiting_roll` | `committed` | `failed`), `CampaignLockRegistry` (per-`(campaign_id, world_id)` `asyncio.Lock`), `bump_revision()`, `find_turn()`, and `upsert_turn_record()`.
  - `src/api/v2_routes.py`: Extended `StreamTurnBody` with `turn_id`, `expected_revision`, and `check_id`. In `/api/v2/dm/turn/stream`:
    - Acquires per-campaign async lock.
    - Rejects stale `expected_revision` with HTTP 409.
    - Returns idempotent `done` replay (`idempotent_replay: true`) if `turn_id` is already committed.
    - Stages HP/damage, clock ticks, location, mechanic events, director notes, and chat messages; commits them in SQLite only after streaming finishes cleanly.
    - On stream exception, records a `failed` `TurnRecord` with `committed=False`, leaves no partial authoritative state mutation, and emits terminal `type: "error"`.
    - Marks `meta` and `token` SSE events with `"provisional": true` and emits one terminal `done` or `error` event.
  - `client/src/components/ChatPanel.jsx`: Generates a `turn_id` per action, tracks and sends `expected_revision`, and keeps `loading` locked until terminal `done`/`error` arrives (removed premature unlock on first token).
- **Acceptance evidence:**
  - `test_dnd003_turn_idempotency_and_stale_revision` (PASSED)
  - `test_dnd003_failed_stream_leaves_no_partial_mutation` (PASSED)

### DND-004 — Bind manual rolls to pending actions

- **Goal:** Replace trusted client-supplied outcomes with server-owned pending checks bound to campaign, world, turn, revision, ruleset, modifier, DC, and advantage.
- **Changes:**
  - `src/core/session_store.py`: Added `PendingCheck` model and persistence helpers (`load_pending_checks`, `save_pending_checks`, `create_pending_check`).
  - `src/api/v2_routes.py`:
    - Rejects any `roll_result` without a server-owned `check_id` (HTTP 400).
    - Emits `roll_required` SSE with `check_id`, `turn_id`, `revision`, and `core_roll` when a roll is required.
    - Added `GET /api/v2/checks` and `POST /api/v2/checks/{check_id}/resolve` accepting optional `manual_rolls: list[int] | None`.
    - Validates die count and face bounds against the active ruleset, rejects wrong campaign/world (409), ruleset drift (409), already-resolved checks (409), and expired checks (410).
    - Computes outcomes identically for auto and manual rolls and records the event once.
    - Resuming `/api/v2/dm/turn/stream` with `check_id` loads the resolved server outcome without re-assessing a different action.
  - `client/src/components/ChatPanel.jsx`: Updated `handleRollPending()` to call `POST /api/v2/checks/{check_id}/resolve` and resume with `check_id` and `turn_id`.
- **Acceptance evidence:**
  - `test_dnd004_pending_check_rejects_forged_and_duplicate` (PASSED)

### DND-005 — Make save, restore, reset and undo coherent

- **Goal:** Create a versioned save format with canonical keys, scoped reset, coherent full-turn undo, and export/import round-trip compatibility.
- **Changes:**
  - Standardized on `SAVE_SCHEMA_VERSION = 2` and canonical `active_character` key everywhere (with legacy fallback reads for `character` and `character_data` on import/load).
  - `_build_full_save_payload()` / `_restore_save_payload()` cover `active_ruleset`, `active_character`, `player_location`, `player_gold`, `inventory_items`, `dynamic_clocks`, `dm_director_notes`, `world_lorebook`, `mechanic_events`, `turn_log`, `messages`, and `kg_checkpoint` metadata.
  - Incompatible future versions (`schema_version > 2`) are rejected visibly with HTTP 400.
  - Restoring a save bumps session `revision` so stale pre-restore vectors/requests are rejected/filtered.
  - `POST /api/v2/dm/reset` calls `reset_session_state()`, deleting only the active `(campaign_id, world_id)` keys plus its KG namespace; other campaigns and shared catalogs are untouched.
  - `POST /api/v2/dm/undo` restores full turn-before state (`active_ruleset`, `active_character`, `player_location`, `player_gold`, `dynamic_clocks`, `mechanic_events`, `dm_director_notes`, `messages`) and bumps `revision`.
- **Acceptance evidence:**
  - `test_dnd005_save_restore_schema_version_and_export_roundtrip` (PASSED)
  - `test_dnd005_reset_scoped_to_active_campaign_only` (PASSED)

### DND-006 — Synchronize knowledge graph and semantic memory

- **Goal:** Make graph and lore writes idempotent, stamp revision/world provenance on vectors, prevent stale/retired/superseded recall, preserve catalog/hub on export, and expose `admitted` vs `committed` vs `indexed` separately.
- **Changes:**
  - `src/core/memory/hub.py`:
    - Added `last_error: str | None = None` on `CampaignMemoryScope` for honest failure reporting.
    - Made `record_episode()` idempotent by `episode_id` and `record_lore()` idempotent by `entry_id`.
    - Stamped `campaign_id`, `world_id`, `revision`, and `is_current` on `upsert_vector()` payloads.
    - Filtered out `is_current=False`, retired/other `world_id`s, and `revision > max_revision` in `search_semantic()`.
    - Iterated `reversed(list(all_stmts()))` in `recall_local_world_context()` so latest authoritative statements override older properties.
    - Preserved `dnd:hub` and `dnd:catalog` namespaces in `ingest_contract_edges()` graph exports.
  - `src/api/v2_routes.py`:
    - Recorded `admitted`, `committed`, `indexed`, and `projection_errors` separately on each `TurnRecord`.
    - Enqueued failed KG episode writes into `projection_queue`.
    - Added `GET /api/v2/memory/status` and `POST /api/v2/memory/retry-projections`.
- **Acceptance evidence:**
  - `test_dnd006_idempotent_episode_and_retired_world_vector_filter` (PASSED)
  - `test_campaign_memory_hub_isolates_paths_and_namespaces` (PASSED)
  - `test_campaign_scope_record_and_recall_turn` (PASSED)

### DND-007 — Fix integration drift and hide private world data

- **Goal:** Point the Vite dev proxy at the game API, remove retired combat UI controls, omit hidden clocks from player payloads, and enforce invite tokens consistently on debug/private routes.
- **Changes:**
  - `client/vite.config.js`: Updated proxy target from `http://127.0.0.1:8000` to `http://127.0.0.1:8001` (with `DND_APP_PORT` / `DND_API_TARGET` overrides).
  - `client/src/components/DiceRoller.jsx`: Deleted unused `Swords` import, `combatStatus` state, and dead `startCombat()` method referencing retired `/api/combat/start`.
  - `src/api/v2_routes.py`:
    - `GET /api/v2/clocks` omits `hidden=True` clocks by default; `include_hidden=true` requires `_check_invite_token`.
    - `GET /api/v2/dm/session` omits private Director notes and hidden clocks.
    - Enforced `_check_invite_token` on `GET /api/v2/kg/stats`, `GET /api/v2/kg/view`, `GET /api/v2/memory/status`, `POST /api/v2/memory/retry-projections`, and `GET /api/v2/dm/director`.
- **Acceptance evidence:**
  - `test_dnd007_hidden_clocks_and_debug_endpoints_protected` (PASSED)
  - `test_dnd007_vite_proxy_and_diceroller_clean` (PASSED)

---

## Bug Found and Fixed During Verification

- **Symptom:** `test_dnd003_turn_idempotency_and_stale_revision` failed with `sqlalchemy.exc.IntegrityError: UNIQUE constraint failed: campaign_state.key` on `session::test-campaign::test-world::chat_messages`.
- **Cause:** `SessionLocal` is configured with `autoflush=False`. Calling `append_session_message(..., commit=False)` twice inside the same staged commit meant the second `SELECT` did not see the pending uncommitted `chat_messages` row, so SQLAlchemy attempted a duplicate `INSERT`.
- **Fix:** Added `db.flush()` at the end of `_raw_set_no_commit()` in `src/core/session_store.py`. This keeps the write inside the open transaction (still rollback-safe on failure) while ensuring subsequent queries in the same transaction observe staged rows.

---

## Verification Commands & Results

1. **Isolated backend suite:**
   ```powershell
   e:\ai\dnd\.venv\Scripts\python.exe -m pytest tests/test_p0_foundation.py tests/test_v2_routes.py tests/test_ruleset_and_state.py tests/test_phase1_isolation_and_speech.py -v --tb=short --basetemp e:\ai\dnd\.pytest_tmp
   ```
   - **Result:** `32 passed, 1 warning in 84.24s (0:01:24)` — exit code `0`.
   - **Warning:** Upstream `starlette.testclient` `DeprecationWarning` about `anyio.abc.BlockingPortal`.

2. **Frontend production build:**
   ```powershell
   Set-Location "e:\ai\dnd\client"; npm run build
   ```
   - **Result:** `dist/index.html 0.72 kB`, `dist/assets/index-DOU98sSw.css 13.92 kB`, `dist/assets/index-B3FLfAXx.js 236.32 kB`, `✓ built in 27.53s` — exit code `0`.

---

## Known Limitations & Follow-Up Notes

- **Projection queue replay:** `POST /api/v2/memory/retry-projections` currently tracks queue status and preserves errors truthfully, but full replay of persisted `MemoryEpisode` payloads from the queue is not yet wired to a durable episode blob store.
- **Individual ticket files:** `docs/tickets/README.md` status table is updated to `Done` for DND-001 through DND-007, while the individual `DND-001.md`–`DND-007.md` markdown files still have their original `Planned` headers/checkboxes (can be synced if desired).
- **Test runtime & temp dir:** In this Windows environment, pytest's default temp dir (`C:\Users\Randy\AppData\Local\Temp\pytest-of-Randy\pytest-current`) throws `PermissionError` during cleanup, so runs use `--basetemp e:\ai\dnd\.pytest_tmp`. Also, the 32-test batch took ~84s because `test_p0_foundation.py` exercises real in-memory KGK kernels and multiple FastAPI `TestClient` lifecycles.
- **Active DB migration:** Existing `e:\ai\dnd\dnd_state.db` was intentionally left untouched. Back it up before running against live data; default-session reads use `legacy_fallback=True` to open existing unprefixed keys cleanly without destructive migration.
- **Next section:** Ready to begin **P1 Playable Game Surface (`DND-008` – `DND-012`)** when you give the go-ahead.
