"""World-aware hero creation validation and deterministic options (DND-072).

Constrains species, classes/professions, magic, and starter gear against the
compiled world's ``WorldConstraints`` and ``item_templates`` instead of global
lookup alone. Prevents unexplained equipment or unsupported magic on launch.
"""

from __future__ import annotations

import hashlib
import random
from typing import Any

from .character_creator import PlayerCharacter
from .fantasy_constraints import WorldConstraints, migrate_world_laws_to_constraints
from .world_blueprint import WorldBlueprint

_DEFAULT_CLASSES = {
    "heroic": ["Warden", "Ranger", "Scholar", "Rogue", "Cleric", "Bard"],
    "dark": ["Sellsword", "Tracker", "Apothecarist", "Scout", "Lantern-Keeper"],
    "gothic": ["Investigator", "Relic-Hunter", "Fencer", "Scholar", "Watchman"],
    "war": ["Vanguard", "Outrider", "Quartermaster", "Sapient", "Banneret"],
    "intrigue": ["Envoy", "Cutpurse", "Duellist", "Clerk", "Factor"],
    "exploration": ["Wayfarer", "Cartographer", "Mariner", "Herbalist", "Warden"],
}


def get_world_hero_options(blueprint: WorldBlueprint) -> dict[str, Any]:
    """Return allowed species, professions/classes, starter gear, and magic availability."""
    raw_c = blueprint.metadata.get("constraints")
    if isinstance(raw_c, dict):
        constraints = WorldConstraints.model_validate(raw_c)
    else:
        constraints = migrate_world_laws_to_constraints(blueprint.laws)

    allowed_species = [s for s in constraints.allowed_species_tags if s not in set(constraints.excluded_species_tags)]
    classes = _DEFAULT_CLASSES.get(constraints.template_id, _DEFAULT_CLASSES["heroic"])
    magic_allowed = constraints.magic_level != "none" and "magic" not in [c.lower() for c in constraints.excluded_categories]
    starter_gear = [
        {"template_id": t.template_id, "name": t.name, "category": t.item_category, "provenance": f"world:{blueprint.world_id}"}
        for t in blueprint.item_templates[:6]
        if t.item_category in constraints.allowed_equipment_categories
    ]
    return {
        "world_id": blueprint.world_id,
        "allowed_species": allowed_species,
        "allowed_classes": classes,
        "magic_allowed": magic_allowed,
        "magic_level": constraints.magic_level,
        "starter_gear": starter_gear,
        "portrait_mode": "optional_placeholder",
    }


def validate_hero_for_world(
    hero: PlayerCharacter,
    blueprint: WorldBlueprint,
) -> dict[str, Any]:
    """Validate a hero draft against the compiled world's constraints and item templates."""
    opts = get_world_hero_options(blueprint)
    errors: list[str] = []
    if hero.race and hero.race.lower() not in {s.lower() for s in opts["allowed_species"]}:
        errors.append(f"Species '{hero.race}' is not permitted in this world.")
    if hero.character_class not in opts["allowed_classes"]:
        errors.append(f"Class '{hero.character_class}' is not permitted in this world.")
    if hero.spells and not opts["magic_allowed"]:
        errors.append("This world has magic disabled; starting spells are not permitted.")
    known_gear = {g["name"].lower() for g in opts["starter_gear"]}
    # Allow common travel basics alongside world templates
    basic_gear = {"waterskin", "rations", "lantern", "rope", "travel cloak", "bedroll", "coin purse"}
    unknown_gear = [
        item for item in hero.equipment
        if item.lower() not in known_gear and item.lower() not in basic_gear
    ]
    if unknown_gear:
        errors.append(f"Unprovenanced starting gear not in world catalog: {', '.join(unknown_gear)}.")

    hero_id = f"HERO-{hashlib.sha256(f'{blueprint.world_id}:{hero.name}'.encode()).hexdigest()[:10].upper()}"
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "hero_id": hero_id,
        "world_id": blueprint.world_id,
    }


def build_random_hero(blueprint: WorldBlueprint, *, seed: int = 2026, name: str = "Rowan Vale") -> PlayerCharacter:
    """Deterministically generate a world-valid starter hero with zero model calls."""
    opts = get_world_hero_options(blueprint)
    rng = random.Random(f"hero:{blueprint.world_id}:{seed}:{name}")
    species = rng.choice(opts["allowed_species"] or ["human"]).title()
    cls = rng.choice(opts["allowed_classes"] or ["Wayfarer"])
    gear = [g["name"] for g in opts["starter_gear"][:2]]
    return PlayerCharacter(
        name=name,
        race=species,
        character_class=cls,
        background="Local Traveler",
        level=1,
        hp=18,
        max_hp=18,
        ac=12,
        equipment=gear,
        spells=[],
        goal="Find your footing and uncover what troubles the settlement.",
    )
