# NOESIS launch flow — first vertical slice

## Player flow

Main menu → New adventure → The Open Road → Arrival at Stoneglass → name your hero → Scene.

Continue resumes the active playable session (or the newest playable session if the active scope is empty). My worlds lists existing initialized sessions and resumes a selected world. Create a world uses staged Genesis and enters the compiled world. Scene → Menu returns without resetting or healing the hero. A new starter run always has a new world identity.

The approved six adventure illustrations live in docs/design/artwork. The Open Road and The Dying Kingdom are launchable; the remaining four are previews, not promises of playable worlds. The selected starter determines its own blueprint and hero inventory. Stoneglass Harbor has a local illustrative fallback until a registered scene image is available. Cinzel and Literata are bundled locally.

## Backend contract

- GET /api/v2/adventures/menu — starter catalogue and public resumable session summaries; no private blueprint or actor motives.
- POST /api/v2/adventures/start — starter_id, campaign_id, request_id (UUID), hero_name. A deterministic seed derived from the UUID compiles an isolated blueprint. The prologue and hero are committed once; a retry activates the existing run instead of overwriting it.
- POST /api/v2/adventures/resume — campaign_id, world_id. Rejects unknown or uninitialized worlds without creating them.
- Session switches restore the authoritative inventory and equipped slots for the selected scope.

The Stoneglass blueprint adapts the existing deterministic Genesis pipeline to an original coastal world. It includes Mara Kell, Tomas Vorn, Harbor Guild, Outer Brokers, Brinecrawler, equipment templates, merchant stock, a missing-ships quest and a living-world clock. No inference or image generation is required to launch it. Normal AI narration after the authored prologue still uses the configured DM runtime.

## Verification and follow-up

- Isolated test: tests/test_starter_navigation.py — start, retry, unknown resume, discovery, two worlds with separate inventory, and menu state.
- Existing production Vite build includes the seven illustrations and local fonts.
- Live model streaming and browser/mobile visual QA are separate opt-in checks.
- Remaining work: full character creation flow, tangible KG-backed entities/encounters, remaining four starter blueprints, portable starter identity in save exports, visual map, and deeper theme-specific art. The current server still has one globally active world context; concurrent sessions from different players are not supported by this menu.

## World creation and launch integration

```mermaid
flowchart TD
    M["Launch menu"] --> S["Select starter and name hero"]
    M --> D["Guided or freeform creator"]
    S --> B["Starter-specific blueprint"]
    D --> C["Creation draft + explicit fantasy constraints"]
    C --> B
    B --> V["Compiler validates references"]
    V --> H["World-aware hero and equipment"]
    H --> DB[("Isolated scoped runtime")]
    DB --> VIEW["Scene, actions and known routes"]
    M --> R["Resume playable world"]
    R --> DB
```

See [P11-P16 integration remediation](reports/p11-p16-integration-remediation.md) for acceptance fixes, including exclusions and second starter identity.
