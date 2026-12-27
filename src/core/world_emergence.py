"""Deterministic World Emergence systems (P5: DND-031 through DND-037).

Zero per-entity cloud LLM calls: all history epochs, detail materialization,
entity lifecycle tracking, subjective belief revision, rumor propagation,
simulation tiering, and opportunity derivation run deterministically from
persisted state and seeds.
"""

from __future__ import annotations

import random
import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from .living_world import NPCActor, QuestRecord, WorldSimulationState
from .world_blueprint import BlueprintLocation, WorldBlueprint, stable_id


# ── DND-031: Bounded Pre-Play History ────────────────────────────────────────

class HistoryEvent(BaseModel):
    event_id: str
    epoch: int
    kind: Literal["production", "shortage", "faction_move", "crisis", "treaty"]
    title: str
    detail: str = ""
    cause_event_id: str = ""
    affected_ids: list[str] = Field(default_factory=list)


class PreplayHistoryResult(BaseModel):
    world_id: str
    seed: int
    epochs_run: int
    events: list[HistoryEvent] = Field(default_factory=list)
    faction_resource_deltas: dict[str, int] = Field(default_factory=dict)
    initial_claims: list[str] = Field(default_factory=list)


def simulate_preplay_history(
    blueprint: WorldBlueprint,
    *,
    epochs: int = 3,
    seed: int | None = None,
) -> PreplayHistoryResult:
    """Run deterministic abstract pre-play history distinct from campaign ``world_time``."""
    h_seed = blueprint.seed if seed is None else int(seed)
    rng = random.Random(f"history:{h_seed}:{blueprint.world_id}")
    capped_epochs = max(0, min(12, int(epochs)))
    events: list[HistoryEvent] = []
    deltas: dict[str, int] = {f.faction_id: 0 for f in blueprint.factions}
    claims: list[str] = []
    prev_id = ""

    for ep in range(1, capped_epochs + 1):
        if blueprint.factions:
            fac = blueprint.factions[rng.randrange(len(blueprint.factions))]
            change = rng.choice([-1, 1])
            deltas[fac.faction_id] = deltas.get(fac.faction_id, 0) + change
            kind: Literal["production", "shortage", "faction_move", "crisis", "treaty"] = (
                "shortage" if change < 0 else "production"
            )
            ev_id = stable_id("HIS", h_seed, f"ep:{ep}:{fac.faction_id}")
            title = f"Epoch {ep}: {fac.name} {'faced supply loss' if change < 0 else 'built reserves'}"
            events.append(
                HistoryEvent(
                    event_id=ev_id,
                    epoch=ep,
                    kind=kind,
                    title=title,
                    detail=f"Resource delta {change:+d} prior to campaign start.",
                    cause_event_id=prev_id,
                    affected_ids=[fac.faction_id],
                )
            )
            claims.append(f"Historical report: {title}")
            prev_id = ev_id

    return PreplayHistoryResult(
        world_id=blueprint.world_id,
        seed=h_seed,
        epochs_run=capped_epochs,
        events=events,
        faction_resource_deltas=deltas,
        initial_claims=claims,
    )


# ── DND-032: Hierarchical Materialization Manifest ───────────────────────────

class MaterializedDetail(BaseModel):
    location_id: str
    child_ids: list[str] = Field(default_factory=list)
    features: list[str] = Field(default_factory=list)
    seed: int = 0


class MaterializationManifest(BaseModel):
    entries: dict[str, MaterializedDetail] = Field(default_factory=dict)


def materialize_location_detail(
    blueprint: WorldBlueprint,
    manifest: MaterializationManifest,
    location_id: str,
) -> MaterializedDetail:
    """Idempotently expand an unmaterialized location without rewriting existing canon."""
    if location_id in manifest.entries:
        return manifest.entries[location_id]

    loc = next((l for l in blueprint.locations if l.location_id == location_id), None)
    if loc is None:
        raise ValueError(f"Unknown location_id '{location_id}'.")

    rng = random.Random(f"mat:{blueprint.seed}:{location_id}")
    child_a = stable_id("LOC", blueprint.seed, f"{location_id}:sub0")
    child_b = stable_id("LOC", blueprint.seed, f"{location_id}:sub1")
    features = [
        f"{loc.climate.title()} {rng.choice(['corridor', 'courtyard', 'alcove'])}",
        f"Local trace of {rng.choice(['recent passage', 'old repairs', 'stored tools'])}",
    ]
    detail = MaterializedDetail(
        location_id=location_id,
        child_ids=[child_a, child_b],
        features=features,
        seed=blueprint.seed,
    )
    loc.is_materialized = True
    manifest.entries[location_id] = detail
    return detail


# ── DND-033: Entity Lifecycle & Provenance ───────────────────────────────────

class EntityLifecycleEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: f"LCE-{uuid.uuid4().hex[:8].upper()}")
    entity_id: str
    event_type: Literal["created", "transferred", "moved", "modified", "damaged", "retired"]
    from_owner: str = ""
    to_owner: str = ""
    revision: int = 0
    cause_event_id: str = ""
    detail: str = ""
    ts: int = Field(default_factory=lambda: int(time.time()))


class EntityLifecycleLog(BaseModel):
    owners: dict[str, str] = Field(default_factory=dict)
    retired: list[str] = Field(default_factory=list)
    events: list[EntityLifecycleEvent] = Field(default_factory=list)
    processed_event_ids: list[str] = Field(default_factory=list)

    def is_active(self, entity_id: str) -> bool:
        return entity_id not in self.retired

    def transfer(
        self,
        entity_id: str,
        *,
        to_owner: str,
        revision: int = 0,
        event_id: str = "",
        cause_event_id: str = "",
    ) -> bool:
        if not self.is_active(entity_id):
            return False
        if event_id and event_id in self.processed_event_ids:
            return False
        prev = self.owners.get(entity_id, "")
        self.owners[entity_id] = to_owner
        eid = event_id or f"LCE-{uuid.uuid4().hex[:8].upper()}"
        self.events.append(
            EntityLifecycleEvent(
                event_id=eid,
                entity_id=entity_id,
                event_type="transferred",
                from_owner=prev,
                to_owner=to_owner,
                revision=revision,
                cause_event_id=cause_event_id,
            )
        )
        if event_id:
            self.processed_event_ids.append(event_id)
        return True

    def retire(
        self,
        entity_id: str,
        *,
        reason: str = "destroyed",
        revision: int = 0,
        cause_event_id: str = "",
    ) -> bool:
        if entity_id in self.retired:
            return False
        self.retired.append(entity_id)
        self.events.append(
            EntityLifecycleEvent(
                entity_id=entity_id,
                event_type="retired",
                from_owner=self.owners.get(entity_id, ""),
                revision=revision,
                cause_event_id=cause_event_id,
                detail=reason,
            )
        )
        return True

    def history_for(self, entity_id: str) -> list[EntityLifecycleEvent]:
        return [e for e in self.events if e.entity_id == entity_id]


# ── DND-034 & DND-035: Subjective Claims, Beliefs & Propagation ──────────────

class SubjectiveClaim(BaseModel):
    claim_id: str = Field(default_factory=lambda: f"CLM-{uuid.uuid4().hex[:8].upper()}")
    owner_actor_id: str
    subject_id: str
    statement: str
    source_kind: Literal["direct", "hearsay", "legacy"] = "direct"
    source_actor_id: str = ""
    source_event_id: str = ""
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    acquired_time: int = 0
    revision: int = 1
    is_current: bool = True
    supersedes_claim_id: str = ""
    dedupe_key: str = ""


class BeliefStore(BaseModel):
    claims: list[SubjectiveClaim] = Field(default_factory=list)

    def record_claim(self, claim: SubjectiveClaim) -> bool:
        dk = claim.dedupe_key or f"{claim.owner_actor_id}|{claim.subject_id}|{claim.statement.strip().lower()}"
        if any(c.dedupe_key == dk and c.is_current for c in self.claims):
            return False
        claim.dedupe_key = dk
        self.claims.append(claim)
        return True

    def revise_claim(
        self,
        *,
        owner_actor_id: str,
        old_claim_id: str,
        new_statement: str,
        source_kind: Literal["direct", "hearsay", "legacy"] = "direct",
        source_event_id: str = "",
        confidence: float = 0.9,
        acquired_time: int = 0,
    ) -> SubjectiveClaim | None:
        old = next((c for c in self.claims if c.claim_id == old_claim_id and c.owner_actor_id == owner_actor_id), None)
        if old is None:
            return None
        old.is_current = False
        new_claim = SubjectiveClaim(
            owner_actor_id=owner_actor_id,
            subject_id=old.subject_id,
            statement=new_statement,
            source_kind=source_kind,
            source_event_id=source_event_id,
            confidence=confidence,
            acquired_time=acquired_time,
            revision=old.revision + 1,
            is_current=True,
            supersedes_claim_id=old.claim_id,
        )
        new_claim.dedupe_key = f"{owner_actor_id}|{old.subject_id}|{new_statement.strip().lower()}"
        self.claims.append(new_claim)
        return new_claim

    def active_claims_for(self, actor_id: str) -> list[SubjectiveClaim]:
        return [c for c in self.claims if c.owner_actor_id == actor_id and c.is_current]

    def migrate_legacy_strings(self, actor_id: str, items: list[str]) -> int:
        added = 0
        for s in items:
            if self.record_claim(
                SubjectiveClaim(
                    owner_actor_id=actor_id,
                    subject_id="legacy",
                    statement=s,
                    source_kind="legacy",
                    confidence=0.5,
                )
            ):
                added += 1
        return added


def propagate_claim(
    store: BeliefStore,
    *,
    claim_id: str,
    from_actor_id: str,
    to_actor_id: str,
    connected: bool,
    trust: float = 0.7,
    current_time: int = 0,
    distort: bool = False,
) -> SubjectiveClaim | None:
    """Propagate a claim only across a valid connection, applying trust & deduplication."""
    if not connected:
        return None
    src = next((c for c in store.claims if c.claim_id == claim_id and c.owner_actor_id == from_actor_id and c.is_current), None)
    if src is None:
        return None
    text = f"Rumor: {src.statement}" if distort else src.statement
    conf = round(max(0.1, min(1.0, src.confidence * max(0.2, min(1.0, trust)))), 2)
    received = SubjectiveClaim(
        owner_actor_id=to_actor_id,
        subject_id=src.subject_id,
        statement=text,
        source_kind="hearsay",
        source_actor_id=from_actor_id,
        source_event_id=src.source_event_id,
        confidence=conf,
        acquired_time=current_time,
        dedupe_key=f"{to_actor_id}|{src.subject_id}|{text.strip().lower()}",
    )
    if not store.record_claim(received):
        return None
    return received


# ── DND-036: Adaptive Actor Simulation Depth ─────────────────────────────────

SimulationTier = Literal["prominent", "active", "background", "dormant"]


def assign_simulation_tiers(
    actors: list[NPCActor],
    *,
    player_location: str,
    max_active: int = 4,
) -> dict[str, SimulationTier]:
    """Assign simulation depth tiers deterministically by locality and budget."""
    loc_low = (player_location or "").strip().lower()
    tiers: dict[str, SimulationTier] = {}
    active_used = 0
    for actor in sorted(actors, key=lambda a: (0 if a.location.lower() == loc_low else 1, a.npc_id)):
        if actor.status != "active":
            tiers[actor.npc_id] = "dormant"
        elif actor.location.lower() == loc_low and active_used < max_active:
            tiers[actor.npc_id] = "prominent"
            active_used += 1
        elif active_used < max_active:
            tiers[actor.npc_id] = "active"
            active_used += 1
        else:
            tiers[actor.npc_id] = "background"
    return tiers


# ── DND-037: Emergent Opportunity Derivation ─────────────────────────────────

def derive_opportunities_from_state(
    state: WorldSimulationState,
    beliefs: BeliefStore,
    *,
    current_location: str,
) -> list[QuestRecord]:
    """Derive optional story opportunities from committed faction scarcity & local events."""
    opportunities: list[QuestRecord] = []
    existing_ids = {q.quest_id for q in state.quest_records}

    for fac in state.faction_states:
        if fac.resources <= 1:
            qid = stable_id("OPP", state.rng_seed, f"res:{fac.faction_id}")
            if qid not in existing_ids:
                opportunities.append(
                    QuestRecord(
                        quest_id=qid,
                        title=f"Supply Run for {fac.name}",
                        kind="opportunity",
                        summary=f"{fac.name} is critically low on resources.",
                        status="offered",
                        deadline_time=state.world_time + 120,
                        related_entities=[fac.faction_id],
                        cause_event_id=f"scarcity:{fac.faction_id}",
                        is_player_visible=False,
                    )
                )

    loc_low = (current_location or "").strip().lower()
    for ev in state.resolved_events[-10:]:
        if ev.discoverable and ev.location.lower() == loc_low and ev.kind in ("faction_action", "clock_consequence"):
            qid = stable_id("OPP", state.rng_seed, f"ev:{ev.event_id}")
            if qid not in existing_ids:
                opportunities.append(
                    QuestRecord(
                        quest_id=qid,
                        title=f"Investigate: {ev.title}",
                        kind="opportunity",
                        summary=ev.detail,
                        status="offered",
                        related_entities=list(ev.affected_entities),
                        cause_event_id=ev.event_id,
                        is_player_visible=False,
                    )
                )
    return opportunities
