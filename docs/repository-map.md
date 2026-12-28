# Repository & API map (F3 checkpoint)

**Baseline:** `4b04195` (2026-12-28). This supersedes the historical `c5170c1` source map. The original remains in Git history. Runtime data, credentials, virtualenvs and build outputs are deliberately excluded. Endpoint presence documents a mounted handler, not proof that every path is usable in the UI or that all behavior has been validated.

## Source and responsibility map

| Area | Current sources | Guide |
| --- | --- | --- |
| Application and scope | `src/api/app.py`, `v2_routes.py`, `core/session_store.py`, `database.py`, `game_persistence.py`, `campaign_state.py` | [Session persistence](session-persistence.md) |
| Play shell | `client/src/App.jsx`, `reader.css`, `components/LaunchMenu.jsx`, `ChatPanel.jsx`, `SceneObjects.jsx` | [Architecture atlas](release-architecture-atlas.md) |
| Player panels | `WorldMapPanel.jsx`, `CharacterPanel.jsx`, `JournalPanel.jsx`, `RulesPanel.jsx`, `DiceRoller.jsx` (under `client/src/components/`) | [Player actions](player-action-resolution.md) |
| Guided creation | `WorldCreatorPanel.jsx`, `core/world_creation_draft.py`, `fantasy_constraints.py`, `world_aware_hero.py`, `world_genesis.py`, `world_blueprint.py`, `world_compiler.py` | [Guided creation](guided-world-creation.md) |
| Starter and action mechanics | `core/starter_adventures.py`, `stoneglass.py`, `action_intents.py`, `gameplay_actions.py`, `ruleset.py`, `mechanics/`, `player_view.py` | [Stoneglass](stoneglass-opening.md) |
| Living world | `core/living_world.py`, `ecology.py`, `world_emergence.py`, `governance/` | [Living world](living-world-runtime.md) |
| Durable work | `core/postcommit.py`, `causal_events.py`, `governance/causal_distribution.py`, `gateway.py`, `integration.py`, `scheduler.py` | [Postcommit](postcommit-runtime.md), [causal distribution](causal-event-distribution.md) |
| Authoring / configuration | `core/catalog_db.py`, `template_inheritance.py`, `authoring_modes.py`, `switch_manifest.py` | [Content authoring](content-authoring.md) |
| Narrative and recall | `core/dm_pipeline_v2.py`, `dm_context_pipeline.py`, `story_director.py`, `lorebook.py`, `memory/`, `llm_client.py`, `ai_clients.py` | [Memory](memory-and-admission.md) |
| Art and audio | `core/artwork.py`, `starter_artwork.py`, `speech.py`, `AssetWorkshopPanel.jsx`, `SceneArtwork.jsx`, `EntityArtwork.jsx`, `VoiceControls.jsx`, `AmbientAudioToggle.jsx` | [Artwork workshop](artwork-workshop.md) |
| Developer observation | `core/diagnostics.py`, `architecture_observer.py`, `DiagnosticsPanel.jsx`, `ArchitectureInspector.jsx`, `EcologyInspector.jsx`, `IntelligenceDiagnostics.jsx` | [Diagnostics](diagnostics-and-analytics.md) |
| Setup | `start.bat`, `pyproject.toml`, `uv.lock`, `client/vite.config.js` | [Launch guide](noesis-launch-guide.md) |

Backend paths beginning `core/` are under `src/`; component-only names are under `client/src/components/`. Some helper modules are not mounted as standalone endpoints (e.g. legacy combat utility). The production app serves built React static assets; the dev proxy is separate. Reference [system topology](architecture.md) for actual execution flow.

## Client navigation

```mermaid
flowchart LR
    A[App] --> M[Launch menu]
    M --> C[World creator]
    M --> S[Scene shell]
    C --> S
    S --> N[Nearby objects and action composer]
    S --> P[Map, Hero, Journal]
    S --> E[Artwork, Rules, Dice]
    N --> V[FastAPI v2]
    P --> V
    E --> V
    A -.-> D[Explicit diagnostics URL]
    D --> V
```

The active scope comes from server state, not browser preference. Normal scene actions and supported chat intents share authoritative mechanical handlers; arbitrary narrative actions use the DM pipeline. Server state updates refresh relevant panels. Menu return is not reset. The app supports a responsive single-player scene and drawer layout, not concurrent multi-user sessions.

## Mounted routes

`src/api/app.py`: `GET /api/health`; `WS /api/ws/state` (legacy socket accepts then closes); static frontend mount if built. The following inventory is extracted from decorators in `src/api/v2_routes.py`; every listed relative path uses `/api/v2`. Do not treat a route name as authorization to call it on a live campaign; inspect handler guards and body schema first. Some older research/author helpers have partial integration and are not player-facing.

| Route group | Mounted methods and relative paths |
| --- | --- |
| `sessions` | `GET /sessions`; `POST /sessions`; `POST /sessions/switch`; `POST /sessions/resume` |
| `adventures` | `GET /adventures/menu`; `POST /adventures/resume`; `POST /adventures/start` |
| `scene` | `GET /scene/objects`; `POST /scene/interact` |
| `rulesets` | `GET /rulesets/presets` |
| `ruleset` | `GET /ruleset`; `PUT /ruleset`; `POST /ruleset/patch`; `POST /ruleset/propose` |
| `roll` | `POST /roll` |
| `checks` | `GET /checks`; `POST /checks/{check_id}/resolve` |
| `character` | `GET /character`; `GET /character/archetypes`; `POST /character`; `POST /character/generate` |
| `clocks` | `GET /clocks`; `POST /clocks`; `POST /clocks/{clock_id}/tick`; `DELETE /clocks/{clock_id}` |
| `dm` | `POST /dm/turn/stream`; `GET /dm/saves`; `POST /dm/saves`; `POST /dm/saves/{slot_id}/load`; `DELETE /dm/saves/{slot_id}`; `POST /dm/reset`; `GET /dm/session`; `GET /dm/director`; `POST /dm/start`; `POST /dm/recap`; `POST /dm/session-zero`; `POST /dm/undo` |
| `world` | `POST /world/generate`; `GET /world/time`; `POST /world/wait`; `GET /world/actors`; `GET /world/factions`; `POST /world/factions/{faction_id}/intervene`; `GET /world/quests` |
| `kg` | `GET /kg/stats`; `GET /kg/view` |
| `memory` | `GET /memory/status`; `POST /memory/retry-projections` |
| `diagnostics` | `GET /diagnostics`; `POST /diagnostics/postcommit/retry`; `GET /diagnostics/architecture`; `GET /diagnostics/analytics`; `POST /diagnostics/clear`; `GET /diagnostics/system` |
| `speech` | `GET /speech/status`; `POST /speech/tts`; `POST /speech/stt`; `GET /speech/voices` |
| `lore` | `GET /lore`; `POST /lore`; `POST /lore/import`; `DELETE /lore/{entry_id}` |
| `campaign` | `GET /campaign/export`; `POST /campaign/import` |
| `state` | `GET /state/player`; `POST /state/discover` |
| `map` | `GET /map` |
| `travel` | `POST /travel` |
| `inventory` | `GET /inventory`; `POST /inventory/items`; `DELETE /inventory/items/{item_id}`; `POST /inventory/equip`; `POST /inventory/unequip` |
| `journal` | `GET /journal`; `POST /journal` |
| `trade` | `GET /trade/merchants`; `POST /trade/buy`; `POST /trade/sell` |
| `rest` | `POST /rest` |
| `encounters` | `POST /encounters/resolve` |
| `showcase` | `POST /showcase/seed` |
| `creation` | `POST /creation/drafts`; `GET /creation/drafts/{draft_id}`; `PATCH /creation/drafts/{draft_id}`; `POST /creation/drafts/{draft_id}/hero-options`; `POST /creation/drafts/{draft_id}/launch` |
| `author` | `POST /author/items/preview`; `POST /author/items/apply` |
| `genesis` | `POST /genesis/run`; `GET /genesis/blueprint` |
| `emergence` | `POST /emergence/history`; `POST /emergence/materialize` |
| `assets` | `GET /assets/workshop`; `POST /assets/sync`; `POST /assets/import`; `POST /assets/library/import`; `POST /assets/assign`; `GET /assets/image/{digest}`; `GET /assets/scene` |
| `governance` | `GET /governance/status`; `POST /governance/switches` |

SSE turn events include `roll_required`, `meta`, `token`, `error`, `done`. Tokens are provisional; completion and postcommit status matter. See [player action resolution](player-action-resolution.md).

## Test and evidence map

| Target | Test anchors |
| --- | --- |
| Foundation and persistence | `test_p0_foundation.py`, `test_save_load_reset.py`, `test_starter_navigation.py`, `test_phase1_isolation_and_speech.py` |
| Player mechanics and UI/API | `test_action_intents.py`, `test_stoneglass_opening.py`, `test_stoneglass_governed_playtest.py`, `test_p1_game_surface.py`, `test_p3_gameplay_and_showcase.py` |
| Creation and content | `test_p11_fantasy_foundation.py`, `test_p12_guided_creation.py`, `test_p13_p14_living_authoring.py`, `test_p15_p16_starters_and_release.py`, `test_p11_p16_integrated_acceptance.py` |
| World time and creatures | `test_p2_living_world.py`, `test_creature_lifecycle.py`, `test_autonomous_authority.py`, `test_p5_world_emergence.py` |
| Governance and experiments | `test_p6_agent_governance.py` through `test_p10_evaluation_and_ablations.py`, `test_governance_api_integration.py`, `test_emergent_simulation_pilot.py` |
| Recovery, causal delivery | `test_postcommit_recovery.py`, `test_causal_distribution.py`, `test_architecture_observer.py` |
| Knowledge and inference | `test_kg_contracts_and_seed.py`, `test_kg_viewer.py`, `test_three_state_admission.py`, `test_local_world_context.py`, `test_mar_context_pipeline.py`, `test_llm_client.py` |
| Diagnostics and art | `test_diagnostics.py`, `test_diagnostics_anchors.py`, `test_asset_workshop.py` |

Test names are coverage anchors, not a comprehensive mapping of all assertions. F1 observed 170/170 isolated tests at `eea4f8f`; F2 changed CSS only, ran 19 targeted tests, built frontend and exercised desktop/mobile browser journeys. F3 recorded the owner-approved waiver of another full backend rerun. See [release verification](reports/noesis-release-verification.md). Tests that instantiate the default app require isolated environment paths even when other fixtures inject stores. Do not run the live launcher as an offline fixture.
