from core.diagnostics import trace_store, DiagnosticTraceStore
from core.ecology import tick_world_ecology
from core.dm_pipeline_v2 import DMPipelineV2
import uuid

def start(c, starter):
    cid = c.get("/api/v2/adventures/menu").json()["active_campaign_id"]
    r = c.post("/api/v2/adventures/start", json={"starter_id":starter,"campaign_id":cid,"request_id":str(uuid.uuid4()),"hero_name":"Audit Hero"})
    assert r.status_code == 200, r.text
    return r.json()["session"]
import json
import pytest


@pytest.fixture
def audit_client(isolated_client, monkeypatch, tmp_path):
    monkeypatch.setenv("DND_DIAGNOSTICS_DB", str(tmp_path / "audit.db"))
    trace_store.clear()
    return isolated_client


def snapshot(c):
    r = c.get("/api/v2/diagnostics/architecture")
    assert r.status_code == 200, r.text
    return r.json()


def stages(t):
    return {a["anchor"].removeprefix("arch:"): a for a in t["anchors"]}


def test_stoneglass_wait_rest_replay_and_isolation(audit_client, monkeypatch):
    c = audit_client
    first = start(c, "open_road")
    assert not snapshot(c)["traces"]
    r = c.post("/api/v2/world/wait", json={"minutes": 75, "action_id": "audit-wait"})
    assert r.status_code == 200, r.text
    t = snapshot(c)["traces"][0]
    assert t["metadata"]["path"] == "wait"
    s = stages(t)
    assert {"clock", "events", "npc_policy", "factions", "ecology", "clocks_quests", "commit", "governance", "cognition", "scheduler", "reasoning", "gateway", "outbox", "response"} <= s.keys()
    assert s["clock"]["detail"]["minutes"] == 75
    assert s["cognition"]["detail"]["actors"] > 0
    assert list(s).index("commit") < list(s).index("cognition")
    assert t["metadata"]["world_time_after"] - t["metadata"]["world_time_before"] == 75
    assert c.post("/api/v2/world/wait", json={"minutes":75,"action_id":"audit-wait"}).status_code == 200
    replay = stages(snapshot(c)["traces"][0])
    assert replay["clock"]["status"] == "skipped" and "commit" not in replay
    r = c.post("/api/v2/rest", json={"kind": "short", "action_id": "audit-rest"})
    assert r.status_code == 200, r.text
    assert {"commit", "cognition", "outbox"} <= stages(snapshot(c)["traces"][0]).keys()
    # Retained evidence survives reopening the trace store.
    store = DiagnosticTraceStore(db_path=trace_store._initialized)
    assert len(store.architecture_traces(campaign_id=first["campaign_id"],world_id=first["world_id"])) == 3
    start(c, "dying_kingdom")
    assert not snapshot(c)["traces"]
    assert c.post("/api/v2/adventures/resume", json={"campaign_id":first["campaign_id"],"world_id":first["world_id"]}).status_code == 200
    assert len(snapshot(c)["traces"]) == 3
    monkeypatch.setenv("DND_INVITE_TOKEN", "audit-token")
    assert c.get("/api/v2/diagnostics/architecture", headers={"CF-Connecting-IP":"203.0.113.5"}).status_code == 401


def test_freeform_commits_clock_once(audit_client, monkeypatch):
    c = audit_client
    async def assess(msg, genre=""):
        return {"intent": "ooc" if msg == "OOC" else "roleplay", "scene_mood":"calm","needs_roll":False,"rules_fit":True,"difficulty":"medium"}
    monkeypatch.setattr(DMPipelineV2, "assess_turn", staticmethod(assess))
    async def narration(self, **kwargs):
        yield "The gatekeeper nods."
    monkeypatch.setattr(DMPipelineV2, "stream_turn", narration)
    before = c.get("/api/v2/world/time").json()["world_time"]
    req = {"message":"Greet the guard","turn_id":"audit-freeform"}
    r = c.post("/api/v2/dm/turn/stream", json=req)
    assert r.status_code == 200, r.text
    assert any(json.loads(line[6:]).get("committed") for line in r.text.splitlines() if line.startswith("data: ")), r.text
    t = snapshot(c)["traces"][0]
    s = stages(t)
    assert {"intent","recall","narration","clock","commit","memory_admission","memory_projection","governance","response"} <= s.keys()
    assert list(s).index("narration") < list(s).index("commit") < list(s).index("governance")
    assert t["metadata"]["world_time_after"] == before + 5
    assert c.post("/api/v2/dm/turn/stream", json=req).status_code == 200
    assert c.get("/api/v2/world/time").json()["world_time"] == before + 5
    assert "commit" not in stages(snapshot(c)["traces"][0])
    r = c.post("/api/v2/dm/turn/stream", json={"message":"OOC","turn_id":"audit-ooc"})
    assert r.status_code == 200, r.text
    assert stages(snapshot(c)["traces"][0])["clock"]["status"] == "skipped"
    assert c.get("/api/v2/world/time").json()["world_time"] == before + 5
    async def interrupted(self, **kwargs):
        yield "Provisional."
        raise RuntimeError("offline test interruption")
    monkeypatch.setattr(DMPipelineV2, "stream_turn", interrupted)
    r = c.post("/api/v2/dm/turn/stream", json={"message":"Interrupted", "turn_id":"audit-failed"})
    assert r.status_code == 200
    failed = snapshot(c)["traces"][0]
    assert failed["status"] == "failed" and "commit" not in stages(failed)
    assert c.get("/api/v2/world/time").json()["world_time"] == before + 5


def test_ecology_preserves_unprocessed_intervals():
    state = {"last_interval":0,"populations":{}}
    result = tick_world_ecology(state, 0, 3000)
    assert result["intervals_processed"] == 24 and result["backlog_intervals"] == 26
    assert state["last_interval"] == 24
    result = tick_world_ecology(state, 3000, 3060)
    assert state["last_interval"] == 48 and result["backlog_intervals"] == 3
def test_structured_travel_and_disabled_governance(audit_client):
    c = audit_client
    start(c, "open_road")
    r = c.post("/api/v2/travel", json={"destination":"Lantern Market","expected_revision":c.get("/api/v2/dm/session").json()["revision"]})
    assert r.status_code == 200, r.text
    t = snapshot(c)["traces"][0]
    assert t["metadata"]["path"] == "travel"
    assert {"action","clock","commit","governance","response"} <= stages(t).keys()
    scene = c.get("/api/v2/scene/objects").json()["scene"]
    merchant = next(e for e in scene["entities"] if e["title"] == "Old Bram")
    listing = next(i for i in merchant["listings"] if i["name"] == "Salt-Cured Timber")
    r = c.post("/api/v2/scene/interact", json={"campaign_id":scene["campaign_id"],"world_id":scene["world_id"],"expected_revision":scene["revision"],"action_id":str(uuid.uuid4()),"entity_id":merchant["id"],"action":"buy:"+listing["id"]})
    assert r.status_code == 200, r.text
    t = snapshot(c)["traces"][0]
    assert t["metadata"]["path"] == "structured"
    assert {"action","clock","commit","governance","response"} <= stages(t).keys()
    h = c.get("/api/v2/governance/status").json()["manifest"]["config_hash"]
    r = c.post("/api/v2/governance/switches", json={"expected_hash":h,"mode":"disabled"})
    assert r.status_code == 200, r.text
    assert c.post("/api/v2/world/wait", json={"minutes":5,"action_id":"audit-disabled"}).status_code == 200
    s = stages(snapshot(c)["traces"][0])
    assert s["governance"]["status"] == "skipped" and "cognition" not in s
