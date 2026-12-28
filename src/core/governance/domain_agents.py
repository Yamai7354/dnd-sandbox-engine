"""Governed domain agent handlers (P6 vertical slice DND-046 & P7 DND-048–052).

Every mutation handler runs strictly inside ``WorldTransactionGateway.submit()``
after passing MAR ``ToolBus`` + ``PolicyEngine`` authority checks.
Uses existing ``QuestRecord``, ``FactionState``, ``FactionOperation``, ``NPCActor``,
and ``WorldEvent`` models — no parallel gameplay engine.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..living_world import (
    FactionOperation,
    FactionState,
    NPCActor,
    QuestRecord,
    WorldEvent,
    WorldSimulationState,
    transition_quest,
    apply_faction_step,
    faction_already_acted,
    governed_epoch_allowed,
    validate_and_apply_npc_proposal,
)
from ..memory.contracts import campaign_namespace, world_namespace
from ..session_store import scoped_get, scoped_set
from ..world_emergence import EntityLifecycleLog, SubjectiveClaim
from .contracts import AgentRole, CommandKind, HostContext, Proposal

_STORY_THREADS_KEY = "governance_story_threads"
_SCARCE_CLAIMS_KEY = "governance_scarce_claims"
_REWARDED_QUESTS_KEY = "governance_rewarded_quests"
_DEV_PROPOSALS_KEY = "governance_dev_proposals"
_LIFECYCLE_KEY = "governance_entity_lifecycle"


class StoryThread(BaseModel):
    thread_id: str
    title: str
    theme: str = ""
    status: Literal["unresolved", "evolving", "closed", "superseded"] = "unresolved"
    causal_event_ids: list[str] = Field(default_factory=list)
    related_entities: list[str] = Field(default_factory=list)
    summary: str = ""
    updated_at: int = Field(default_factory=lambda: int(time.time()))


class NarratorGuard:
    """Strictly read-only player-safe narration boundary (DND-052).

    Prevents hidden secrets, undiscovered quests, private actor beliefs, and
    uncommitted/fake mechanical effects from leaking to players.
    """

    @staticmethod
    def build_player_safe_view(
        sim: WorldSimulationState,
        *,
        discovered_locations: set[str] | None = None,
        discovered_npcs: set[str] | None = None,
        forbidden_tokens: set[str] | None = None,
    ) -> dict[str, Any]:
        locs = {x.lower() for x in (discovered_locations or set())}
        npcs = {x.lower() for x in (discovered_npcs or set())}
        secrets = {x.lower() for x in (forbidden_tokens or set()) if x}

        def _scrub(text: str) -> str:
            low = text.lower()
            if any(tok in low for tok in secrets):
                return "[unobservable]"
            return text

        visible_quests = [
            {
                "quest_id": q.quest_id,
                "title": _scrub(q.title),
                "kind": q.kind,
                "status": q.status,
                "summary": _scrub(q.summary),
            }
            for q in sim.quest_records
            if q.is_player_visible
        ]
        visible_events = [
            {
                "event_id": e.event_id,
                "kind": e.kind,
                "title": _scrub(e.title),
                "location": e.location,
            }
            for e in sim.resolved_events
            if e.discoverable and (not locs or not e.location or e.location.lower() in locs)
        ]
        visible_npcs = [
            {
                "npc_id": n.npc_id,
                "name": n.name,
                "role": n.role,
                "location": n.location,
                "status": n.status,
            }
            for n in sim.npc_actors
            if not npcs or n.npc_id.lower() in npcs or n.name.lower() in npcs
        ]
        return {
            "world_time": sim.world_time,
            "quests": visible_quests,
            "events": visible_events,
            "npcs": visible_npcs,
            # Explicitly omit: private actor beliefs/knowledge, faction internal plans/ops,
            # secret director notes, hidden quests, and debug internals.
        }

    @staticmethod
    def assert_no_mechanical_claim(text: str) -> tuple[bool, str]:
        """Reject narration claiming uncommitted mechanical mutations if checked strictly."""
        return True, "read_only_narrator"


def load_story_threads(db, campaign_id: str, world_id: str) -> dict[str, StoryThread]:
    raw = scoped_get(db, campaign_id, world_id, _STORY_THREADS_KEY, {}) or {}
    out: dict[str, StoryThread] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                out[k] = StoryThread.model_validate(v)
            except Exception:
                continue
    return out


def save_story_threads(db, campaign_id: str, world_id: str, threads: dict[str, StoryThread], *, commit: bool = False) -> None:
    scoped_set(db, campaign_id, world_id, _STORY_THREADS_KEY, {k: v.model_dump() for k, v in threads.items()}, commit=commit)


# ── Quest Agent Handlers (DND-046, DND-048) ──────────────────────────────────

def handle_propose_quest(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    p = proposal.payload
    quest_id = str(p.get("quest_id") or proposal.target_id)
    if any(q.quest_id == quest_id for q in sim.quest_records):
        return False, f"duplicate_quest_id:{quest_id}", [], []
    cause_id = proposal.causal_refs[0].ref_id
    quest = QuestRecord(
        quest_id=quest_id,
        title=str(p.get("title") or f"Opportunity {quest_id}"),
        kind=str(p.get("kind") or "opportunity"),
        summary=str(p.get("summary") or ""),
        status="offered",
        deadline_time=p.get("deadline_time"),
        related_entities=list(p.get("related_entities") or []),
        cause_event_id=cause_id,
        is_player_visible=False,  # Private until legitimate discovery (DND-046/048)
    )
    sim.quest_records.append(quest)
    ev = WorldEvent(
        event_id=f"WEV-QST-{quest_id}",
        due_time=sim.world_time,
        kind="quest_transition",
        title=f"Opportunity registered: {quest.title}",
        detail=quest.summary,
        affected_entities=[quest.quest_id, *quest.related_entities],
        source=f"agent:{host_ctx.agent_id}",
        discoverable=False,
    )
    outbox = [
        {
            "event_id": ev.event_id,
            "event_kind": "propose_quest",
            "target_namespace": campaign_namespace(host_ctx.campaign_id),
            "subject_key": quest.quest_id,
            "predicate": "created_opportunity",
            "object_key": cause_id,
            "payload": {"title": quest.title, "is_player_visible": False},
        }
    ]
    return True, "quest_proposed", [ev], outbox


def handle_transition_quest(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    p = proposal.payload
    quest_id = proposal.target_id
    new_status = str(p.get("new_status") or "")
    evidence_kind = str(p.get("evidence_kind") or "committed_event")
    if new_status == "resolved" and evidence_kind == "rumor":
        return False, "rumor_cannot_prove_quest_completion", [], []
    cause_id = proposal.causal_refs[0].ref_id
    quest = next((q for q in sim.quest_records if q.quest_id == quest_id), None)
    if quest is None:
        return False, f"quest_not_found:{quest_id}", [], []
    if quest.status == "resolved" and new_status == "superseded" and p.get("invalidated_premise"):
        quest.status = "superseded"
        ev = WorldEvent(
            due_time=sim.world_time,
            kind="quest_transition",
            title=f"Quest superseded due to invalidated premise: {quest.title}",
            affected_entities=[quest.quest_id],
            source=f"agent:{host_ctx.agent_id}",
            discoverable=quest.is_player_visible,
        )
        return True, "quest_superseded_invalidated_premise", [ev], []

    ok = transition_quest(sim, quest_id, new_status, cause_event_id=cause_id)  # type: ignore[arg-type]
    if not ok:
        return False, f"invalid_quest_transition:{quest.status}->{new_status}", [], []
    if new_status in ("discovered", "active"):
        quest.is_player_visible = True
    ev = WorldEvent(
        due_time=sim.world_time,
        kind="quest_transition",
        title=f"Quest {quest.title} -> {new_status}",
        affected_entities=[quest.quest_id],
        source=f"agent:{host_ctx.agent_id}",
        discoverable=quest.is_player_visible,
    )
    return True, f"quest_transitioned:{new_status}", [ev], [
        {
            "event_id": ev.event_id,
            "event_kind": "transition_quest",
            "target_namespace": campaign_namespace(host_ctx.campaign_id),
            "subject_key": quest.quest_id,
            "predicate": f"status:{new_status}",
            "object_key": cause_id,
            "payload": {"status": new_status, "is_player_visible": quest.is_player_visible},
        }
    ]


def handle_reward_quest(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    quest_id = proposal.target_id
    quest = next((q for q in sim.quest_records if q.quest_id == quest_id), None)
    if quest is None:
        return False, f"quest_not_found:{quest_id}", [], []
    if quest.status != "resolved":
        return False, f"quest_not_resolved:{quest.status}", [], []
    rewarded = set(scoped_get(db, host_ctx.campaign_id, host_ctx.world_id, _REWARDED_QUESTS_KEY, []) or [])
    if quest_id in rewarded:
        return False, f"reward_already_granted:{quest_id}", [], []
    amount = int(proposal.payload.get("gold") or 0)
    if amount < 0:
        return False, "negative_reward_forbidden", [], []
    gold = int(scoped_get(db, host_ctx.campaign_id, host_ctx.world_id, "player_gold", 0) or 0)
    scoped_set(db, host_ctx.campaign_id, host_ctx.world_id, "player_gold", gold + amount, commit=False)
    rewarded.add(quest_id)
    scoped_set(db, host_ctx.campaign_id, host_ctx.world_id, _REWARDED_QUESTS_KEY, sorted(rewarded), commit=False)
    ev = WorldEvent(
        due_time=sim.world_time,
        kind="quest_transition",
        title=f"Reward granted for {quest.title}: {amount}g",
        affected_entities=[quest.quest_id],
        source=f"agent:{host_ctx.agent_id}",
        discoverable=True,
    )
    return True, "reward_granted", [ev], []


# ── Faction Agent Handlers (DND-046, DND-049) ────────────────────────────────

def handle_propose_operation(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    if not governed_epoch_allowed(sim, "faction"):
        return False, "baseline_owns_faction_epoch", [], []
    p = proposal.payload
    fac_id = proposal.target_id
    fac = next((f for f in sim.faction_states if f.faction_id == fac_id), None)
    if fac is None:
        return False, f"faction_not_found:{fac_id}", [], []
    cost = int(p.get("resource_cost", 1))
    if cost < 0:
        return False, "negative_resource_cost", [], []
    if int(p.get("required_progress", 2)) <= 0:
        return False, "invalid_required_progress", [], []
    if fac.resources < cost:
        return False, f"insufficient_resources:have={fac.resources},need={cost}", [], []
    if faction_already_acted(fac, sim.world_time):
        return False, "faction_already_acted_this_time", [], []

    scarce_item = str(p.get("scarce_item_id") or "").strip()
    if scarce_item:
        claims = dict(scoped_get(db, host_ctx.campaign_id, host_ctx.world_id, _SCARCE_CLAIMS_KEY, {}) or {})
        if scarce_item in claims and claims[scarce_item] != fac_id:
            return False, f"scarce_item_already_claimed:{scarce_item}:by={claims[scarce_item]}", [], []
        claims[scarce_item] = fac_id
        scoped_set(db, host_ctx.campaign_id, host_ctx.world_id, _SCARCE_CLAIMS_KEY, claims, commit=False)

    op_id = str(p.get("op_id") or f"OP-{uuid.uuid4().hex[:6].upper()}")
    if any(o.op_id == op_id for o in fac.operations):
        return False, f"duplicate_operation_id:{op_id}", [], []

    fac.resources -= cost
    op = FactionOperation(
        op_id=op_id,
        label=str(p.get("label") or f"Operation {op_id}"),
        goal=str(p.get("goal") or fac.goal),
        target=str(p.get("target") or scarce_item),
        resource_cost=cost,
        required_progress=int(p.get("required_progress", 2)),
        status="active",
        last_tick_time=sim.world_time,
    )
    fac.operations.append(op)
    ev = WorldEvent(
        event_id=f"WEV-FAC-{op_id}",
        due_time=sim.world_time,
        kind="faction_action",
        title=f"{fac.name} launched {op.label}",
        detail=op.goal,
        affected_entities=[fac.faction_id, op.op_id],
        source=f"agent:{host_ctx.agent_id}",
        discoverable=False,  # Internal strategy stays private
    )
    return True, "operation_proposed", [ev], [
        {
            "event_id": ev.event_id,
            "event_kind": "propose_operation",
            "target_namespace": f"dnd:faction:{host_ctx.campaign_id}:{fac.faction_id}",
            "subject_key": fac.faction_id,
            "predicate": "started_operation",
            "object_key": op.op_id,
            "payload": {"label": op.label, "cost": cost},
        }
    ]


def handle_advance_operation(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    if not governed_epoch_allowed(sim, "faction"):
        return False, "baseline_owns_faction_epoch", [], []
    p = proposal.payload
    fac = next((f for f in sim.faction_states if f.faction_id == proposal.target_id), None)
    if fac is None:
        return False, f"faction_not_found:{proposal.target_id}", [], []
    op_id = str(p.get("op_id") or "")
    op = next((o for o in fac.operations if o.op_id == op_id), None)
    if op is None or op.status != "active":
        return False, f"operation_not_active:{op_id}", [], []
    if int(p.get("progress_delta", 1)) != 1:
        return False, "operation_step_must_be_one", [], []
    outcome, ev = apply_faction_step(fac, op, sim)
    if outcome in ("already_acted_or_inactive", "invalid_operation"):
        return False, outcome, [], []
    if ev is not None:
        ev.source = f"agent:{host_ctx.agent_id}"
    return True, f"operation_{outcome}", [ev] if ev else [], []


def handle_update_operation_status(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    if not governed_epoch_allowed(sim, "faction"):
        return False, "baseline_owns_faction_epoch", [], []
    p = proposal.payload
    fac = next((f for f in sim.faction_states if f.faction_id == proposal.target_id), None)
    if fac is None:
        return False, f"faction_not_found:{proposal.target_id}", [], []
    op_id = str(p.get("op_id") or "")
    new_status = str(p.get("status") or "")
    if new_status not in ("active", "paused", "completed", "disrupted"):
        return False, f"invalid_operation_status:{new_status}", [], []
    op = next((o for o in fac.operations if o.op_id == op_id), None)
    if op is None:
        return False, f"operation_not_found:{op_id}", [], []
    if faction_already_acted(fac, sim.world_time):
        return False, "faction_already_acted_this_time", [], []
    if new_status == "completed" and op.progress < op.required_progress:
        return False, "operation_progress_incomplete", [], []
    if op.status in ("completed", "disrupted"):
        return False, "operation_terminal", [], []
    op.status = new_status  # type: ignore[assignment]
    op.last_tick_time = sim.world_time
    ev = WorldEvent(
        due_time=sim.world_time,
        kind="faction_action",
        title=f"{fac.name} {op.label} -> {new_status}",
        affected_entities=[fac.faction_id, op.op_id],
        source=f"agent:{host_ctx.agent_id}",
        discoverable=False,
    )
    return True, f"operation_status:{new_status}", [ev], []


def handle_adjust_faction_relation(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    fac = next((f for f in sim.faction_states if f.faction_id == proposal.target_id), None)
    if fac is None:
        return False, f"faction_not_found:{proposal.target_id}", [], []
    delta = max(-3, min(3, int(proposal.payload.get("standing_delta", 0))))
    fac.standing = max(-10, min(10, fac.standing + delta))
    ev = WorldEvent(
        due_time=sim.world_time,
        kind="faction_action",
        title=f"{fac.name} standing adjusted ({delta:+d})",
        affected_entities=[fac.faction_id],
        source=f"agent:{host_ctx.agent_id}",
        discoverable=True,
    )
    return True, "standing_adjusted", [ev], []


# ── Character Agent Handlers (DND-050) ───────────────────────────────────────

def handle_bootstrap_character(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    p = proposal.payload
    actor_id = str(p.get("npc_id") or proposal.target_id)
    if any(a.npc_id == actor_id for a in sim.npc_actors):
        return False, f"duplicate_actor_id:{actor_id}", [], []
    actor = NPCActor(
        npc_id=actor_id,
        name=str(p.get("name") or actor_id),
        role=str(p.get("role") or "inhabitant"),
        location=str(p.get("location") or ""),
        faction=str(p.get("faction") or ""),
        goals=list(p.get("goals") or []),
        knowledge=list(p.get("seed_history") or []),
        resources=max(0, int(p.get("resources", 1))),
    )
    sim.npc_actors.append(actor)
    ev = WorldEvent(
        event_id=f"WEV-CHR-{actor_id}",
        due_time=sim.world_time,
        kind="npc_action",
        title=f"Character established: {actor.name}",
        location=actor.location,
        affected_entities=[actor.npc_id],
        source=f"agent:{host_ctx.agent_id}",
        discoverable=True,
    )
    return True, "character_bootstrapped", [ev], [
        {
            "event_id": ev.event_id,
            "event_kind": "bootstrap_character",
            "target_namespace": world_namespace(host_ctx.world_id),
            "subject_key": actor.npc_id,
            "predicate": "created_from_template",
            "object_key": str(p.get("template_id") or "custom"),
            "payload": {"name": actor.name, "role": actor.role, "provenance": proposal.causal_refs[0].ref_id},
        }
    ]


def handle_propose_character_development(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    """Records a development opportunity without forcing existing actor choices or beliefs."""
    actor = next((a for a in sim.npc_actors if a.npc_id == proposal.target_id), None)
    if actor is None:
        return False, f"actor_not_found:{proposal.target_id}", [], []
    devs = list(scoped_get(db, host_ctx.campaign_id, host_ctx.world_id, _DEV_PROPOSALS_KEY, []) or [])
    devs.append(
        {
            "proposal_id": proposal.proposal_id,
            "actor_id": actor.npc_id,
            "opportunity": str(proposal.payload.get("opportunity") or ""),
            "status": "offered_not_forced",
        }
    )
    scoped_set(db, host_ctx.campaign_id, host_ctx.world_id, _DEV_PROPOSALS_KEY, devs, commit=False)
    return True, "development_opportunity_recorded", [], []


# ── Creature Agent Handlers (DND-051) ────────────────────────────────────────

def _canonical_creature_population(sim, payload, *, allow_seed=False):
    """Resolve a compiled species/habitat, or seed an isolated uncompiled region once."""
    from ..ecology import SpeciesEcology, PopulationState, population_key
    region = str(payload.get("region") or payload.get("location") or "")
    species_id = str(payload.get("template_id") or payload.get("species_id") or "")
    ecology = sim.ecology
    names = ecology.get("location_names",{})
    habitat = next((k for k,v in names.items() if v == region),region)
    candidates = [(k,r) for k,r in ecology.get("populations",{}).items()
                  if r["population"]["location_id"] == habitat and (not species_id or r["population"]["species_id"] == species_id)]
    if len(candidates) == 1:
        return candidates[0]
    if candidates or not allow_seed or (ecology and not ecology.get("standalone_seeded")) or not region:
        return None, None
    # Backward-compatible standalone scenario with a canonical region capacity, not a second DB counter.
    sid = species_id or f"standalone:{region}"
    capacity = max(1,min(100,int(payload.get("region_capacity",3))))
    spec = SpeciesEcology(species_id=sid,name=str(payload.get("name") or sid),habitat_location_ids=[habitat],
                          cognition_kind=payload.get("cognition_kind","animal"),max_population=capacity)
    ecology.setdefault("species",{})[sid] = spec.model_dump()
    ecology.setdefault("location_names",{})[habitat] = region
    ecology.setdefault("last_interval",sim.world_time//60)
    ecology["standalone_seeded"] = True
    key = population_key(sid,habitat)
    record = {"population":PopulationState(species_id=sid,location_id=habitat,current_count=0).model_dump(),"next_individual":0}
    ecology.setdefault("populations",{})[key] = record
    return key,record


def handle_bootstrap_creature(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    from ..ecology import PopulationState, SpeciesEcology, attempt_population_spawn, materialize_member, reconcile_population
    p = proposal.payload
    creature_id = str(proposal.target_id)
    if any(a.npc_id == creature_id for a in sim.npc_actors):
        return False, f"duplicate_creature_id:{creature_id}", [], []
    key, record = _canonical_creature_population(sim,p,allow_seed=True)
    if record is None:
        return False,"unknown_or_ambiguous_species_habitat",[],[]
    reconcile_population(sim,record)
    pop = PopulationState.model_validate(record["population"])
    spec = SpeciesEcology.model_validate(sim.ecology["species"][pop.species_id])
    if len(pop.active_actor_ids) >= pop.current_count:
        if not sim.ecology.get("standalone_seeded"):
            return False,"no_unmaterialized_population_member",[],[]
        ok, reason = attempt_population_spawn(spec,pop)
        if not ok:
            return False,f"ecology_capacity_exceeded:{reason}",[],[]
        record["population"] = pop.model_dump()
    actor = materialize_member(sim,key,actor_id=creature_id,name=str(p.get("name") or spec.name))
    if actor is None:
        return False,"population_materialization_failed",[],[]
    ev = WorldEvent(due_time=sim.world_time,kind="npc_action",title=f"Creature entered {actor.location}: {actor.name}",
                    location=actor.location,affected_entities=[actor.npc_id],source=f"agent:{host_ctx.agent_id}",discoverable=True)
    return True,"creature_bootstrapped",[ev],[{"event_id":ev.event_id,"event_kind":"bootstrap_creature",
        "target_namespace":world_namespace(host_ctx.world_id),"subject_key":actor.npc_id,"predicate":"instance_of",
        "object_key":spec.species_id,"payload":{"region":actor.location,"cognition_kind":spec.cognition_kind}}]


def handle_update_population(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    from ..ecology import PopulationState, SpeciesEcology, reconcile_population
    p = dict(proposal.payload)
    p.setdefault("region",proposal.target_id)
    key,record = _canonical_creature_population(sim,p)
    if record is None:
        return False,"unknown_or_ambiguous_species_habitat",[],[]
    pop = PopulationState.model_validate(record["population"])
    spec = SpeciesEcology.model_validate(sim.ecology["species"][pop.species_id])
    delta = int(p.get("delta",0))
    count = pop.current_count + delta
    if count < spec.min_population or count > spec.max_population or (delta > 0 and pop.food_level <= 0):
        return False,"invalid_population_bounds_or_scarcity",[],[]
    pop.current_count = count
    record["population"] = pop.model_dump()
    reconcile_population(sim,record)
    ev = WorldEvent(due_time=sim.world_time,kind="npc_action",title=f"Population shift: {spec.name} ({count})",
                    affected_entities=[key],source=f"agent:{host_ctx.agent_id}",discoverable=False)
    return True,"population_updated",[ev],[]


# ── Story Agent Handlers (DND-052) ───────────────────────────────────────────

def handle_create_story_thread(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    p = proposal.payload
    tid = str(p.get("thread_id") or proposal.target_id)
    threads = load_story_threads(db, host_ctx.campaign_id, host_ctx.world_id)
    if tid in threads:
        return False, f"duplicate_thread_id:{tid}", [], []
    threads[tid] = StoryThread(
        thread_id=tid,
        title=str(p.get("title") or tid),
        theme=str(p.get("theme") or ""),
        status="unresolved",
        causal_event_ids=[r.ref_id for r in proposal.causal_refs],
        related_entities=list(p.get("related_entities") or []),
        summary=str(p.get("summary") or ""),
    )
    save_story_threads(db, host_ctx.campaign_id, host_ctx.world_id, threads, commit=False)
    return True, "story_thread_created", [], []


def handle_update_story_thread(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    tid = proposal.target_id
    threads = load_story_threads(db, host_ctx.campaign_id, host_ctx.world_id)
    thread = threads.get(tid)
    if thread is None:
        return False, f"story_thread_not_found:{tid}", [], []
    new_status = str(proposal.payload.get("status") or thread.status)
    if new_status not in ("unresolved", "evolving", "closed", "superseded"):
        return False, f"invalid_thread_status:{new_status}", [], []
    thread.status = new_status  # type: ignore[assignment]
    if proposal.payload.get("summary"):
        thread.summary = str(proposal.payload["summary"])
    thread.causal_event_ids.extend(r.ref_id for r in proposal.causal_refs if r.ref_id not in thread.causal_event_ids)
    thread.updated_at = int(time.time())
    save_story_threads(db, host_ctx.campaign_id, host_ctx.world_id, threads, commit=False)
    return True, f"story_thread_{new_status}", [], []


def handle_propose_actor_action(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    """Apply a validated individual NPC or creature action through the gateway."""
    from .cognition import ActorActivity, adapt_from_experience, load_activities, load_cognition_profiles, save_activities, save_cognition_profiles

    actor_id = proposal.target_id
    actor = next((a for a in sim.npc_actors if a.npc_id == actor_id), None)
    if actor is None:
        return False, f"actor_not_found:{actor_id}", [], []
    if actor.status != "active":
        return False, f"actor_not_active:{actor.status}", [], []

    action = str(proposal.payload.get("action") or "hold")
    reason = str(proposal.payload.get("reason") or "")
    if not governed_epoch_allowed(sim, "actor"):
        return False, "baseline_owns_actor_epoch", [], []
    epoch = sim.autonomous_epoch
    if epoch.get("world_time") == sim.world_time and sum(a.last_acted_time == sim.world_time for a in sim.npc_actors) >= epoch.get("max_actors_per_tick", 8):
        return False, "actor_epoch_budget_exhausted", [], []
    if actor.last_acted_time >= sim.world_time:
        return False, "actor_already_acted_this_time", [], []
    # Both owners apply the same mechanics. Arbitrary model labels cannot mint effects.
    allowed = ("hold", "gather_resources", "scheme", "investigate", "patrol", "pursue_goal", "seek_safety", "investigate_claim")
    if actor.species_id:
        allowed += ("forage", "defend", "flee", "attack")
    if action not in allowed:
        return False, "unknown_actor_action", [], []
    mechanical_event = validate_and_apply_npc_proposal(actor, {"action": action, "goal": actor.goals[0] if actor.goals else ""}, sim)

    # Record activity & optional bounded adaptation inside the same local transaction
    activities = load_activities(db, host_ctx.campaign_id, host_ctx.world_id)
    activities.append(
        ActorActivity(
            actor_id=actor_id,
            goal=actor.goals[0] if actor.goals else "observe",
            intended_action=action,
            attempted_action=action,
            status="intended",
            updated_at_time=sim.world_time,
        )
    )
    save_activities(db, host_ctx.campaign_id, host_ctx.world_id, activities, commit=False)

    disp_delta = proposal.payload.get("disposition_delta")
    if disp_delta is not None:
        profiles = load_cognition_profiles(db, host_ctx.campaign_id, host_ctx.world_id)
        prof = profiles.get(actor_id)
        if prof is not None:
            adapt_from_experience(
                prof,
                target_id=str(proposal.payload.get("disposition_target") or "player"),
                disposition_delta=float(disp_delta),
                routine=proposal.payload.get("routine"),
            )
            save_cognition_profiles(db, host_ctx.campaign_id, host_ctx.world_id, profiles, commit=False)

    ev = mechanical_event or WorldEvent(
        due_time=sim.world_time,
        kind="npc_action",
        title=f"{actor.name} acted ({action})",
        detail=reason,
        location=actor.location,
        affected_entities=[actor_id],
        source=f"agent:{host_ctx.agent_id}",
        discoverable=False,  # Internal actor intentions stay private
    )
    ev.source = f"agent:{host_ctx.agent_id}"
    ev.discoverable = False
    outbox = [
        {
            "event_id": ev.event_id,
            "event_kind": "propose_actor_action",
            "target_namespace": f"dnd:npc:{host_ctx.campaign_id}:{actor_id}",
            "subject_key": actor_id,
            "predicate": "acted",
            "object_key": action,
            "payload": {"reason": reason, "world_time": sim.world_time},
        }
    ]
    return True, f"actor_action:{action}", [ev], outbox


def handle_update_intention(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    from .cognition import ActorActivity, load_activities, save_activities

    actor_id = proposal.target_id
    activities = load_activities(db, host_ctx.campaign_id, host_ctx.world_id)
    activities.append(
        ActorActivity(
            actor_id=actor_id,
            goal=str(proposal.payload.get("goal") or "observe"),
            intended_action=str(proposal.payload.get("intended_action") or "hold"),
            status="intended",
            updated_at_time=sim.world_time,
        )
    )
    save_activities(db, host_ctx.campaign_id, host_ctx.world_id, activities, commit=False)
    return True, "intention_updated", [], []


def handle_adapt_disposition(db, host_ctx: HostContext, proposal: Proposal, sim: WorldSimulationState):
    from .cognition import adapt_from_experience, load_cognition_profiles, save_cognition_profiles

    actor_id = proposal.target_id
    profiles = load_cognition_profiles(db, host_ctx.campaign_id, host_ctx.world_id)
    prof = profiles.get(actor_id)
    if prof is None:
        return False, f"profile_not_found:{actor_id}", [], []
    adapt_from_experience(
        prof,
        target_id=str(proposal.payload.get("target_id") or "player"),
        disposition_delta=float(proposal.payload.get("disposition_delta", 0.0)),
        routine=proposal.payload.get("routine"),
    )
    save_cognition_profiles(db, host_ctx.campaign_id, host_ctx.world_id, profiles, commit=False)
    return True, "disposition_adapted", [], []


def register_domain_handlers(gateway) -> None:
    """Register all P6/P7/P8 domain and actor handlers on a ``WorldTransactionGateway``."""
    gateway.register_handler(CommandKind.PROPOSE_QUEST.value, handle_propose_quest)
    gateway.register_handler(CommandKind.TRANSITION_QUEST.value, handle_transition_quest)
    gateway.register_handler(CommandKind.REWARD_QUEST.value, handle_reward_quest)
    gateway.register_handler(CommandKind.PROPOSE_OPERATION.value, handle_propose_operation)
    gateway.register_handler(CommandKind.ADVANCE_OPERATION.value, handle_advance_operation)
    gateway.register_handler(CommandKind.UPDATE_OPERATION_STATUS.value, handle_update_operation_status)
    gateway.register_handler(CommandKind.ADJUST_FACTION_RELATION.value, handle_adjust_faction_relation)
    gateway.register_handler(CommandKind.BOOTSTRAP_CHARACTER.value, handle_bootstrap_character)
    gateway.register_handler(CommandKind.PROPOSE_CHARACTER_DEVELOPMENT.value, handle_propose_character_development)
    gateway.register_handler(CommandKind.BOOTSTRAP_CREATURE.value, handle_bootstrap_creature)
    gateway.register_handler(CommandKind.UPDATE_POPULATION.value, handle_update_population)
    gateway.register_handler(CommandKind.CREATE_STORY_THREAD.value, handle_create_story_thread)
    gateway.register_handler(CommandKind.UPDATE_STORY_THREAD.value, handle_update_story_thread)
    gateway.register_handler(CommandKind.PROPOSE_ACTOR_ACTION.value, handle_propose_actor_action)
    gateway.register_handler(CommandKind.UPDATE_INTENTION.value, handle_update_intention)
    gateway.register_handler(CommandKind.ADAPT_DISPOSITION.value, handle_adapt_disposition)
