"""Atomic compiler from validated WorldBlueprint to playable runtime session (DND-029)."""

from __future__ import annotations

from typing import Any

from .campaign_state import DynamicClock
from .gameplay_actions import Merchant, MerchantListing, save_merchants
from .living_world import (
    FactionOperation,
    FactionState,
    NPCActor,
    QuestRecord,
    WorldSimulationState,
    save_living_world,
)
from .player_view import DiscoveryState, record_discovery, route_key, save_discovery
from .session_store import bump_revision, ensure_session_record, scoped_get, scoped_set
from .story_director import DirectorNotes, StoryFaction, StoryLocation, StoryNPC, StoryQuest
from .world_blueprint import WorldBlueprint


def compile_blueprint_to_session(
    db,
    blueprint: WorldBlueprint,
    *,
    campaign_id: str,
    world_id: str | None = None,
    allow_overwrite: bool = False,
    starting_gold: int = 60,
    commit: bool = True,
) -> dict[str, Any]:
    """Validate and atomically compile a ``WorldBlueprint`` into an isolated campaign session.

    Refuses to overwrite an existing populated session unless ``allow_overwrite=True``.
    """
    errors = blueprint.validate_integrity()
    if errors:
        raise ValueError(f"Cannot compile invalid blueprint: {'; '.join(errors)}")

    target_wid = (world_id or blueprint.world_id).strip().lower()
    if not allow_overwrite:
        existing_bp = scoped_get(db, campaign_id, target_wid, "world_blueprint", None)
        existing_dir = scoped_get(db, campaign_id, target_wid, "dm_director_notes", None)
        if existing_bp is not None or existing_dir is not None:
            raise FileExistsError(
                f"Session '{campaign_id}/{target_wid}' already contains a world. Use allow_overwrite=True or a new world_id."
            )

    loc_by_id = {l.location_id: l for l in blueprint.locations}
    fac_by_id = {f.faction_id: f for f in blueprint.factions}
    tpl_by_id = {t.template_id: t for t in blueprint.item_templates}
    start_loc = loc_by_id[blueprint.starting_location_id]

    # Build adjacency names for DirectorNotes
    adj: dict[str, list[str]] = {l.location_id: [] for l in blueprint.locations}
    for rt in blueprint.routes:
        if rt.from_id in loc_by_id and rt.to_id in loc_by_id:
            adj[rt.from_id].append(loc_by_id[rt.to_id].name)
            if rt.bidirectional:
                adj[rt.to_id].append(loc_by_id[rt.from_id].name)

    notes = DirectorNotes(
        premise=blueprint.tagline or blueprint.concept,
        starting_location=start_loc.name,
        locations=[
            StoryLocation(
                name=l.name,
                kind=l.kind,
                description=l.description,
                secret=l.private_secret,
                connected_to=adj.get(l.location_id, []),
            )
            for l in blueprint.locations
        ],
        factions=[
            StoryFaction(name=f.name, goal=f.goal, standing=f.standing, secret=f.private_secret)
            for f in blueprint.factions
        ],
        npcs=[
            StoryNPC(
                name=a.name,
                role=a.role,
                location=loc_by_id[a.location_id].name if a.location_id in loc_by_id else "",
                faction=fac_by_id[a.faction_id].name if a.faction_id in fac_by_id else "",
                motive=a.private_motive,
                secret=a.private_motive,
            )
            for a in blueprint.actors
        ],
        quests=[
            StoryQuest(title=q.title, kind=q.kind if q.kind in ("story", "side", "faction") else "side", summary=q.summary, status="active")
            for q in blueprint.quests
        ],
    )

    from .ecology import seed_world_ecology
    living = WorldSimulationState(
        ecology=seed_world_ecology(blueprint),
        world_time=0,
        rng_seed=blueprint.seed,
        npc_actors=[
            NPCActor(
                npc_id=a.actor_id,
                name=a.name,
                role=a.role,
                location=loc_by_id[a.location_id].name if a.location_id in loc_by_id else "",
                faction=fac_by_id[a.faction_id].name if a.faction_id in fac_by_id else "",
                goals=[g.description for g in a.goals],
                knowledge=list(a.initial_knowledge),
                resources=a.resources,
            )
            for a in blueprint.actors
        ],
        faction_states=[
            FactionState(
                faction_id=f.faction_id,
                name=f.name,
                goal=f.goal,
                standing=f.standing,
                resources=f.resources,
                operations=[
                    FactionOperation(
                        op_id=op.op_id,
                        label=op.label,
                        goal=op.goal,
                        target=loc_by_id[op.target_location_id].name if op.target_location_id in loc_by_id else "",
                        resource_cost=op.resource_cost,
                        required_progress=op.required_progress,
                    )
                    for op in f.operations
                ],
            )
            for f in blueprint.factions
        ],
        quest_records=[
            QuestRecord(
                quest_id=q.quest_id,
                title=q.title,
                kind=q.kind,
                summary=q.summary,
                status="active" if q.is_player_visible else "offered",
                deadline_time=q.deadline_time,
                related_entities=list(q.related_ids),
                is_player_visible=q.is_player_visible,
            )
            for q in blueprint.quests
        ],
    )

    clocks = [
        DynamicClock(
            id=c.clock_id,
            label=c.label,
            segments=c.segments,
            filled=0,
            kind=c.kind,
            consequence=c.consequence,
            hidden=c.hidden,
        )
        for c in blueprint.clocks
    ]

    merchants: dict[str, Merchant] = {}
    for m in blueprint.merchants:
        listings: list[MerchantListing] = []
        for tid in m.item_template_ids:
            tpl = tpl_by_id.get(tid)
            if tpl is None:
                continue
            price = max(1, int(round(tpl.base_price * m.price_multiplier)))
            listings.append(
                MerchantListing(
                    item_id=tpl.template_id,
                    name=tpl.name,
                    price=price,
                    stock=2,
                    item_category=tpl.item_category,
                    weight=tpl.weight,
                    slot=tpl.slot,
                    stat_modifiers=dict(tpl.stat_modifiers),
                    damage_dice=tpl.damage_dice,
                )
            )
        merchants[m.merchant_id] = Merchant(
            merchant_id=m.merchant_id,
            name=m.name,
            location=loc_by_id[m.location_id].name if m.location_id in loc_by_id else "",
            gold=m.gold,
            listings=listings,
        )

    disc = DiscoveryState()
    record_discovery(disc, kind="location", key=start_loc.name, label=start_loc.name, source="genesis")
    # Reveal direct routes from starting location only (keep deeper world hidden until explored)
    for rt in blueprint.routes:
        if rt.from_id == start_loc.location_id and rt.to_id in loc_by_id:
            peer = loc_by_id[rt.to_id].name
            record_discovery(disc, kind="location", key=peer, label=peer, source="genesis")
            record_discovery(disc, kind="route", key=route_key(start_loc.name, peer), label=f"{start_loc.name} ↔ {peer}", source="genesis")
    for q in blueprint.quests:
        if q.is_player_visible:
            record_discovery(disc, kind="quest", key=q.title, label=q.title, source="genesis")

    # Stage all writes atomically in one SQLite transaction
    ensure_session_record(db, campaign_id, target_wid, label=blueprint.name, commit=False)
    scoped_set(db, campaign_id, target_wid, "world_blueprint", blueprint.model_dump(), commit=False)
    scoped_set(db, campaign_id, target_wid, "active_ruleset", blueprint.ruleset.model_dump(), commit=False)
    scoped_set(db, campaign_id, target_wid, "dm_director_notes", notes.model_dump(), commit=False)
    scoped_set(db, campaign_id, target_wid, "player_location", start_loc.name, commit=False)
    scoped_set(db, campaign_id, target_wid, "player_gold", int(starting_gold), commit=False)
    scoped_set(db, campaign_id, target_wid, "dynamic_clocks", [c.model_dump() for c in clocks], commit=False)
    from .ecology import materialize_local_creatures
    materialize_local_creatures(living, blueprint.model_dump(), start_loc.name)
    save_living_world(db, campaign_id, target_wid, living, commit=False)
    save_discovery(db, campaign_id, target_wid, disc, commit=False)
    save_merchants(db, campaign_id, target_wid, merchants, commit=False)
    from .template_inheritance import create_local_template, ContentInstance
    pinned = {r["catalog_id"]: r for r in blueprint.metadata.get("pinned_catalog_refs", [])}
    snapshots, instance_records, template_ids = {}, {}, {}
    for template in [*blueprint.item_templates, *blueprint.creature_templates]:
        kind = "Item" if hasattr(template, "item_category") else "Monster"
        properties = template.model_dump()
        source = next((t.split(":", 1)[1] for t in template.descriptive_traits if t.startswith("catalog:")), None)
        ref = pinned.get(source)
        record = create_local_template(world_id=target_wid, node_type=kind,
            category=template.item_category if kind == "Item" else "monsters", label=template.name, properties=properties)
        # Use the canonical blueprint ID as the immutable runtime snapshot key.
        record.world_template_id = f"{target_wid}:{template.template_id}"
        record.created_at = 0
        if ref:
            record.origin_catalog_id = source
            record.origin_catalog_version = ref["version"]
            record.base_properties = ref.get("properties", {})
            record.overrides = properties
            record.effective_properties = {**record.base_properties, **properties}
            record.is_local_original = False
            record.source_provenance = f"catalog:{source}@v{ref['version']}"
        snapshots[record.world_template_id] = record.model_dump()
        template_ids[template.template_id] = record.world_template_id
    for instance in blueprint.item_instances:
        record = ContentInstance(instance_id=instance.instance_id, world_id=target_wid,
            world_template_id=template_ids[instance.template_id], label=tpl_by_id[instance.template_id].name,
            owner_id=instance.owner_id, condition=instance.condition, provenance=instance.provenance, created_at=0)
        instance_records[record.instance_id] = record.model_dump()
    scoped_set(db, campaign_id, target_wid, "world_template_snapshots", snapshots, commit=False)
    scoped_set(db, campaign_id, target_wid, "world_content_instances", instance_records, commit=False)
    rev = bump_revision(db, campaign_id, target_wid, commit=commit)

    return {
        "campaign_id": campaign_id,
        "world_id": target_wid,
        "revision": rev,
        "summary": blueprint.safe_summary(),
        "live_calls_used": int(blueprint.metadata.get("live_calls_used", 0)),
    }


def project_blueprint_to_kg(
    blueprint: WorldBlueprint,
    memory_hub: Any,
    *,
    campaign_id: str,
) -> tuple[int, int]:
    """Project a compiled world's living entities into ``dnd:world:<world_id>`` (zero ``dnd:catalog``)."""
    from .memory.contracts import HUB_NAMESPACE, KGEdgeContract, NodeType, RelationType, world_namespace

    wid = blueprint.world_id
    w_ns = world_namespace(wid)
    world_key = f"world:{wid}"
    world_label = f"World: {blueprint.name}"
    edges: list[KGEdgeContract] = [
        KGEdgeContract(
            subject_key="hub:dnd",
            subject_label="dnd hub",
            subject_type=NodeType.HUB,
            relation=RelationType.HAS_WORLD,
            object_key=world_key,
            object_label=world_label,
            object_type=NodeType.WORLD,
            namespace=HUB_NAMESPACE,
            source_document="world_seed",
        )
    ]

    loc_names = {l.location_id: l.name for l in blueprint.locations}
    fac_names = {f.faction_id: f.name for f in blueprint.factions}
    fac_by_id = {f.faction_id: f for f in blueprint.factions}

    for fac in blueprint.factions:
        edges.append(
            KGEdgeContract(
                subject_key=world_key,
                subject_label=world_label,
                subject_type=NodeType.WORLD,
                relation=RelationType.HAS_FACTION,
                object_key=f"faction:{fac.faction_id}",
                object_label=fac.name,
                object_type=NodeType.FACTION,
                namespace=w_ns,
                source_document="world_seed",
                properties={"goal": fac.goal},
            )
        )
    for actor in blueprint.actors:
        edges.append(
            KGEdgeContract(
                subject_key=world_key,
                subject_label=world_label,
                subject_type=NodeType.WORLD,
                relation=RelationType.HAS_NPC,
                object_key=f"npc:{actor.actor_id}",
                object_label=actor.name,
                object_type=NodeType.NPC,
                namespace=w_ns,
                source_document="world_seed",
                properties={
                    "role": actor.role,
                    "location": loc_names.get(actor.location_id, ""),
                    "faction": fac_names.get(actor.faction_id, ""),
                },
            )
        )
        fac = fac_by_id.get(actor.faction_id)
        if fac is not None:
            edges.append(
                KGEdgeContract(
                    subject_key=f"npc:{actor.actor_id}",
                    subject_label=actor.name,
                    subject_type=NodeType.NPC,
                    relation=RelationType.MEMBER_OF,
                    object_key=f"faction:{fac.faction_id}",
                    object_label=fac.name,
                    object_type=NodeType.FACTION,
                    namespace=w_ns,
                    source_document="world_seed",
                )
            )
    for mer in blueprint.merchants:
        edges.append(
            KGEdgeContract(
                subject_key=world_key,
                subject_label=world_label,
                subject_type=NodeType.WORLD,
                relation=RelationType.HAS_NPC,
                object_key=f"merchant:{mer.merchant_id}",
                object_label=mer.name,
                object_type=NodeType.NPC,
                namespace=w_ns,
                source_document="world_seed",
                properties={"role": "Merchant", "location": loc_names.get(mer.location_id, "")},
            )
        )
    for q in blueprint.quests:
        edges.append(
            KGEdgeContract(
                subject_key=world_key,
                subject_label=world_label,
                subject_type=NodeType.WORLD,
                relation=RelationType.HAS_QUEST,
                object_key=f"quest:{q.quest_id}",
                object_label=q.title,
                object_type=NodeType.QUEST,
                namespace=w_ns,
                source_document="world_seed",
                properties={"kind": q.kind},
            )
        )
    for cr in blueprint.creature_templates:
        edges.append(
            KGEdgeContract(
                subject_key=world_key,
                subject_label=world_label,
                subject_type=NodeType.WORLD,
                relation=RelationType.INVOLVES,
                object_key=f"creature:{cr.template_id}",
                object_label=cr.name,
                object_type=NodeType.MONSTER,
                namespace=w_ns,
                source_document="world_seed",
                properties={"threat_level": cr.threat_level, "hp": cr.hp, "ac": cr.ac},
            )
        )

    return memory_hub.ingest_contract_edges(
        edges,
        export_namespaces=[HUB_NAMESPACE, w_ns, f"dnd:campaign:{campaign_id}"],
    )
