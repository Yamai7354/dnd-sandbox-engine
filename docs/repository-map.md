# Repository & API Map

Historical source map at `c5170c1`, supplemented by the current integration below. Runtime data, secrets,
virtualenvs and build outputs are deliberately excluded.

## Current integration additions (2026-12-28)

| Source | Responsibility |
| --- | --- |
| core/action_intents.py | Explicit affordance and destination resolution |
| core/architecture_observer.py | Request-scoped execution anchors and audit status |
| core/ecology.py | Aggregate ecology, local materialization and linked lifecycle |
| core/governance/ | Cognition, authority, scheduling, gateway and outbox |
| core/world_creation_draft.py, core/fantasy_constraints.py | Guided creation and explicit fantasy constraints |
| core/world_aware_hero.py, core/template_inheritance.py | World-aware hero and template resolution |
| core/authoring_modes.py, core/switch_manifest.py | Authoring modes and system switch definitions |
| core/stoneglass.py, core/starter_adventures.py | Local affordances and deterministic starter compilation |
| client/src/components/ArchitectureInspector.jsx, EcologyInspector.jsx | Observed path and population/individual diagnostics |
| client/src/components/IntelligenceDiagnostics.jsx | Governance diagnostics |
| client/src/components/WorldCreatorPanel.jsx, SceneObjects.jsx, LaunchMenu.jsx | Creation, scene interactions and starter navigation |

Current routes include GET /api/v2/diagnostics/architecture, GET /api/v2/scene/objects,
POST /api/v2/scene/interact, POST /api/v2/travel, and POST /api/v2/dm/turn/stream.
See [architecture](architecture.md) for the current execution topology and
[player actions](player-action-resolution.md) for shared transaction semantics.

## Source tree

```text
dnd/
  README.md, CLAUDE.md, AUDIT_REPORT.md
  docs/                    architecture, contracts and implementation notes
  start.bat                build, service probes, optional tunnel, launch
  pyproject.toml, uv.lock  Python and editable sibling dependencies
  client/
    src/
      App.jsx              shell, genre selection, responsive tab layout
      apiHeaders.js        JSON / optional invite-token headers
      main.jsx             React bootstrap
      App.css, index.css   visual system
      components/
        GenreSelect.jsx    genre choice stored in browser
        OnboardingModal.jsx first-use instructions/preferences
        ChatPanel.jsx      SSE, active scene, action chips, HP, checks
        RulesPanel.jsx     rules, world generation, clocks, lore, diagnostics
        DiceRoller.jsx     manual dice and skill checks; stale combat call
        VoiceControls.jsx  optional browser recording / TTS playback
    public/                icons and web manifest
    vite.config.js          development proxy (currently :8000)
  src/
    main.py                alternate Uvicorn launcher
    api/
      app.py               application, DB and router construction, static UI
      v2_routes.py          mounted API and main turn orchestration
    core/
      dm_pipeline_v2.py     inference gates, steering, prompts, helper tools
      dm_context_pipeline.py MAR context provider ordering
      ai_clients.py         Decision / Embedding / Rerank clients
      llm_client.py         model profiles and story/logic routing
      story_director.py     world blueprint, planning and compaction
      world_generator.py    full custom genre/rules/world generation
      character_creator.py  character generation / archetype lookup
      ruleset.py            declarative rules and roll resolution
      campaign_state.py     clocks, snapshots and undo log
      database.py           tables and SQLite session
      game_persistence.py   typed state save/load helpers
      lorebook.py           lore import, storage and recall
      speech.py             optional ElevenLabs integration
      memory/
        contracts.py        node/relation and namespace schemas
        hub.py              KGK scope, writes, recall, projection, Qdrant
        three_state.py      typed episodes and admission gate
        kg_viewer.py        PyVis graph stats and interactive views
      combat/engine.py      legacy standalone combat engine (not mounted)
      mechanics/
        dice.py             standalone dice utility
        skill_checks.py     standalone check utility
        economy.py          pricing / trading helpers
        inventory.py        item and equipment engine
        navigation.py       travel helper
        journal.py          journal and decisions
  scripts/seed_kg.py         optional catalog seeding
  tests/                    unit, component and API tests
```

## Frontend wiring

```mermaid
flowchart LR
    Genre["GenreSelect"] --> App["App"]
    App --> Chat["Play / ChatPanel"]
    App --> Rules["RulesPanel"]
    App --> Dice["DiceRoller"]
    App --> Onboard["OnboardingModal"]
    Chat --> Voice["VoiceControls"]
    Chat -->|"session / start / stream / roll"| API["/api/v2"]
    Rules -->|"ruleset / world / lore / clocks / diagnostics"| API
    Dice -->|"roll"| API
    Voice -->|"speech"| API
    Dice -.->|"stale /api/combat/start"| Missing["No mounted endpoint"]
```

Desktop presents chat and side panels; mobile exposes Play, Rules and Dice
tabs. Genre selection alone is not a world reset. Play resumption fetches
60 recent messages and vitals. Save slots, character creation and KG view
exist as backend routes; the current main client is not a complete game HUD
for them.

## HTTP surface

All paths below use `/api/v2` unless stated otherwise.

| Area | Methods and relative paths | Main implementation |
| --- | --- | --- |
| Health | GET /api/health | app.py |
| Legacy socket | WS /api/ws/state (accept then close) | app.py |
| Rules | GET /rulesets/presets; GET, PUT /ruleset; POST /ruleset/patch, /ruleset/propose | ruleset.py |
| Rolls | POST /roll | roll_check |
| Character | GET, POST /character; GET /character/archetypes; POST /character/generate | character_creator.py |
| Clocks | GET, POST /clocks; POST /clocks/{clock_id}/tick; DELETE /clocks/{clock_id} | campaign_state.py |
| Story | POST /dm/start, /dm/session-zero, /dm/turn/stream, /dm/recap, /dm/undo; GET /dm/session, /dm/director | dm_pipeline_v2.py, story_director.py |
| World | POST /world/generate | world_generator.py |
| Saves | GET, POST /dm/saves; POST /dm/saves/{slot_id}/load; DELETE /dm/saves/{slot_id}; POST /dm/reset | v2_routes.py |
| Graph | GET /kg/stats, /kg/view | kg_viewer.py |
| Diagnostics | GET /diagnostics, /diagnostics/analytics; POST /diagnostics/clear | diagnostics.py, v2_routes.py |
| Governance | GET /governance/status; POST /governance/switches | src/core/governance/, v2_routes.py |
| Speech | GET /speech/status, /speech/voices; POST /speech/tts, /speech/stt | speech.py |
| Lore | GET, POST /lore; POST /lore/import; DELETE /lore/{entry_id} | lorebook.py |
| Exchange | GET /campaign/export; POST /campaign/import | v2_routes.py |

SSE events: `roll_required` (pause), `meta` (initial mechanics), `token`
(narration chunk), `error` (stream generation failure), `done` (post-turn
summary). Post-token work may still be running; a token is not a commit.

## Test map

| Test file(s) | Coverage target |
| --- | --- |
| test_turn_decision_gates, test_stakes_and_damage | Gate behavior and failed-check consequences |
| test_ruleset_and_state | Rules, clock and snapshot behavior |
| test_mar_context_pipeline, test_llm_client | Ordered context and model routing |
| test_character_creator, test_world_generator, test_story_director | Structured generation and planning |
| test_p6_agent_governance .. test_p10_evaluation_and_ablations | Governed contracts, MAR bridge, gateway, KGK scopes, domain agents, cognition, jurisdiction, ablations |
| test_governance_api_integration, test_stoneglass_governed_playtest | Live API hooks, SSE, shadow/disabled modes, durable KGK, Stoneglass scenario |
| test_diagnostics_anchors | Trace anchors, SQLite persistence (`diagnostics.db`), time-series analytics, invite gating |
| test_three_state_admission, test_local_world_context | Episode retention and locality |
| test_kg_contracts_and_seed, test_kg_viewer | Graph schema, catalog and viewer |
| test_phase1_isolation_and_speech | Namespaces, retrieval and optional speech |
| test_lorebook, test_save_load_reset | Lore and persistence behavior |
| test_v2_routes, test_diagnostics | Mounted app endpoints; import live DB |

Coverage targets are not proof that the suite passes or that every feature
works end-to-end. Use isolated DB fixtures for safe API regression tests.
