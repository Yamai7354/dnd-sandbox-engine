from __future__ import annotations

import uuid
from core.ecology import (
    PopulationState, SpeciesEcology, materialize_local_creatures, tick_world_ecology,
    resolve_linked_creature,
)
from core.governance.cognition import load_cognition_profiles
from core.governance.gateway import load_receipts
from core.living_world import WorldSimulationState, load_living_world
from core.session_store import scoped_get, scoped_set


def test_population_births_are_anonymous_and_scarcity_retires_individuals():
    spec = SpeciesEcology(species_id="wolf",name="Wolf",habitat_location_ids=["den"],
                          max_population=3,max_hp=12,resource_sources=["prey"])
    pop = PopulationState(species_id="wolf",location_id="den",current_count=1,food_level=10,
                          active_actor_ids=["old-phantom"])
    sim = WorldSimulationState(ecology={"species":{"wolf":spec.model_dump()},
        "populations":{"wolf:den":{"population":pop.model_dump()}},"location_names":{"den":"Den"},"last_interval":0})
    record = sim.ecology["populations"]["wolf:den"]
    result = tick_world_ecology(sim.ecology,0,60,living=sim)
    assert result["births"] == 1
    assert record["population"]["current_count"] == 2 and not record["population"]["active_actor_ids"]
    assert sim.npc_actors == []
    actor, = materialize_local_creatures(sim, {}, "Den")
    assert materialize_local_creatures(sim, {}, "Den") == []
    assert record["population"]["current_count"] == 2
    assert record["population"]["active_actor_ids"] == [actor.npc_id]
    record["population"]["food_level"] = 0
    result = tick_world_ecology(sim.ecology,60,120,living=sim)
    assert result["losses"] == 1 and result["individuals_retired"] == 0
    assert actor.status == "active" and record["population"]["current_count"] == 1
    result = tick_world_ecology(sim.ecology,120,180,living=sim)
    assert result["individuals_retired"] == 1
    assert actor.creature_state == "scarcity_lost" and actor.status == "incapacitated"
    assert record["population"]["current_count"] == 0 and not record["population"]["active_actor_ids"]
    assert materialize_local_creatures(sim, {}, "Den") == []


def test_death_and_retreat_count_once():
    spec = SpeciesEcology(species_id="s",name="Stalker",habitat_location_ids=["h"])
    pop = PopulationState(species_id="s",location_id="h",current_count=2)
    sim = WorldSimulationState(ecology={"species":{"s":spec.model_dump()},"populations":{"s:h":{"population":pop.model_dump()}}})
    actor, = materialize_local_creatures(sim,{},"h")
    assert resolve_linked_creature(sim,actor,"fled")
    assert not resolve_linked_creature(sim,actor,"defeated")
    record = sim.ecology["populations"]["s:h"]
    assert record["population"]["current_count"] == 2 and actor.npc_id in record["population"]["active_actor_ids"]
    other, = materialize_local_creatures(sim,{},"h")
    assert other.npc_id != actor.npc_id
    assert resolve_linked_creature(sim,other,"defeated")
    assert not resolve_linked_creature(sim,other,"defeated")
    assert record["population"]["current_count"] == 1
    assert record["population"]["active_actor_ids"] == [actor.npc_id]


def test_live_route_individual_cognition_and_restore(isolated_client, isolated_db, monkeypatch, tmp_path):
    c = isolated_client
    monkeypatch.setenv("DND_DIAGNOSTICS_DB",str(tmp_path/"creature.db"))
    cid = c.get("/api/v2/adventures/menu").json()["active_campaign_id"]
    r = c.post("/api/v2/adventures/start",json={"starter_id":"open_road","campaign_id":cid,
        "request_id":str(uuid.uuid4()),"hero_name":"Ecology audit"})
    assert r.status_code == 200,r.text
    sess = r.json()["session"]; cid,wid = sess["campaign_id"],sess["world_id"]
    def scene(): return c.get("/api/v2/scene/objects").json()["scene"]
    def sim(): return load_living_world(isolated_db,cid,wid)
    def profiles(): return load_cognition_profiles(isolated_db,cid,wid)
    before = sim()
    assert not any(a.species_id for a in before.npc_actors)
    initial_count = sum(r["population"]["current_count"] for r in before.ecology["populations"].values())
    r = c.post("/api/v2/travel",json={"destination":"Tidewatch Pier","expected_revision":scene()["revision"]})
    assert r.status_code == 200,r.text
    card = next(e for e in scene()["entities"] if e["kind"] == "creature")
    aid = card["id"]
    actor = next(a for a in sim().npc_actors if a.npc_id == aid)
    assert actor.species_id == card["species_id"] and actor.creature_hp == card["hp"]
    assert profiles()[aid].kind == "animal"
    assert sum(r["population"]["current_count"] for r in sim().ecology["populations"].values()) == initial_count
    assert next(e for e in scene()["entities"] if e["kind"] == "creature")["id"] == aid
    assert len([a for a in sim().npc_actors if a.species_id]) == 1
    # Make the first blow nonlethal so the creature can retain the observed attack.
    char = scoped_get(isolated_db,cid,wid,"active_character")
    char["attributes"]["STR"] = 1
    scoped_set(isolated_db,cid,wid,"active_character",char)
    hp_before = actor.creature_hp
    mind_before = profiles()[aid].model_dump()
    slot = c.post("/api/v2/dm/saves",json={"name":"Before attack"}).json()["slot_id"]
    before_receipts = len([r for r in load_receipts(isolated_db,cid,wid).values() if r.target_id == aid and r.command == "propose_actor_action" and r.status == "committed"])
    s=scene(); action_id=str(uuid.uuid4())
    payload={"campaign_id":cid,"world_id":wid,"expected_revision":s["revision"],"action_id":action_id,"entity_id":aid,"action":"attack"}
    r=c.post("/api/v2/scene/interact",json=payload)
    assert r.status_code == 200,r.text
    after=sim(); actor=next(a for a in after.npc_actors if a.npc_id==aid)
    assert actor.creature_hp <= hp_before and actor.last_acted_time == after.world_time
    mind=profiles()[aid]
    assert mind.dispositions["player"] < 0
    assert any("attack" in claim.statement for claim in mind.beliefs.claims)
    assert len([r for r in load_receipts(isolated_db,cid,wid).values() if r.target_id == aid and r.command == "propose_actor_action" and r.status == "committed"]) == before_receipts
    assert c.post("/api/v2/scene/interact",json=payload).json()["duplicate"]
    diag=c.get("/api/v2/diagnostics/architecture").json()
    linked=[a for p in diag["ecology"]["populations"] for a in p["individuals"]]
    assert any(a["id"] == aid and a["mind"]["kind"] == "animal" for a in linked)
    assert c.post(f"/api/v2/dm/saves/{slot}/load").status_code == 200
    assert next(a for a in sim().npc_actors if a.npc_id==aid).creature_hp == hp_before
    assert profiles()[aid].model_dump() == mind_before


def test_compiled_gateway_uses_existing_population_and_template_kind(isolated_db):
    from core.governance.integration import NoesisGovernanceRuntime
    from core.governance.contracts import AgentRole, CausalRef, CommandKind, Proposal
    from core.living_world import save_living_world, WorldEvent
    from core.session_store import ensure_session_record
    db=isolated_db; cid,wid="ecology","canonical"
    spec=SpeciesEcology(species_id="griffin",name="Griffin",habitat_location_ids=["peak"],
                        cognition_kind="intelligent_creature",max_population=2,max_hp=24)
    pop=PopulationState(species_id="griffin",location_id="peak",current_count=1)
    sim=WorldSimulationState(ecology={"species":{"griffin":spec.model_dump()},"populations":{"griffin:peak":{"population":pop.model_dump()}},"location_names":{"peak":"Peak"}})
    save_living_world(db,cid,wid,sim)
    rt=NoesisGovernanceRuntime()
    ctx=rt.host_context(db,cid,wid,agent_id="creature_mgr",role=AgentRole.CREATURE)
    def spawn(pid, target, region):
        return rt.submit_via_mar(db,ctx,Proposal(proposal_id=pid,command=CommandKind.BOOTSTRAP_CREATURE,target_id=target,
            expected_revision=ensure_session_record(db,cid,wid).revision,causal_refs=(CausalRef(ref_kind="event",ref_id="E1"),),
            payload={"template_id":"griffin","region":region,"region_capacity":99,"cognition_kind":"animal"}))
    assert not spawn("bad","x","Marsh")["accepted"]
    assert spawn("good","g1","Peak")["accepted"]
    assert not spawn("duplicate","g2","Peak")["accepted"]
    s=load_living_world(db,cid,wid)
    assert s.ecology["populations"]["griffin:peak"]["population"]["current_count"] == 1
    assert s.npc_actors[0].creature_max_hp == 24 and s.npc_actors[0].role == "creature:intelligent_creature"
    rt.dispatch_committed_event(db,cid,wid,WorldEvent(event_id="E2",kind="player_action",title="A visitor arrives",location="Peak",status="resolved"))
    assert load_cognition_profiles(db,cid,wid)["g1"].kind == "intelligent_creature"
