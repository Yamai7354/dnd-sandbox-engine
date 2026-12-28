# NOESIS — Local-first Asset Workshop

The visual projection is separate from canon: images never grant equipment, reveal hidden facts, mutate combat, or advance time. No image-generation API or model is called by this feature.

**F3 status:** local artwork workshop and bundled starter assets are part of the frozen release; F2 browser checks verified scene artwork persisted across resume. Imported assets retain separate backup requirements; see [session persistence](session-persistence.md) and [launch guide](noesis-launch-guide.md). No new asset generation or provider integration is part of F4.

## Use the workshop

1. Start or load a world and open **Artwork** in the game rail.
2. Known locations, characters, discovered factions, owned items and the hero are automatically queued on opening or refreshing the workshop. Copy the generated prompt into your preferred manual image generator.
3. Import the output (static PNG, JPEG or WebP; max 8 MiB, 4096 pixels per side and 16 megapixels). Imported images are decoded, sanitized, and deduplicated. The current location's artwork is displayed in the scene reader automatically; other assets are previewed in the workshop.
4. Use **Library** to explicitly upload generic artwork, choose its type, and reuse it for matching entity types in any world of the same campaign. Direct entity imports are not automatically shared.
5. Import a different image to create a new version; reimporting the current image is idempotent. No prompts or images are sent anywhere by the app.

## Architecture

### Stoneglass starter artwork

The Open Road automatically resolves the curated local artwork in `docs/design/artwork/the-open-road/` through `core/starter_artwork.py`. No manual import, API call, SQLite image copy, or new world generation is needed. Only player-visible runtime profiles are eligible; manual and library assignments take precedence. The workshop labels these defaults **Bundled artwork**. They are not shared with unrelated worlds, even if an entity has the same name. Keep the artwork directory with a deployed backend.

| Entity | Selected source (export suffix) |
| --- | --- |
| Stoneglass Harbor | `stoneglass-harbor.png` |
| Tidewatch Pier | `ea94f37f.jpg` |
| Lantern Market | `c3a23a5c.jpg` |
| Mara Kell | `2493a830.jpg` |
| Tomas Vorn | `b634386f.jpg` |
| Old Bram | `4408ad76.jpg` (alternate merchant portrait, assigned provisionally) |
| Brinecrawler | `6c72adb1.jpg` |
| Ashwood Spear | `1c194587.jpg` |
| Watch Cloak | `88c2faa4.jpg` |

Alternate source images remain untouched. The pier art shows a lit beacon, unlike the authored opening's dark lighthouse; a dark-beacon variant would resolve that visual inconsistency. Hero portrait, ledger, broken signal mechanism, shelter, Tideforged Cutlass and Reinforced Harbor Coat remain without dedicated illustrations. The first two shop upgrades can use the existing item workshop after purchase until a stock-item art projection is added.

```mermaid
flowchart TD
    A[Committed world and discovery state] --> B[Player-safe projection]
    B --> C[Visual profiles and manual prompt queue]
    D[User-provided artwork] --> E[Decode and sanitize raster]
    E --> F[Content-addressed SQLite blobs]
    F --> G[Scoped artwork registry]
    C --> G
    F --> H[Explicit campaign library]
    H --> G
    G --> I[Workshop previews and current-location scene art]
```

- `core/artwork.py`: deterministic visual-profile join, manual prompt generation, registry, bitmap normalization, version history and reusable library.
- `core/database.py`: new `artwork_blobs` and `artwork_library` tables; initialized via existing SQLAlchemy `create_all` at startup.
- `core/session_store.py`: `artwork_registry` scoped by campaign/world. Reset clears that world's associations, not the campaign library or underlying blobs. Artwork is not rolled back with gameplay; it is not included in portable save exports yet. Back up the SQLite database to preserve both artwork and associations.
- `GET /api/v2/assets/workshop`: player-safe known records, prompts and library. `POST /api/v2/assets/sync`: persist missing records, idempotently.
- `POST /api/v2/assets/import`: multipart `file`, query `entity_key`, `campaign_id`, `world_id`.
- `POST /api/v2/assets/library/import`: multipart `file`, query `name`, `kind`, `campaign_id`, `world_id`.
- `POST /api/v2/assets/assign`: query `entity_key`, `library_id`, `campaign_id`, `world_id`.
- `GET /api/v2/assets/scene`: current location's attached digest (or null). `GET /api/v2/assets/image/{digest}`: raster bytes only if linked to a currently visible entity or explicitly shared campaign library. Existing invite token applies to all artwork endpoints.

WorldBlueprint IDs and persistent NPC IDs are used where available. Older DirectorNotes-only locations and NPCs use deterministic world-scoped name-based IDs. Creature templates are not listed until a committed discovery fact `creature:<template_id>` is recorded; the Stoneglass opening now records this when the Brinecrawler becomes visible. Equipment uses the current inventory instance ID. Prompts are deliberately based only on public descriptors, not private motives, hidden facts or director notes.

## Not yet implemented

- Automated image generation, external provider adapters, and automatic reference-image submission.
- Appearance changes driven by equipment, lifecycle or world events (versions can currently be imported manually).
- Outside the Stoneglass opening, hero/creature/item art in gameplay panels; layered 2D scenes, animation, asset deletion/garbage collection, and portable artwork bundles. Stoneglass now renders imported NPC and creature portraits in Nearby and hero/item art in Hero.

## Verification

Run the isolated integration tests, which create temporary SQLite databases and use mocked inference:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_asset_workshop.py -q
cd client
npm run build
```
