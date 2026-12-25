# CLAUDE.md

Reference guide for working in `e:\ai\dnd`.

## Project Overview

AI-driven, mobile-first D&D sandbox engine designed for solo or small-group play
(max 3 players). FastAPI backend (`src/api/app.py` + `src/api/v2_routes.py`)
serves a slim 3-tab React 19 + Vite PWA (`client/`: **Play** / **Rules** /
**Dice**).

- **Knowledge Graph:** `knowledge-graph-kernel` (`../kgk`) + NetworkX projection,
  stored per-campaign in `data/campaigns/<id>/kgk.db` and `graph.json`.
  `src/core/memory/hub.py` is the **only** file allowed to hold a bare
  `KnowledgeGraphKernel`.
- **Context Assembly:** `agent-runtime` (`../mar`) `ContextPipeline` in
  `src/core/dm_context_pipeline.py` with 5 ordered providers:
  `campaign_state`, `director_notes`, `recalled_memory`, `recent_history`,
  `player_turn`.
- **Vector Store:** Shared Qdrant server on `:6335` (`qdrant-client==1.19.1`),
  strictly isolated in `dnd_kgk_768` (768-d for `google/embeddinggemma-2`).
  `assert_safe_collection_name()` refuses `kgk_*`, `ape*`, `char:*`, `world:*`,
  or any collection not starting with `dnd_`.
- **No Neo4j, no Docker required, no LM Studio, no MGL `:8080`, no Obsidian vault.**

## Running & Tooling

- **Python:** managed with `uv` on Python 3.13 (`uv run --no-sync ...`).
- **Start script:** `start.bat` (builds `client/dist/`, runs read-only checks
  on `:8090`, `:8801`, `:8804`, `:6335`, launches `api.app:app` on port `8001`
  — CRS uses `:8000`, leave it untouched).
- **Tests:** `uv run --no-sync pytest tests -q`
- **Frontend build:** `cd client && npm run build`

## Shared Inference & Env

Configured in `.env` (see `.env.example`; never print secrets):
- **LLM (cloud):** OpenRouter Alibaba BYOK (`VOICE_MODEL` & `HELPER_MODEL`),
  with per-world `dm_voice_model` override in `RuleSet.voice`.
- **Local Decision:** `http://127.0.0.1:8090` (`d3-flash-Artemis`) — parallel
  turn gates (`intent`, `needs_roll`, `difficulty`, `scene_mood`).
- **Local Embeddings:** `http://127.0.0.1:8801/v1` (`google/embeddinggemma-2`).
- **Local Reranker:** `http://127.0.0.1:8804/v1` (`bge-reranker-v2-m3`).
- **Speech (ElevenLabs):** **OFF by default** (`SPEECH_ENABLED=false`);
  supports per-world `dm_tts_model` override.
- **Auth:** Optional single `DND_INVITE_TOKEN` (`?token=` / `X-DND-Token`) for
  public tunnel access.

## Key Modules & Docs

- `docs/README.md` — Documentation index & quickstart.
- `docs/architecture.md` — Full v2 system map, ports, turn cycle, and isolation.
- `docs/kg-contracts.md` — Hub-and-spoke topology, `dnd:` namespace rules,
  dataset compatibility, and `--include-third-party` ruleset switch.
- `docs/memory-and-admission.md` — Three-state memory (`CONTENT`/`EXPERIENCE`/
  `PERSPECTIVE`), staged `propose → commit` admission, WAL mode, compaction.
- `docs/story-director.md` — Session Zero Genesis Pass + gated off-screen
  planning loop (`src/core/story_director.py`).
- `docs/world-generator-and-rules.md` — Genre-agnostic World Generator,
  `RuleSet` presets, Lorebook, and Decision-gated `rules_fit` flexibility.
- `src/core/memory/hub.py` — `CampaignMemoryHub` & isolation guards.
- `src/core/memory/contracts.py` — `NodeType`, `RelationType`, source gates.
- `src/core/ruleset.py` — Declarative `RuleSet`, 5 presets, server-side
  `roll_check()`, natural-language rule patches.
- `src/core/campaign_state.py` — `DynamicClock`, undo snapshots, live state
  snapshot.
- `src/core/lorebook.py` — Dynamic World Lorebook + semantic recall via `:8804`.
- `scripts/seed_kg.py` — Idempotent catalog seeder (`--fetch-srd`,
  `--include-third-party`, `--archetypes`, `--dry-run`).

## Constraints

- Do not modify sibling repos (`E:\ai\crs`, `E:\ai\mar`, `E:\ai\kgk`).
- Never overwrite CRS Qdrant collections (`kgk_*`).
- Raw datasets under `docs/datasets/*.csv`, `docs/datasets/*.tsv`, and
  `docs/datasets/srd/` stay gitignored (do not load 1.2M-row
  `over_one_mil_chars.csv` into KGK or Qdrant).
- Keep ElevenLabs speech off by default unless `SPEECH_ENABLED=true`.
