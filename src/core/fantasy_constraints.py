"""Structured fantasy world constraints and genre templates (DND-066).

Genre presets are inspectable configuration defaults, NOT hardcoded permissions:
players can mix or override fantasy constraints freely inside supported NOESIS
mechanics. Unsupported non-fantasy mechanics are flagged explicitly before
compilation rather than improvised by narration or silently replaced.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .world_blueprint import WorldLaws

SUPPORTED_MECHANICS = frozenset(
    {
        "d20_checks",
        "2d6_checks",
        "d100_checks",
        "diceless",
        "tactical_combat",
        "theater_combat",
        "clocks",
        "inventory_equipment",
        "trade_economy",
        "simple_crafting",
        "factions",
        "relationships",
        "discovery",
        "ecology",
    }
)

UNSUPPORTED_MECHANIC_KEYWORDS = {
    "orbital": "orbital physics / spacecraft combat",
    "starship": "starship tactical simulation",
    "cyberware": "cybernetic augmentation slots",
    "hacking": "network/cyber intrusion minigame",
    "firearm_ballistics": "modern firearm ballistics",
    "stock_market": "real-time financial market simulation",
    "multiplayer_pvp": "multiplayer networking",
    "realtime_physics": "real-time physics engine",
}


class WorldConstraints(BaseModel):
    """Structured fantasy world constraints validated at creation and runtime."""

    template_id: str = "custom"
    genre_label: str = "heroic fantasy"
    tone: str = "grounded adventure"
    magic_level: Literal["none", "low", "moderate", "high"] = "low"
    tech_level: Literal["ancient", "medieval", "early_renaissance"] = "medieval"
    allowed_species_tags: list[str] = Field(default_factory=lambda: ["human", "elf", "dwarf", "halfling"])
    excluded_species_tags: list[str] = Field(default_factory=list)
    allowed_equipment_categories: list[str] = Field(
        default_factory=lambda: ["weapon", "armor", "utility", "consumable"]
    )
    excluded_categories: list[str] = Field(default_factory=list)
    allowed_magic_traditions: list[str] = Field(default_factory=list)
    excluded_magic_traditions: list[str] = Field(default_factory=list)
    supported_mechanics: list[str] = Field(
        default_factory=lambda: [
            "d20_checks",
            "tactical_combat",
            "clocks",
            "inventory_equipment",
            "trade_economy",
            "simple_crafting",
            "factions",
            "relationships",
            "discovery",
            "ecology",
        ]
    )
    requested_unsupported_mechanics: list[str] = Field(default_factory=list)
    custom_notes: list[str] = Field(default_factory=list)


GENRE_TEMPLATES: dict[str, WorldConstraints] = {
    "heroic": WorldConstraints(
        template_id="heroic",
        genre_label="heroic fantasy",
        tone="hopeful, adventurous, classic D&D",
        magic_level="moderate",
        tech_level="medieval",
        allowed_species_tags=["human", "elf", "dwarf", "halfling", "gnome", "half-elf"],
        allowed_magic_traditions=["cat:magic_trad:hearth_warding", "cat:magic_trad:high_arcanum"],
        custom_notes=["Classic heroic quests, resilient communities, varied fantasy ruins."],
    ),
    "dark": WorldConstraints(
        template_id="dark",
        genre_label="dark fantasy",
        tone="grim, scarce resources, morally grey",
        magic_level="low",
        tech_level="medieval",
        allowed_species_tags=["human", "dwarf", "half-orc", "elf"],
        excluded_magic_traditions=["cat:magic_trad:high_arcanum"],
        allowed_magic_traditions=["cat:magic_trad:ashen_rites", "cat:magic_trad:hearth_warding"],
        custom_notes=["Magic carries social suspicion or tangible cost."],
    ),
    "gothic": WorldConstraints(
        template_id="gothic",
        genre_label="gothic fantasy",
        tone="atmospheric, eerie, mystery-driven",
        magic_level="low",
        tech_level="early_renaissance",
        allowed_species_tags=["human", "elf", "half-elf"],
        excluded_categories=[],
        allowed_magic_traditions=["cat:magic_trad:hearth_warding", "cat:magic_trad:ashen_rites"],
        custom_notes=["Lantern-lit towns, haunted estates, shrouded legends."],
    ),
    "war": WorldConstraints(
        template_id="war",
        genre_label="war fantasy",
        tone="gritty, strategic, supply-focused",
        magic_level="low",
        tech_level="medieval",
        allowed_species_tags=["human", "dwarf", "half-orc", "elf"],
        allowed_magic_traditions=["cat:magic_trad:hearth_warding"],
        custom_notes=["Border fortresses, scarce iron, competing military commands."],
    ),
    "intrigue": WorldConstraints(
        template_id="intrigue",
        genre_label="intrigue fantasy",
        tone="political, diplomatic, reputation-heavy",
        magic_level="low",
        tech_level="early_renaissance",
        allowed_species_tags=["human", "elf", "dwarf", "halfling", "half-elf"],
        allowed_magic_traditions=["cat:magic_trad:hearth_warding", "cat:magic_trad:tide_craft"],
        custom_notes=["Guilds, courts, favors, secrets, and leverage."],
    ),
    "exploration": WorldConstraints(
        template_id="exploration",
        genre_label="exploration fantasy",
        tone="curious, weathered, discovery-driven",
        magic_level="low",
        tech_level="medieval",
        allowed_species_tags=["human", "elf", "dwarf", "halfling", "gnome"],
        allowed_magic_traditions=["cat:magic_trad:tide_craft", "cat:magic_trad:hearth_warding"],
        custom_notes=["Uncharted coastlines, ruins, seasonal weather, ecology."],
    ),
}


def get_genre_template(template_id: str) -> WorldConstraints:
    """Return a deep copy of an inspectable genre template default."""
    key = (template_id or "").strip().lower()
    if key not in GENRE_TEMPLATES:
        raise KeyError(f"Unknown fantasy genre template '{template_id}'. Available: {', '.join(sorted(GENRE_TEMPLATES))}")
    return GENRE_TEMPLATES[key].model_copy(deep=True)


def validate_world_constraints(
    constraints: WorldConstraints,
    *,
    requested_text: str = "",
) -> dict[str, Any]:
    """Validate structured constraints for conflicts and unsupported mechanics."""
    errors: list[str] = []
    warnings: list[str] = []
    unsupported: list[dict[str, str]] = []

    # 1. Magic level vs magic tradition conflict
    if constraints.magic_level == "none" and constraints.allowed_magic_traditions:
        errors.append(
            "Conflict: magic_level is 'none' but allowed_magic_traditions is non-empty."
        )
    if constraints.magic_level == "none" and "magic" not in constraints.excluded_categories:
        warnings.append("Consider adding 'magic' to excluded_categories when magic_level is 'none'.")

    # 2. Overlapping allow/exclude lists
    overlap_species = sorted(set(constraints.allowed_species_tags) & set(constraints.excluded_species_tags))
    if overlap_species:
        errors.append(f"Conflict: species both allowed and excluded: {', '.join(overlap_species)}.")

    overlap_trad = sorted(set(constraints.allowed_magic_traditions) & set(constraints.excluded_magic_traditions))
    if overlap_trad:
        errors.append(f"Conflict: magic traditions both allowed and excluded: {', '.join(overlap_trad)}.")

    # 3. Supported mechanics check
    bad_mech = sorted(set(constraints.supported_mechanics) - SUPPORTED_MECHANICS)
    if bad_mech:
        errors.append(f"Unsupported mechanics requested: {', '.join(bad_mech)}.")

    for req in constraints.requested_unsupported_mechanics:
        unsupported.append(
            {
                "requested": req,
                "reason": "Not implemented in the NOESIS fantasy ruleset.",
                "suggestion": "Reframe as a supported fantasy flavor/trait or remove before compiling.",
            }
        )

    # 4. Scan optional user concept text for non-fantasy unsupported systems
    lower = (requested_text or "").lower()
    for kw, desc in UNSUPPORTED_MECHANIC_KEYWORDS.items():
        if kw.replace("_", " ") in lower or kw in lower:
            unsupported.append(
                {
                    "requested": kw,
                    "reason": f"Requires {desc}, which is outside the supported fantasy ruleset.",
                    "suggestion": f"Approve a fantasy-compatible interpretation (e.g. arcane device, siege clock) or remove '{kw}'.",
                }
            )

    if unsupported:
        errors.append(
            "Unsupported non-fantasy mechanics require explicit revision or compatible fantasy reframing."
        )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "unsupported": unsupported,
    }


def migrate_world_laws_to_constraints(laws: WorldLaws) -> WorldConstraints:
    """Non-destructively derive ``WorldConstraints`` from legacy ``WorldLaws``."""
    tech = laws.tech_level if laws.tech_level in ("ancient", "medieval") else "early_renaissance"
    excluded = ["magic"] if laws.magic_level == "none" else []
    return WorldConstraints(
        template_id="migrated_legacy",
        genre_label=laws.genre,
        tone=laws.tone,
        magic_level=laws.magic_level,
        tech_level=tech,  # type: ignore[arg-type]
        excluded_categories=excluded,
        custom_notes=list(laws.custom_laws),
    )
