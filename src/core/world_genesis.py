"""Staged, bounded, deterministic World Genesis orchestrator (P4: DND-024 – DND-028).

Stages execute in strict order, passing validated prior facts forward:
1. ``laws``      — genre, tech/magic laws, ruleset, SRD catalog opt-in
2. ``geography`` — hierarchical locations, routes, travel costs, resources
3. ``ecology``   — genre-matched item templates, creature templates, habitat links
4. ``economy``   — population groups, scarcity-priced merchants, competing factions
5. ``actors``    — persistent NPC instances, typed goals, local knowledge, possessions

Runs deterministically with 0 network/LLM calls in seeded mode.
"""

from __future__ import annotations

import random
from typing import Any, Literal

from pydantic import BaseModel, Field

from .ruleset import get_preset_ruleset
from .world_blueprint import (
    ActorGoal,
    BUDGET_PROFILES,
    BlueprintActor,
    BlueprintClock,
    BlueprintFaction,
    BlueprintLocation,
    BlueprintMerchant,
    BlueprintOperation,
    BlueprintQuest,
    BlueprintRoute,
    CreatureTemplate,
    GenerationBudget,
    ItemInstance,
    ItemTemplate,
    PopulationGroup,
    ResourceNode,
    WorldBlueprint,
    WorldLaws,
    stable_id,
)

GENESIS_STAGES = ("laws", "geography", "ecology", "economy", "actors")


class GenesisRunState(BaseModel):
    seed: int
    concept: str
    style: str = ""
    budget: GenerationBudget = Field(default_factory=lambda: BUDGET_PROFILES["standard"])
    fantasy_only: bool = False
    completed_stages: list[str] = Field(default_factory=list)
    stage_outputs: dict[str, dict[str, Any]] = Field(default_factory=dict)
    failed_stage: str | None = None
    error: str | None = None
    live_calls_used: int = 0


def _detect_genre(concept: str, style: str) -> tuple[str, Literal["ancient", "medieval", "industrial", "modern", "scifi"], Literal["none", "low", "moderate", "high"], bool]:
    text = f"{concept} {style}".lower()
    if any(k in text for k in ("space", "station", "orbital", "sci-fi", "scifi", "cyber", "starship", "mars", "colony")):
        return "scifi", "scifi", "none", False
    if any(k in text for k in ("noir", "detective", "mystery", "murder", "heist", "1920", "victorian", "city")):
        return "mystery", "industrial", "none", False
    if any(k in text for k in ("post-apoc", "wasteland", "survival", "bunker")):
        return "survival", "industrial", "none", False
    return "fantasy", "medieval", "low", True


def _stage_laws(run: GenesisRunState) -> dict[str, Any]:
    genre, tech, magic, use_srd = ("fantasy", "medieval", "low", True) if run.fantasy_only else _detect_genre(run.concept, run.style)
    rng = random.Random(f"{run.seed}:laws")
    titles = {
        "scifi": ["Kepler Ring", "Aetheris Station", "Cinder Array", "Drift Outpost"],
        "mystery": ["Foghaven", "Ashwick Port", "Glassford", "Marrowgate"],
        "survival": ["Dustline Hold", "Rust Basin", "Iron well", "Redway"],
        "fantasy": ["Highford", "Briarwatch", "Saltmire", "Dunhollow"],
    }
    world_name = rng.choice(titles.get(genre, titles["fantasy"]))
    laws = WorldLaws(
        genre=genre,
        tone=run.style or f"grounded {genre}",
        magic_level=magic,
        tech_level=tech,
        use_srd_catalog=use_srd,
        custom_laws=[
            f"Genre law: {genre} setting with {tech} technology and {magic} magic.",
            "Consequences persist across travel and time.",
        ],
    )
    rs_preset = "narrative_pbta" if genre in ("mystery", "scifi") else "dnd_5e_lite"
    ruleset = get_preset_ruleset(rs_preset).model_copy(update={"genre": genre})
    return {
        "world_id": stable_id("WLD", run.seed, genre).lower(),
        "name": world_name,
        "tagline": f"A {genre} sandbox born from: {run.concept[:90]}",
        "laws": laws.model_dump(),
        "ruleset": ruleset.model_dump(),
    }


def _stage_geography(run: GenesisRunState) -> dict[str, Any]:
    laws = WorldLaws.model_validate(run.stage_outputs["laws"]["laws"])
    world_name = run.stage_outputs["laws"]["name"]
    seed = run.seed
    rng = random.Random(f"{seed}:geo")

    if laws.genre == "scifi":
        res_defs = [
            ("Water Ice", "life_support", rng.choice(["scarce", "normal"])),
            ("Alloy Scrap", "material", "normal"),
            ("Reactor Cells", "energy", "scarce"),
        ]
        loc_defs = [
            ("world", None, world_name, "orbital_station", "Pressurized ring orbiting a rust-red dwarf.", "vacuum-sealed"),
            ("region", "world", "Docking Ring", "sector", "Cargo bays humming with tugs and customs beacons.", "recycled cool"),
            ("settlement", "region", "Hub Concourse", "hub", "Neon-lit commons linking transit, shops, and vents.", "dry sterile"),
            ("local", "settlement", "Airlock Seven", "module", "Heavy bulkhead doors scarred by micrometeorites.", "chilly"),
            ("local", "settlement", "Hydroponics Deck", "module", "Warm mist curling over stacked algae trays.", "humid"),
        ]
    elif laws.genre == "mystery":
        res_defs = [
            ("Coal Gas", "energy", "normal"),
            ("Press Ink", "material", "abundant"),
            ("Cipher Ledgers", "intel", "scarce"),
        ]
        loc_defs = [
            ("world", None, world_name, "city", "Rain-slicked avenues laced with gaslamps and tramlines.", "foggy"),
            ("region", "world", "Old Quarter", "district", "Narrow brick lanes crowded with bookshops and tea rooms.", "damp"),
            ("settlement", "region", "Station Square", "plaza", "Clocktower square where couriers trade rumors.", "overcast"),
            ("local", "settlement", "Harbor Archive", "building", "Vaulted reading rooms stacked with shipping manifests.", "musty"),
            ("local", "settlement", "Switchyard Alley", "alley", "Dim loading lane beside rusted rail sidings.", "rainy"),
        ]
    else:
        res_defs = [
            ("Timber", "material", "normal"),
            ("Iron Ore", "material", rng.choice(["scarce", "normal"])),
            ("Fresh Spring", "life_support", "abundant"),
        ]
        loc_defs = [
            ("world", None, world_name, "realm", "Rolling valleys framed by misted ridges and old watchtowers.", "temperate"),
            ("region", "world", "Border March", "region", "Terraced farms and timber roads watching the pass.", "breezy"),
            ("settlement", "region", "Crossing Square", "settlement", "Stone market ringed by blacksmith smoke and signposts.", "mild"),
            ("local", "settlement", "North Watch", "outpost", "Weathered gatehouse overlooking the winding ridge road.", "windy"),
            ("local", "settlement", "Mill Pond", "hamlet", "Turning waterwheel beside mossy timber storehouses.", "cool"),
        ]

    resources = [
        ResourceNode(
            resource_id=stable_id("RES", seed, rname),
            name=rname,
            kind=rkind,
            abundance=rabund,
            description=f"{rabund.title()} {rname.lower()} available in {world_name}.",
        )
        for rname, rkind, rabund in res_defs
    ]

    tier_ids: dict[str, str] = {}
    locations: list[BlueprintLocation] = []
    for idx, (tier, parent_tier, lname, lkind, ldesc, climate) in enumerate(loc_defs):
        lid = stable_id("LOC", seed, f"{tier}:{idx}")
        pid = tier_ids.get(parent_tier) if parent_tier else None
        if tier not in tier_ids:
            tier_ids[tier] = lid
        locations.append(
            BlueprintLocation(
                location_id=lid,
                parent_id=pid,
                tier=tier,  # type: ignore[arg-type]
                name=lname,
                kind=lkind,
                description=ldesc,
                climate=climate,
                resources=[resources[idx % len(resources)].resource_id],
                is_materialized=(idx < 4),  # Keep deepest detail unmaterialized for P5 DND-032!
                private_secret=f"Hidden detail inside {lname}.",
            )
        )

    hub = locations[2]
    local_a = locations[3]
    local_b = locations[4]
    routes = [
        BlueprintRoute(
            route_id=stable_id("RTE", seed, hub.location_id, local_a.location_id),
            from_id=hub.location_id,
            to_id=local_a.location_id,
            travel_minutes=20,
            hazard="low",
        ),
        BlueprintRoute(
            route_id=stable_id("RTE", seed, hub.location_id, local_b.location_id),
            from_id=hub.location_id,
            to_id=local_b.location_id,
            travel_minutes=35,
            hazard="medium",
        ),
    ]

    return {
        "starting_location_id": hub.location_id,
        "resources": [r.model_dump() for r in resources],
        "locations": [l.model_dump() for l in locations],
        "routes": [r.model_dump() for r in routes],
    }


def _stage_ecology(run: GenesisRunState) -> dict[str, Any]:
    laws = WorldLaws.model_validate(run.stage_outputs["laws"]["laws"])
    resources = [ResourceNode.model_validate(r) for r in run.stage_outputs["geography"]["resources"]]
    locations = [BlueprintLocation.model_validate(l) for l in run.stage_outputs["geography"]["locations"]]
    seed = run.seed
    r0 = resources[0].resource_id
    r1 = resources[1].resource_id if len(resources) > 1 else r0
    hab = locations[-1].location_id

    if laws.genre == "scifi":
        items = [
            ItemTemplate(template_id=stable_id("ITM", seed, "cutter"), name="Arc Cutter", item_category="weapon", weight=2.0, slot="main_hand", stat_modifiers={"attack": 2}, damage_dice="1d8", base_price=45, source_resources=[r1], descriptive_traits=["industrial"]),
            ItemTemplate(template_id=stable_id("ITM", seed, "seal"), name="EVA Patch Kit", item_category="utility", weight=1.0, slot="off_hand", stat_modifiers={"power": 1}, damage_dice="1d4", base_price=25, source_resources=[r0], descriptive_traits=["pressurized"]),
        ]
        creatures = [
            CreatureTemplate(template_id=stable_id("CRE", seed, "drone"), name="Rogue Loader Drone", habitat_location_ids=[hab], threat_level="medium", hp=14, ac=13, damage_dice="1d6", xp_reward=60, descriptive_traits=["autonomous"]),
        ]
    elif laws.genre == "mystery":
        items = [
            ItemTemplate(template_id=stable_id("ITM", seed, "cane"), name="Weighted Cane", item_category="weapon", weight=1.5, slot="main_hand", stat_modifiers={"attack": 1}, damage_dice="1d6", base_price=30, source_resources=[r1], descriptive_traits=["concealed"]),
            ItemTemplate(template_id=stable_id("ITM", seed, "lens"), name="Pocket Lens", item_category="utility", weight=0.5, slot="accessory_1", stat_modifiers={"intelligence": 1}, damage_dice="1d4", base_price=20, source_resources=[r0], descriptive_traits=["brass"]),
        ]
        creatures = [
            CreatureTemplate(template_id=stable_id("CRE", seed, "enforcer"), name="Alley Enforcer", habitat_location_ids=[hab], threat_level="medium", hp=12, ac=12, damage_dice="1d6", xp_reward=50, descriptive_traits=["streetwise"]),
        ]
    else:
        items = [
            ItemTemplate(template_id=stable_id("ITM", seed, "spear"), name="Ashwood Spear", item_category="weapon", weight=3.0, slot="main_hand", stat_modifiers={"attack": 2}, damage_dice="1d8", base_price=35, source_resources=[r0, r1], descriptive_traits=["balanced"]),
            ItemTemplate(template_id=stable_id("ITM", seed, "cloak"), name="Watch Cloak", item_category="armor", weight=2.0, slot="chest", stat_modifiers={"ac": 1}, damage_dice="1d4", base_price=28, source_resources=[r0], descriptive_traits=["weathered"]),
        ]
        creatures = [
            CreatureTemplate(template_id=stable_id("CRE", seed, "hound"), name="Ridge Stalker", habitat_location_ids=[hab], threat_level="medium", hp=13, ac=12, damage_dice="1d6", xp_reward=55, descriptive_traits=["territorial"]),
        ]

    # Create two distinct item instances from the first template to prove template/instance separation
    instances = [
        ItemInstance(instance_id=stable_id("INS", seed, "inst_a"), template_id=items[0].template_id, condition="intact", provenance="genesis"),
        ItemInstance(instance_id=stable_id("INS", seed, "inst_b"), template_id=items[0].template_id, condition="worn", provenance="genesis"),
    ]
    return {
        "item_templates": [i.model_dump() for i in items],
        "item_instances": [i.model_dump() for i in instances],
        "creature_templates": [c.model_dump() for c in creatures],
    }


def _stage_economy(run: GenesisRunState) -> dict[str, Any]:
    geo = run.stage_outputs["geography"]
    eco = run.stage_outputs["ecology"]
    locations = [BlueprintLocation.model_validate(l) for l in geo["locations"]]
    resources = [ResourceNode.model_validate(r) for r in geo["resources"]]
    items = [ItemTemplate.model_validate(i) for i in eco["item_templates"]]
    seed = run.seed
    hub = next(l for l in locations if l.location_id == geo["starting_location_id"])
    local_a = locations[3]
    local_b = locations[4]

    scarce_count = sum(1 for r in resources if r.abundance == "scarce")
    price_mult = 1.25 if scarce_count > 0 else 1.0

    populations = [
        PopulationGroup(group_id=stable_id("POP", seed, hub.location_id), location_id=hub.location_id, name=f"{hub.name} Residents", size=120, culture="pragmatic", occupations=["traders", "technicians"]),
    ]
    merchants = [
        BlueprintMerchant(
            merchant_id=stable_id("MER", seed, hub.location_id),
            location_id=hub.location_id,
            name="Quartermaster Orin",
            gold=180,
            item_template_ids=[i.template_id for i in items],
            price_multiplier=price_mult,
        )
    ]
    factions = [
        BlueprintFaction(
            faction_id=stable_id("FAC", seed, "stewards"),
            name="Civic Stewards",
            goal=f"Maintain order and supplies in {hub.name}",
            resources=3,
            operations=[BlueprintOperation(op_id=stable_id("OP", seed, "stewards"), label="Secure Supply Line", goal="Keep routes open", target_location_id=local_a.location_id, resource_id=resources[0].resource_id, resource_cost=1, required_progress=2)],
            private_secret="Reserves are thinner than publicly admitted.",
        ),
        BlueprintFaction(
            faction_id=stable_id("FAC", seed, "brokers"),
            name="Outer Brokers",
            goal=f"Leverage scarcity at {local_b.name}",
            resources=3,
            operations=[BlueprintOperation(op_id=stable_id("OP", seed, "brokers"), label="Corner Reserve", goal="Drive up trade prices", target_location_id=local_b.location_id, resource_id=resources[1].resource_id, resource_cost=1, required_progress=2)],
            private_secret="Secretly hoarding scarce stock.",
        ),
    ]
    quests = [
        BlueprintQuest(quest_id=stable_id("QST", seed, "supply"), title="Stabilize the Supply Line", kind="story", summary=f"Help secure transit between {hub.name} and {local_a.name}.", deadline_time=120, related_ids=[factions[0].faction_id], is_player_visible=True),
    ]
    clocks = [
        BlueprintClock(clock_id=stable_id("CLK", seed, "shortage"), label="Supply Crunch", segments=2, kind="threat", consequence="Prices spike and routes tighten.", hidden=False),
    ]
    return {
        "populations": [p.model_dump() for p in populations],
        "merchants": [m.model_dump() for m in merchants],
        "factions": [f.model_dump() for f in factions],
        "quests": [q.model_dump() for q in quests],
        "clocks": [c.model_dump() for c in clocks],
    }


def _stage_actors(run: GenesisRunState) -> dict[str, Any]:
    geo = run.stage_outputs["geography"]
    eco = run.stage_outputs["ecology"]
    econ = run.stage_outputs["economy"]
    hub_id = geo["starting_location_id"]
    locations = [BlueprintLocation.model_validate(l) for l in geo["locations"]]
    factions = [BlueprintFaction.model_validate(f) for f in econ["factions"]]
    instances = [ItemInstance.model_validate(i) for i in eco["item_instances"]]
    seed = run.seed

    actors = [
        BlueprintActor(
            actor_id=stable_id("ACT", seed, "warden"),
            name="Warden Tessa",
            role="Steward",
            location_id=hub_id,
            faction_id=factions[0].faction_id,
            goals=[ActorGoal(goal_id=stable_id("GOL", seed, "tessa"), kind="protect", target_id=hub_id, description="Protect the central hub")],
            initial_knowledge=[f"Knows the route to {locations[3].name} is stressed"],
            item_instance_ids=[instances[0].instance_id],
            resources=1,
            private_motive="Fears losing civic control.",
        ),
        BlueprintActor(
            actor_id=stable_id("ACT", seed, "broker"),
            name="Broker Vance",
            role="Steward",  # Intentionally same title as Tessa to prove distinct goal-driven behavior!
            location_id=locations[4].location_id,
            faction_id=factions[1].faction_id,
            goals=[ActorGoal(goal_id=stable_id("GOL", seed, "vance"), kind="scheme", target_id=locations[4].location_id, description="Smuggle reserves for profit")],
            initial_knowledge=[f"Tracks shipments leaving {locations[4].name}"],
            item_instance_ids=[instances[1].instance_id],
            resources=2,
            private_motive="Plans to buy out the stewards.",
        ),
    ]
    return {"actors": [a.model_dump() for a in actors]}


_STAGE_HANDLERS = {
    "laws": _stage_laws,
    "geography": _stage_geography,
    "ecology": _stage_ecology,
    "economy": _stage_economy,
    "actors": _stage_actors,
}


def run_staged_genesis(
    *,
    concept: str,
    style: str = "",
    seed: int = 2026,
    profile: Literal["compact", "standard", "expansive"] = "standard",
    resume_state: GenesisRunState | None = None,
    fail_on_stage: str | None = None,
    constraints: Any | None = None,
    catalog_db: Any | None = None,
    catalog_version: int | None = None,
) -> tuple[WorldBlueprint, GenesisRunState]:
    """Execute staged deterministic genesis with budget bounds, optional constraints/catalog, and stage resume."""
    from .fantasy_constraints import WorldConstraints, validate_world_constraints

    validated_constraints: WorldConstraints | None = None
    if constraints is not None:
        validated_constraints = (
            constraints
            if isinstance(constraints, WorldConstraints)
            else WorldConstraints.model_validate(constraints)
        )
        check = validate_world_constraints(validated_constraints, requested_text=f"{concept} {style}")
        if not check["valid"]:
            raise ValueError(f"World constraints validation failed: {'; '.join(check['errors'])}")

    budget = BUDGET_PROFILES.get(profile, BUDGET_PROFILES["standard"])
    state = resume_state.model_copy(deep=True) if resume_state is not None else GenesisRunState(seed=seed, concept=concept, style=style, budget=budget, fantasy_only=validated_constraints is not None)
    state.failed_stage = None
    state.error = None

    for stage_name in GENESIS_STAGES:
        if stage_name in state.completed_stages and stage_name in state.stage_outputs:
            continue
        if fail_on_stage == stage_name:
            state.failed_stage = stage_name
            state.error = f"Simulated failure in stage '{stage_name}'."
            raise RuntimeError(state.error)
        handler = _STAGE_HANDLERS[stage_name]
        state.stage_outputs[stage_name] = handler(state)
        state.completed_stages.append(stage_name)

    laws_out = state.stage_outputs["laws"]
    geo_out = state.stage_outputs["geography"]
    eco_out = state.stage_outputs["ecology"]
    econ_out = state.stage_outputs["economy"]
    act_out = state.stage_outputs["actors"]

    pinned_catalog_refs: list[dict[str, Any]] = []
    if validated_constraints is not None:
        laws_out = dict(laws_out)
        laws_dict = dict(laws_out["laws"])
        laws_dict["genre"] = validated_constraints.genre_label
        laws_dict["tone"] = validated_constraints.tone
        laws_dict["magic_level"] = validated_constraints.magic_level
        laws_dict["tech_level"] = (
            "medieval" if validated_constraints.tech_level == "early_renaissance" else validated_constraints.tech_level
        )
        laws_dict["custom_laws"] = list(validated_constraints.custom_notes) or laws_dict.get("custom_laws", [])
        laws_out["laws"] = laws_dict

    # Optional catalog-backed selection (DND-067): deterministic, respects excluded categories
    if catalog_db is not None and validated_constraints is not None:
        excluded = [c.lower() for c in validated_constraints.excluded_categories]
        genre_key = "fantasy"
        rng_cat = random.Random(f"{state.seed}:catalog")
        items_out = list(eco_out["item_templates"])
        creatures_out = list(eco_out["creature_templates"])
        res_ids = [r["resource_id"] for r in geo_out["resources"]]
        hab_id = geo_out["locations"][-1]["location_id"]

        if "weapons" not in excluded:
            weps = catalog_db.search(
                category="weapons",
                genre=genre_key,
                exclude_categories=excluded,
                limit=40,
            )
            if weps:
                pick = weps[rng_cat.randrange(len(weps))]
                pinned_catalog_refs.append({"catalog_id": pick["catalog_id"], "category": "weapons", "version": pick.get("template_version", 1), "properties": dict(pick.get("properties") or {})})
                # Replace the generic weapon while retaining the original stable template ID
                # and dependent instance/merchant references.
                props = pick.get("properties") or {}
                import re
                raw_damage = str(props.get("damage_dice") or props.get("damage") or "1d6")
                damage = raw_damage if re.fullmatch(r"\d+d\d+(?:[+-]\d+)?", raw_damage) else "1d6"
                def safe_number(value, default, maximum):
                    try:
                        number = float(value)
                        return number if 0 <= number <= maximum else default
                    except (ValueError, TypeError):
                        return default
                template = next((i for i in items_out if i["item_category"] == "weapon"), None)
                item = ItemTemplate(
                    template_id=template["template_id"] if template else stable_id("ITM", state.seed, pick["catalog_id"]),
                    name=pick["label"], item_category="weapon", weight=safe_number(props.get("weight"), 2.5, 100),
                    slot="main_hand", stat_modifiers={"attack": 1}, damage_dice=damage,
                    base_price=int(safe_number(props.get("base_price", props.get("price_gp")), 30, 10000)),
                    source_resources=[res_ids[0]] if res_ids else [], descriptive_traits=[f"catalog:{pick['catalog_id']}"])
                if template:
                    items_out[items_out.index(template)] = item.model_dump()
                else:
                    items_out.append(item.model_dump())
        if "monsters" not in excluded:
            mons = catalog_db.search(
                category="monsters",
                genre=genre_key,
                exclude_categories=excluded,
                limit=40,
            )
            if mons:
                pick = mons[rng_cat.randrange(len(mons))]
                pinned_catalog_refs.append({"catalog_id": pick["catalog_id"], "category": "monsters", "version": pick.get("template_version", 1), "properties": dict(pick.get("properties") or {})})
                props = pick.get("properties") or {}
                def bounded_int(value, default, cap):
                    try:
                        return max(1, min(cap, int(float(value))))
                    except (ValueError, TypeError, OverflowError):
                        return default
                original = creatures_out[0] if creatures_out else None
                new_creature = CreatureTemplate(
                    template_id=original["template_id"] if original else stable_id("CRE", state.seed, pick["catalog_id"]),
                    name=pick["label"], habitat_location_ids=[hab_id], threat_level="medium",
                    hp=bounded_int(props.get("hp"),14,100), ac=bounded_int(props.get("ac"),12,25),
                    damage_dice="1d6", xp_reward=55, descriptive_traits=[f"catalog:{pick['catalog_id']}"])
                if original:
                    creatures_out[0] = new_creature.model_dump()
                else:
                    creatures_out.append(new_creature.model_dump())
        eco_out = dict(eco_out)
        eco_out["item_templates"] = items_out
        eco_out["creature_templates"] = creatures_out

    if validated_constraints is not None:
        # Apply exclusions to ALL templates, not just catalog additions; prune dependent references.
        excluded = {c.lower() for c in validated_constraints.excluded_categories}
        allowed = set(validated_constraints.allowed_equipment_categories)
        eco_out = dict(eco_out)
        items = [t for t in eco_out["item_templates"]
                 if t["item_category"] in allowed and t["item_category"] not in excluded
                 and t["item_category"] + "s" not in excluded and "items" not in excluded]
        item_ids = {t["template_id"] for t in items}
        eco_out["item_templates"] = items
        eco_out["item_instances"] = [i for i in eco_out["item_instances"] if i["template_id"] in item_ids]
        instance_ids = {i["instance_id"] for i in eco_out["item_instances"]}
        act_out = dict(act_out)
        act_out["actors"] = [{**a, "item_instance_ids": [i for i in a["item_instance_ids"] if i in instance_ids]} for a in act_out["actors"]]
        if excluded & {"monsters", "monster", "creatures", "creature"}:
            eco_out["creature_templates"] = []
        econ_out = dict(econ_out)
        econ_out["merchants"] = [{**m, "item_template_ids": [i for i in m["item_template_ids"] if i in item_ids]}
                                  for m in econ_out["merchants"]]
        used_catalog_ids = {t.split(":", 1)[1] for obj in [*eco_out["item_templates"],*eco_out["creature_templates"]] for t in obj.get("descriptive_traits",[]) if t.startswith("catalog:")}
        pinned_catalog_refs = [r for r in pinned_catalog_refs if r["catalog_id"] in used_catalog_ids]

    metadata: dict[str, Any] = {
        "profile": state.budget.profile,
        "live_calls_used": state.live_calls_used,
    }
    if validated_constraints is not None:
        metadata["constraints"] = validated_constraints.model_dump()
    if catalog_version is not None:
        metadata["catalog_version"] = int(catalog_version)
    elif catalog_db is not None and hasattr(catalog_db, "schema_version"):
        metadata["catalog_version"] = int(catalog_db.schema_version())
    if pinned_catalog_refs:
        metadata["pinned_catalog_refs"] = pinned_catalog_refs

    blueprint = WorldBlueprint(
        world_id=laws_out["world_id"],
        seed=state.seed,
        name=laws_out["name"],
        concept=state.concept,
        tagline=laws_out["tagline"],
        laws=WorldLaws.model_validate(laws_out["laws"]),
        ruleset=laws_out["ruleset"],
        starting_location_id=geo_out["starting_location_id"],
        resources=[ResourceNode.model_validate(r) for r in geo_out["resources"]],
        locations=[BlueprintLocation.model_validate(l) for l in geo_out["locations"]],
        routes=[BlueprintRoute.model_validate(r) for r in geo_out["routes"]],
        item_templates=[ItemTemplate.model_validate(i) for i in eco_out["item_templates"]],
        item_instances=[ItemInstance.model_validate(i) for i in eco_out["item_instances"]],
        creature_templates=[CreatureTemplate.model_validate(c) for c in eco_out["creature_templates"]],
        populations=[PopulationGroup.model_validate(p) for p in econ_out["populations"]],
        merchants=[BlueprintMerchant.model_validate(m) for m in econ_out["merchants"]],
        factions=[BlueprintFaction.model_validate(f) for f in econ_out["factions"]],
        actors=[BlueprintActor.model_validate(a) for a in act_out["actors"]],
        quests=[BlueprintQuest.model_validate(q) for q in econ_out["quests"]],
        clocks=[BlueprintClock.model_validate(c) for c in econ_out["clocks"]],
        metadata=metadata,
    )
    errors = blueprint.validate_integrity()
    if errors:
        raise ValueError(f"Generated blueprint failed integrity check: {'; '.join(errors)}")
    return blueprint, state
