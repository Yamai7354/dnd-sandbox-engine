# Session identity, persistence and restore

**Frozen F3 baseline:** `4b04195`. Scope is the pair `(campaign_id, world_id)`; branch generation fences historical execution after restore/undo/reset, and revision orders authoritative changes. A single application has one active scope, even though its database contains multiple saved worlds.

```mermaid
flowchart TB
    Menu[Main menu and My worlds] --> Registry[Session registry]
    Registry --> Active[Active campaign and world]
    Active --> Load[Switch scoped services, inventory and memory]
    Load --> State[(Scoped canonical state)]
    State --> Turn[Action or turn, expected revision and identity]
    Turn --> Lock[Scope lock and validation]
    Lock --> Commit[Commit state, receipt and pending jobs]
    Commit --> State
    Commit --> Jobs[Postcommit delivery and projection]
    State --> Resume[Resume current saved state]
    Resume --> Active
```

`SessionRecord` includes revision, world time, branch generation and retired identifiers. `TurnRecord` tracks pending/awaiting-roll/committed/failed status plus projection indicators; `PendingCheck` is bound to campaign, world, turn, revision, ruleset and expiry. Explicit mechanical receipts and turn IDs guard supported duplicate requests. `scoped_get` supports legacy default-world fallback, which is not an invitation to share state across new worlds. In-memory locks and active selection are single-process, not distributed multi-user isolation.

## Resume is not the same operation as restore

```mermaid
flowchart TD
    Current[Current active scoped state] --> Snapshot[Named save or export schema v2]
    Snapshot --> Restore[Load slot or import into active scope]
    Restore --> Fence[Advance branch and revision; invalidate old work]
    Fence --> State[Restored scoped game state]
    Fence --> Projection[Derived graph and index recovery boundaries]
    Current --> Resume[Menu or session resume]
    Resume --> Existing[Select existing persisted world without rewind]
    State --> UI[Refresh player-safe view]
    Existing --> UI
```

| Operation | Route | Meaning |
| --- | --- | --- |
| Select / create session | `/sessions`, `/sessions/switch`, `/sessions/resume` | Registry and active scope management |
| Starter resume | POST `/adventures/resume` | Switch to initialized world; unknown world rejected |
| Named save | GET/POST `/dm/saves` | Enumerate or capture snapshot in current scope |
| Load/delete | POST `/dm/saves/{slot_id}/load`, DELETE `/dm/saves/{slot_id}` | Restore state or remove slot |
| Undo/reset | POST `/dm/undo`, `/dm/reset` | Explicit state/branch changes, not menu navigation |
| Exchange | GET `/campaign/export`, POST `/campaign/import` | Export/restore save bundle; import targets active scope, not an automatic new world |

All paths above are relative to `/api/v2`. The v2 save payload includes ruleset, character, location/gold/inventory, clocks, director/lore/mechanics, turn log, discovery/journal, living-world state, cognition/activities, merchants, resolved encounters, starter and Stoneglass progress, blueprint, hero ID, governance switches/manifest, template snapshots/instances, messages and KG checkpoint metadata. It is a selected snapshot, not a dump of every runtime table; full postcommit/causal ledgers and external projections are not portable snapshot contents. Older save schemas have compatibility handling; newer unsupported versions are rejected. Import is not promised to be an atomic cross-store transaction or a full backup. Keep an independent file backup before destructive operations.

## Store boundaries and recovery

| Store | Authority and recovery scope |
| --- | --- |
| Runtime `dnd_state.db` (configurable) | Authoritative world state, session registry, saves, action/turn receipts, jobs and causal ledger |
| `data/campaigns/<id>/kgk.db`, `graph.json` | Derived/published knowledge and graph view; provenance/branch limits differ from canonical restore |
| Optional vector index | Scoped semantic retrieval, not authoritative gameplay; rebuild/replay may need separate action |
| Catalog, art, diagnostics | Reference content, visual assets and observations, not all part of save payload |

Branch changes prevent old pending jobs from applying to the restored branch; retries of committed action follow-up must not replay time or rewards. Cross-database projection and already-published history have separate recovery limitations. See [postcommit runtime](postcommit-runtime.md) and [causal event distribution](causal-event-distribution.md). For file backup and operational instructions see [launch guide](noesis-launch-guide.md); physical backup should preserve the scoped data directory and asset files if they are needed, not only the save JSON.

**Evidence:** F1 full isolated suite included save/undo/reset, causal branch isolation and fault recovery. F2 returned from The Dying Kingdom to completed Stoneglass with time, currency, item, XP, quest and relationship intact. Named save/import and branch fault coverage is automated, not a demonstrated multi-device disaster-recovery drill. See [release report](reports/noesis-release-verification.md).

Sources: `src/core/session_store.py`, `game_persistence.py`, `campaign_state.py`, `database.py`, `src/api/v2_routes.py` (`_switch_scope`, `_build_full_save_payload`, `_restore_save_payload`), `tests/test_save_load_reset.py`, `test_p0_foundation.py`, `test_postcommit_recovery.py`, `test_starter_navigation.py`.
