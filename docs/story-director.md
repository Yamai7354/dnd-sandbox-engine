# Story Director — Living-World Planning Layer

Implementation: [`src/core/story_director.py`](../src/core/story_director.py)
Wired into: [`src/api/v2_routes.py`](../src/api/v2_routes.py),
[`src/core/dm_context_pipeline.py`](../src/core/dm_context_pipeline.py),
[`src/core/dm_pipeline_v2.py`](../src/core/dm_pipeline_v2.py)

## Why It Exists

Instead of shipping a massive pre-built world map with hundreds of towns a
party never visits, the Story Director builds a **tight, active world right
around the player** at campaign start and keeps plotting off-screen so the DM
feels proactive rather than purely reactive.

## Flow

1. **Session Zero Genesis Pass (`POST /api/v2/dm/start`)**
   - Calls `generate_world_blueprint()` once via `HELPER_MODEL` to produce:
     - 1 starting hub + 2–3 nearby locations
     - 2–3 competing factions with goals, secrets, and consequences if ignored
     - 3–4 NPCs with roles, motives, faction ties, and secrets
     - 1 main `story` quest + 1–2 `side`/`faction` hooks
     - 2 hidden off-screen `DynamicClock`s
   - Saves `DirectorNotes` to SQLite (`dm_director_notes`), saves starter
     clocks, updates `player_location`, and projects factions/NPCs/quests/locations
     into `dnd:world:<id>` via `memory_hub.ingest_contract_edges()`.
   - Narrates the *in medias res* opening scene grounded in those private notes.

2. **Private Context Injection (every turn)**
   - `_DirectorNotesProvider` in `dm_context_pipeline.py` injects the formatted
     notebook at priority `15` (between `campaign_state` and `recalled_memory`).
   - Marked explicitly as private DM notes: never dump secrets verbatim;
     foreshadow and reveal through play.

3. **Off-Screen Director Pass (gated)**
   - `should_replan_director()` triggers every **3 turns** *or* immediately on
     `travel` / `combat` intents (avoiding extra LLM calls on casual chatter).
   - First runs `compact_old_episodes()` to roll older promoted episodes into
     bounded `chapter_summaries` / `campaign_arc_recap` without deleting raw
     history in `kgk.db`.
   - Passes `campaign_scope.recall_episodes_for_reflection()` (deduplicated
     `visited_locations` + grouped `CONTENT` / `EXPERIENCE` / current
     `PERSPECTIVE`) so the Director reflects on what it already tried and avoids
     repeating beats.
   - `advance_director_plan()` updates `active_threads`, `foreshadowing`,
     `next_beats`, and `secret_twists`, and returns up to 2 clock IDs to tick.
   - Completed clocks emit `clock_triggered` mechanic events so the DM and UI
     acknowledge the consequence.

## API Endpoints

- `POST /api/v2/dm/start` — runs Genesis Pass (when notes are absent or
  `world_idea` is provided) and opens the story.
- `POST /api/v2/dm/turn/stream` — injects private notes, streams narration,
  and runs the gated replan pass after completing the reply.
- `GET /api/v2/dm/director` — returns the current `DirectorNotes` JSON for
  inspection/debugging.
