from __future__ import annotations

import uuid


def test_starter_launch_resume_isolation(isolated_client):
    c = isolated_client
    menu = c.get("/api/v2/adventures/menu").json()
    assert len(menu["starters"]) == 6
    assert {s["id"] for s in menu["starters"] if s["available"]} == {"open_road", "dying_kingdom"}
    cid = menu["active_campaign_id"]
    body = {"starter_id": "open_road", "campaign_id": cid, "request_id": str(uuid.uuid4()), "hero_name": "Aster"}
    assert c.post("/api/v2/adventures/start", json={**body, "starter_id": "lurking_dark"}).status_code == 400
    before = c.get("/api/v2/sessions").json()
    assert c.post("/api/v2/adventures/resume", json={"campaign_id": cid, "world_id": "no-such-world"}).status_code == 404
    assert c.get("/api/v2/sessions").json() == before

    result = c.post("/api/v2/adventures/start", json=body)
    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload["created"] and payload["live_calls_used"] == 0
    first = payload["session"]
    assert first["location"] == "Stoneglass Harbor" and first["hero_name"] == "Aster"
    state = c.get("/api/v2/dm/session").json()
    assert len(state["messages"]) == 1
    assert "three ships" in state["messages"][0]["content"]
    assert "Mara Kell" in str(c.get("/api/v2/state/player").json())
    # Retry is a resume, not a reset or a duplicate prologue.
    retry = c.post("/api/v2/adventures/start", json=body).json()
    assert not retry["created"]
    assert retry["session"]["world_id"] == first["world_id"]
    assert len(c.get("/api/v2/dm/session").json()["messages"]) == 1
    item = c.post("/api/v2/inventory/items", json={"name": "Harbor Rope", "weight": 1})
    assert item.status_code == 200, item.text
    second = c.post("/api/v2/adventures/start", json={**body, "request_id": str(uuid.uuid4()), "hero_name": "Briar"}).json()["session"]
    assert second["world_id"] != first["world_id"]
    second_items = c.get("/api/v2/inventory").json()["items"]
    assert {i["name"] for i in second_items} == {"Ashwood Spear", "Watch Cloak"}
    assert all(i["equipped"] for i in second_items)
    r = c.post("/api/v2/adventures/resume", json={"campaign_id": cid, "world_id": first["world_id"]})
    assert r.status_code == 200, r.text
    assert r.json()["session"]["hero_name"] == "Aster"
    assert any(i["name"] == "Harbor Rope" for i in c.get("/api/v2/inventory").json()["items"])
    data = c.get("/api/v2/adventures/menu").json()
    assert data["active"]["world_id"] == first["world_id"]
    assert {first["world_id"], second["world_id"]} <= {s["world_id"] for s in data["sessions"]}
