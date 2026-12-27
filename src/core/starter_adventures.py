"""Original NOESIS starter catalog and deterministic first playable adventure."""
from __future__ import annotations

import hashlib

from .world_genesis import run_staged_genesis
from .world_blueprint import ItemTemplate, WorldBlueprint, stable_id


STARTERS = [
    {"id": "dying_kingdom", "name": "The Dying Kingdom", "genre": "Dark fantasy", "tagline": "The throne is contested. Every ally has a price.", "artwork": "the-dying-kingdom", "available": False},
    {"id": "lurking_dark", "name": "The Lurking Dark", "genre": "Gothic horror", "tagline": "Something old has woken. The villagers won't say its name.", "artwork": "the-lurking-dark", "available": False},
    {"id": "blood_and_iron", "name": "Blood and Iron", "genre": "War & survival", "tagline": "There are no heroes here. Only those who survived.", "artwork": "blood-and-iron", "available": False},
    {"id": "open_road", "name": "The Open Road", "genre": "Heroic fantasy", "tagline": "The map has edges. You are going past them.", "artwork": "the-open-road", "available": True,
     "location": "Stoneglass Harbor", "prologue_title": "Arrival at Stoneglass", "prologue_artwork": "stoneglass-harbor",
     "prologue": "You arrive in Stoneglass Harbor as the last ferry of the evening pulls away. A week ago, a letter from an old friend drew you to this lonely coast. Now three ships are missing, and the town has stopped lighting its lighthouse.\n\nAt the end of the pier, a dockmaster watches the darkening water. She notices your arrival and beckons you closer."},
    {"id": "courts_and_daggers", "name": "Courts and Daggers", "genre": "Intrigue", "tagline": "Everyone wears a mask at court. Yours is just newer.", "artwork": "courts-and-daggers", "available": False},
    {"id": "long_wander", "name": "The Long Wander", "genre": "Discovery", "tagline": "No destination. Only what you find along the way.", "artwork": "the-long-wander", "available": False},
]


def starter_by_id(starter_id: str) -> dict | None:
    return next((s for s in STARTERS if s["id"] == starter_id), None)


def open_road_blueprint(request_id: str, world_id: str) -> WorldBlueprint:
    """Adapt deterministic Genesis output to the approved Stoneglass opening.

    Relationships remain stable ID references. The authored prologue names only
    entities and facts seeded in this blueprint.
    """
    seed = int(hashlib.sha256(request_id.encode()).hexdigest()[:12], 16)
    bp, _ = run_staged_genesis(concept="A wandering adventurer arrives at a coastal harbor where three ships have disappeared", style="heroic fantasy, atmospheric coastal adventure", seed=seed, profile="standard")
    bp.world_id = world_id
    bp.name = "Stoneglass Harbor"
    bp.tagline = "Three ships have vanished. The lighthouse is dark. The road awaits."
    bp.metadata.update({"starter_id": "open_road", "starter_request_id": request_id})
    # The generator's fantasy template provides one world, one region, a hub and two local routes.
    bp.locations[0].name = "Stoneglass Coast"
    bp.locations[0].description = "A coast of wooded hills, tidal coves and distant ridge roads."
    bp.locations[1].name = "The Fogbound Shore"
    bp.locations[1].description = "An old coastal road winds between farms, fishing villages and abandoned watchtowers."
    hub = next(l for l in bp.locations if l.location_id == bp.starting_location_id)
    hub.name = "Stoneglass Harbor"
    hub.description = "Foggy tidal harbor with weathered timber piers, slate roofs, lanterns and a dark lighthouse."
    bp.locations[3].name = "Tidewatch Pier"
    bp.locations[3].description = "An old timber pier overlooking the unlit lighthouse and gray sea."
    bp.locations[4].name = "Lantern Market"
    bp.locations[4].description = "A small market of provisions, dry goods and fishing equipment."
    bp.locations[3].kind = "pier"
    bp.locations[4].kind = "market"
    for loc, secret in zip(bp.locations, [
        "An abandoned coastal signal network links the old watchtowers.",
        "A disused smuggling trail bypasses the harbor road.",
        "The harbor's shipping ledger has been altered.",
        "Someone has removed the lighthouse's signal mechanism.",
        "A merchant has concealed supplies in an old warehouse.",
    ]):
        loc.private_secret = secret
    bp.populations[0].name = "Stoneglass Residents"
    bp.populations[0].occupations = ["fishers", "traders", "shipwrights"]
    bp.actors[0].name = "Mara Kell"
    bp.actors[0].role = "Dockmaster"
    bp.actors[0].initial_knowledge = ["Three ships have gone missing; the lighthouse has stopped lighting."]
    bp.actors[0].goals[0].description = "Investigate missing ships and keep the harbor safe."
    bp.actors[0].private_motive = "Wants to protect the harbor without admitting the guild's shortage of supplies."
    bp.actors[1].name = "Tomas Vorn"
    bp.actors[1].role = "Merchant factor"
    bp.actors[1].initial_knowledge = ["Tracks shipments leaving Lantern Market."]
    bp.actors[1].private_motive = "Hopes to profit from scarce supplies while concealing his own dealings."
    bp.factions[0].name = "Harbor Guild"
    bp.factions[0].goal = "Keep the harbor and shipping routes safe."
    bp.factions[1].name = "Outer Brokers"
    bp.factions[1].goal = "Control scarce supplies at Lantern Market."
    bp.quests[0].title = "The Missing Ships"
    bp.quests[0].summary = "Speak with the dockmaster and investigate why vessels have disappeared near the unlit lighthouse."
    bp.quests[0].deadline_time = None
    bp.quests[0].related_ids = [bp.actors[0].actor_id, bp.locations[3].location_id]
    bp.creature_templates[0].name = "Brinecrawler"
    bp.creature_templates[0].descriptive_traits = ["armored shell", "coastal creature"]
    bp.creature_templates[0].habitat_location_ids = [bp.locations[3].location_id]
    bp.merchants[0].name = "Old Bram"
    bp.merchants[0].location_id = bp.locations[4].location_id
    upgrades = [
        ItemTemplate(template_id=stable_id("ITM", seed, "tideforged-cutlass"), name="Tideforged Cutlass",
                     item_category="weapon", slot="main_hand", weight=3.5, stat_modifiers={"attack": 3},
                     damage_dice="1d10", base_price=45, descriptive_traits=["worn forged steel", "curved blade"]),
        ItemTemplate(template_id=stable_id("ITM", seed, "reinforced-coat"), name="Reinforced Harbor Coat",
                     item_category="armor", slot="chest", weight=4, stat_modifiers={"ac": 2},
                     base_price=38, descriptive_traits=["layered leather", "weatherproof"]),
    ]
    bp.item_templates.extend(upgrades)
    bp.merchants[0].item_template_ids = [i.template_id for i in upgrades]
    errors = bp.validate_integrity()
    if errors:
        raise ValueError("Invalid Open Road starter: " + "; ".join(errors))
    return bp
