# System Architecture (v2)

A mobile-first, local-first tabletop RPG sandbox engine built for solo or
small-group play (max 3 players).

## High-Level Diagram

```mermaid
flowchart TB
    UI["React 19 PWA (Play / Rules / Dice)<br>client/dist served at /"]
    API["FastAPI v2 (src/api/app.py)<br>Port 8001"]
    DEC["Local Decision (:8090)<br>d3-flash-Artemis"]
    EMB["Local Embeddings (:8801/v1)<br>google/embeddinggemma-2"]
    RRK["Local Reranker (:8804/v1)<br>bge-reranker-v2-m3"]
    LLM["Cloud LLM (OpenRouter BYOK)<br>VOICE_MODEL / HELPER_MODEL"]
    MAR["MAR ContextPipeline<br>(5 ordered providers)"]
    KGK["KGK SQLite (WAL)<br>data/campaigns/id/kgk.db"]
    NX["NetworkX Projection<br>graph.json"]
    QDR["Qdrant (:6335)<br>dnd_kgk_768 ONLY"]
    SQL["Runtime SQLite<br>(rules, clocks, lore, notes, chat)"]
    TTS["ElevenLabs TTS/STT<br>(OFF by default)"]

    UI -->|"HTTP + SSE"| API
    API --> DEC
    API --> EMB
    API --> RRK
    API --> MAR
    MAR --> LLM
    API --> SQL
    API --> KGK
    KGK -->|"export"| NX
    API --> QDR
    API -.->|"SPEECH_ENABLED=true"| TTS
```

## Ports & Shared Infrastructure

| Service | Address | Role |
| :--- | :--- | :--- |
| D&D Sandbox API + PWA | `http://localhost:8001` | This project (`api.app:app`) |
| CRS (sibling project) | `http://localhost:8000` | Untouched; never share collections |
| Decision inference | `http://127.0.0.1:8090` | 5 parallel turn gates (`intent`, `needs_roll`, `difficulty`, `scene_mood`, `rules_fit`) + memory admission |
| Embeddings | `http://127.0.0.1:8801/v1` | 768-d vectors for semantic recall & episode indexing |
| Reranker | `http://127.0.0.1:8804/v1` | Semantic lorebook + hybrid context reranking |
| Qdrant | `http://127.0.0.1:6335` | Isolated `dnd_kgk_768` collection (`qdrant-client==1.19.1`) |

## Turn Cycle (`POST /api/v2/dm/turn/stream`)

1. **Parallel Decision gates (`:8090`)** classify `intent`, `needs_roll`,
   `difficulty`, `scene_mood`, and `rules_fit`.
2. **Server-side roll** runs only when `core_roll != "diceless"` and either
   the player forced a roll or `rules_fit && needs_roll`.
3. **Hybrid recall**: embeds the query (`:8801`), searches `dnd_kgk_768`,
   semantically recalls World Lorebook entries (`:8804`), pulls current
   `recall_recent()` snippets, and reranks the merged pool.
4. **MAR `ContextPipeline`** (`src/core/dm_context_pipeline.py`) assembles
   5 priority-ordered fragments:
   1. `campaign_state` (priority 10)
   2. `director_notes` (priority 15 — private DM notebook + `RULE FLEXIBILITY` note when `rules_fit=False`)
   3. `recalled_memory` (priority 20)
   4. `recent_history` (priority 30)
   5. `player_turn` (priority 40)
5. **Streaming narration** via `ModelRouter` (`dm_voice_model` override supported).
6. **Post-turn updates**:
   - Saves chat messages to disposable `recent_history`.
   - When gated (every 3 turns or on `travel`/`combat`), compacts older
     episodes (`compact_old_episodes`), reflects on recent three-state episodes
     (`advance_director_plan`), and ticks earned `DynamicClock`s.
   - Runs **Staged Memory Admission** (`evaluate_turn_admission`): promotes
     only consequential beats to `kgk.db` + `graph.json` + `dnd_kgk_768` as
     `CONTENT` / `EXPERIENCE` / `PERSPECTIVE` records.
   - Generates 4 tappable mobile action chips.

## Isolation Guarantees

- `src/core/memory/hub.py` is the **one** file allowed to hold a bare
  `KnowledgeGraphKernel`.
- `assert_safe_collection_name()` rejects `kgk_*`, `ape*`, `char:*`, `world:*`,
  and any Qdrant collection not prefixed with `dnd_`.
- All KGK namespaces start with `dnd:`.
- No Neo4j, no Docker required, no LM Studio, no MGL `:8080`, no Obsidian vault.
