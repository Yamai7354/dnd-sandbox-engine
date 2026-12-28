"""Matched no-player simulation pilot through the mounted gameplay routes."""
import json

from core.ecology import SpeciesEcology, PopulationState, materialize_member
from core.governance.cognition import load_cognition_profiles
from core.governance.domain_agents import load_story_threads
from core.governance.integration import save_switches
from core.governance.switches import GovernanceSwitches
from core.living_world import NPCActor, FactionState, FactionOperation, WorldEvent, WorldSimulationState, load_living_world, save_living_world
from core.postcommit import load_jobs


def test_matched_world_scarcity_pilot(isolated_client, isolated_db, monkeypatch, tmp_path):
    c = isolated_client
    monkeypatch.setenv("DND_DIAGNOSTICS_DB", str(tmp_path/"pilot.db"))
    cid = "simulation-pilot"
    spec = SpeciesEcology(species_id="marsh-crab", name="Marsh crab", habitat_location_ids=["disrupted", "control"],
                          max_population=3, resource_sources=["shellfish"])
    def seed():
        def pop(habitat, food):
            return {"population":PopulationState(species_id=spec.species_id,location_id=habitat,current_count=2,food_level=food).model_dump()}
        return WorldSimulationState(rng_seed=2026,
            npc_actors=[NPCActor(npc_id="guard",name="Guard",goals=["protect gate"],location="Starting Area",resources=0),
                        NPCActor(npc_id="broker",name="Broker",goals=["profit"],location="Starting Area",resources=0)],
            faction_states=[FactionState(faction_id="guild",name="Guild",resources=2,operations=[
                FactionOperation(op_id="relief",label="Relief supplies",resource_cost=1,required_progress=3)])],
            pending_events=[WorldEvent(event_id="PILOT-STORM",due_time=120,kind="scheduled",title="Marsh flood",
                detail="A storm damages food supplies.",location="Starting Area",affected_entities=["guard","broker"],source="pilot_storm")],
            ecology={"species":{spec.species_id:spec.model_dump()},"populations":{
                "marsh-crab:disrupted":pop("disrupted",1),"marsh-crab:control":pop("control",10)},
                "location_names":{"disrupted":"Starting Area","control":"Protected Marsh"},"last_interval":0})
    measurements={}
    for mode in ("baseline","governed"):
        r=c.post("/api/v2/sessions",json={"campaign_id":cid,"world_id":mode,"switch":True})
        assert r.status_code==200,r.text
        sim=seed()
        member=materialize_member(sim,"marsh-crab:disrupted")
        assert member
        save_living_world(isolated_db,cid,mode,sim)
        save_switches(isolated_db,cid,mode,GovernanceSwitches(actor_authority=mode,faction_authority=mode))
        rows=[]
        for step in range(1,4):
            r=c.post("/api/v2/world/wait",json={"minutes":60,"action_id":f"pilot-{step}","max_actors_per_tick":4})
            assert r.status_code==200,r.text
            assert not r.json()["governance"].get("postcommit_pending"),r.text
            sim=load_living_world(isolated_db,cid,mode)
            op=sim.faction_states[0].operations[0]
            profiles=load_cognition_profiles(isolated_db,cid,mode)
            rows.append({"time":sim.world_time,"supplies":sim.faction_states[0].resources,"progress":op.progress,"operation":op.status,
                "disrupted":sim.ecology["populations"]["marsh-crab:disrupted"]["population"]["current_count"],
                "control":sim.ecology["populations"]["marsh-crab:control"]["population"]["current_count"],
                "actors":{a.npc_id:a.next_action for a in sim.npc_actors if a.status=="active"},
                "retired":sum(a.creature_state=="scarcity_lost" for a in sim.npc_actors),
                "event_resolved":any(e.event_id=="PILOT-STORM" for e in sim.resolved_events),
                "storm_perceived":sum("PILOT-STORM" in p.experience_refs for p in profiles.values()),
                "threads":len(load_story_threads(isolated_db,cid,mode)),
                "storm_threads":sum(t.title=="Marsh flood" for t in load_story_threads(isolated_db,cid,mode).values()),
                "unfinished_jobs":sum(j.status not in ("completed","skipped","superseded") for j in load_jobs(isolated_db,cid,mode))})
        measurements[mode]=rows
        assert rows[-1]["time"]==180
        assert rows[-1]["supplies"]==0 and rows[-1]["progress"]==2 and rows[-1]["operation"]=="paused"
        assert rows[-1]["disrupted"]==0 and rows[-1]["control"]>0
        assert rows[-1]["retired"]>=1 and rows[-1]["event_resolved"]
        assert rows[-1]["unfinished_jobs"]==0
        assert rows[-1]["storm_perceived"]==2 and rows[-1]["storm_threads"]==1
        assert not any(t.title.startswith("World advanced") for t in load_story_threads(isolated_db,cid,mode).values())
        from core.causal_events import load_events
        ledger=load_events(isolated_db,cid,mode)
        storm=next(e for e in ledger if e.event.event_id=="PILOT-STORM")
        assert storm.status=="delivered" and set(storm.recipients["actors"])=={"guard","broker"}
        assert not any(e.status=="pending" for e in ledger)
    print("PILOT_RESULT "+json.dumps(measurements,sort_keys=True))
