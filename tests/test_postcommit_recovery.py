from __future__ import annotations

import uuid

from core.governance.integration import NoesisGovernanceRuntime
from core.governance.gateway import load_receipts
from core.governance.scheduler import load_jobs as scheduler_jobs
from core.postcommit import enqueue, load_jobs
from core.session_store import ensure_session_record, bump_branch_generation, scoped_get, scoped_set


def test_queue_is_atomic_and_branch_scoped(isolated_db):
    db = isolated_db
    cid, wid = "test", "world"
    rec = ensure_session_record(db, cid, wid)
    scoped_set(db, cid, wid, "test_effect", 1, commit=False)
    enqueue(db, cid, wid, event_id="event", branch=rec.branch_generation,
            revision=1, world_time=5, governance={"event_id": "event"})
    assert len(load_jobs(db,cid,wid)) == 2
    db.rollback()
    assert not load_jobs(db,cid,wid)
    assert scoped_get(db,cid,wid,"test_effect") is None
    enqueue(db,cid,wid,event_id="event",branch=rec.branch_generation,revision=1,
            world_time=5,governance={"event_id":"event"})
    db.commit()
    enqueue(db,cid,wid,event_id="event",branch=rec.branch_generation,revision=1,
            world_time=5,governance={"event_id":"event"})
    db.commit()
    assert len(load_jobs(db,cid,wid)) == 2
    bump_branch_generation(db,cid,wid,commit=True)
    assert not load_jobs(db,cid,"another-world")


def test_interrupted_governance_after_gateway_commit_recovers_original_batch(isolated_client, isolated_db, monkeypatch, tmp_path):
    c = isolated_client
    monkeypatch.setenv("DND_DIAGNOSTICS_DB", str(tmp_path/"postcommit.db"))
    cid = c.get("/api/v2/adventures/menu").json()["active_campaign_id"]
    response = c.post("/api/v2/adventures/start",json={"starter_id":"open_road","campaign_id":cid,
        "request_id":str(uuid.uuid4()),"hero_name":"Recovery"})
    assert response.status_code == 200, response.text
    session = response.json()["session"]; cid,wid = session["campaign_id"],session["world_id"]
    original = NoesisGovernanceRuntime.submit_via_mar_async
    crashed = []
    async def interrupted(self, db, host_ctx, proposal):
        result = await original(self, db, host_ctx, proposal)
        if result.get("accepted") and not crashed:
            crashed.append(proposal.proposal_id)
            raise RuntimeError("injected loss after gateway commit")
        return result
    monkeypatch.setattr(NoesisGovernanceRuntime,"submit_via_mar_async",interrupted)
    def diag(): return c.get("/api/v2/diagnostics/architecture").json()
    before = diag()["scope"]["world_time"]
    r = c.post("/api/v2/world/wait",json={"minutes":60,"action_id":"recovery-wait"})
    assert r.status_code == 200,r.text
    assert crashed, "fixture needs at least one successful proposal"
    assert r.json()["governance"]["postcommit_pending"]
    snapshot = diag()
    assert snapshot["scope"]["world_time"] == before + 60
    assert snapshot["postcommit"]["counts"]["failed"] == 1
    assert any(j.status == "running" for j in scheduler_jobs(isolated_db,cid,wid))
    receipt_before = load_receipts(isolated_db,cid,wid)[crashed[0]].model_dump()
    # An unfinished event must finish at its original time.
    blocked = c.post("/api/v2/world/wait",json={"minutes":30,"action_id":"other-wait"})
    assert blocked.status_code == 409
    assert diag()["scope"]["world_time"] == before + 60
    monkeypatch.setattr(NoesisGovernanceRuntime,"submit_via_mar_async",original)
    payload = {"campaign_id":cid, "world_id":wid, "branch":snapshot["scope"]["branch_generation"]}
    r = c.post("/api/v2/diagnostics/postcommit/retry", json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["counts"].get("failed",0) == 0, r.text
    assert r.json()["counts"]["completed"] == 2
    assert load_receipts(isolated_db,cid,wid)[crashed[0]].model_dump() == receipt_before
    assert not any(j.status == "running" for j in scheduler_jobs(isolated_db,cid,wid))
    final = diag()["scope"]
    from core.causal_events import load_events
    ledger=load_events(isolated_db,cid,wid)
    assert ledger and not any(e.status=="pending" for e in ledger)
    assert len({(e.branch,e.event.event_id) for e in ledger})==len(ledger)
    assert final["world_time"] == before + 60
    r = c.post("/api/v2/diagnostics/postcommit/retry",json=payload)
    assert r.status_code == 200
    assert diag()["scope"]["revision"] == final["revision"]
    assert c.post("/api/v2/world/wait",json={"minutes":60,"action_id":"recovery-wait"}).status_code == 200
    assert diag()["scope"]["world_time"] == before+60


def test_old_branch_jobs_are_never_executed(isolated_client, isolated_db):
    c=isolated_client
    scope=c.get("/api/v2/diagnostics/architecture").json()["scope"]
    cid,wid=scope["campaign_id"],scope["world_id"]
    enqueue(isolated_db,cid,wid,event_id="old",branch=scope["branch_generation"],
            revision=scope["revision"],world_time=scope["world_time"],governance={"invalid":"would fail"})
    isolated_db.commit()
    branch=bump_branch_generation(isolated_db,cid,wid,commit=True)
    r=c.post("/api/v2/diagnostics/postcommit/retry",json={"campaign_id":cid,"world_id":wid,"branch":branch})
    assert r.status_code==200,r.text
    assert all(j.status=="superseded" for j in load_jobs(isolated_db,cid,wid))
    assert all(j.attempts==0 for j in load_jobs(isolated_db,cid,wid))

def test_partial_episode_repairs_missing_channels(isolated_memory_hub):
    from core.memory.three_state import build_three_state_episode
    scope=isolated_memory_hub.issue_campaign("repair-world")
    episode=build_three_state_episode(player_id="p",player_input="Investigate",dm_reply="A clue.",intent="investigate")
    real=scope.campaign_scope
    class InterruptScope:
        count=0
        def ingest(self, statement):
            self.count+=1
            if self.count==3:
                raise RuntimeError("fault after anchor and first channel")
            return real.ingest(statement)
    scope.campaign_scope=InterruptScope()
    assert not scope.record_episode(episode,revision=1)
    scope.campaign_scope=real
    assert scope.record_episode(episode,revision=1)
    def records():
        return [st.properties.get("record_id") for st in scope._kernel.store.all_statements()
                if st.properties.get("episode_id")==episode.episode_id and st.properties.get("record_id")]
    assert sorted(records())==sorted(c.record_id for c in episode.channels)
    assert scope.record_episode(episode,revision=1)
    assert len(records())==3


def test_failed_embedding_retries_saved_episode_without_re_admission(isolated_client, isolated_db, monkeypatch, tmp_path):
    from core.dm_pipeline_v2 import DMPipelineV2
    from core.session_store import find_turn
    from tests.conftest import OfflineClientDouble
    c=isolated_client
    monkeypatch.setenv("DND_DIAGNOSTICS_DB",str(tmp_path/"memory_recovery.db"))
    async def assess(*args,**kwargs):
        return {"intent":"investigate","scene_mood":"calm","needs_roll":False,"rules_fit":True,
                "difficulty":"medium","reply_mode":"calm_beat"}
    async def narrate(*args,**kwargs):
        yield "A hint appears."
    monkeypatch.setattr(DMPipelineV2,"assess_turn",assess)
    monkeypatch.setattr(DMPipelineV2,"stream_turn",narrate)
    scope=c.get("/api/v2/diagnostics/architecture").json()["scope"]; cid,wid=scope["campaign_id"],scope["world_id"]
    r=c.post("/api/v2/dm/turn/stream",json={"message":"Search for clues","turn_id":"recover-memory"})
    assert r.status_code==200,r.text
    assert find_turn(isolated_db,cid,wid,"recover-memory").committed
    jobs=load_jobs(isolated_db,cid,wid)
    admission=next(j for j in jobs if j.kind=="admission")
    projection=next(j for j in jobs if j.kind=="memory_projection")
    assert admission.status=="completed" and projection.status=="failed"
    assert admission.result["episode"]["episode_id"]
    assert not find_turn(isolated_db,cid,wid,"recover-memory").indexed
    async def available(self,texts,*args,**kwargs):
        return [[0.1,0.2] for _ in texts]
    monkeypatch.setattr(OfflineClientDouble,"embed",available)
    r=c.post("/api/v2/diagnostics/postcommit/retry",json={"campaign_id":cid,"world_id":wid,"branch":scope["branch_generation"]})
    assert r.status_code==200,r.text
    assert find_turn(isolated_db,cid,wid,"recover-memory").indexed
    jobs=load_jobs(isolated_db,cid,wid)
    after=next(j for j in jobs if j.kind=="admission")
    assert after.result==admission.result and after.attempts==1
    assert next(j for j in jobs if j.kind=="memory_projection").attempts==2


def test_legacy_projection_retry_does_not_claim_success(isolated_client, isolated_db):
    from core.session_store import enqueue_projection, load_projection_queue
    c=isolated_client
    scope=c.get("/api/v2/diagnostics/architecture").json()["scope"]
    cid,wid=scope["campaign_id"],scope["world_id"]
    enqueue_projection(isolated_db,cid,wid,{"kind":"episode","episode_id":"legacy","error":"no replay inputs"})
    r=c.post("/api/v2/memory/retry-projections")
    assert r.status_code==200,r.text
    assert r.json()=={"retried":0,"remaining":1,"legacy_unrecoverable":1}
    assert len(load_projection_queue(isolated_db,cid,wid))==1
    assert c.get("/api/v2/memory/status").json()["pending_projections"]==1
