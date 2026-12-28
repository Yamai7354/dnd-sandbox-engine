"""Authority integration: exercise real gameplay, not merely isolated imports."""
from __future__ import annotations

from core.diagnostics import trace_store
from core.governance.contracts import AgentRole, CausalRef, CommandKind, Proposal
from core.governance.gateway import load_receipts
from core.governance.integration import NoesisGovernanceRuntime
from core.living_world import (
    FactionOperation, FactionState, NPCActor, WorldSimulationState,
    load_living_world, save_living_world,
)
from core.session_store import ensure_session_record


def seed(db, cid, wid, *, resources=2):
    sim = WorldSimulationState(npc_actors=[
        NPCActor(npc_id="a1", name="Guard", goals=["protect gate"], resources=0),
        NPCActor(npc_id="a2", name="Broker", goals=["profit"], resources=0),
    ], faction_states=[FactionState(faction_id="fac_1", name="Guild", resources=resources, operations=[
        FactionOperation(op_id="op1", label="Blockade", resource_cost=1, required_progress=2),
        FactionOperation(op_id="op2", label="Supply", resource_cost=1, required_progress=2),
    ])])
    save_living_world(db, cid, wid, sim)
    ensure_session_record(db, cid, wid)
    return sim


def test_gameplay_single_owner_and_control(isolated_client, isolated_db, monkeypatch, tmp_path):
    c = isolated_client
    monkeypatch.setenv("DND_DIAGNOSTICS_DB", str(tmp_path / "authority.db"))
    trace_store.clear()
    session = c.get("/api/v2/dm/session").json()
    cid, wid = session["campaign_id"], session["world_id"]
    seed(isolated_db, cid, wid)
    def wait(aid, minutes=10):
        r = c.post("/api/v2/world/wait", json={"minutes": minutes, "action_id": aid, "max_actors_per_tick":1})
        assert r.status_code == 200, r.text
        return r.json()
    def inspector():
        return c.get("/api/v2/diagnostics/architecture").json()
    def anchors():
        return {a["anchor"].removeprefix("arch:"):a for a in inspector()["traces"][0]["anchors"]}
    def switches(**patch):
        snap = inspector()
        r = c.post("/api/v2/governance/switches", json={"expected_hash":snap["authority"]["config_hash"],
             "expected_campaign_id":cid, "expected_world_id":wid, **patch})
        assert r.status_code == 200, r.text

    result = wait("tick-1")
    assert result["summary"]["actors_processed"] == 0
    assert result["summary"]["factions_progressed"] == []
    sim = load_living_world(isolated_db, cid, wid)
    assert sim.faction_states[0].resources == 1
    assert [op.progress for op in sim.faction_states[0].operations] == [1,0]
    assert sum(a.last_acted_time == 10 for a in sim.npc_actors) == 1
    trace = anchors()
    assert trace["npc_policy"]["status"] == trace["factions"]["status"] == "skipped"
    assert trace["authority"]["detail"]["actor"] == "governed"
    comparisons = trace["policy_comparison"]["detail"]["decisions"]
    assert {d["role"] for d in comparisons} == {"actor","faction"}
    assert all(d["outcome"] == "committed" for d in comparisons)
    # Same ID and zero-minute wait do not authorize another action/spend.
    wait("tick-1")
    wait("zero", 0)
    same = load_living_world(isolated_db, cid, wid)
    assert same.faction_states[0].model_dump() == sim.faction_states[0].model_dump()
    assert [a.model_dump() for a in same.npc_actors] == [a.model_dump() for a in sim.npc_actors]
    # Switch the same world to the baseline; governance still runs story/quest but cannot act.
    switches(actor_authority="baseline", faction_authority="baseline")
    result = wait("tick-2")
    assert result["summary"]["actors_processed"] == 1
    assert len(result["summary"]["factions_progressed"]) == 1
    sim = load_living_world(isolated_db, cid, wid)
    assert sim.faction_states[0].resources == 0
    assert [op.progress for op in sim.faction_states[0].operations] == [2,0]
    trace = anchors()
    assert trace["npc_policy"]["status"] == trace["factions"]["status"] == "ok"
    assert trace["authority"]["detail"]["faction"] == "baseline"
    assert trace["policy_comparison"]["detail"]["compared"] == 0
    # Underfunded next operation pauses with no extra spending.
    switches(actor_authority="governed", faction_authority="governed")
    wait("tick-3")
    sim = load_living_world(isolated_db, cid, wid)
    assert sim.faction_states[0].operations[1].status == "paused"
    assert sim.faction_states[0].resources == 0
    assert sim.faction_states[0].operations[1].progress == 0
    receipts = list(load_receipts(isolated_db,cid,wid).values())
    assert len([r for r in receipts if r.command == "advance_operation" and r.status == "committed"]) == 2
    assert inspector()["authority"]["actor"]["effective"] == "governed"


def test_gateway_enforces_one_action_and_paid_step(isolated_db):
    db = isolated_db
    cid, wid = "audit", "world"
    seed(db,cid,wid,resources=4)
    rt = NoesisGovernanceRuntime()
    def submit(pid, role, target, command, payload):
        ctx = rt.host_context(db,cid,wid,agent_id=target,role=role,assigned_entity_ids=frozenset({target}))
        return rt.submit_via_mar(db,ctx,Proposal(proposal_id=pid,command=command,target_id=target,
            expected_revision=ensure_session_record(db,cid,wid).revision,
            causal_refs=(CausalRef(ref_kind="event",ref_id="test-event"),),payload=payload))
    assert submit("f1",AgentRole.FACTION,"fac_1",CommandKind.ADVANCE_OPERATION,{"op_id":"op1","progress_delta":2})["accepted"] is False
    assert submit("f2",AgentRole.FACTION,"fac_1",CommandKind.ADVANCE_OPERATION,{"op_id":"op1"})["accepted"]
    assert not submit("f3",AgentRole.FACTION,"fac_1",CommandKind.ADVANCE_OPERATION,{"op_id":"op2"})["accepted"]
    assert not submit("f4",AgentRole.FACTION,"fac_1",CommandKind.PROPOSE_OPERATION,{"op_id":"op3"})["accepted"]
    assert submit("a1-p",AgentRole.ACTOR,"a1",CommandKind.PROPOSE_ACTOR_ACTION,{"action":"gather_resources"})["accepted"]
    assert not submit("a1-q",AgentRole.ACTOR,"a1",CommandKind.PROPOSE_ACTOR_ACTION,{"action":"patrol"})["accepted"]
    sim = load_living_world(db,cid,wid)
    assert sim.npc_actors[0].resources == 1 and sim.npc_actors[0].next_action == "gather_resources"
    assert sim.faction_states[0].resources == 3 and [o.progress for o in sim.faction_states[0].operations] == [1,0]



def test_epoch_prevents_mid_clock_owner_transfer_and_budget_bypass(isolated_db):
    from core.living_world import advance_world_time
    db = isolated_db
    cid, wid = "epoch", "world"
    sim = seed(db,cid,wid,resources=4)
    rt = NoesisGovernanceRuntime()
    def actor(pid, target):
        ctx = rt.host_context(db,cid,wid,agent_id=target,role=AgentRole.ACTOR,assigned_entity_ids=frozenset({target}))
        return rt.submit_via_mar(db,ctx,Proposal(proposal_id=pid,command=CommandKind.PROPOSE_ACTOR_ACTION,
            target_id=target,expected_revision=ensure_session_record(db,cid,wid).revision,
            causal_refs=(CausalRef(ref_kind="event",ref_id="test-event"),),payload={"action":"gather_resources"}))
    # Baseline owns elapsed time 10, even the actor not selected under the cap.
    advance_world_time(sim, minutes=10, action_id="b", max_actors_per_tick=1)
    save_living_world(db,cid,wid,sim)
    assert actor("p1","a2")["accepted"] is False
    # Next elapsed tick transfers authority. The cap persists across gateway submissions.
    sim = load_living_world(db,cid,wid)
    advance_world_time(sim, minutes=10, action_id="g", max_actors_per_tick=1, actor_owner="governed", faction_owner="governed")
    save_living_world(db,cid,wid,sim)
    assert actor("p2","a2")["accepted"] is True
    assert actor("p3","a1")["accepted"] is False
    # A zero-duration tick cannot clear the persisted epoch budget.
    sim = load_living_world(db,cid,wid)
    advance_world_time(sim, minutes=0, action_id="zero", actor_owner="baseline")
    save_living_world(db,cid,wid,sim)
    assert actor("p4","a1")["accepted"] is False
