"""Deterministic living-world simulation core (P2: DND-013 through DND-018).

All simulation steps run synchronously, deterministically, and without per-entity
LLM calls. Randomness derives solely from the persisted ``rng_seed`` and ``rng_state``.
"""

from __future__ import annotations

import random
import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from .campaign_state import DynamicClock
from .session_store import scoped_get, scoped_set


# ── Models ───────────────────────────────────────────────────────────────────

class WorldEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: f"WEV-{uuid.uuid4().hex[:8].upper()}")
    due_time: int = 0
    kind: Literal["scheduled", "clock_consequence", "faction_action", "npc_action", "quest_transition", "player_action"] = "scheduled"
    title: str
    detail: str = ""
    location: str = ""
    affected_entities: list[str] = Field(default_factory=list)
    source: str = "simulation"
    status: Literal["scheduled", "resolved"] = "scheduled"
    resolved_at: int | None = None
    discoverable: bool = True
    canon_effect: dict[str, Any] | None = None  # host-authored exact effect; never supplied by player prose
    branch_generation: int | None = None
    interaction_kind: str = ""  # server-authored situated encounter evidence


class NPCActor(BaseModel):
    npc_id: str = Field(default_factory=lambda: f"NPC-{uuid.uuid4().hex[:6].upper()}")
    name: str
    role: str = ""
    location: str = ""
    faction: str = ""
    goals: list[str] = Field(default_factory=list)
    relationships: dict[str, int] = Field(default_factory=dict)  # target_id -> standing (-10..10)
    knowledge: list[str] = Field(default_factory=list)  # ONLY facts this NPC learned/witnessed
    resources: int = 1
    next_action: str = "hold"
    status: Literal["active", "incapacitated", "departed"] = "active"
    last_acted_time: int = -1
    # Linked creatures are materialized members of one canonical habitat population.
    species_id: str = ""
    habitat_id: str = ""
    creature_hp: int | None = None
    creature_max_hp: int | None = None
    creature_state: Literal["resident", "retreated", "dead", "scarcity_lost"] | None = None


class FactionOperation(BaseModel):
    op_id: str = Field(default_factory=lambda: f"OP-{uuid.uuid4().hex[:6].upper()}")
    label: str
    goal: str = ""
    target: str = ""
    resource_cost: int = 1
    progress: int = 0
    required_progress: int = 3
    status: Literal["active", "paused", "completed", "disrupted"] = "active"
    last_tick_time: int = -1


class FactionState(BaseModel):
    faction_id: str = Field(default_factory=lambda: f"FAC-{uuid.uuid4().hex[:6].upper()}")
    name: str
    goal: str = ""
    standing: int = 0
    resources: int = 3
    operations: list[FactionOperation] = Field(default_factory=list)


class QuestRecord(BaseModel):
    quest_id: str = Field(default_factory=lambda: f"QST-{uuid.uuid4().hex[:6].upper()}")
    title: str
    kind: Literal["story", "side", "faction", "opportunity"] = "story"
    summary: str = ""
    status: Literal["offered", "discovered", "active", "resolved", "failed", "expired", "superseded"] = "offered"
    deadline_time: int | None = None
    related_entities: list[str] = Field(default_factory=list)
    cause_event_id: str = ""
    is_player_visible: bool = False


class WorldSimulationState(BaseModel):
    world_time: int = 0  # deterministic in-game minutes elapsed
    rng_seed: int = 42
    rng_state: int = 0  # monotonic draw counter for deterministic replay
    processed_action_ids: list[str] = Field(default_factory=list)
    pending_events: list[WorldEvent] = Field(default_factory=list)
    resolved_events: list[WorldEvent] = Field(default_factory=list)
    npc_actors: list[NPCActor] = Field(default_factory=list)
    faction_states: list[FactionState] = Field(default_factory=list)
    quest_records: list[QuestRecord] = Field(default_factory=list)
    ecology: dict[str, Any] = Field(default_factory=dict)
    last_tick_summary: dict[str, Any] = Field(default_factory=dict)
    autonomous_epoch: dict[str, Any] = Field(default_factory=dict)  # owner/budget of last elapsed tick


# ── Persistence Helpers ──────────────────────────────────────────────────────

def load_living_world(db, campaign_id: str, world_id: str) -> WorldSimulationState:
    raw = scoped_get(db, campaign_id, world_id, "living_world", None)
    if isinstance(raw, dict):
        try:
            return WorldSimulationState.model_validate(raw)
        except Exception:
            pass
    return WorldSimulationState()


def save_living_world(
    db,
    campaign_id: str,
    world_id: str,
    state: WorldSimulationState,
    *,
    commit: bool = True,
) -> None:
    scoped_set(db, campaign_id, world_id, "living_world", state.model_dump(), commit=commit)


def _deterministic_roll(state: WorldSimulationState, upper: int = 100) -> int:
    rng = random.Random(f"{state.rng_seed}:{state.rng_state}")
    state.rng_state += 1
    return rng.randint(1, max(1, upper))


# ── NPC Knowledge & Bounded Policy (DND-014) ─────────────────────────────────

def grant_npc_knowledge(actor: NPCActor, fact: str) -> bool:
    clean = (fact or "").strip()
    if not clean or clean in actor.knowledge:
        return False
    actor.knowledge.append(clean)
    return True


def propose_npc_action(actor: NPCActor, state: WorldSimulationState) -> dict[str, Any]:
    """Deterministic utility-based NPC action proposal (no cloud LLM per entity)."""
    if actor.status != "active":
        return {"npc_id": actor.npc_id, "action": "none", "reason": actor.status}
    if actor.species_id:
        from .ecology import creature_context, choose_creature_action
        context = creature_context(state, actor)
        if context:
            return {"npc_id":actor.npc_id, "action":choose_creature_action(context), "reason":"ecological_needs"}
        return {"npc_id":actor.npc_id,"action":"hold","reason":"missing_creature_population"}
    if not actor.goals:
        return {"npc_id": actor.npc_id, "action": "hold", "reason": "no_active_goal"}
    return {"npc_id": actor.npc_id, "action": choose_goal_action(actor.goals, actor.resources), "goal": actor.goals[0]}


def choose_goal_action(goals: list[str], resources: int) -> str:
    """Shared pure goal-policy primitive; cognition can override it with situated needs/beliefs."""
    if not goals:
        return "hold"
    primary_goal = goals[0].lower()
    if "protect" in primary_goal or "guard" in primary_goal or "order" in primary_goal:
        return "patrol"
    if "expose" in primary_goal or "investigate" in primary_goal or "find" in primary_goal:
        return "investigate"
    if resources <= 0:
        return "gather_resources"
    if "profit" in primary_goal or "smuggle" in primary_goal or "steal" in primary_goal:
        return "scheme"
    return "pursue_goal"


def governed_epoch_allowed(state: WorldSimulationState, role: str) -> bool:
    epoch = state.autonomous_epoch
    return epoch.get("world_time") != state.world_time or epoch.get(f"{role}_owner") != "baseline"


def validate_and_apply_npc_proposal(
    actor: NPCActor,
    proposal: dict[str, Any],
    state: WorldSimulationState,
) -> WorldEvent | None:
    """Validate an NPC proposal before mutating actor/world state."""
    if actor.status != "active" or actor.last_acted_time >= state.world_time:
        return None
    action = str(proposal.get("action") or "hold")
    actor.next_action = action
    actor.last_acted_time = state.world_time
    if action == "gather_resources":
        actor.resources += 1
        return WorldEvent(
            due_time=state.world_time,
            kind="npc_action",
            title=f"{actor.name} secured supplies",
            detail=f"{actor.name} gathered resources in {actor.location or 'an undisclosed location'}.",
            location=actor.location,
            affected_entities=[actor.npc_id],
            source=f"npc:{actor.npc_id}",
            status="resolved",
            resolved_at=state.world_time,
            discoverable=True,
        )
    if action in ("scheme", "investigate", "patrol", "pursue_goal", "seek_safety", "investigate_claim", "forage", "defend", "flee", "attack"):
        return WorldEvent(
            due_time=state.world_time,
            kind="npc_action",
            title=f"{actor.name} acted ({action})",
            detail=f"{actor.name} took the action {action}.",
            location=actor.location,
            affected_entities=[actor.npc_id],
            source=f"npc:{actor.npc_id}",
            status="resolved",
            resolved_at=state.world_time,
            discoverable=True,
        )
    return None


# ── Faction Intervention (DND-015) ───────────────────────────────────────────

def faction_already_acted(fac: FactionState, world_time: int) -> bool:
    return any(op.last_tick_time >= world_time for op in fac.operations)


def select_faction_operation(fac: FactionState, world_time: int) -> FactionOperation | None:
    """One operation per faction per clock value; stable order across policies."""
    if faction_already_acted(fac, world_time):
        return None
    return next((op for op in sorted(fac.operations, key=lambda o: o.op_id)
                 if op.status == "active"), None)


def apply_faction_step(fac: FactionState, op: FactionOperation, state: WorldSimulationState) -> tuple[str, WorldEvent | None]:
    """Shared canonical progress rule for baseline and governed operations."""
    if op.status != "active" or faction_already_acted(fac, state.world_time):
        return "already_acted_or_inactive", None
    if op.resource_cost < 0 or op.required_progress <= 0:
        return "invalid_operation", None
    op.last_tick_time = state.world_time
    if fac.resources < op.resource_cost:
        op.status = "paused"
        return "paused", WorldEvent(kind="faction_action",title=f"{fac.name} paused {op.label}",
            detail="Insufficient operation resources.",affected_entities=[fac.faction_id,op.op_id],
            source=f"faction:{fac.faction_id}",status="resolved",resolved_at=state.world_time,
            due_time=state.world_time,discoverable=False)
    fac.resources -= op.resource_cost
    op.progress += 1
    if op.progress >= op.required_progress:
        op.status = "completed"
    ev = WorldEvent(
        due_time=state.world_time, kind="faction_action",
        title=f"{fac.name} advanced {op.label} ({op.progress}/{op.required_progress})",
        detail=op.goal, location=op.target, affected_entities=[fac.faction_id, op.op_id],
        source=f"faction:{fac.faction_id}", status="resolved",
        resolved_at=state.world_time, discoverable=op.status == "completed",
    )
    return op.status, ev


def apply_faction_intervention(
    state: WorldSimulationState,
    faction_id: str,
    *,
    standing_delta: int = 0,
    resource_delta: int = 0,
    disrupt_operation: bool = False,
) -> FactionState | None:
    fac = next((f for f in state.faction_states if f.faction_id == faction_id or f.name.lower() == faction_id.lower()), None)
    if fac is None:
        return None
    fac.standing = max(-10, min(10, fac.standing + standing_delta))
    fac.resources = max(0, fac.resources + resource_delta)
    if disrupt_operation:
        for op in fac.operations:
            if op.status == "active":
                op.status = "disrupted"
                state.resolved_events.append(
                    WorldEvent(
                        due_time=state.world_time,
                        kind="faction_action",
                        title=f"Operation disrupted: {op.label}",
                        detail=f"Player intervention halted {fac.name}'s operation '{op.label}'.",
                        affected_entities=[fac.faction_id, op.op_id],
                        source="player_intervention",
                        status="resolved",
                        resolved_at=state.world_time,
                    )
                )
                break
    return fac


# ── Quest Transitions (DND-017) ──────────────────────────────────────────────

_ALLOWED_QUEST_TRANSITIONS: dict[str, set[str]] = {
    "offered": {"discovered", "active", "expired", "superseded"},
    "discovered": {"active", "resolved", "failed", "expired", "superseded"},
    "active": {"resolved", "failed", "expired", "superseded"},
    "resolved": set(),
    "failed": set(),
    "expired": set(),
    "superseded": set(),
}


def transition_quest(
    state: WorldSimulationState,
    quest_id: str,
    new_status: Literal["offered", "discovered", "active", "resolved", "failed", "expired", "superseded"],
    *,
    cause_event_id: str = "",
) -> bool:
    quest = next((q for q in state.quest_records if q.quest_id == quest_id or q.title.lower() == quest_id.lower()), None)
    if quest is None:
        return False
    allowed = _ALLOWED_QUEST_TRANSITIONS.get(quest.status, set())
    if new_status not in allowed:
        return False
    quest.status = new_status
    quest.cause_event_id = cause_event_id or quest.cause_event_id
    if new_status in ("discovered", "active"):
        quest.is_player_visible = True
    state.resolved_events.append(
        WorldEvent(
            due_time=state.world_time,
            kind="quest_transition",
            title=f"Quest {new_status}: {quest.title}",
            detail=f"Transitioned to {new_status}.",
            affected_entities=[quest.quest_id, *quest.related_entities],
            source=cause_event_id or "simulation",
            status="resolved",
            resolved_at=state.world_time,
            discoverable=quest.is_player_visible,
        )
    )
    return True


# ── Bounded Deterministic Scheduler (DND-013, 014, 015, 016, 017) ────────────

def advance_world_time(
    state: WorldSimulationState,
    *,
    minutes: int,
    action_id: str = "",
    clocks: list[DynamicClock] | None = None,
    max_actors_per_tick: int = 8,
    max_events_per_tick: int = 12,
    actor_owner: Literal["baseline", "governed"] = "baseline",
    faction_owner: Literal["baseline", "governed"] = "baseline",
    resolved_sink: list[WorldEvent] | None = None,
) -> dict[str, Any]:
    """Advance in-game time deterministically through ordered simulation phases.

    Idempotent by ``action_id``: retrying the same action returns immediately
    without advancing time, clocks, factions, or NPCs twice.
    """
    from .architecture_observer import observe
    if action_id and action_id in state.processed_action_ids:
        observe("clock", status="skipped", reason="duplicate_action")
        return {"skipped_duplicate": True, "world_time": state.world_time}

    initial_event_ids = {e.event_id for e in state.resolved_events}
    delta = max(0, int(minutes))
    prev_time = state.world_time
    state.world_time += delta
    if delta:
        state.autonomous_epoch = {"world_time":state.world_time, "actor_owner":actor_owner,
                                  "faction_owner":faction_owner, "max_actors_per_tick":max_actors_per_tick}
    observe("clock", minutes=delta, before=prev_time, after=state.world_time)
    if action_id:
        state.processed_action_ids.append(action_id)
        state.processed_action_ids = state.processed_action_ids[-200:]

    resolved_this_tick: list[str] = []
    actors_processed = 0
    factions_progressed: list[str] = []
    clocks_resolved: list[str] = []
    quests_expired: list[str] = []

    # Phase 1: Process due scheduled events up to budget (keep remaining queued!)
    still_pending: list[WorldEvent] = []
    for ev in sorted(state.pending_events, key=lambda e: (e.due_time, e.event_id)):
        if ev.status == "scheduled" and ev.due_time <= state.world_time and len(resolved_this_tick) < max_events_per_tick:
            ev.status = "resolved"
            ev.resolved_at = state.world_time
            state.resolved_events.append(ev)
            resolved_this_tick.append(ev.event_id)
        else:
            still_pending.append(ev)
    state.pending_events = still_pending
    observe("events", resolved=len(resolved_this_tick), pending=len(still_pending))

    # Phase 2: Only the selected authority may mutate actors.
    if delta > 0 and actor_owner == "baseline":
        for actor in sorted(state.npc_actors, key=lambda a: a.npc_id):
            if actors_processed >= max_actors_per_tick:
                break
            if actor.status != "active" or actor.last_acted_time >= state.world_time:
                continue
            proposal = propose_npc_action(actor, state)
            ev = validate_and_apply_npc_proposal(actor, proposal, state)
            if ev is not None:
                state.resolved_events.append(ev)
                resolved_this_tick.append(ev.event_id)
            actors_processed += 1

    observe("npc_policy", status="ok" if delta and actor_owner == "baseline" else "skipped", owner=actor_owner, processed=actors_processed, available=len(state.npc_actors))

    # Phase 3: Only the selected authority may spend resources/progress operations.
    if delta > 0 and faction_owner == "baseline":
        for fac in sorted(state.faction_states, key=lambda f: f.faction_id):
            op = select_faction_operation(fac, state.world_time)
            if op is None:
                continue
            outcome, ev = apply_faction_step(fac, op, state)
            if ev is not None:
                state.resolved_events.append(ev)
                resolved_this_tick.append(ev.event_id)
                if outcome != "paused":
                    factions_progressed.append(f"{fac.name}:{op.label}")

    observe("factions", status="ok" if delta and faction_owner == "baseline" else "skipped", owner=faction_owner, progressed=len(factions_progressed), available=len(state.faction_states))

    # Ecology uses elapsed-time intervals (not number of API calls).
    if delta > 0 and state.ecology:
        from .ecology import tick_world_ecology
        ecology_summary = tick_world_ecology(state.ecology, prev_time, state.world_time, living=state)
        observe("ecology", status="ok" if ecology_summary["intervals_processed"] else "skipped", **ecology_summary)
    else:
        observe("ecology", status="skipped", reason="no_ecology" if not state.ecology else "no_elapsed_time")

    # Phase 4: Resolve triggered threat clocks exactly once
    if clocks:
        for clk in clocks:
            if clk.status == "triggered" or (clk.completed and clk.status == "active"):
                ev = WorldEvent(
                    due_time=state.world_time,
                    kind="clock_consequence",
                    title=f"Consequence: {clk.label}",
                    detail=clk.consequence or f"{clk.label} completed.",
                    affected_entities=[clk.id],
                    source=f"clock:{clk.id}",
                    status="resolved",
                    resolved_at=state.world_time,
                    discoverable=not clk.hidden,
                )
                state.resolved_events.append(ev)
                clk.mark_resolved(world_time=state.world_time, event_id=ev.event_id)
                clocks_resolved.append(clk.id)
                resolved_this_tick.append(ev.event_id)

    # Phase 5: Event-driven quest expiration checks
    for quest in sorted(state.quest_records, key=lambda q: q.quest_id):
        if quest.status in ("offered", "discovered", "active") and quest.deadline_time is not None:
            if state.world_time >= quest.deadline_time:
                if transition_quest(state, quest.quest_id, "expired", cause_event_id=action_id or "world_time"):
                    quests_expired.append(quest.quest_id)

    observe("clocks_quests", clocks_resolved=len(clocks_resolved), quests_expired=len(quests_expired))

    # Capture immutable event snapshots BEFORE the bounded display history is trimmed.
    if resolved_sink is not None:
        resolved_sink.extend(e.model_copy(deep=True) for e in state.resolved_events if e.event_id not in initial_event_ids)
    # Bound resolved event history to avoid unbounded growth
    state.resolved_events = state.resolved_events[-200:]

    summary = {
        "skipped_duplicate": False,
        "prev_time": prev_time,
        "world_time": state.world_time,
        "delta_minutes": delta,
        "events_resolved": resolved_this_tick,
        "events_still_pending": len(state.pending_events),
        "actors_processed": actors_processed,
        "actor_owner": actor_owner,
        "faction_owner": faction_owner,
        "max_actors_per_tick": max_actors_per_tick,
        "factions_progressed": factions_progressed,
        "clocks_resolved": clocks_resolved,
        "quests_expired": quests_expired,
    }
    state.last_tick_summary = summary
    return summary


# ── Grounded Narration Context Builder (DND-018) ─────────────────────────────

def build_grounded_narration_context(
    state: WorldSimulationState,
    *,
    current_location: str,
    recent_limit: int = 5,
) -> str:
    """Build an authoritative grounding block for the narrator.

    - Includes ONLY committed world events at ``current_location`` or global discoverable events.
    - Includes ONLY actor-local knowledge for NPCs present at ``current_location``.
    - Explicitly forbids narration from silently changing HP, items, location, or quest status.
    """
    loc_low = (current_location or "").strip().lower()
    lines: list[str] = [
        f"World Time: {state.world_time} minutes elapsed",
        "GROUNDING RULE: Narrate committed facts and player perception only. Do not grant items, alter HP, teleport, or mark quests complete by text alone.",
    ]

    local_events = [
        ev for ev in reversed(state.resolved_events)
        if ev.discoverable and (not ev.location or ev.location.lower() == loc_low)
    ][:recent_limit]
    if local_events:
        lines.append("Observed/Committed Events Here:")
        for ev in local_events:
            lines.append(f"- {ev.title}: {ev.detail}")

    local_npcs = [
        a for a in state.npc_actors
        if a.status == "active" and a.location.lower() == loc_low
    ]
    if local_npcs:
        lines.append("NPCs Present (actor-local knowledge only — keep hidden motives private):")
        for npc in local_npcs:
            known = ", ".join(npc.knowledge[:4]) if npc.knowledge else "only immediate surroundings"
            lines.append(f"- {npc.name} ({npc.role}): knows [{known}]")

    return "\n".join(lines)
