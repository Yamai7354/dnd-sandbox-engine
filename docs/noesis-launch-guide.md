# NOESIS — Launch Guide & Human Playtest Rubric (Offline RC)

**Date:** 2026-12-28 | **Release status:** Offline Release Candidate — **F3 Closed / Approved** (`702c5cd` + final F3 docs)
**Offline RC meaning:** "Offline RC" means release verification ran against **offline deterministic inference doubles** (`0` live calls). It does **not** mean the standard `.\start.bat` launcher guarantees offline operation if `LLM_PROFILE=cloud` or external API keys are configured in `.env`.
**Playable starters:** `The Open Road` (Stoneglass Harbor — primary RC) and `The Dying Kingdom` (King's Ford — secondary starter).
**Previews (intentionally gated):** `The Lurking Dark`, `Blood and Iron`, `Courts and Daggers`, `The Long Wander`.
**MSR:** Deferred future research project; not required to play NOESIS.

## 1. Quick Start & Continue

1. Double-click or run `.\start.bat` from `E:\ai\dnd`.
   - Builds `client/dist/` automatically and starts FastAPI/uvicorn on `http://127.0.0.1:8001`.
2. Open `http://127.0.0.1:8001`.
   - **New game:** Click **New adventure** → select **The Open Road** (recommended) or **The Dying Kingdom** → name your hero → **Enter the world**.
   - **Continue:** Click **Continue** or **My worlds** to resume any saved world (each world is isolated).
   - **Custom world:** Click **Create a world** → pick a fantasy genre, customize constraints or exclude categories (e.g., `magic`), review the draft, choose a world-valid hero, and enter.
   - **Diagnostics (host only):** `http://127.0.0.1:8001/?diagnostics=1` (no token needed on direct localhost when `CLOUDFLARE_TUNNEL_ENABLED=false`).
3. To stop cleanly, press `Ctrl+C` in the server console.

## 2. Backup & Restore

Stop the server before copying database files:

- **Primary campaign/save database:** `dnd_state.db`
- **Reference fantasy catalog (read-only during play):** `data/catalog.db`
- **Per-campaign knowledge graph:** `data/campaigns/<campaign_id>/kgk.db` and `graph.json`
- **Diagnostics observer log (optional):** `data/diagnostics.db`

**Backup:** copy those files to a dated folder outside `E:\ai\dnd\`. For a fuller recovery backup preserve the configured data directory (including imported artwork/asset records and all campaign directories), not merely the listed default paths. If using an external vector service, preserve or plan to rebuild its scoped indexes separately. Named in-game saves and exported bundles are useful snapshots, not complete infrastructure backups. See [session persistence](session-persistence.md).
**Restore:** stop the server, replace the files from your backup copy, and restart `.\start.bat`.

## 3. Configuration Checklist (No Secrets)

Verify these `.env` keys locally (never share or commit `.env`):

- **Strictly local-only access:** set all three together:
  - `DND_APP_HOST=127.0.0.1`
  - `CLOUDFLARE_TUNNEL_ENABLED=false`
  - `TAILSCALE_SERVE_ENABLED=false`
- `DND_INVITE_TOKEN` (required for any remote/tunneled access; ignored on direct localhost when `CLOUDFLARE_TUNNEL_ENABLED=false`).
- `LLM_PROFILE=cloud` (or `hybrid` to pair cloud LLM with shared local decision/embedding/rerank services at `:8090` / `:8801` / `:8804`).
- `OPENROUTER_API_KEY` / `VOICE_MODEL` / `HELPER_MODEL` — only needed if enabling live narration.
- `ELEVENLABS_API_KEY` — optional for speech TTS/STT.

> **Cost & privacy notice:** Automated F0–F2 verification used offline deterministic inference doubles (`0` live calls). Live OpenRouter narration and remote friend play remain **unverified (`NOT RUN`)** and require explicit owner approval (provider billing varies by prompt/response tokens and turn frequency; remote access sends gameplay traffic over the configured tunnel/tailnet).

## 4. Known Issues (Non-Blocking for Offline RC)

- Custom worlds open to `"Your adventure awaits"` until clicking **Begin adventure** (no automatic prologue yet).
- Custom creator displays raw catalog ID strings (e.g., `cat:magic_trad:hearth_warding`) and omits an explicit compile-profile selector.
- Starter prologue **Enter the world** button sits partially below the fold at `1280×800`.
- Diagnostics `Runtime & API` route table prints duplicated `/api/v2/api/v2/...` prefix.
- Tidewatch Pier bundled art shows a lit lighthouse beacon, whereas the authored opening describes an unlit lighthouse.
- Upstream Starlette warning: `anyio.abc.BlockingPortal` deprecation (non-blocking).
- Recovery via Execution Inspector is explicit/manual (single-process; no background worker).
- Uncommitted local `start.bat` changes (auto-kill port check + `--timeout-graceful-shutdown 3`) remain excluded from Git pending owner review.

## 5. Human Playtest Rubric

Score each item `1–5` and note concrete examples during a real live session:

| Criterion | What to look for | Score (1–5) | Notes |
| --- | --- | :---: | --- |
| Readability | Short, vivid prose; clear hit/miss AC/HP & quest feedback; no filler or walls of text | | |
| Believable inhabitants | Mara, Tomas, Brinecrawler, and custom NPCs act consistently from local knowledge | | |
| Consequence consistency | Travel, purchases, equipped gear, quest rewards, and standings persist across reload | | |
| Going off-script | Free-form actions resolve sensibly without inventing illegal items/XP or breaking state | | |
| Visual coherence | Bundled art, hero card, map, journal, and mobile (`390×844`) layout read cleanly | | |
| Latency & reliability | Turn response time, streaming smoothness, error handling, and clean save/resume | | |
