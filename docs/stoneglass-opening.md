# Stoneglass Harbor: opening slice

## Gameplay loop

The Open Road now has a playable opening with deterministic world-local game objects. Start a fresh adventure from the main menu, enter Stoneglass, explore the physical scene, investigate the missing ships, and return to Mara with the evidence. The opening quest concludes with a reward and a changed relationship; the freeform sandbox remains open afterward.

| Place | Playable objects |
| --- | --- |
| Stoneglass Harbor | Mara Kell, shipping ledger, harbor shelter |
| Tidewatch Pier | Brinecrawler, signal mechanism (accessible after the encounter) |
| Lantern Market | Tomas Vorn, Old Bram's stock (new worlds; older runs preserve their compiled merchant location) |

Players can fight the Brinecrawler with currently equipped weapons and armor, distract it without violence, or leave and return. Monster HP persists; the server determines rolls, damage and rewards. Rest advances world time and heals living characters. Trade updates real gold, stock and inventory. NPCs and creatures have stable blueprint/runtime IDs; the authored clue objects are world-scoped. Discovery and journal entries are produced at commit, not by prose.

## UI

The scene reader keeps the location illustration and prose prominent, with a nearby-object panel beside it on wide screens and below it on smaller screens. Nearby is collapsible; the mobile header jumps to it. The map shows only discovered hub routes. Hero cards show attributes, equipment and imported artwork; freeform character replacement and conjuring items are hidden in starter play. Suggested DM actions stay behind their optional button.

The artwork workshop automatically queues a creature after discovery, and imported NPC/creature art appears on the nearby cards while imported hero/item art appears on the hero panel. Missing art uses honest icons/placeholders. No external image-generation API is required. See [Stoneglass artwork prompts](design/stoneglass-art-prompts.md).

## Authority and persistence

- GET /api/v2/scene/objects: local public object projections, known outbound paths, gold, clock and quest status; never private motives or unrevealed clue details.
- POST /api/v2/scene/interact: campaign/world identity, entity ID, server-advertised action ID, request UUID and expected revision. Validates against current local availability and uses the campaign lock. Identical retries return committed results; stale or unavailable interactions are rejected.
- The scoped stoneglass_progress record persists clue state, encounter HP/status, round counter and action receipts. Save slots now include world blueprint, starter identity and opening progress. Scene interactions commit story, journal, discovery, living-world, inventory, character and quest changes together.
- Narration receives committed local facts and physical objects. Explicit chat commands for currently advertised actions now use the same mechanical transaction as Nearby, and known-route travel shares the map executor. See [unified player actions](player-action-resolution.md). Arbitrary prose remains narrative.

## Scope

This is an original, finite quest opening, not a whole finished multi-world RPG. The Dying Kingdom is also launchable with its own compiled world and hero equipment; remaining previews are not asserted playable. Local mechanical resolution does not require a narration model; freeform narration does. Full live inference, remote/mobile device playtests, bespoke portrait and location artwork, and generic KG-to-interactable compilation across arbitrary worlds remain separate work. Existing sessions retain their existing compiled blueprint, rather than being regenerated.
