import json
import uuid

from core.action_intents import resolve_scene_intent
from core.dm_pipeline_v2 import DMPipelineV2
from core.session_store import find_turn


def test_intent_uses_only_visible_affordances():
    scene = {"destinations": ["Tidewatch Pier"], "entities": [
        {"id": "1", "title": "Wolf", "actions": [{"id": "attack"}]},
        {"id": "2", "title": "Wolf", "actions": [{"id": "attack"}]},
        {"id": "3", "title": "Ledger", "actions": []},
        {"id": "4", "title": "Trader", "actions": [{"id": "buy:knife"}],
         "listings": [{"id": "knife", "name": "Knife"}]},
    ]}
    assert resolve_scene_intent("I attack the wolf.", scene).status == "clarify"
    assert resolve_scene_intent("Examine the ledger", scene).status == "clarify"
    assert resolve_scene_intent("Buy knife from Trader", scene).action == "buy:knife"
    assert resolve_scene_intent("Travel to Tidewatch Pier", scene).target == "Tidewatch Pier"
    assert resolve_scene_intent("Travel to the moon", scene).status == "clarify"
    assert resolve_scene_intent("Could I attack the wolf?", scene).status == "narrative"
    assert resolve_scene_intent("I smile.", scene).status == "narrative"


def test_chat_uses_mechanical_transactions_and_replays(isolated_client, isolated_db, monkeypatch, tmp_path):
    c = isolated_client
    monkeypatch.setenv("DND_DIAGNOSTICS_DB", str(tmp_path / "actions.db"))
    cid = c.get("/api/v2/adventures/menu").json()["active_campaign_id"]
    launched = c.post("/api/v2/adventures/start", json={"starter_id": "open_road",
        "campaign_id": cid, "request_id": str(uuid.uuid4()), "hero_name": "Action test"})
    assert launched.status_code == 200, launched.text
    session = launched.json()["session"]
    cid, wid = session["campaign_id"], session["world_id"]

    async def forbidden(*args, **kwargs):
        raise AssertionError("Explicit mechanics must not invoke narrative assessment")
    monkeypatch.setattr(DMPipelineV2, "assess_turn", forbidden)

    def scene():
        return c.get("/api/v2/scene/objects").json()["scene"]

    def send(message, turn_id, revision):
        r = c.post("/api/v2/dm/turn/stream", json={"message": message, "turn_id": turn_id,
            "expected_revision": revision})
        assert r.status_code == 200, r.text
        return next(x for x in (json.loads(l[6:]) for l in r.text.splitlines()
                    if l.startswith("data: ")) if x["type"] == "done")

    before = scene()
    bad = send("Examine invisible crown", "missing", before["revision"])
    assert not bad["committed"]
    assert scene()["revision"] == before["revision"]
    ledger = next(e for e in before["entities"] if e["title"] == "Shipping ledger")
    result = send("I examine the shipping ledger.", "ledger", before["revision"])
    assert result["committed"] and result["text"]
    after = scene()
    assert next(e for e in after["entities"] if e["id"] == ledger["id"])["discovered"]
    assert after["world_time"] > before["world_time"]
    assert find_turn(isolated_db, cid, wid, "ledger").committed
    assert send("I examine the shipping ledger.", "ledger", before["revision"])["idempotent_replay"]
    assert scene()["revision"] == after["revision"]
    trace = c.get("/api/v2/diagnostics/architecture").json()["traces"]
    committed = next(t for t in trace if any(a["anchor"] == "arch:action_resolution" and
        a["detail"]["route"] == "matched" for a in t["anchors"]))
    assert "arch:commit" in {a["anchor"] for a in committed["anchors"]}

    travel = send("I travel to Tidewatch Pier.", "travel", after["revision"])
    assert travel["location"] == "Tidewatch Pier"
    pier = scene()
    assert pier["world_time"] == after["world_time"] + 30
    assert send("I travel to Tidewatch Pier.", "travel", after["revision"])["idempotent_replay"]
    assert scene()["world_time"] == pier["world_time"]
    creature = next(e for e in pier["entities"] if e["kind"] == "creature")
    attack = send("Attack " + creature["title"], "attack", pier["revision"])
    assert attack["committed"]
    last = scene()
    assert last["world_time"] > pier["world_time"]
    assert send("Attack " + creature["title"], "attack", pier["revision"])["idempotent_replay"]
    assert scene()["revision"] == last["revision"]
