"""Local-first NOESIS artwork contracts, no model calls or live database access."""
import io

from PIL import Image


def png(color):
    stream = io.BytesIO()
    Image.new("RGB", (16, 16), color).save(stream, format="PNG")
    return stream.getvalue()


def test_workshop_scope_privacy_versions_and_reuse(isolated_client, isolated_db, monkeypatch):
    c = isolated_client
    assert c.post("/api/v2/showcase/seed").status_code == 200
    state = c.get("/api/v2/assets/workshop").json()
    assert state["provider"] == "manual"
    entries = state["entities"]
    assert any(e["name"] == "Mara Kell" and e["entity_id"] == "NPC-MARA" for e in entries)
    assert not any(e["name"] in {"Tomas Vorn", "Lantern Foundry", "Foundry Keepers"} for e in entries)
    assert "smuggler cellar" not in str(state).lower()
    scope = {"campaign_id": state["campaign_id"], "world_id": state["world_id"]}
    assert c.post("/api/v2/assets/sync", params=scope).status_code == 200
    assert c.post("/api/v2/assets/sync", params=scope).json() == c.get("/api/v2/assets/workshop").json()
    current = c.get("/api/v2/assets/scene").json()
    assert current["location"] == "Saltwind Square" and current["digest"] is None
    key = next(e["key"] for e in entries if e["name"] == "Mara Kell")
    params = {**scope, "entity_key": key}
    bad = c.post("/api/v2/assets/import", params=params, files={"file": ("evil.svg", b"<svg></svg>", "image/svg+xml")})
    assert bad.status_code == 400
    assert c.post("/api/v2/assets/import", params={**scope, "entity_key": "npc:NPC-TOMAS"}, files={"file": ("x.png", png("red"), "image/png")}).status_code == 404
    one = c.post("/api/v2/assets/import", params=params, files={"file": ("mara.png", png("red"), "image/png")})
    assert one.status_code == 200, one.text
    digest = one.json()["digest"]
    assert one.json()["status"] == "ready"
    assert c.get(f"/api/v2/assets/image/{digest}").status_code == 200
    again = c.post("/api/v2/assets/import", params=params, files={"file": ("mara.png", png("red"), "image/png")})
    assert len(again.json()["versions"]) == 1
    two = c.post("/api/v2/assets/import", params=params, files={"file": ("mara-new.png", png("blue"), "image/png")})
    assert len(two.json()["versions"]) == 2
    assert two.json()["digest"] != digest
    library = c.post("/api/v2/assets/library/import", params={**scope, "name": "Reusable portrait", "kind": "npc"}, files={"file": ("portrait.png", png("green"), "image/png")})
    assert library.status_code == 200, library.text
    reusable = library.json()
    assigned = c.post("/api/v2/assets/assign", params={**params, "library_id": reusable["id"]})
    assert assigned.json()["digest"] == reusable["digest"]
    assert assigned.json()["versions"][-1]["source"] == "library"
    from core.database import ArtworkBlob
    assert isolated_db.query(ArtworkBlob).count() == 3
    loc_key = next(e["key"] for e in entries if e["name"] == "Saltwind Square")
    location_art = c.post("/api/v2/assets/import", params={**scope, "entity_key": loc_key}, files={"file": ("place.png", png("yellow"), "image/png")})
    assert location_art.status_code == 200
    assert c.get("/api/v2/assets/scene").json()["digest"] == location_art.json()["digest"]
    # Another world in the same campaign sees only explicitly reusable art, not private entity artwork.
    created = c.post("/api/v2/sessions", json={"campaign_id": scope["campaign_id"], "world_id": "other-world", "activate": True})
    assert created.status_code == 200, created.text
    switched = c.post("/api/v2/sessions/switch", json={"campaign_id": scope["campaign_id"], "world_id": "other-world"})
    assert switched.status_code == 200, switched.text
    other = c.get("/api/v2/assets/workshop").json()
    assert any(a["id"] == reusable["id"] for a in other["library"])
    assert c.get(f"/api/v2/assets/image/{digest}").status_code == 404
    assert c.get(f"/api/v2/assets/image/{reusable['digest']}").status_code == 200
    assert c.post("/api/v2/assets/sync", params=scope).status_code == 409
    monkeypatch.setenv("DND_INVITE_TOKEN", "test-token")
    assert c.get("/api/v2/assets/workshop").status_code == 401
    assert c.get(f"/api/v2/assets/image/{reusable['digest']}").status_code == 401
    assert c.get("/api/v2/assets/workshop", headers={"X-DND-Token": "test-token"}).status_code == 200


def test_genesis_asset_profiles_use_stable_ids_and_discovery(isolated_client, isolated_db):
    c = isolated_client
    created = c.post("/api/v2/genesis/run", json={"concept": "Orbital salvage station", "seed": 66, "compile": True, "activate": True})
    assert created.status_code == 200, created.text
    state = c.get("/api/v2/assets/workshop").json()
    assert any(e["kind"] == "location" and e["entity_id"].startswith("LOC-") for e in state["entities"])
    assert all("science fiction" in e["art_direction"] for e in state["entities"])
    assert not any(e["kind"] == "creature" for e in state["entities"])
    from core.session_store import scoped_get
    bp = scoped_get(isolated_db, state["campaign_id"], state["world_id"], "world_blueprint")
    creature = bp["creature_templates"][0]
    reveal = c.post("/api/v2/state/discover", json={"kind": "fact", "key": f"creature:{creature['template_id']}", "label": creature["name"]})
    assert reveal.status_code == 200, reveal.text
    seen = c.get("/api/v2/assets/workshop").json()
    assert any(e["kind"] == "creature" and e["entity_id"] == creature["template_id"] for e in seen["entities"])


def test_open_road_bundled_artwork_is_scoped_and_overridable(isolated_client, isolated_db):
    from core.database import ArtworkBlob
    from core.starter_artwork import ART_ROOT
    from hashlib import sha256
    from uuid import uuid4

    c = isolated_client
    menu = c.get("/api/v2/adventures/menu").json()
    body = {"starter_id": "open_road", "campaign_id": menu["active_campaign_id"],
            "request_id": str(uuid4()), "hero_name": "Aster"}
    assert c.post("/api/v2/adventures/start", json=body).status_code == 200

    def workshop():
        return {e["name"]: e for e in c.get("/api/v2/assets/workshop").json()["entities"]}

    def scene():
        return c.get("/api/v2/scene/objects").json()["scene"]

    def travel(destination):
        r = c.post("/api/v2/travel", json={"destination": destination, "expected_revision": scene()["revision"]})
        assert r.status_code == 200, r.text

    initial = workshop()
    for name in ("Stoneglass Harbor", "Mara Kell", "Ashwood Spear", "Watch Cloak"):
        assert initial[name]["bundled"] and initial[name]["status"] == "ready"
        assert c.get(f"/api/v2/assets/image/{initial[name]['digest']}").status_code == 200
    assert initial["Aster"]["status"] == "pending"
    assert c.get("/api/v2/assets/scene").json()["digest"] == initial["Stoneglass Harbor"]["digest"]
    creature_digest = sha256(next(ART_ROOT.glob("*_6c72adb1.jpg")).read_bytes()).hexdigest()
    assert "Brinecrawler" not in initial
    assert c.get(f"/api/v2/assets/image/{creature_digest}").status_code == 404
    travel("Lantern Market")
    market = workshop()
    for name in ("Lantern Market", "Old Bram", "Tomas Vorn"):
        assert market[name]["bundled"]
    assert next(e for e in scene()["entities"] if e["title"] == "Old Bram")["art_digest"] == market["Old Bram"]["digest"]
    travel("Stoneglass Harbor")
    travel("Tidewatch Pier")
    pier = workshop()
    assert pier["Tidewatch Pier"]["bundled"]
    assert pier["Brinecrawler"]["digest"] == creature_digest
    assert c.get(f"/api/v2/assets/image/{creature_digest}").headers["content-type"] == "image/jpeg"
    assert next(e for e in scene()["entities"] if e["title"] == "Brinecrawler")["art_digest"] == creature_digest
    assert isolated_db.query(ArtworkBlob).count() == 0
    s = scene()
    override = c.post("/api/v2/assets/import", params={"campaign_id":s["campaign_id"], "world_id":s["world_id"],
        "entity_key":pier["Tidewatch Pier"]["key"]}, files={"file":("custom.png", png("blue"), "image/png")})
    assert override.status_code == 200, override.text
    assert c.get("/api/v2/assets/scene").json()["digest"] == override.json()["digest"]
    assert not workshop()["Tidewatch Pier"].get("bundled")
    assert c.post("/api/v2/adventures/start", json={**body, "request_id":str(uuid4())}).status_code == 200
    assert workshop()["Mara Kell"]["digest"] == initial["Mara Kell"]["digest"]
    assert c.get(f"/api/v2/assets/image/{creature_digest}").status_code == 404
