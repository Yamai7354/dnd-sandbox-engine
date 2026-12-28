"""Versioned WorldBlueprint schema, deterministic identity, and integrity validation (DND-023).

Separates:
- Immutable genesis canon (``WorldBlueprint``)
- Mutable committed runtime state (``living_world``, ``inventory_items``, ``discovery_state``)
- Derived projections (KGK/NetworkX, ``PlayerStateView``)
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from .mechanics.inventory import EquipmentSlot
from .ruleset import RuleSet, get_preset_ruleset

BLUEPRINT_SCHEMA_VERSION = 1
_DICE_RE = re.compile(r"^\d+d\d+(?:[+-]\d+)?$")
_ALLOWED_STAT_KEYS = frozenset({"attack", "damage", "ac", "hp", "strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma", "power"})


def stable_id(prefix: str, seed: int | str, *parts: str) -> str:
    """Generate a reproducible ID from canonical seed and parent identity (never display name)."""
    raw = "|".join([str(prefix), str(seed), *(str(p) for p in parts)])
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10].upper()
    return f"{prefix}-{digest}"


# ── Laws & Generation Budgets ────────────────────────────────────────────────

class WorldLaws(BaseModel):
    genre: str = "fantasy"
    tone: str = "grounded adventure"
    magic_level: Literal["none", "low", "moderate", "high"] = "low"
    tech_level: Literal["ancient", "medieval", "industrial", "modern", "scifi"] = "medieval"
    use_srd_catalog: bool = False
    custom_laws: list[str] = Field(default_factory=list)


class GenerationBudget(BaseModel):
    profile: Literal["compact", "standard", "expansive"] = "standard"
    max_regions: int = Field(default=2, ge=1, le=8)
    max_settlements: int = Field(default=3, ge=1, le=12)
    max_local_areas: int = Field(default=4, ge=1, le=20)
    max_npcs: int = Field(default=6, ge=1, le=24)
    max_factions: int = Field(default=3, ge=1, le=8)
    max_items: int = Field(default=6, ge=1, le=24)
    max_creatures: int = Field(default=4, ge=1, le=16)
    max_attempts_per_stage: int = Field(default=2, ge=1, le=5)
    max_live_calls: int = Field(default=0, ge=0, le=20)


BUDGET_PROFILES: dict[str, GenerationBudget] = {
    "compact": GenerationBudget(profile="compact", max_regions=1, max_settlements=1, max_local_areas=2, max_npcs=3, max_factions=2, max_items=3, max_creatures=2),
    "standard": GenerationBudget(profile="standard", max_regions=2, max_settlements=2, max_local_areas=4, max_npcs=4, max_factions=2, max_items=4, max_creatures=3),
    "expansive": GenerationBudget(profile="expansive", max_regions=3, max_settlements=4, max_local_areas=8, max_npcs=8, max_factions=3, max_items=8, max_creatures=5),
}


# ── Geography & Resources (DND-025) ──────────────────────────────────────────

class ResourceNode(BaseModel):
    resource_id: str
    name: str
    kind: str = "material"
    abundance: Literal["scarce", "normal", "abundant"] = "normal"
    description: str = ""


class BlueprintLocation(BaseModel):
    location_id: str
    parent_id: str | None = None
    tier: Literal["world", "region", "settlement", "local"] = "local"
    name: str
    kind: str = "area"
    description: str = ""
    climate: str = "temperate"
    resources: list[str] = Field(default_factory=list)  # ResourceNode IDs
    is_materialized: bool = True
    private_secret: str = ""


class BlueprintRoute(BaseModel):
    route_id: str
    from_id: str
    to_id: str
    travel_minutes: int = Field(default=30, ge=0)
    cost_gold: int = Field(default=0, ge=0)
    hazard: str = "low"
    bidirectional: bool = True


# ── Ecology, Equipment & Creature Templates (DND-026) ────────────────────────

class ItemTemplate(BaseModel):
    template_id: str
    name: str
    item_category: Literal["weapon", "armor", "utility", "consumable"] = "utility"
    weight: float = Field(default=1.0, ge=0.0)
    slot: str | None = None
    stat_modifiers: dict[str, int] = Field(default_factory=dict)
    damage_dice: str = "1d4"
    base_price: int = Field(default=10, ge=0)
    source_resources: list[str] = Field(default_factory=list)
    descriptive_traits: list[str] = Field(default_factory=list)
    unsupported_mechanics: list[str] = Field(default_factory=list)


class ItemInstance(BaseModel):
    instance_id: str
    template_id: str
    owner_id: str = ""
    condition: str = "intact"
    custom_notes: str = ""
    provenance: str = "genesis"


class CreatureTemplate(BaseModel):
    template_id: str
    name: str
    habitat_location_ids: list[str] = Field(default_factory=list)
    threat_level: Literal["low", "medium", "high", "deadly"] = "medium"
    cognition_kind: Literal["animal", "intelligent_creature", "humanoid"] = "animal"
    temperament: Literal["timid", "territorial", "cautious", "opportunistic", "aggressive"] = "territorial"
    diet: str = "omnivore"
    carrying_capacity: int = Field(default=4, ge=1, le=100)
    hp: int = Field(default=12, ge=1)
    ac: int = Field(default=12, ge=1)
    damage_dice: str = "1d6"
    xp_reward: int = Field(default=50, ge=0)
    descriptive_traits: list[str] = Field(default_factory=list)


# ── Settlements, Economy & Factions (DND-027) ────────────────────────────────

class PopulationGroup(BaseModel):
    group_id: str
    location_id: str
    name: str
    size: int = Field(default=50, ge=1)
    culture: str = ""
    occupations: list[str] = Field(default_factory=list)


class BlueprintMerchant(BaseModel):
    merchant_id: str
    location_id: str
    name: str
    gold: int = Field(default=150, ge=0)
    item_template_ids: list[str] = Field(default_factory=list)
    price_multiplier: float = Field(default=1.0, gt=0.0)


class BlueprintOperation(BaseModel):
    op_id: str
    label: str
    goal: str = ""
    target_location_id: str = ""
    resource_id: str = ""
    resource_cost: int = Field(default=1, ge=1)
    required_progress: int = Field(default=2, ge=1)


class BlueprintFaction(BaseModel):
    faction_id: str
    name: str
    goal: str = ""
    standing: int = 0
    resources: int = Field(default=3, ge=0)
    operations: list[BlueprintOperation] = Field(default_factory=list)
    private_secret: str = ""


# ── Actors & Knowledge (DND-028) ─────────────────────────────────────────────

class ActorGoal(BaseModel):
    goal_id: str
    kind: Literal["protect", "investigate", "scheme", "gather_resources", "pursue_goal", "descriptive"] = "pursue_goal"
    target_id: str = ""
    description: str
    executable: bool = True


class BlueprintActor(BaseModel):
    actor_id: str
    name: str
    role: str
    location_id: str
    faction_id: str = ""
    goals: list[ActorGoal] = Field(default_factory=list)
    initial_knowledge: list[str] = Field(default_factory=list)
    item_instance_ids: list[str] = Field(default_factory=list)
    resources: int = Field(default=1, ge=0)
    private_motive: str = ""


class BlueprintQuest(BaseModel):
    quest_id: str
    title: str
    kind: Literal["story", "side", "faction", "opportunity"] = "story"
    summary: str = ""
    deadline_time: int | None = None
    related_ids: list[str] = Field(default_factory=list)
    is_player_visible: bool = False


class BlueprintClock(BaseModel):
    clock_id: str
    label: str
    segments: int = Field(default=4, ge=2, le=12)
    kind: Literal["threat", "faction", "quest", "mystery"] = "threat"
    consequence: str = ""
    hidden: bool = False


# ── Root Blueprint ───────────────────────────────────────────────────────────

class WorldBlueprint(BaseModel):
    schema_version: int = BLUEPRINT_SCHEMA_VERSION
    world_id: str
    seed: int
    name: str
    concept: str
    tagline: str = ""
    laws: WorldLaws = Field(default_factory=WorldLaws)
    ruleset: RuleSet = Field(default_factory=lambda: get_preset_ruleset("dnd_5e_lite"))
    starting_location_id: str = ""
    resources: list[ResourceNode] = Field(default_factory=list)
    locations: list[BlueprintLocation] = Field(default_factory=list)
    routes: list[BlueprintRoute] = Field(default_factory=list)
    item_templates: list[ItemTemplate] = Field(default_factory=list)
    item_instances: list[ItemInstance] = Field(default_factory=list)
    creature_templates: list[CreatureTemplate] = Field(default_factory=list)
    populations: list[PopulationGroup] = Field(default_factory=list)
    merchants: list[BlueprintMerchant] = Field(default_factory=list)
    factions: list[BlueprintFaction] = Field(default_factory=list)
    actors: list[BlueprintActor] = Field(default_factory=list)
    quests: list[BlueprintQuest] = Field(default_factory=list)
    clocks: list[BlueprintClock] = Field(default_factory=list)
    history_refs: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def validate_integrity(self) -> list[str]:
        """Return a list of validation errors (empty means valid blueprint)."""
        errors: list[str] = []
        if self.schema_version != BLUEPRINT_SCHEMA_VERSION:
            errors.append(f"Unsupported blueprint schema_version {self.schema_version}.")

        # Check duplicate IDs
        def _check_unique(items: list[Any], attr: str, label: str) -> set[str]:
            seen: set[str] = set()
            for obj in items:
                val = getattr(obj, attr)
                if val in seen:
                    errors.append(f"Duplicate {label} id: {val}")
                seen.add(val)
            return seen

        res_ids = _check_unique(self.resources, "resource_id", "resource")
        loc_ids = _check_unique(self.locations, "location_id", "location")
        _check_unique(self.routes, "route_id", "route")
        item_tpl_ids = _check_unique(self.item_templates, "template_id", "item_template")
        inst_ids = _check_unique(self.item_instances, "instance_id", "item_instance")
        _check_unique(self.creature_templates, "template_id", "creature_template")
        _check_unique(self.populations, "group_id", "population")
        _check_unique(self.merchants, "merchant_id", "merchant")
        fac_ids = _check_unique(self.factions, "faction_id", "faction")
        _check_unique(self.actors, "actor_id", "actor")
        _check_unique(self.quests, "quest_id", "quest")
        _check_unique(self.clocks, "clock_id", "clock")

        if self.starting_location_id and self.starting_location_id not in loc_ids:
            errors.append(f"starting_location_id '{self.starting_location_id}' does not exist.")

        # Location hierarchy & resource references
        for loc in self.locations:
            if loc.parent_id and loc.parent_id not in loc_ids:
                errors.append(f"Location '{loc.location_id}' has dangling parent_id '{loc.parent_id}'.")
            for rid in loc.resources:
                if rid not in res_ids:
                    errors.append(f"Location '{loc.location_id}' references unknown resource '{rid}'.")

        # Routes
        for rt in self.routes:
            if rt.from_id not in loc_ids:
                errors.append(f"Route '{rt.route_id}' has dangling from_id '{rt.from_id}'.")
            if rt.to_id not in loc_ids:
                errors.append(f"Route '{rt.route_id}' has dangling to_id '{rt.to_id}'.")

        # Item templates
        for tpl in self.item_templates:
            if tpl.slot is not None and tpl.slot not in EquipmentSlot.ALL_SLOTS:
                errors.append(f"ItemTemplate '{tpl.template_id}' has invalid slot '{tpl.slot}'.")
            if not _DICE_RE.match(tpl.damage_dice):
                errors.append(f"ItemTemplate '{tpl.template_id}' has invalid damage_dice '{tpl.damage_dice}'.")
            for k in tpl.stat_modifiers:
                if k not in _ALLOWED_STAT_KEYS:
                    errors.append(f"ItemTemplate '{tpl.template_id}' has unsupported stat modifier '{k}'.")
            for rid in tpl.source_resources:
                if rid not in res_ids:
                    errors.append(f"ItemTemplate '{tpl.template_id}' references unknown resource '{rid}'.")

        # Item instances
        for inst in self.item_instances:
            if inst.template_id not in item_tpl_ids:
                errors.append(f"ItemInstance '{inst.instance_id}' references unknown template '{inst.template_id}'.")

        # Creature templates
        for cr in self.creature_templates:
            if not _DICE_RE.match(cr.damage_dice):
                errors.append(f"CreatureTemplate '{cr.template_id}' has invalid damage_dice '{cr.damage_dice}'.")
            for lid in cr.habitat_location_ids:
                if lid not in loc_ids:
                    errors.append(f"CreatureTemplate '{cr.template_id}' references unknown habitat '{lid}'.")

        # Populations & Merchants
        for pop in self.populations:
            if pop.location_id not in loc_ids:
                errors.append(f"Population '{pop.group_id}' references unknown location '{pop.location_id}'.")
        for mer in self.merchants:
            if mer.location_id not in loc_ids:
                errors.append(f"Merchant '{mer.merchant_id}' references unknown location '{mer.location_id}'.")
            for tid in mer.item_template_ids:
                if tid not in item_tpl_ids:
                    errors.append(f"Merchant '{mer.merchant_id}' references unknown item template '{tid}'.")

        # Factions & Operations
        for fac in self.factions:
            for op in fac.operations:
                if op.target_location_id and op.target_location_id not in loc_ids:
                    errors.append(f"Operation '{op.op_id}' references unknown location '{op.target_location_id}'.")
                if op.resource_id and op.resource_id not in res_ids:
                    errors.append(f"Operation '{op.op_id}' references unknown resource '{op.resource_id}'.")

        # Actors
        for act in self.actors:
            if act.location_id not in loc_ids:
                errors.append(f"Actor '{act.actor_id}' references unknown location '{act.location_id}'.")
            if act.faction_id and act.faction_id not in fac_ids:
                errors.append(f"Actor '{act.actor_id}' references unknown faction '{act.faction_id}'.")
            for iid in act.item_instance_ids:
                if iid not in inst_ids:
                    errors.append(f"Actor '{act.actor_id}' references unknown item instance '{iid}'.")

        return errors

    def safe_summary(self) -> dict[str, Any]:
        """Player-safe genesis summary omitting all private secrets and motives."""
        start_loc = next((l.name for l in self.locations if l.location_id == self.starting_location_id), "")
        return {
            "schema_version": self.schema_version,
            "world_id": self.world_id,
            "seed": self.seed,
            "name": self.name,
            "tagline": self.tagline,
            "genre": self.laws.genre,
            "tech_level": self.laws.tech_level,
            "magic_level": self.laws.magic_level,
            "use_srd_catalog": self.laws.use_srd_catalog,
            "ruleset_id": self.ruleset.id,
            "starting_location": start_loc,
            "counts": {
                "locations": len(self.locations),
                "routes": len(self.routes),
                "resources": len(self.resources),
                "factions": len(self.factions),
                "actors": len(self.actors),
                "item_templates": len(self.item_templates),
                "creature_templates": len(self.creature_templates),
                "merchants": len(self.merchants),
                "quests": len(self.quests),
                "clocks": len([c for c in self.clocks if not c.hidden]),
            },
        }


def adapt_legacy_world_dict(raw: dict[str, Any], *, seed: int = 1) -> WorldBlueprint:
    """Explicit compatibility adapter for legacy GeneratedWorld-shaped dictionaries."""
    wid = str(raw.get("world_id") or stable_id("WLD", seed, "legacy"))
    genre = str(raw.get("genre") or "fantasy")
    rs_raw = raw.get("ruleset")
    ruleset = RuleSet.model_validate(rs_raw) if isinstance(rs_raw, dict) else get_preset_ruleset("dnd_5e_lite")
    start_name = str(raw.get("starting_location") or "Starting Area")
    start_id = stable_id("LOC", seed, "start")
    return WorldBlueprint(
        world_id=wid,
        seed=seed,
        name=str(raw.get("name") or wid),
        concept=str(raw.get("concept") or raw.get("tagline") or "Legacy world"),
        tagline=str(raw.get("tagline") or ""),
        laws=WorldLaws(genre=genre, use_srd_catalog=bool(raw.get("use_srd_catalog", False))),
        ruleset=ruleset,
        starting_location_id=start_id,
        locations=[
            BlueprintLocation(
                location_id=start_id,
                tier="local",
                name=start_name,
                kind="settlement",
                description="Adapted from legacy world record.",
            )
        ],
        metadata={"adapted_from_legacy": True},
    )
