"""Causal delivery through actual mounted gameplay and explicit branch boundaries."""
import uuid

from core.causal_events import load_events, stage_events, snapshot
from core.governance.cognition import load_cognition_profiles
from core.governance.domain_agents import load_story_threads
from core.governance.gateway import load_receipts
from core.governance.integration import save_switches
from core.governance.scheduler import load_jobs as scheduler_jobs
from core.governance.switches import GovernanceSwitches
from core.living_world import WorldEvent, NPCActor, FactionState, FactionOperation, WorldSimulationState, load_living_world, save_living_world
from core.session_store import ensure_session_record, bump_branch_generation


def test_situated_delivery_private_faction_and_one_batch(isolated_client, isolated_db, monkeypatch, tmp_path):
    c=isolated_client; db=isolated_db
    monkeypatch.setenv("DND_DIAGNOSTICS_DB",str(tmp_path/"causal.db"))
    scope=c.get("/api/v2/diagnostics/architecture").json()["scope"]; cid,wid=scope["campaign_id"],scope["world_id"]
    def event(eid,title,location,targets,public=True):
        return WorldEvent(event_id=eid,kind="scheduled",due_time=10,title=title,location=location,
            affected_entities=targets,discoverable=public,source="test_disaster")
    state=WorldSimulationState(npc_actors=[
        NPCActor(npc_id="local",name="Local",location="Starting Area",faction="Guild",goals=["protect"],resources=0),
        NPCActor(npc_id="remote",name="Remote",location="Remote",faction="Other",goals=["profit"],resources=0),
        NPCActor(npc_id="bystander",name="Bystander",location="Starting Area",goals=["protect"],resources=0)],
        faction_states=[FactionState(faction_id="guild",name="Guild",resources=2,operations=[FactionOperation(op_id="g-op",label="Relief",required_progress=3)]),
                        FactionState(faction_id="other",name="Other",resources=2,operations=[FactionOperation(op_id="o-op",label="Aid",required_progress=3)])],
        pending_events=[event("FLOOD","Flood","Starting Area",["local"]),
                        event("REMOTE","Remote landslide","Remote",["remote"]),
                        event("SECRET","Secret plan","Starting Area",["guild","local"],False)])
    save_living_world(db,cid,wid,state)
    save_switches(db,cid,wid,GovernanceSwitches(max_calls_per_turn=6,max_actions_per_turn=6,max_tokens_per_turn=1200))
    resp=c.post("/api/v2/world/wait",json={"minutes":10,"max_actors_per_tick":1,"action_id":"causal-tick"})
    assert resp.status_code==200,resp.text
    assert not resp.json()["governance"]["postcommit_pending"],resp.text
    rows={r.event.event_id:r for r in load_events(db,cid,wid)}
    assert set(rows["FLOOD"].recipients["actors"])=={"local","bystander"}
    assert rows["FLOOD"].recipients["factions"]==["guild"]
    assert rows["REMOTE"].recipients["actors"]==["remote"]
    assert rows["REMOTE"].recipients["factions"]==["other"]
    assert rows["SECRET"].recipients["actors"]==[]
    assert rows["SECRET"].recipients["factions"]==["guild"]
    assert not rows["SECRET"].recipients["story"] and not rows["SECRET"].recipients["quest"]
    profiles=load_cognition_profiles(db,cid,wid)
    assert "FLOOD" in profiles["local"].experience_refs and "FLOOD" not in profiles["remote"].experience_refs
    assert all("SECRET" not in p.experience_refs for p in profiles.values())
    live=load_living_world(db,cid,wid)
    assert sum(a.last_acted_time==10 for a in live.npc_actors)<=1
    assert all(f.resources>=1 for f in live.faction_states)
    # No second scheduler selection for gateway-generated consequences.
    trace=c.get("/api/v2/diagnostics/architecture").json()["traces"][0]
    assert sum(a["anchor"]=="arch:scheduler" for a in trace["anchors"])==1
    receipts=[r for r in load_receipts(db,cid,wid).values() if r.status=="committed"]
    assert len(receipts)<=6
    children=[r for r in rows.values() if r.parents]
    assert children and all(r.status=="delivered" and r.depth>=1 for r in children)
    assert all(any(p in rows for p in r.parents) for r in children)
    assert not any(t.title=="Secret plan" or t.title.startswith("World advanced") for t in load_story_threads(db,cid,wid).values())
    # Player endpoint does not list remote or private event prose.
    public=c.get("/api/v2/world/time").json()["resolved_events"]
    assert "SECRET" not in {e["event_id"] for e in public} and "REMOTE" not in {e["event_id"] for e in public}
    rev=c.get("/api/v2/diagnostics/architecture").json()["scope"]["revision"]
    assert c.post("/api/v2/world/wait",json={"minutes":10,"max_actors_per_tick":1,"action_id":"causal-tick"}).status_code==200
    assert len(load_events(db,cid,wid))==len(rows)
    assert c.get("/api/v2/diagnostics/architecture").json()["scope"]["revision"]==rev


def test_causal_ledger_rollback_and_branch_isolation(isolated_db):
    db=isolated_db; cid,wid="causal","trial"
    rec=ensure_session_record(db,cid,wid)
    e=WorldEvent(event_id="old",title="Old branch event",status="resolved",resolved_at=1)
    stage_events(db,cid,wid,branch=rec.branch_generation,revision=1,events=[e])
    assert len(load_events(db,cid,wid))==1
    db.rollback(); assert not load_events(db,cid,wid)
    stage_events(db,cid,wid,branch=rec.branch_generation,revision=1,events=[e]); db.commit()
    branch=bump_branch_generation(db,cid,wid,commit=True)
    old=snapshot(db,cid,wid,branch)
    assert old["counts"]=={} and old["events"][0]["status"]=="superseded"
    stage_events(db,cid,wid,branch=branch,revision=2,events=[e]); db.commit()
    assert len(load_events(db,cid,wid))==2

def test_depth_limit_keeps_evidence_but_blocks_new_proposals(isolated_db):
    from core.governance.causal_distribution import deliver_pending
    from core.governance.scheduler import BoundedEventDispatcher
    db=isolated_db; cid,wid="depth","world"; rec=ensure_session_record(db,cid,wid)
    sim=WorldSimulationState(world_time=10,npc_actors=[NPCActor(npc_id="witness",name="Witness",location="Marsh")])
    for n in range(3):
        e=WorldEvent(event_id=f"chain-{n}",title=f"Flood stage {n}",kind="scheduled",location="Marsh",status="resolved",resolved_at=10)
        stage_events(db,cid,wid,branch=rec.branch_generation,revision=1,events=[e],parents=[f"chain-{n-1}"] if n else [])
    sw=GovernanceSwitches(max_causal_depth=1)
    _,_,_,_,jobs,rows=deliver_pending(db,cid,wid,sim,rec,sw,BoundedEventDispatcher(switches=sw),batch_id="test",initial=False)
    db.commit()
    deep=next(r for r in rows if r.event.event_id=="chain-2")
    assert deep.depth==2 and deep.recipients["actors"]==["witness"]
    assert deep.recipients["scheduled"]==[] and "depth_limit" in deep.reason
    assert not any(j.event_id=="chain-2" for j in jobs)
    assert "chain-2" in load_cognition_profiles(db,cid,wid)["witness"].experience_refs


def test_tick_capture_survives_display_history_limit():
    from core.living_world import advance_world_time
    sim=WorldSimulationState(pending_events=[WorldEvent(event_id=f"burst-{i:03}",title="Weather",due_time=1) for i in range(205)])
    seen=[]
    advance_world_time(sim,minutes=1,max_events_per_tick=205,resolved_sink=seen)
    assert len(sim.resolved_events)==200
    assert len(seen)==205 and len({e.event_id for e in seen})==205
