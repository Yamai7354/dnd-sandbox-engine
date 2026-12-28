# NOESIS launch flow - frozen release candidate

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
- F2 completed desktop/mobile viewport checks using the isolated deterministic runtime. Both available starters were launched and resumed, and the Stoneglass quest completed with persisted consequences. See [release verification](reports/noesis-release-verification.md). Live model streaming and remote play remain separate opt-in checks.
- Guided creation, hero selection, map, nearby interactions and starter identity in v2 snapshots are implemented. Arbitrary KG-to-interactable compilation, remaining four starter blueprints and deeper bespoke art are deferred. The current server still has one globally active world context; concurrent sessions from different players are not supported by this menu. See [session persistence](session-persistence.md) for resume vs snapshot restore.

## World creation and launch integration

```mermaid
flowchart TD
    M["Launch menu"] --> S["Select starter and name hero"]
    M --> D["Guided or freeform creator"]
    S --> B["Starter-specific blueprint"]
    D --> C["Creation draft + explicit fantasy constraints"]
    C --> A["Review blueprint and store exact hash"]
    A --> H2["World-aware hero options and validation"]
    H2 --> V
    B --> V["Compiler validates references"]
    V --> H["World-aware hero and equipment"]
    H --> DB[("Isolated scoped runtime")]
    DB --> VIEW["Scene, actions and known routes"]
    M --> R["Resume playable world"]
    R --> DB
```

See [guided world creation](guided-world-creation.md) for the mounted draft-review-launch protocol, [P11-P16 integration remediation](reports/p11-p16-integration-remediation.md) for historical acceptance fixes, and [launch guide](noesis-launch-guide.md) for the frozen RC.
