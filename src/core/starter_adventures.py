"""Original NOESIS starter catalog and deterministic first playable adventure."""
from __future__ import annotations

import hashlib

from .fantasy_constraints import get_genre_template
from .world_genesis import run_staged_genesis
from .world_blueprint import ItemTemplate, WorldBlueprint, stable_id


STARTERS = [
    {"id": "dying_kingdom", "name": "The Dying Kingdom", "genre": "Dark fantasy", "tagline": "The throne is contested. Every ally has a price.", "artwork": "the-dying-kingdom", "available": True,
     "starting_gear": ["Blackiron Halberd", "Ashen Rain Cloak"], "goal": "Recover the missing royal seal", "initial_npc": "Captain Brenna",
     "location": "King's Ford", "prologue_title": "Embers at King's Ford", "prologue_artwork": "the-dying-kingdom",
     "prologue": "Rain hammers the cracked banner stones of King's Ford as rival scouts trade cold stares across the mud. Word arrived at dusk: the royal seal is missing from the Broken Keep, and both the Crown Loyalists and the Iron Regency demand your allegiance before sunrise."},
    {"id": "lurking_dark", "name": "The Lurking Dark", "genre": "Gothic horror", "tagline": "Something old has woken. The villagers won't say its name.", "artwork": "the-lurking-dark", "available": False},
    {"id": "blood_and_iron", "name": "Blood and Iron", "genre": "War & survival", "tagline": "There are no heroes here. Only those who survived.", "artwork": "blood-and-iron", "available": False},
    {"id": "open_road", "name": "The Open Road", "genre": "Heroic fantasy", "tagline": "The map has edges. You are going past them.", "artwork": "the-open-road", "available": True,
     "starting_gear": ["Ashwood Spear", "Watch Cloak"], "goal": "Investigate the missing ships", "initial_npc": "Mara Kell",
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
    supplies = [
        ItemTemplate(template_id=stable_id("ITM", seed, "salt-timber"), name="Salt-Cured Timber", base_price=3, weight=0.5),
        ItemTemplate(template_id=stable_id("ITM", seed, "waxed-linen"), name="Waxed Linen", base_price=2, weight=0.2),
        ItemTemplate(template_id=stable_id("ITM", seed, "craft-knife"), name="Craft Knife", base_price=5, weight=0.5),
    ]
    bp.item_templates.extend(supplies)
    bp.metadata["crafting_recipes"] = [{"recipe_id": "stoneglass:trail-wrap", "name": "Weatherproof Trail Wrap",
        "required_materials": {supplies[0].template_id: 1, supplies[1].template_id: 1},
        "required_tool": supplies[2].template_id, "output_item_name": "Weatherproof Trail Wrap",
        "output_category": "utility", "output_value_gold": 8}]
    bp.merchants[0].item_template_ids = [i.template_id for i in upgrades + supplies]
    errors = bp.validate_integrity()
    if errors:
        raise ValueError("Invalid Open Road starter: " + "; ".join(errors))
    return bp


def dying_kingdom_blueprint(request_id: str, world_id: str) -> WorldBlueprint:
    """DND-087: Second original playable fantasy starter proving starter-registry reuse."""
    seed = int(hashlib.sha256(f"dk:{request_id}".encode()).hexdigest()[:12], 16)
    constraints = get_genre_template("dark")
    bp, _ = run_staged_genesis(
        concept="A contested dark fantasy kingdom where the royal seal vanished from a ruined keep",
        style="dark fantasy, scarce iron, grim politics",
        seed=seed,
        profile="standard",
        constraints=constraints,
    )
    bp.world_id = world_id
    bp.name = "The Dying Kingdom"
    bp.tagline = "The throne is contested. Every ally has a price."
    bp.metadata.update({"starter_id": "dying_kingdom", "starter_request_id": request_id})
    bp.locations[0].name = "Ashen Reach"
    bp.locations[0].description = "A rain-worn realm of peat moors, battered keeps, and toll roads."
    bp.locations[1].name = "The Regent's March"
    bp.locations[1].description = "Muddy supply lanes scarred by retreating wagons and burnt signposts."
    hub = next(l for l in bp.locations if l.location_id == bp.starting_location_id)
    hub.name = "King's Ford"
    hub.description = "A stone crossing crowded with refugees, blacksmith tents, and wary watchmen."
    bp.locations[3].name = "Broken Keep"
    bp.locations[3].description = "Shattered parapet overlooking the northern road where the seal went missing."
    bp.locations[4].name = "Sunken Abbey"
    bp.locations[4].description = "Half-flooded cloister said to shelter desperate smugglers and old relics."
    bp.populations[0].name = "Ford Refugees & Watch"
    bp.actors[0].name = "Captain Brenna"
    bp.actors[0].role = "Loyalist Captain"
    bp.actors[0].private_motive = "Needs the royal seal before the regency claims the bridge."
    bp.actors[1].name = "Chancellor Vael"
    bp.actors[1].role = "Regency Envoy"
    bp.actors[1].private_motive = "Buying debts from starving garrisons."
    bp.factions[0].name = "Crown Loyalists"
    bp.factions[1].name = "Iron Regency"
    bp.quests[0].title = "The Contested Seal"
    bp.quests[0].summary = "Trace the missing royal seal between Broken Keep and Sunken Abbey."
    bp.creature_templates[0].name = "Moor Stalker"
    bp.creature_templates[0].descriptive_traits = ["pale hide", "pack scavenger"]
    bp.merchants[0].name = "Peddler Orin"
    dk_gear = [
        ItemTemplate(template_id=stable_id("ITM", seed, "blackiron-halberd"), name="Blackiron Halberd",
                     item_category="weapon", slot="main_hand", weight=5.0, stat_modifiers={"attack": 2},
                     damage_dice="1d10", base_price=40, descriptive_traits=["pitted steel", "heavy"]),
        ItemTemplate(template_id=stable_id("ITM", seed, "ash-cloak"), name="Ashen Rain Cloak",
                     item_category="armor", slot="chest", weight=2.5, stat_modifiers={"ac": 1},
                     base_price=24, descriptive_traits=["waxed wool", "dark gray"]),
    ]
    bp.item_templates = dk_gear
    for instance in bp.item_instances:
        instance.template_id = dk_gear[0].template_id
    bp.merchants[0].item_template_ids = [i.template_id for i in dk_gear]
    errors = bp.validate_integrity()
    if errors:
        raise ValueError("Invalid Dying Kingdom starter: " + "; ".join(errors))
    return bp


def build_starter_blueprint(starter_id: str, request_id: str, world_id: str) -> WorldBlueprint:
    """Reusable starter registry dispatcher (DND-087)."""
    meta = starter_by_id(starter_id)
    if meta is None or not meta.get("available"):
        raise ValueError(f"Starter adventure '{starter_id}' is not currently playable.")
    if starter_id == "open_road":
        return open_road_blueprint(request_id, world_id)
    if starter_id == "dying_kingdom":
        return dying_kingdom_blueprint(request_id, world_id)
    raise ValueError(f"No blueprint compiler registered for starter '{starter_id}'.")
