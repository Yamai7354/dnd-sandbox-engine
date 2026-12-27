"""Isolated acceptance tests for P7 Creative Domain Agents (DND-048–052)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.database import Base
from core.governance import AgentRole, CausalRef, CommandKind, Proposal
from core.governance.domain_agents import load_story_threads
from core.governance.integration import NoesisGovernanceRuntime
from core.living_world import FactionState, load_living_world, save_living_world
from core.session_store import ensure_session_record, scoped_get


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    sim = load_living_world(session, "c", "w")
    sim.faction_states = [
        FactionState(faction_id="fac_1", name="One", resources=3),
        FactionState(faction_id="fac_2", name="Two", resources=3),
    ]
    save_living_world(session, "c", "w", sim, commit=True)
    ensure_session_record(session, "c", "w")
    yield session
    session.close()


def test_dnd048_quest_rumor_guard_and_single_reward(db):
    rt = NoesisGovernanceRuntime()
    q_ctx = rt.host_context(db, "c", "w", agent_id="q", role=AgentRole.QUEST)
    assert rt.submit_via_mar(
        db, q_ctx,
        Proposal(
            proposal_id="PQ1", command=CommandKind.PROPOSE_QUEST, target_id="q1", expected_revision=0,
            causal_refs=(CausalRef(ref_kind="event", ref_id="E1"),),
            payload={"quest_id": "q1", "title": "Lost Relic"},
        ),
    )["accepted"]
    # Hidden until discovered
    assert rt.player_safe_view(db, "c", "w")["quests"] == []
    # Discover + try completing from rumor (must fail)
    rt.submit_via_mar(db, q_ctx, Proposal(proposal_id="PQ2", command=CommandKind.TRANSITION_QUEST, target_id="q1", expected_revision=1, causal_refs=(CausalRef(ref_kind="event", ref_id="E2"),), payload={"new_status": "discovered"}))
    bad = rt.submit_via_mar(db, q_ctx, Proposal(proposal_id="PQ3", command=CommandKind.TRANSITION_QUEST, target_id="q1", expected_revision=2, causal_refs=(CausalRef(ref_kind="claim", ref_id="C1"),), payload={"new_status": "resolved", "evidence_kind": "rumor"}))
    assert bad["accepted"] is False
    # Valid resolution + reward once
    rt.submit_via_mar(db, q_ctx, Proposal(proposal_id="PQ4", command=CommandKind.TRANSITION_QUEST, target_id="q1", expected_revision=2, causal_refs=(CausalRef(ref_kind="event", ref_id="E3"),), payload={"new_status": "resolved"}))
    assert rt.submit_via_mar(db, q_ctx, Proposal(proposal_id="PQ5", command=CommandKind.REWARD_QUEST, target_id="q1", expected_revision=3, causal_refs=(CausalRef(ref_kind="event", ref_id="E3"),), payload={"gold": 50}))["accepted"]
    dup_rew = rt.submit_via_mar(db, q_ctx, Proposal(proposal_id="PQ6", command=CommandKind.REWARD_QUEST, target_id="q1", expected_revision=4, causal_refs=(CausalRef(ref_kind="event", ref_id="E3"),), payload={"gold": 50}))
    assert dup_rew["accepted"] is False
    assert scoped_get(db, "c", "w", "player_gold", 0) == 50


def test_dnd049_faction_scarce_item_competition(db):
    rt = NoesisGovernanceRuntime()
    f1 = rt.host_context(db, "c", "w", agent_id="fac_1", role=AgentRole.FACTION, assigned_entity_ids=frozenset({"fac_1"}))
    f2 = rt.host_context(db, "c", "w", agent_id="fac_2", role=AgentRole.FACTION, assigned_entity_ids=frozenset({"fac_2"}))
    assert rt.submit_via_mar(
        db, f1,
        Proposal(proposal_id="PF1", command=CommandKind.PROPOSE_OPERATION, target_id="fac_1", expected_revision=0,
                 causal_refs=(CausalRef(ref_kind="event", ref_id="E1"),),
                 payload={"op_id": "op1", "scarce_item_id": "obsidian_key", "resource_cost": 1}),
    )["accepted"]
    loser = rt.submit_via_mar(
        db, f2,
        Proposal(proposal_id="PF2", command=CommandKind.PROPOSE_OPERATION, target_id="fac_2", expected_revision=1,
                 causal_refs=(CausalRef(ref_kind="event", ref_id="E1"),),
                 payload={"op_id": "op2", "scarce_item_id": "obsidian_key", "resource_cost": 1}),
    )
    assert loser["accepted"] is False
    assert "scarce_item_already_claimed" in loser["reason"]


def test_dnd050_dnd051_dnd052_character_creature_story_and_narrator(db):
    rt = NoesisGovernanceRuntime()
    ch = rt.host_context(db, "c", "w", agent_id="char_mgr", role=AgentRole.CHARACTER)
    cr = rt.host_context(db, "c", "w", agent_id="cr_mgr", role=AgentRole.CREATURE)
    st = rt.host_context(db, "c", "w", agent_id="story_mgr", role=AgentRole.STORY)

    assert rt.submit_via_mar(
        db, ch,
        Proposal(proposal_id="PC1", command=CommandKind.BOOTSTRAP_CHARACTER, target_id="npc_aria", expected_revision=0,
                 causal_refs=(CausalRef(ref_kind="blueprint", ref_id="bp_1"),),
                 payload={"name": "Aria", "location": "dock", "template_id": "tpl:scholar"}),
    )["accepted"]
    # Duplicate bootstrap rejected
    assert not rt.submit_via_mar(
        db, ch,
        Proposal(proposal_id="PC2", command=CommandKind.BOOTSTRAP_CHARACTER, target_id="npc_aria", expected_revision=1,
                 causal_refs=(CausalRef(ref_kind="blueprint", ref_id="bp_1"),),
                 payload={"name": "Aria"}),
    )["accepted"]

    # Creature ecology capacity cap enforced (capacity=1)
    assert rt.submit_via_mar(
        db, cr,
        Proposal(proposal_id="PK1", command=CommandKind.BOOTSTRAP_CREATURE, target_id="cr_wolf", expected_revision=1,
                 causal_refs=(CausalRef(ref_kind="seed", ref_id="eco_1"),),
                 payload={"name": "Ash Wolf", "region": "ridge", "region_capacity": 1, "cognition_kind": "animal"}),
    )["accepted"]
    over_cap = rt.submit_via_mar(
        db, cr,
        Proposal(proposal_id="PK2", command=CommandKind.BOOTSTRAP_CREATURE, target_id="cr_drake", expected_revision=2,
                 causal_refs=(CausalRef(ref_kind="seed", ref_id="eco_1"),),
                 payload={"name": "Cinder Drake", "region": "ridge", "region_capacity": 1, "cognition_kind": "intelligent_creature"}),
    )
    assert over_cap["accepted"] is False
    assert "ecology_capacity_exceeded" in over_cap["reason"]

    # Story thread lifecycle
    assert rt.submit_via_mar(
        db, st,
        Proposal(proposal_id="PS1", command=CommandKind.CREATE_STORY_THREAD, target_id="thr_1", expected_revision=2,
                 causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-CHR-npc_aria"),),
                 payload={"title": "The Glass Oath", "theme": "trust"}),
    )["accepted"]
    assert rt.submit_via_mar(
        db, st,
        Proposal(proposal_id="PS2", command=CommandKind.UPDATE_STORY_THREAD, target_id="thr_1", expected_revision=3,
                 causal_refs=(CausalRef(ref_kind="event", ref_id="WEV-CHR-npc_aria"),),
                 payload={"status": "evolving"}),
    )["accepted"]
    assert load_story_threads(db, "c", "w")["thr_1"].status == "evolving"
    # Narrator view scrubs forbidden secret tokens
    safe = rt.player_safe_view(db, "c", "w", forbidden_tokens={"glass oath"})
    assert "secret" not in str(safe).lower()
