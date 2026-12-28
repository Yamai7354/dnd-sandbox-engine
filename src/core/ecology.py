"""Ecological identity, bounded populations, non-hostile creature behavior, and crafting (DND-073–DND-076).

Reuses the deterministic NOESIS simulation model without per-entity live LLM calls:
- Populations/templates are separated from individual actors.
- Spawning respects habitat carrying capacity and available food/resources.
- Creatures choose ``forage``, ``defend``, ``flee``, ``investigate``, or ``attack``
  based on needs, temperament, health, and local facts (never mandatory attack).
- Simple crafting validates known recipe, tools, and finite materials with provenance.
"""

from __future__ import annotations

from typing import Any, Literal
import hashlib

from pydantic import BaseModel, Field




class SpeciesEcology(BaseModel):
    species_id: str
    name: str
    habitat_location_ids: list[str] = Field(default_factory=list)
    diet: str = "omnivore"
    resource_sources: list[str] = Field(default_factory=list)
    predators: list[str] = Field(default_factory=list)
    prey: list[str] = Field(default_factory=list)
    temperament: Literal["timid", "territorial", "cautious", "opportunistic", "aggressive"] = "territorial"
    cognition_kind: Literal["animal", "intelligent_creature", "humanoid"] = "animal"
    min_population: int = Field(default=0, ge=0)
    max_population: int = Field(default=4, ge=1)
    harvestable_materials: list[str] = Field(default_factory=list)
    max_hp: int = Field(default=12, ge=1)


class PopulationState(BaseModel):
    species_id: str
    location_id: str
    current_count: int = Field(default=1, ge=0)
    food_level: int = Field(default=3, ge=0, le=10)
    active_actor_ids: list[str] = Field(default_factory=list)


class CraftingRecipe(BaseModel):
    recipe_id: str
    name: str
    required_materials: dict[str, int] = Field(default_factory=dict)  # material_id -> qty
    required_tool: str = ""
    output_item_name: str
    output_category: Literal["weapon", "armor", "utility", "consumable"] = "utility"
    output_value_gold: int = Field(default=15, ge=0)


def attempt_population_spawn(
    ecology: SpeciesEcology,
    pop: PopulationState,
    actor_id: str | None = None,
) -> tuple[bool, str]:
    """Allow spawning only when habitat matches, capacity remains, and food is sufficient."""
    if pop.location_id not in ecology.habitat_location_ids:
        return False, "invalid_habitat"
    if actor_id and actor_id in pop.active_actor_ids:
        return False, "already_spawned"
    if pop.current_count >= ecology.max_population:
        return False, "at_carrying_capacity"
    if pop.food_level <= 0:
        return False, "resource_scarcity"
    pop.current_count += 1
    if actor_id:
        pop.active_actor_ids.append(actor_id)
    return True, "spawned"


def apply_scarcity_tick(ecology: SpeciesEcology, pop: PopulationState, *, food_delta: int, preserve_links: bool = False) -> dict[str, Any]:
    """Update food level and shrink population cleanly if scarcity persists."""
    pop.food_level = max(0, min(10, pop.food_level + food_delta))
    outcome = "stable"
    if pop.food_level == 0 and pop.current_count > ecology.min_population:
        pop.current_count -= 1
        # Anonymous members are lost first; linked individuals are reconciled by the living-world tick.
        if not preserve_links:
            pop.active_actor_ids = pop.active_actor_ids[:pop.current_count]
        outcome = "declined_scarcity"
    elif pop.food_level >= 5 and pop.current_count < ecology.max_population:
        outcome = "capacity_available"
    return {"outcome": outcome, "current_count": pop.current_count, "food_level": pop.food_level}


def resolve_creature_behavior(
    ecology: SpeciesEcology,
    *,
    hp_ratio: float,
    hunger: float,
    intruder_present: bool,
    intruder_hostile: bool,
    distracted_by_food: bool = False,
) -> str:
    """DND-074: deterministic policy avoiding mandatory attack for non-hostile creatures."""
    if hp_ratio <= 0.35:
        return "flee"
    if distracted_by_food and hunger >= 0.4:
        return "forage"
    if not intruder_present:
        return "forage" if hunger >= 0.5 else "investigate"
    if ecology.temperament == "timid":
        return "flee"
    if intruder_hostile:
        return "defend" if ecology.temperament in ("territorial", "cautious") else "attack"
    if ecology.temperament == "aggressive":
        return "attack"
    if ecology.temperament == "territorial":
        return "defend"
    return "investigate"


def craft_item_checked(
    recipe: CraftingRecipe,
    *,
    known_recipes: set[str],
    inventory_materials: dict[str, int],
    owned_tools: set[str],
) -> dict[str, Any]:
    """DND-076: validate recipe knowledge, tools, and finite materials before crafting."""
    if recipe.recipe_id not in known_recipes:
        return {"ok": False, "reason": "recipe_not_known"}
    if recipe.required_tool and recipe.required_tool not in owned_tools:
        return {"ok": False, "reason": f"missing_tool:{recipe.required_tool}"}
    for mat_id, qty in recipe.required_materials.items():
        if int(inventory_materials.get(mat_id, 0)) < qty:
            return {"ok": False, "reason": f"insufficient_material:{mat_id}"}
    # Deduct materials deterministically
    updated = dict(inventory_materials)
    for mat_id, qty in recipe.required_materials.items():
        updated[mat_id] = updated.get(mat_id, 0) - qty
        if updated[mat_id] <= 0:
            updated.pop(mat_id, None)
    return {
        "ok": True,
        "reason": "crafted",
        "output_item": {
            "name": recipe.output_item_name,
            "category": recipe.output_category,
            "value_gold": recipe.output_value_gold,
            "provenance": f"crafted:{recipe.recipe_id}",
        },
        "remaining_materials": updated,
    }


def load_ecology_state(db, campaign_id: str, world_id: str) -> dict[str, Any]:
    from .living_world import load_living_world
    return load_living_world(db,campaign_id,world_id).ecology


def save_ecology_state(db, campaign_id: str, world_id: str, state: dict[str, Any], *, commit: bool = True) -> None:
    from .living_world import load_living_world, save_living_world
    living = load_living_world(db,campaign_id,world_id)
    living.ecology = state
    save_living_world(db,campaign_id,world_id,living,commit=commit)


def seed_world_ecology(blueprint):
    """Seed aggregate populations only; individuals are created on encounter."""
    locations = {loc.location_id: loc for loc in blueprint.locations}
    species, populations = {}, {}
    for creature in blueprint.creature_templates:
        resources = sorted({r for h in creature.habitat_location_ids if h in locations for r in locations[h].resources})
        spec = SpeciesEcology(species_id=creature.template_id, name=creature.name,
                              habitat_location_ids=creature.habitat_location_ids, resource_sources=resources,
                              cognition_kind=creature.cognition_kind, temperament=creature.temperament,
                              diet=creature.diet, max_population=creature.carrying_capacity, max_hp=creature.hp)
        species[spec.species_id] = spec.model_dump()
        for habitat in spec.habitat_location_ids:
            pop = PopulationState(species_id=spec.species_id, location_id=habitat)
            populations[f"{spec.species_id}:{habitat}"] = {"population": pop.model_dump(), "behavior": "investigate", "next_individual": 0}
    return {"species": species, "populations": populations, "location_names": {k:v.name for k,v in locations.items()}, "last_interval": 0}


def hydrate_ecology_metadata(state, blueprint: dict) -> None:
    """Refresh missing legacy metadata without resetting food, counts, or identities."""
    ecology = state.ecology
    if not ecology:
        return
    ecology.setdefault("location_names", {}).update({l["location_id"]:l["name"] for l in blueprint.get("locations", [])})
    for creature in blueprint.get("creature_templates", []):
        raw = ecology.get("species", {}).get(creature["template_id"])
        if raw is not None:
            raw.setdefault("max_hp", creature.get("hp",12))
            raw.setdefault("cognition_kind", creature.get("cognition_kind","animal"))
            raw.setdefault("temperament", creature.get("temperament","territorial"))


def population_key(species_id: str, habitat_id: str) -> str:
    return f"{species_id}:{habitat_id}"


def linked_members(living, pop: PopulationState):
    return sorted((a for a in living.npc_actors if a.species_id == pop.species_id and a.habitat_id == pop.location_id
                   and a.creature_state in ("resident","retreated")), key=lambda a:a.npc_id)


def reconcile_population(living, record: dict, *, reason: str = "scarcity") -> int:
    """Discard phantom legacy IDs; lose anonymous members before real individuals."""
    pop = PopulationState.model_validate(record["population"])
    members = linked_members(living, pop)
    lost = 0
    # Retreated members are retired first under scarcity, then stable ID order.
    for actor in sorted(members, key=lambda a:(a.creature_state != "retreated", a.npc_id))[:max(0,len(members)-pop.current_count)]:
        actor.creature_state = "scarcity_lost"
        actor.status = "incapacitated"
        actor.creature_hp = 0
        actor.next_action = "hold"
        from .living_world import WorldEvent
        living.resolved_events.append(WorldEvent(kind="npc_action",title=f"{actor.name} was lost to scarcity",
            location=actor.location,affected_entities=[actor.npc_id],source="ecology",status="resolved",
            due_time=living.world_time,resolved_at=living.world_time,discoverable=False))
        lost += 1
    pop.active_actor_ids = [a.npc_id for a in linked_members(living,pop)]
    record["population"] = pop.model_dump()
    return lost


def materialize_member(living, key: str, *, actor_id: str | None = None, name: str | None = None):
    """Reserve one existing member; never increment the population to render an actor."""
    from .living_world import NPCActor
    record = living.ecology.get("populations", {}).get(key)
    if record is None:
        return None
    reconcile_population(living, record)
    pop = PopulationState.model_validate(record["population"])
    if len(pop.active_actor_ids) >= pop.current_count:
        return None
    spec = SpeciesEcology.model_validate(living.ecology["species"][pop.species_id])
    if actor_id is None:
        serial = int(record.get("next_individual",0))
        while True:
            actor_id = "CR-" + hashlib.sha256(f"{key}:{serial}".encode()).hexdigest()[:20]
            serial += 1
            if not any(a.npc_id == actor_id for a in living.npc_actors):
                break
        record["next_individual"] = serial
    elif any(a.npc_id == actor_id for a in living.npc_actors):
        return None
    actor = NPCActor(npc_id=actor_id, name=name or spec.name, role=f"creature:{spec.cognition_kind}",
                     location=living.ecology.get("location_names",{}).get(pop.location_id,pop.location_id),
                     goals=["survive", "find food"], resources=0, species_id=spec.species_id, habitat_id=pop.location_id,
                     creature_hp=spec.max_hp, creature_max_hp=spec.max_hp, creature_state="resident")
    living.npc_actors.append(actor)
    pop.active_actor_ids.append(actor.npc_id)
    record["population"] = pop.model_dump()
    return actor


def materialize_local_creatures(living, blueprint: dict, location: str, *, limit: int = 4, exclude_species: frozenset[str] = frozenset()) -> list:
    """One resident per local species/habitat, at most four resident cards per location."""
    hydrate_ecology_metadata(living, blueprint)
    names = living.ecology.get("location_names",{})
    created = []
    local = sum(bool(a.species_id) and a.status == "active" and a.location == location for a in living.npc_actors)
    for key, record in sorted(living.ecology.get("populations",{}).items()):
        pop = PopulationState.model_validate(record["population"])
        if pop.species_id in exclude_species or names.get(pop.location_id,pop.location_id) != location:
            continue
        reconcile_population(living, record)
        if local >= limit or any(a.creature_state == "resident" for a in linked_members(living,pop)):
            continue
        actor = materialize_member(living,key)
        if actor:
            created.append(actor)
            local += 1
    return created


def resolve_linked_creature(living, actor, outcome: str) -> bool:
    """Death removes exactly one member; retreat retains the member and its identity."""
    if actor.creature_state != "resident":
        return False
    record = living.ecology["populations"][population_key(actor.species_id,actor.habitat_id)]
    pop = PopulationState.model_validate(record["population"])
    if outcome == "defeated":
        actor.creature_hp = 0
        actor.creature_state = "dead"
        actor.status = "incapacitated"
        pop.current_count = max(0,pop.current_count-1)
        pop.active_actor_ids = [x for x in pop.active_actor_ids if x != actor.npc_id]
    elif outcome in ("fled","distracted"):
        actor.creature_state = "retreated"
        actor.status = "departed"
    else:
        raise ValueError("unknown creature outcome")
    record["population"] = pop.model_dump()
    return True


def creature_context(living, actor) -> dict | None:
    raw = living.ecology.get("species",{}).get(actor.species_id)
    record = living.ecology.get("populations",{}).get(population_key(actor.species_id,actor.habitat_id))
    if not raw or not record:
        return None
    pop = PopulationState.model_validate(record["population"])
    return {"species":raw, "hp_ratio":(actor.creature_hp or 0)/max(1,actor.creature_max_hp or 1),
            "hunger":1-pop.food_level/10, "intruder_present":False, "intruder_hostile":False}


def choose_creature_action(context: dict) -> str:
    spec = SpeciesEcology.model_validate(context["species"])
    return resolve_creature_behavior(spec, hp_ratio=context["hp_ratio"], hunger=context["hunger"],
        intruder_present=context.get("intruder_present",False), intruder_hostile=context.get("intruder_hostile",False),
        distracted_by_food=context.get("distracted_by_food",False))


def ecology_snapshot(living, profiles=None) -> dict:
    """Read-only evidence: actual linked actors, anonymous count, interests and health."""
    profiles = profiles or {}
    def mind(actor):
        p = profiles.get(actor.npc_id)
        return None if p is None else {"kind":p.kind,"tier":p.tier,"beliefs":len(p.beliefs.claims),
                                       "needs":dict(p.needs),"experiences":len(p.experience_refs)}
    populations = []
    for key, record in sorted(living.ecology.get("populations",{}).items()):
        p = PopulationState.model_validate(record["population"])
        members = linked_members(living,p)
        raw = living.ecology.get("species",{}).get(p.species_id,{})
        populations.append({"key":key,"species":raw.get("name",p.species_id),"species_id":p.species_id,
            "location":living.ecology.get("location_names",{}).get(p.location_id,p.location_id),"count":p.current_count,
            "anonymous":max(0,p.current_count-len(members)), "linked":len(members),"food":p.food_level,
            "capacity":raw.get("max_population"),"cognition_kind":raw.get("cognition_kind"),
            "phantom_ids":len(set(p.active_actor_ids)-{a.npc_id for a in members}),"behavior":record.get("behavior"),
            "individuals":[{"id":a.npc_id,"name":a.name,"state":a.creature_state,"hp":a.creature_hp,"max_hp":a.creature_max_hp,"action":a.next_action,"mind":mind(a)} for a in members]})
    keys = {p["key"] for p in populations}
    orphan_ids = [a.npc_id for a in living.npc_actors if a.species_id and a.creature_state in ("resident","retreated") and population_key(a.species_id,a.habitat_id) not in keys]
    return {"populations":populations,"orphan_ids":orphan_ids,"total":sum(p["count"] for p in populations),"linked":sum(p["linked"] for p in populations),
            "anonymous":sum(p["anonymous"] for p in populations),"retired":[{"id":a.npc_id,"name":a.name,"state":a.creature_state,"mind":mind(a)}
                for a in living.npc_actors if a.species_id and a.creature_state in ("dead","scarcity_lost")],
            "last_interval":living.ecology.get("last_interval",0)}


def tick_world_ecology(state, previous_time, current_time, *, living=None):
    """Bound aggregate work, with births anonymous and losses reflected in linked actors."""
    interval = current_time // 60
    last = state.get("last_interval", previous_time // 60)
    births = losses = retired = 0
    changes = {}
    if living is not None:
        for record in state.get("populations",{}).values():
            retired += reconcile_population(living,record)
    for step in range(last + 1, min(interval, last + 24) + 1):
        for key, record in sorted(state.get("populations", {}).items()):
            pop = PopulationState.model_validate(record["population"])
            spec = SpeciesEcology.model_validate(state["species"][pop.species_id])
            before_count = pop.current_count
            food_delta = (1 if spec.resource_sources else 0) - pop.current_count
            result = apply_scarcity_tick(spec, pop, food_delta=food_delta, preserve_links=living is not None)
            losses += int(result["outcome"] == "declined_scarcity")
            if result["outcome"] == "capacity_available" and pop.current_count:
                births += int(attempt_population_spawn(spec, pop)[0])
            if pop.current_count != before_count:
                change = changes.setdefault(key,{"gains":0,"losses":0,"species":pop.species_id,"location":pop.location_id})
                change["gains"] += max(0,pop.current_count-before_count)
                change["losses"] += max(0,before_count-pop.current_count)
            record["population"] = pop.model_dump()
            if living is not None:
                retired += reconcile_population(living,record)
            else:
                pop.active_actor_ids = pop.active_actor_ids[:pop.current_count]
                record["population"] = pop.model_dump()
            record["behavior"] = resolve_creature_behavior(spec, hp_ratio=1, hunger=1-pop.food_level/10,
                                                           intruder_present=False, intruder_hostile=False)
    # One situated ecological signal per changed habitat per tick, not one
    # narrative incident per anonymous birth/death or hourly interval.
    if living is not None:
        from .living_world import WorldEvent
        for key,change in sorted(changes.items()):
            location=state.get("location_names",{}).get(change["location"],change["location"])
            loss=change["losses"]>0
            living.resolved_events.append(WorldEvent(
                kind="npc_action", title=f"Wildlife scarcity at {location}" if loss else f"Wildlife activity increased at {location}",
                detail="Signs of reduced wildlife activity are evident." if loss else "Signs of increased wildlife activity are evident.",
                location=location,affected_entities=[change["species"],change["location"]],source="ecology",
                status="resolved",resolved_at=current_time,due_time=current_time,discoverable=True))
    processed = max(0, min(interval - last, 24))
    state["last_interval"] = last + processed
    return {"intervals_processed": processed, "backlog_intervals": max(0, interval - state["last_interval"]),
            "populations": len(state.get("populations", {})), "births":births,"losses":losses,"individuals_retired":retired}
