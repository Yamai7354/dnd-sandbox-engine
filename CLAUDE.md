# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI-driven D&D sandbox engine. FastAPI backend (`src/`) serves a React frontend (`client/`). LLMs run locally via LM Studio (OpenAI-compatible API). Neo4j stores the world knowledge graph. SQLite (via SQLAlchemy) persists game state. An optional Memory Graph Library (MGL) at port 8080 provides episodic memory via vector search.

## Running the Project

**Full startup (recommended):** `start.bat` from the repo root. It handles Docker/Neo4j, prompts for LM Studio readiness, builds the frontend, starts MGL, and launches the FastAPI server at `http://localhost:8000`.
- `start.bat` **always** rebuilds the frontend (`npm run build`, ~300ms) — do not add "build only if dist missing" guards.
- To check if the server is already running: `netstat -ano | findstr ":8000"` — the LISTENING row's rightmost column is the uvicorn PID. Uvicorn survives terminal/console close.

**Backend only (dev):**
```
cd src
..\.venv\Scripts\activate
python -m uvicorn api.routes:app --host 0.0.0.0 --port 8000 --reload
```
Note: `routes.py` loads `.env` at module level so it works whether invoked via `main.py` or `uvicorn` directly.

**Frontend dev server (hot reload):**
```
cd client
npm install   # first time only
npm run dev   # Vite dev server, proxied to :8000
```

**Frontend production build:**
```
cd client && npm run build
```
FastAPI serves `client/dist/` as static files at the root.

**Frontend lint:**
```
cd client && npm run lint
```

**Neo4j:** `docker compose -f src/docker-compose.yml up -d`
- Browser UI: `http://localhost:7474`
- Default auth: username `neo4j`, password `memorygraphdev`

## Environment

Copy `.env.example` → `.env` and fill in:
- `LM_STUDIO_STORY_URL` / `LM_STUDIO_LOGIC_URL` — LM Studio endpoints
- `STORY_MODEL` / `LOGIC_MODEL` — exact model names from LM Studio
- `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD` — default password is `memorygraphdev`
- `MGL_URL` — optional episodic memory service (port 8080); all calls fail silently if absent
- `OBSIDIAN_VAULT_PATH` — path to the `dnd_vault/` Obsidian vault
- `DISCORD_BOT_TOKEN` — optional; Discord bot starts in `main.py` only if set

## Architecture

### Backend (`src/`)

**Entry point:** `src/main.py` — starts FastAPI + optional Discord bot via `asyncio.gather`.

**API:** `src/api/routes.py` — single file with all endpoints. All singletons (LLM router, Neo4j driver, engines) are instantiated at module level on startup. Key pattern: engines loaded from SQLite at boot, mutations saved back on every write.

**LLM Routing** (`src/core/llm_client.py`): `ModelRouter` routes requests to two LM Studio endpoints — `story` tasks (temp 0.8) go to the story model; `logic` tasks (temp 0.3) go to the logic model. Profile can be hot-swapped via `POST /api/dev/llm/switch` without restart. The call log ring buffer (200 entries) is exposed via `GET /api/dev/logs`.

**Dev API endpoints** (`/api/dev/*`): `GET /api/dev/llm` (router status), `POST /api/dev/llm/switch` (hot-swap profile), `POST /api/dev/llm/model` (set story or logic model), `POST /api/dev/llm/test` (ping LM Studio), `GET /api/dev/logs` (LLM call log, newest first), `GET /api/dev/errors` (failed calls only), `GET /api/dev/services` (health-check all services), `GET /api/dev/processes` (relevant OS processes), `GET /api/dev/models` (models currently loaded in LM Studio).

**DM Engine** (`src/core/dm_engine.py`): `DungeonMaster` runs the full DM pipeline: retrieve MGL episodic memory → build context from vault/Neo4j → inject personality → stream response. Falls back to Neo4j graph scan if MGL is unavailable.

**MGL Integration:** After each `/api/ask`, a fire-and-forget task posts to MGL `/ingest/chat` then `/pipeline/episode`. The MGL namespace `dnd_world_state` must exist before first use: `POST http://localhost:8080/namespaces` with `{"id": "dnd_world_state", "kind": "project"}`.

**World State** (`src/core/world_state/`): `WorldStateManager` and `WorldQueryAPI` use Cypher directly against Neo4j (no MGL layer for graph writes). All callers receive `{"properties": {...}}` shaped dicts from query results.

**Persistence** (`src/core/game_persistence.py`): All game state (inventory, journal, gold, character, story arcs, combat, campaign slots) is saved to the SQLite `CampaignState` key-value table. Engines are rehydrated from SQLite on every startup.

**Generators** (`src/generators/`): `CharacterGenerator`, `NPCGenerator`, `MonsterGenerator`, `StoryGenerator`, `FactionGenerator`, `ItemGenerator`, `QuestGenerator` — all inherit from `BaseGenerator(vault, llm_router, state_manager)` and generate via LLM then optionally persist to Neo4j. Also: `ImageGenerator` (ComfyUI, `image_gen.py`) and `MapGenerator` (`map_gen.py`).

**Interview Engine** (`src/core/interview.py`): Step-by-step guided character creation via `/api/interview/start`, `/api/interview/answer`, `/api/interview/status/{id}`.

**Combat Engine** (`src/core/combat/engine.py`): `CombatEngine` handles initiative, attack resolution, enemy AI turns (via logic model), XP/leveling, spell slots, loot drops, and faction kill consequences.

**Mechanics** (`src/core/mechanics/`): dice, economy, inventory, journal, navigation, skill_checks — each a singleton instantiated at module level in `routes.py`.

**DM Prompts** (`src/core/dm_prompts.py`): `DM_SYSTEM_HEADER`, `DM_CORE_PROMPT`, `GENRE_CONTEXTS`, `GENRE_THEME_BOUNDARIES` — edit here to tune DM personality or add genres.

**NPC Memory** (`src/core/npc_memory.py`): per-NPC MGL namespaces (`npc_{npc_id}`) created on demand; called on every `/api/ask` for the active NPC.

**World State schema** (`src/core/world_state/schema.py`): `EntityType` enum drives `create_entity_id()` — prefixes: `WLD-` world, `STL-` settlement, `NPC-` NPC, `FRC-` faction, `ITM-` item, `QST-` quest. Always use this function, never hand-craft IDs.

### Frontend (`client/`)

React 19 + Vite. No state management library — component-local state + `fetch` against the FastAPI backend. All API calls target `http://localhost:8000` (or relative paths in production).

`client/src/App.jsx` is the main entry. The UI is a multi-panel layout: `ChatPanel` (DM conversation), `CharacterHUD`, `CombatPanel`, `InventoryPanel`, `JournalPanel`, `TravelPanel`, `ReputationPanel`, `StoryTracker`, `WorldStatus`, `NPCPanel`, `QuestPanel`, `CampaignManager`, `WorldBuilder`, `OnboardingModal` (first-launch tutorial, localStorage-gated), `DevPanel` (Ctrl+Shift+D — 7-tab dev console: Router, Processes, Services, All Calls, Story LLM, Logic LLM, Errors).

### World Data (`dnd_vault/`)

Obsidian vault used as the RAG source for DM context. `VaultManager` (`src/core/vault.py`) reads markdown files. The vault path is configured via `OBSIDIAN_VAULT_PATH`. Structure: `Characters/`, `Factions/`, `NPCs/`, `Worlds/`, `Notes/`, `Missions/`, `Map Generator/`.

## Testing

```bash
pytest tests/                          # unit tests (no external deps)
pytest tests/ -m "not integration"    # exclude integration tests
pytest tests/ -m integration          # requires live Neo4j + LM Studio
```
`asyncio_mode = auto` in pytest.ini — all async tests run without decorator. Integration tests will hang/fail if Neo4j or LM Studio is not reachable.

## Key Constraints

- **No `src/web/`** — that TypeScript prototype was deleted. The canonical frontend is `client/`.
- Neo4j Bolt 5 always requires an AUTH message even when `NEO4J_AUTH=none` — always pass credentials explicitly; no-auth servers accept any credentials.
- `routes.py` must load `.env` at module level (it does) because uvicorn skips `main.py`.
- MGL calls are always fire-and-forget and never block the game loop; all MGL errors are caught and printed, not raised.
