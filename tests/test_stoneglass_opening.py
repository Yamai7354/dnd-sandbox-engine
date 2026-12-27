from __future__ import annotations

import uuid


def test_complete_stoneglass_opening(isolated_client):
    c = isolated_client
    menu = c.get("/api/v2/adventures/menu").json()
    body = {"starter_id":"open_road","campaign_id":menu["active_campaign_id"],"request_id":str(uuid.uuid4()),"hero_name":"Aster"}
    r = c.post("/api/v2/adventures/start", json=body)
    assert r.status_code == 200, r.text
    assert c.get("/api/v2/dm/session").json()["messages"][0]["role"] == "dm"

    def scene():
        r = c.get("/api/v2/scene/objects")
        assert r.status_code == 200, r.text
        return r.json()["scene"]

    def action(target, verb, action_id=None, expected=None):
        s = scene()
        return c.post("/api/v2/scene/interact", json={
            "campaign_id":s["campaign_id"],"world_id":s["world_id"],"expected_revision":s["revision"] if expected is None else expected,
            "action_id":action_id or str(uuid.uuid4()),"entity_id":target,"action":verb})

    def travel(destination):
        r = c.post("/api/v2/travel", json={"destination":destination,"expected_revision":scene()["revision"]})
        assert r.status_code == 200, r.text
        assert c.get("/api/v2/dm/session").json()["messages"][-1]["content"].startswith(f"You arrive at {destination}")
        return scene()

    def entity(name):
        return next(e for e in scene()["entities"] if e["title"] == name)

    s = scene()
    assert s["location"] == "Stoneglass Harbor"
    assert not any(e["title"] in ("Old Bram","Brinecrawler","Broken signal mechanism") for e in s["entities"])
    assert "false signal" not in str(s).lower()
    assert action("stoneglass:signal","inspect").status_code == 400
    ledger = entity("Shipping ledger")
    assert action(ledger["id"],"inspect", expected=s["revision"]-1).status_code == 409
    aid = str(uuid.uuid4())
    r = action(ledger["id"],"inspect",aid)
    assert r.status_code == 200, r.text
    revision = scene()["revision"]
    dup = action(ledger["id"],"inspect",aid)
    assert dup.json()["duplicate"] and scene()["revision"] == revision
    assert action(ledger["id"],"inspect").status_code == 400
    slot = c.post("/api/v2/dm/saves", json={"name":"After ledger"}).json()["slot_id"]
    assert c.post(f"/api/v2/dm/saves/{slot}/load").status_code == 200
    assert entity("Shipping ledger")["discovered"]
    assert action(ledger["id"],"inspect",aid).json()["duplicate"]

    travel("Lantern Market")
    merchant = entity("Old Bram")
    listing = merchant["listings"][0]
    assert listing["name"] == "Tideforged Cutlass"
    gold = scene()["gold"]
    r = action(merchant["id"],"buy:"+listing["id"])
    assert r.status_code == 200, r.text
    assert scene()["gold"] == gold - listing["price"]
    assert any(i["name"] == listing["name"] for i in c.get("/api/v2/inventory").json()["items"])
    purchased = next(i for i in c.get("/api/v2/inventory").json()["items"] if i["name"] == listing["name"])
    assert c.post("/api/v2/inventory/equip", json={"item_id":purchased["id"],"slot":"main_hand"}).status_code == 200
    assert c.get("/api/v2/inventory").json()["equipped"]["main_hand"]["name"] == listing["name"]

    travel("Stoneglass Harbor")
    travel("Tidewatch Pier")
    creature = entity("Brinecrawler")
    assert any(e["kind"] == "creature" and e["name"] == "Brinecrawler" for e in c.get("/api/v2/assets/workshop").json()["entities"])
    assert action("stoneglass:signal","inspect").status_code == 400
    # Server owns combat rolls. Distract or attack, then flee to rest if needed.
    for _ in range(30):
        actors = scene()["entities"]
        if not any(e["id"] == creature["id"] for e in actors):
            break
        r = action(creature["id"],"distract")
        assert r.status_code == 200, r.text
        if c.get("/api/v2/dm/session").json()["hp"] <= 10:
            travel("Stoneglass Harbor")
            for _ in range(3):
                assert action("stoneglass:rest","rest").status_code == 200
            travel("Tidewatch Pier")
    assert entity("Broken signal mechanism")
    r = action("stoneglass:signal","inspect")
    assert r.status_code == 200, r.text
    travel("Stoneglass Harbor")
    mara = entity("Mara Kell")
    gold = scene()["gold"]
    aid = str(uuid.uuid4())
    r = action(mara["id"],"report",aid)
    assert r.status_code == 200, r.text
    assert scene()["quest"]["status"] == "resolved"
    assert scene()["gold"] == gold + 25
    assert action(mara["id"],"report",aid).json()["duplicate"]
    assert action(mara["id"],"report").status_code == 400
    assert scene()["gold"] == gold + 25
    assert c.get("/api/v2/journal").json()["quests"][0]["status"] == "resolved"
    assert c.get("/api/v2/dm/session").json()["character"]["xp"] >= 80
    assert scene()["world_time"] > 0

def test_combat_branch_has_persistent_hp_and_exactly_once_xp(isolated_client):
    c = isolated_client
    menu = c.get("/api/v2/adventures/menu").json()
    r = c.post("/api/v2/adventures/start", json={"starter_id":"open_road","campaign_id":menu["active_campaign_id"],"request_id":"4c2bc8b0-1dcd-43fb-894d-ce59bf3e9999","hero_name":"Briar"})
    assert r.status_code == 200, r.text

    def scene():
        return c.get("/api/v2/scene/objects").json()["scene"]

    def travel(destination):
        r = c.post("/api/v2/travel", json={"destination":destination,"expected_revision":scene()["revision"]})
        assert r.status_code == 200, r.text

    def act(entity_id, verb, aid=None):
        s = scene()
        return c.post("/api/v2/scene/interact", json={"campaign_id":s["campaign_id"],"world_id":s["world_id"],
            "entity_id":entity_id,"action":verb,"action_id":aid or str(uuid.uuid4()),"expected_revision":s["revision"]})

    travel("Tidewatch Pier")
    creature = next(e for e in scene()["entities"] if e["kind"] == "creature")
    previous_hp = creature["hp"]
    for _ in range(40):
        aid = str(uuid.uuid4())
        r = act(creature["id"], "attack", aid)
        assert r.status_code == 200, r.text
        assert "d20" in r.json()["result"]["roll"]
        state = scene()
        assert act(creature["id"], "attack", aid).json()["duplicate"]
        assert scene()["revision"] == state["revision"]
        enemy = next((e for e in state["entities"] if e["id"] == creature["id"]), None)
        if enemy is None:
            break
        assert enemy["hp"] <= previous_hp
        previous_hp = enemy["hp"]
        if c.get("/api/v2/dm/session").json()["hp"] <= 10:
            travel("Stoneglass Harbor")
            for _ in range(4):
                assert act("stoneglass:rest","rest").status_code == 200
            travel("Tidewatch Pier")
            assert next(e for e in scene()["entities"] if e["kind"]=="creature")["hp"] == previous_hp
    assert any(e["id"] == "stoneglass:signal" for e in scene()["entities"])
    assert c.get("/api/v2/dm/session").json()["character"]["xp"] == 55
    assert act(creature["id"],"attack").status_code == 400
    assert c.get("/api/v2/dm/session").json()["character"]["xp"] == 55
