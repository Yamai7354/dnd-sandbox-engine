"""Isolated acceptance tests for P6 Agent Governance Foundation (DND-039–047)."""

from __future__ import annotations

import pytest
from agent_runtime.budget import CancellationController
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.database import Base
from core.governance import (
    AgentRole,
    CausalRef,
    CommandKind,
    CrossAgentRequest,
    GovernanceSwitches,
    Proposal,
)
from core.governance.gateway import load_outbox, load_receipts
from core.governance.integration import NoesisGovernanceRuntime
from core.governance.kgk_bridge import KGKCapabilityBridge, ProjectionOutboxProcessor
from core.governance.mar_bridge import DeterministicModelSubstitute, UsageLedger
from core.governance.requests import CrossAgentRequestBus
from core.governance.scheduler import BoundedEventDispatcher, load_jobs
from core.living_world import FactionState, WorldEvent, load_living_world, save_living_world
from core.session_store import ensure_session_record


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


def _seed_event(db, cid: str = "camp1", wid: str = "world1") -> None:
    sim = load_living_world(db, cid, wid)
    sim.faction_states.append(FactionState(faction_id="fac_a", name="Guild A", resources=1))
    sim.resolved_events.append(
        WorldEvent(event_id="WEV-1", kind="player_action", title="Dock raided", status="resolved", discoverable=True)
    )
    save_living_world(db, cid, wid, sim, commit=True)
    ensure_session_record(db, cid, wid)


def test_dnd040_rejects_forged_fields_bad_version_and_missing_cause():
    with pytest.raises(ValidationError):
        Proposal(
            proposal_id="P1",
            command=CommandKind.PROPOSE_QUEST,
            target_id="q1",
            expected_revision=0,
            causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
            payload={"role": "director"},  # Forged host-owned field
        )
    with pytest.raises(ValidationError):
        Proposal(
            proposal_id="P2",
            schema_version="9.9",
            command=CommandKind.PROPOSE_QUEST,
            target_id="q1",
            expected_revision=0,
            causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
        )
    with pytest.raises(ValidationError):
        Proposal(
            proposal_id="P3",
            command=CommandKind.PROPOSE_QUEST,
            target_id="q1",
            expected_revision=0,
            causal_refs=(),  # Missing causal ref
        )


def test_dnd041_mar_policy_blocks_narrator_and_tracks_unknown_usage(db):
    _seed_event(db)
    rt = NoesisGovernanceRuntime()
    n_ctx = rt.host_context(db, "camp1", "world1", agent_id="narrator", role=AgentRole.NARRATOR)
    prop = Proposal(
        proposal_id="P-NARR-1",
        command=CommandKind.PROPOSE_QUEST,
        target_id="q_illegal",
        expected_revision=0,
        causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
    )
    res = rt.submit_via_mar(db, n_ctx, prop)
    assert res["accepted"] is False
    assert load_living_world(db, "camp1", "world1").quest_records == []

    # Pre-commit cancellation stops execution
    cancel = CancellationController()
    cancel.cancel()
    q_ctx = rt.host_context(db, "camp1", "world1", agent_id="q_agent", role=AgentRole.QUEST)
    c_res = rt.submit_via_mar(db, q_ctx, prop.model_copy(update={"proposal_id": "P-CANCEL"}), cancellation=cancel)
    assert c_res["accepted"] is False
    assert c_res["status"] == "cancelled"

    # Unknown token/cost usage never coerces to zero
    ledger = UsageLedger()
    ledger.record_model_call(provider="test", model="m", input_tokens=None, output_tokens=None, estimated_cost_usd=None)
    snap = ledger.summary()
    assert snap["input_tokens"] is None
    assert snap["estimated_cost_usd"] is None
    assert snap["has_unknown_usage"] is True


def test_dnd042_idempotency_conflict_stale_and_fault_rollback(db):
    _seed_event(db)
    rt = NoesisGovernanceRuntime()
    q_ctx = rt.host_context(db, "camp1", "world1", agent_id="q_agent", role=AgentRole.QUEST)
    prop = Proposal(
        proposal_id="P-Q1",
        command=CommandKind.PROPOSE_QUEST,
        target_id="q1",
        expected_revision=0,
        causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
        payload={"quest_id": "q1", "title": "First Quest"},
    )
    # Pre-commit failure leaves no state, event, or receipt
    fail_res = rt.gateway.submit(db, q_ctx, prop, inject_failure_before_commit=True)
    assert fail_res["accepted"] is False
    assert ensure_session_record(db, "camp1", "world1").revision == 0
    assert load_living_world(db, "camp1", "world1").quest_records == []
    assert load_receipts(db, "camp1", "world1") == {}

    # Real commit
    ok_res = rt.gateway.submit(db, q_ctx, prop)
    assert ok_res["accepted"] is True
    assert ok_res["revision"] == 1
    assert len(load_outbox(db, "camp1", "world1")) == 1

    # Identical retry returns same receipt
    dup_res = rt.gateway.submit(db, q_ctx, prop)
    assert dup_res["accepted"] is True
    assert dup_res["duplicate"] is True
    assert len(load_living_world(db, "camp1", "world1").quest_records) == 1

    # Reused ID with changed payload is rejected as conflict
    changed = prop.model_copy(update={"payload": {"quest_id": "q1", "title": "Tampered"}})
    conf_res = rt.gateway.submit(db, q_ctx, changed)
    assert conf_res["accepted"] is False
    assert conf_res["status"] == "conflict"

    # Stale revision returns replan context without mutating
    stale = prop.model_copy(update={"proposal_id": "P-STALE", "target_id": "q2", "expected_revision": 0, "payload": {"quest_id": "q2"}})
    st_res = rt.gateway.submit(db, q_ctx, stale)
    assert st_res["accepted"] is False
    assert st_res["status"] == "stale"
    assert st_res["replan_context"]["current_revision"] == 1


def test_dnd043_kgk_scope_isolation_and_outbox_recovery(db):
    _seed_event(db)
    rt = NoesisGovernanceRuntime()
    q_ctx = rt.host_context(db, "camp1", "world1", agent_id="q_agent", role=AgentRole.QUEST)
    rt.gateway.submit(
        db,
        q_ctx,
        Proposal(
            proposal_id="P-PROJ-1",
            command=CommandKind.PROPOSE_QUEST,
            target_id="q_secret",
            expected_revision=0,
            causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
            payload={"quest_id": "q_secret", "title": "Hidden Plot"},
        ),
    )

    bridge = KGKCapabilityBridge()
    proc = ProjectionOutboxProcessor(bridge)

    # Simulated failure leaves entry retryable
    r1 = proc.drain(db, "camp1", "world1", fail_next=1)
    assert r1["failed"] == 1
    assert r1["projected"] == 0

    # Recovery succeeds idempotently
    r2 = proc.drain(db, "camp1", "world1")
    assert r2["projected"] == 1
    r3 = proc.drain(db, "camp1", "world1")
    assert r3["projected"] == 0

    # Actor cannot read world or campaign secret namespaces (blocks inheritance leak)
    actor_ctx = rt.host_context(db, "camp1", "world1", agent_id="npc_1", role=AgentRole.ACTOR)
    with pytest.raises(PermissionError):
        bridge.query_facts(actor_ctx, "dnd:campaign:camp1")
    with pytest.raises(PermissionError):
        bridge.query_facts(actor_ctx, "dnd:world:world1")
    with pytest.raises(PermissionError):
        bridge.query_facts(actor_ctx, "dnd:npc:camp1:npc_2")


def test_dnd044_dnd045_scheduler_and_cross_agent_requests(db):
    _seed_event(db)
    sw = GovernanceSwitches(mode="deterministic", max_actions_per_turn=1, max_calls_per_turn=1, max_causal_depth=2)
    disp = BoundedEventDispatcher(switches=sw)
    ev = WorldEvent(event_id="WEV-E1", kind="player_action", title="Alarm", status="resolved")

    created = disp.enqueue_from_event(
        db, "camp1", "world1", ev,
        subscribers=[("agent_low", AgentRole.QUEST, 0.3), ("agent_high", AgentRole.FACTION, 0.9)],
    )
    assert len(created) == 2
    # Duplicate enqueue produces zero duplicate jobs
    dup = disp.enqueue_from_event(db, "camp1", "world1", ev, subscribers=[("agent_high", AgentRole.FACTION, 0.9)])
    assert dup == []

    selected, deferred = disp.select_batch(db, "camp1", "world1")
    assert [j.agent_id for j in selected] == ["agent_high"]
    assert [j.agent_id for j in deferred] == ["agent_low"]
    assert deferred[0].age_turns == 1

    # Cross-agent requests: duplicate, cycle, expiry, depth, receiver authority
    bus = CrossAgentRequestBus(max_depth=2)
    req = CrossAgentRequest(
        request_id="REQ-1",
        source_agent_id="story",
        source_role=AgentRole.STORY,
        target_role=AgentRole.QUEST,
        target_entity_id="q1",
        requested_command=CommandKind.PROPOSE_QUEST,
        causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
        expected_revision=0,
        expires_at_time=10,
    )
    assert bus.submit(db, "camp1", "world1", req, current_world_time=0).status == "pending"
    assert bus.submit(db, "camp1", "world1", req, current_world_time=0).status == "duplicate"
    assert bus.submit(
        db, "camp1", "world1",
        req.model_copy(update={"request_id": "REQ-CYC", "lineage": ("quest:q1",)}),
        current_world_time=0,
    ).status == "cycle"
    assert bus.submit(
        db, "camp1", "world1",
        req.model_copy(update={"request_id": "REQ-EXP", "expires_at_time": 1}),
        current_world_time=5,
    ).status == "expired"
    assert bus.submit(
        db, "camp1", "world1",
        req.model_copy(update={"request_id": "REQ-DEPTH", "depth": 3}),
        current_world_time=0,
    ).status == "depth_exceeded"
    # Wrong receiver rejected
    accepted = bus.accept_as_receiver(db, "camp1", "world1", "REQ-1", receiver_role=AgentRole.FACTION, current_revision=0, current_world_time=0)
    assert accepted is not None and accepted.status == "rejected"


def test_dnd046_dnd047_vertical_slice_and_branch_invalidation(db):
    _seed_event(db)
    rt = NoesisGovernanceRuntime()
    f_ctx = rt.host_context(db, "camp1", "world1", agent_id="fac_a", role=AgentRole.FACTION, assigned_entity_ids=frozenset({"fac_a"}))
    # First operation succeeds (costs 1 of 1 resource)
    r1 = rt.submit_via_mar(
        db, f_ctx,
        Proposal(
            proposal_id="P-OP1",
            command=CommandKind.PROPOSE_OPERATION,
            target_id="fac_a",
            expected_revision=0,
            causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
            payload={"op_id": "op1", "label": "Raid", "resource_cost": 1},
        ),
    )
    assert r1["accepted"] is True
    # Second operation fails due to resource scarcity (cannot invent resources)
    r2 = rt.submit_via_mar(
        db, f_ctx,
        Proposal(
            proposal_id="P-OP2",
            command=CommandKind.PROPOSE_OPERATION,
            target_id="fac_a",
            expected_revision=1,
            causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
            payload={"op_id": "op2", "label": "Second Raid", "resource_cost": 1},
        ),
    )
    assert r2["accepted"] is False
    assert "insufficient_resources" in r2["reason"]

    # Branch boundary invalidates old host_ctx
    new_gen = rt.advance_branch_boundary(db, "camp1", "world1")
    assert new_gen == 1
    stale_branch = rt.submit_via_mar(
        db, f_ctx,
        Proposal(
            proposal_id="P-OLD-BRANCH",
            command=CommandKind.ADJUST_FACTION_RELATION,
            target_id="fac_a",
            expected_revision=1,
            causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-1"),),
            payload={"standing_delta": 1},
        ),
    )
    assert stale_branch["accepted"] is False
    assert stale_branch["status"] == "stale"
