"""Integrated Noesis governance runtime & replayable showcase runner (P9: DND-058–059).

Wires contracts, MAR ToolBus/PolicyEngine, WorldTransactionGateway, KGKCapabilityBridge,
ProjectionOutboxProcessor, BoundedEventDispatcher, CrossAgentRequestBus, domain agents,
actor cognition, and creative jurisdiction behind explicit ``GovernanceSwitches``.
"""

from __future__ import annotations

from typing import Any

from ..living_world import FactionState, NPCActor, QuestRecord, WorldEvent, WorldSimulationState, load_living_world, save_living_world
from ..session_store import (
    bump_branch_generation,
    bump_revision,
    ensure_session_record,
    scoped_get,
    scoped_set,
)
from .cognition import (
    ActorActivity,
    DeterministicActorReasoner,
    adapt_from_experience,
    assign_tier,
    build_actor_context,
    compute_actor_pressure,
    load_activities,
    load_cognition_profiles,
    migrate_npc_to_profile,
    perceive_event,
    save_activities,
    save_cognition_profiles,
)
from .contracts import (
    AgentRole,
    CausalRef,
    CommandKind,
    HostContext,
    Proposal,
    build_default_contracts,
)
from .domain_agents import NarratorGuard, register_domain_handlers
from .gateway import WorldTransactionGateway, invalidate_branch_outbox
from .jurisdiction import CreativeJurisdictionGuard
from .kgk_bridge import KGKCapabilityBridge, ProjectionOutboxProcessor
from .mar_bridge import DeterministicModelSubstitute, GovernedMARBridge, UsageLedger
from .requests import CrossAgentRequestBus, invalidate_branch_requests
from .scheduler import BoundedEventDispatcher, invalidate_branch_jobs
from .switches import GovernanceSwitches

_SWITCHES_KEY = "governance_switches"


def load_switches(db, campaign_id: str, world_id: str) -> GovernanceSwitches:
    raw = scoped_get(db, campaign_id, world_id, _SWITCHES_KEY, None)
    if isinstance(raw, dict):
        try:
            return GovernanceSwitches.model_validate(raw)
        except Exception:
            pass
    return GovernanceSwitches()


def save_switches(db, campaign_id: str, world_id: str, switches: GovernanceSwitches, *, commit: bool = True) -> None:
    scoped_set(db, campaign_id, world_id, _SWITCHES_KEY, switches.model_dump(), commit=commit)


class NoesisGovernanceRuntime:
    """Facade uniting P6–P9 governed agent infrastructure with zero implicit cloud calls."""

    def __init__(
        self,
        *,
        switches: GovernanceSwitches | None = None,
        memory_scope: Any | None = None,
        substitute: DeterministicModelSubstitute | None = None,
    ) -> None:
        self.switches = switches or GovernanceSwitches()
        self.contracts = build_default_contracts()
        self.usage_ledger = UsageLedger()
        self.substitute = substitute or DeterministicModelSubstitute()
        self.gateway = WorldTransactionGateway(contracts=self.contracts)
        register_domain_handlers(self.gateway)
        self.kgk_bridge = KGKCapabilityBridge(memory_scope=memory_scope)
        self.outbox_processor = ProjectionOutboxProcessor(self.kgk_bridge)
        self.dispatcher = BoundedEventDispatcher(switches=self.switches)
        self.request_bus = CrossAgentRequestBus(max_depth=self.switches.max_causal_depth)
        self.jurisdiction = CreativeJurisdictionGuard()
        self.reasoner = DeterministicActorReasoner()
        self._active_db: Any = None

    def _make_mar_bridge(self, db) -> GovernedMARBridge:
        return GovernedMARBridge(
            contracts=self.contracts,
            mutation_executor=lambda hctx, prop: self.gateway.submit(db, hctx, prop),
            usage_ledger=self.usage_ledger,
        )

    def host_context(
        self,
        db,
        campaign_id: str,
        world_id: str,
        *,
        agent_id: str,
        role: AgentRole,
        assigned_entity_ids: frozenset[str] = frozenset(),
    ) -> HostContext:
        rec = ensure_session_record(db, campaign_id, world_id)
        contract = self.contracts[role]
        return HostContext(
            agent_id=agent_id,
            role=role,
            campaign_id=campaign_id,
            world_id=world_id,
            branch_generation=rec.branch_generation,
            assigned_entity_ids=assigned_entity_ids,
            read_scopes=frozenset(contract.read_scopes),
            allowed_commands=contract.allowed_commands,
            max_calls=contract.max_calls_per_run,
            max_tokens=contract.max_tokens_per_run,
            mode=self.switches.effective_mode(role.value),
        )

    def submit_via_mar(
        self,
        db,
        host_ctx: HostContext,
        proposal: Proposal,
        *,
        cancellation=None,
    ) -> dict[str, Any]:
        bridge = self._make_mar_bridge(db)
        return bridge.execute_proposal(
            host_ctx,
            proposal,
            cancellation=cancellation,
            receipt_lookup=lambda pid: (
                r.model_dump()
                if (r := self.gateway.get_receipt(db, host_ctx.campaign_id, host_ctx.world_id, pid)) is not None
                else None
            ),
        )

    def advance_branch_boundary(self, db, campaign_id: str, world_id: str) -> int:
        """Advance branch generation on undo/restore/reset and invalidate stale pending work."""
        new_gen = bump_branch_generation(db, campaign_id, world_id, commit=False)
        invalidate_branch_jobs(db, campaign_id, world_id, new_gen, commit=False)
        invalidate_branch_requests(db, campaign_id, world_id, new_gen, commit=False)
        invalidate_branch_outbox(db, campaign_id, world_id, new_gen, commit=False)
        db.commit()
        return new_gen

    def player_safe_view(
        self,
        db,
        campaign_id: str,
        world_id: str,
        *,
        discovered_locations: set[str] | None = None,
        discovered_npcs: set[str] | None = None,
        forbidden_tokens: set[str] | None = None,
    ) -> dict[str, Any]:
        sim = load_living_world(db, campaign_id, world_id)
        return NarratorGuard.build_player_safe_view(
            sim,
            discovered_locations=discovered_locations,
            discovered_npcs=discovered_npcs,
            forbidden_tokens=forbidden_tokens,
        )

    def drain_projections(self, db, campaign_id: str, world_id: str, *, fail_next: int = 0) -> dict[str, Any]:
        rec = ensure_session_record(db, campaign_id, world_id)
        return self.outbox_processor.drain(
            db,
            campaign_id,
            world_id,
            branch_generation=rec.branch_generation,
            fail_next=fail_next,
        )

    def status_report(self, db, campaign_id: str, world_id: str) -> dict[str, Any]:
        rec = ensure_session_record(db, campaign_id, world_id)
        return {
            "campaign_id": rec.campaign_id,
            "world_id": rec.world_id,
            "revision": rec.revision,
            "branch_generation": rec.branch_generation,
            "world_time": rec.world_time,
            "switches": self.switches.model_dump(),
            "usage": self.usage_ledger.summary(),
        }


def seed_showcase_world(db, campaign_id: str, world_id: str, *, seed: int = 2026) -> WorldSimulationState:
    """Seed an isolated Stoneglass-compatible showcase scenario (never touches live saves)."""
    sim = WorldSimulationState(
        world_time=0,
        rng_seed=seed,
        npc_actors=[
            NPCActor(npc_id="npc_mara", name="Mara Kell", role="harbor_factor", location="stoneglass_dock", faction="fac_merchants", goals=["recover missing manifest"]),
            NPCActor(npc_id="npc_kestrel", name="Kestrel", role="creature:intelligent_creature", location="basalt_cove", goals=["guard nesting cove"]),
        ],
        faction_states=[
            FactionState(faction_id="fac_merchants", name="Glass Quay Guild", goal="secure trade route", resources=3),
            FactionState(faction_id="fac_lantern", name="Lantern Compact", goal="claim salvage rights", resources=2),
        ],
        quest_records=[],
    )
    save_living_world(db, campaign_id, world_id, sim, commit=True)
    ensure_session_record(db, campaign_id, world_id, label="Noesis Intelligent World Showcase")
    return sim


def run_showcase_branch(
    db,
    campaign_id: str,
    world_id: str,
    *,
    branch: str,
    switches: GovernanceSwitches | None = None,
) -> dict[str, Any]:
    """Run one deterministic showcase branch (``ally_merchants`` or ``ignore_quest``)."""
    rt = NoesisGovernanceRuntime(switches=switches or GovernanceSwitches.deterministic_only())
    sim = seed_showcase_world(db, campaign_id, world_id)
    rec = ensure_session_record(db, campaign_id, world_id)

    # Initial committed event
    seed_ev = WorldEvent(
        event_id="WEV-SEED-SHIPS",
        due_time=0,
        kind="player_action",
        title="Beacon went dark at Basalt Cove",
        location="stoneglass_dock",
        affected_entities=["npc_mara", "fac_merchants", "fac_lantern"],
        source="showcase_seed",
        status="resolved",
        resolved_at=0,
        discoverable=True,
    )
    sim.resolved_events.append(seed_ev)
    save_living_world(db, campaign_id, world_id, sim, commit=True)

    # Quest Agent proposes private opportunity
    q_ctx = rt.host_context(db, campaign_id, world_id, agent_id="quest_mgr", role=AgentRole.QUEST)
    q_res = rt.submit_via_mar(
        db,
        q_ctx,
        Proposal(
            proposal_id="P-QST-SHIPS",
            command=CommandKind.PROPOSE_QUEST,
            target_id="qst_ships",
            expected_revision=ensure_session_record(db, campaign_id, world_id).revision,
            causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-SEED-SHIPS"),),
            payload={"quest_id": "qst_ships", "title": "The Missing Ships", "related_entities": ["fac_merchants"]},
        ),
    )

    # Faction competes for scarce salvage beacon
    f_ctx = rt.host_context(db, campaign_id, world_id, agent_id="fac_merchants", role=AgentRole.FACTION, assigned_entity_ids=frozenset({"fac_merchants"}))
    f_res = rt.submit_via_mar(
        db,
        f_ctx,
        Proposal(
            proposal_id="P-FAC-SALVAGE",
            command=CommandKind.PROPOSE_OPERATION,
            target_id="fac_merchants",
            expected_revision=ensure_session_record(db, campaign_id, world_id).revision,
            causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-SEED-SHIPS"),),
            payload={"op_id": "op_salvage", "label": "Claim Salvage Beacon", "resource_cost": 1, "scarce_item_id": "beacon_core"},
        ),
    )

    # Divergent branch decision
    if branch == "ally_merchants":
        q2_ctx = rt.host_context(db, campaign_id, world_id, agent_id="quest_mgr", role=AgentRole.QUEST)
        rt.submit_via_mar(
            db,
            q2_ctx,
            Proposal(
                proposal_id="P-QST-DISC",
                command=CommandKind.TRANSITION_QUEST,
                target_id="qst_ships",
                expected_revision=ensure_session_record(db, campaign_id, world_id).revision,
                causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-SEED-SHIPS"),),
                payload={"new_status": "discovered"},
            ),
        )
        branch_summary = "player_investigated_and_allied_merchants"
    else:
        # Player ignores quest; off-screen faction advances operation
        f2_ctx = rt.host_context(db, campaign_id, world_id, agent_id="fac_merchants", role=AgentRole.FACTION, assigned_entity_ids=frozenset({"fac_merchants"}))
        rt.submit_via_mar(
            db,
            f2_ctx,
            Proposal(
                proposal_id="P-FAC-ADV-1",
                command=CommandKind.ADVANCE_OPERATION,
                target_id="fac_merchants",
                expected_revision=ensure_session_record(db, campaign_id, world_id).revision,
                causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-FAC-op_salvage"),),
                payload={"op_id": "op_salvage", "progress_delta": 2},
            ),
        )
        branch_summary = "player_ignored_quest_faction_completed_offscreen"

    # Individual actor cognition update
    profiles = {a.npc_id: migrate_npc_to_profile(a, kind="intelligent_creature" if "creature" in a.role else "humanoid") for a in load_living_world(db, campaign_id, world_id).npc_actors}
    perceive_event(profiles["npc_mara"], "stoneglass_dock", seed_ev, world_time=0, use_subjective_knowledge=rt.switches.use_subjective_knowledge)
    pressure = compute_actor_pressure(profiles["npc_mara"], has_new_evidence=bool(profiles["npc_mara"].beliefs.claims))
    profiles["npc_mara"].tier = assign_tier(
        pressure,
        active_threshold=rt.switches.active_pressure_threshold,
        prominent_threshold=rt.switches.prominent_pressure_threshold,
        adaptive=rt.switches.use_adaptive_activation,
    )
    mara_decision = rt.reasoner.reason(build_actor_context(profiles["npc_mara"]), pressure)
    if branch == "ally_merchants":
        adapt_from_experience(profiles["npc_mara"], target_id="player", disposition_delta=0.2, routine="trust_player_dock")
    save_cognition_profiles(db, campaign_id, world_id, profiles, commit=True)

    proj = rt.drain_projections(db, campaign_id, world_id)
    final_sim = load_living_world(db, campaign_id, world_id)
    safe = rt.player_safe_view(db, campaign_id, world_id, discovered_locations={"stoneglass_dock"})
    return {
        "branch": branch,
        "summary": branch_summary,
        "revision": ensure_session_record(db, campaign_id, world_id).revision,
        "quest_accepted": q_res["accepted"],
        "faction_accepted": f_res["accepted"],
        "quest_status": final_sim.quest_records[0].status if final_sim.quest_records else None,
        "quest_visible_to_player": final_sim.quest_records[0].is_player_visible if final_sim.quest_records else False,
        "faction_op_status": final_sim.faction_states[0].operations[0].status if final_sim.faction_states[0].operations else None,
        "mara_tier": profiles["npc_mara"].tier,
        "mara_action": mara_decision["action"],
        "mara_player_disposition": profiles["npc_mara"].dispositions.get("player", 0.0),
        "projected_count": proj["projected"],
        "player_safe_quest_count": len(safe["quests"]),
        "usage": rt.usage_ledger.summary(),
    }
