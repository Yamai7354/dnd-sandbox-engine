"""Isolated acceptance tests for P1 Playable Game Surface (DND-008 through DND-012)."""

from __future__ import annotations

from pathlib import Path

from core.session_store import scoped_set
from core.story_director import DirectorNotes, StoryFaction, StoryLocation, StoryNPC, StoryQuest


def _seed_director_world(isolated_app) -> None:
    db = isolated_app.state.db
    notes = DirectorNotes(
        premise="A coastal town hides a sunken archive.",
        starting_location="Harbor Gate",
        locations=[
            StoryLocation(
                name="Harbor Gate",
                kind="settlement",
                description="Fog rolls over salted cobbles.",
                secret="A trapdoor sits under the toll booth.",
                connected_to=["Old Market", "Sunken Vault"],
            ),
            StoryLocation(
                name="Old Market",
                kind="district",
                description="Lantern-lit stalls selling dried fish and rope.",
                secret="The fishmonger runs a cipher ring.",
                connected_to=["Harbor Gate"],
            ),
            StoryLocation(
                name="Sunken Vault",
                kind="dungeon",
                description="Submerged chamber beneath the quay.",
                secret="Contains the stolen seal.",
                connected_to=["Harbor Gate"],
            ),
        ],
        npcs=[
            StoryNPC(
                name="Captain Vane",
                role="Harbor Master",
                location="Harbor Gate",
                faction="Harbor Watch",
                motive="Cover up missing manifests.",
                secret="Paid off by smugglers.",
            )
        ],
        factions=[
            StoryFaction(
                name="Harbor Watch",
                goal="Keep order at the docks.",
                secret="Short on guards.",
                threat_if_ignored="Curfew enacted.",
                standing=2,
            )
        ],
        quests=[
            StoryQuest(
                title="Find the Manifest",
                kind="story",
                summary="Track down the missing cargo ledger.",
                hook="Vane drops a torn page.",
                stakes="The port closes.",
                status="active",
            )
        ],
        next_beats=["Ambushed at midnight"],
        secret_twists=["Vane is the smuggler"],
    )
    scoped_set(db, "test-campaign", "test-world", "dm_director_notes", notes.model_dump())
    scoped_set(db, "test-campaign", "test-world", "player_location", "Harbor Gate")


def test_dnd008_player_projection_hides_secrets_and_undiscovered_entities(isolated_client, isolated_app):
    _seed_director_world(isolated_app)
    c = isolated_client

    c.post("/api/v2/clocks", json={"label": "Visible Tide", "segments": 4, "hidden": False})
    c.post("/api/v2/clocks", json={"label": "Hidden Ambush", "segments": 4, "hidden": True})

    sess = c.get("/api/v2/dm/session").json()
    pv = c.get("/api/v2/state/player").json()
    assert pv["revision"] == sess["revision"]

    raw_str = str(pv)
    assert "trapdoor" not in raw_str
    assert "cipher ring" not in raw_str
    assert "Paid off by smugglers" not in raw_str
    assert "Cover up missing manifests" not in raw_str
    assert "Hidden Ambush" not in raw_str
    assert "Sunken Vault" not in raw_str
    assert "Find the Manifest" not in raw_str
    assert pv["visible_npcs"] == []
    assert pv["visible_factions"] == []
    assert pv["visible_quests"] == []
    assert [clk["label"] for clk in pv["visible_clocks"]] == ["Visible Tide"]

    # Explicit discovery reveals entity and bumps revision
    rev_before = pv["revision"]
    d_npc = c.post("/api/v2/state/discover", json={"kind": "npc", "key": "Captain Vane", "source": "dialogue"})
    assert d_npc.status_code == 200
    assert d_npc.json()["added"] is True
    assert d_npc.json()["revision"] == rev_before + 1
    npcs = d_npc.json()["state"]["visible_npcs"]
    assert len(npcs) == 1
    assert npcs[0]["name"] == "Captain Vane"
    assert "motive" not in npcs[0]
    assert "secret" not in npcs[0]


def test_dnd010_map_and_travel_validation_and_persistence(isolated_client, isolated_app):
    _seed_director_world(isolated_app)
    c = isolated_client

    # Before discovering route to Old Market, map only shows Harbor Gate and no hidden vault
    m0 = c.get("/api/v2/map").json()
    assert m0["current_location"] == "Harbor Gate"
    assert [l["name"] for l in m0["locations"]] == ["Harbor Gate"]
    assert m0["reachable_destinations"] == []

    # Invalid / undiscovered travel rejected without teleporting
    bad = c.post("/api/v2/travel", json={"destination": "Sunken Vault"})
    assert bad.status_code == 400
    assert c.get("/api/v2/map").json()["current_location"] == "Harbor Gate"

    # Discover route to Old Market -> becomes reachable
    c.post("/api/v2/state/discover", json={"kind": "route", "key": "Harbor Gate->Old Market", "source": "map_scrap"})
    m1 = c.get("/api/v2/map").json()
    assert "Old Market" in m1["reachable_destinations"]
    assert "Sunken Vault" not in m1["reachable_destinations"]

    # Travel succeeds and updates location + revision
    tr = c.post("/api/v2/travel", json={"destination": "Old Market"})
    assert tr.status_code == 200
    assert tr.json()["location"] == "Old Market"
    assert c.get("/api/v2/dm/session").json()["location"] == "Old Market"

    # Save & restore preserves discovered routes
    saved = c.post("/api/v2/dm/saves", json={"name": "At Market"}).json()
    c.post("/api/v2/travel", json={"destination": "Harbor Gate"})
    assert c.get("/api/v2/dm/session").json()["location"] == "Harbor Gate"
    c.post(f"/api/v2/dm/saves/{saved['slot_id']}/load")
    m_restored = c.get("/api/v2/map").json()
    assert m_restored["current_location"] == "Old Market"
    assert any(r["to"] == "Old Market" or r["from"] == "Old Market" for r in m_restored["routes"])


def test_dnd011_inventory_equip_unequip_and_validation(isolated_client):
    c = isolated_client

    added = c.post("/api/v2/inventory/items", json={"id": "SWD-1", "name": "Iron Blade", "item_category": "weapon", "slot": "main_hand"})
    assert added.status_code == 200
    assert len(added.json()["inventory"]["items"]) == 1

    # Invalid slot rejected
    bad_slot = c.post("/api/v2/inventory/equip", json={"item_id": "SWD-1", "slot": "wings"})
    assert bad_slot.status_code == 400

    # Unknown item rejected
    bad_item = c.post("/api/v2/inventory/equip", json={"item_id": "NOPE", "slot": "main_hand"})
    assert bad_item.status_code == 404

    # Equip succeeds and appears in equipped slots
    eq = c.post("/api/v2/inventory/equip", json={"item_id": "SWD-1", "slot": "main_hand"})
    assert eq.status_code == 200
    assert eq.json()["inventory"]["equipped"]["main_hand"]["name"] == "Iron Blade"

    # Export/import preserves equipped item
    exported = c.get("/api/v2/campaign/export").json()
    assert any(i["id"] == "SWD-1" and i["equipped"] is True for i in exported["state"]["inventory_items"])

    # Unequip succeeds
    uneq = c.post("/api/v2/inventory/unequip", json={"item_id": "SWD-1"})
    assert uneq.status_code == 200
    assert uneq.json()["inventory"]["equipped"]["main_hand"] is None

    # Delete removes item
    assert c.delete("/api/v2/inventory/items/SWD-1").status_code == 200
    assert c.get("/api/v2/inventory").json()["items"] == []


def test_dnd012_journal_idempotency_and_privacy(isolated_client, isolated_app):
    _seed_director_world(isolated_app)
    c = isolated_client

    # Reveal quest and faction
    c.post("/api/v2/state/discover", json={"kind": "quest", "key": "Find the Manifest", "source": "clue"})
    c.post("/api/v2/state/discover", json={"kind": "faction", "key": "Harbor Watch", "source": "rumor"})

    # Idempotent journal entry by event_id
    e1 = c.post("/api/v2/journal", json={"event_id": "EVT-100", "category": "discovery", "title": "Saw torn ledger", "detail": "In the toll booth."})
    e2 = c.post("/api/v2/journal", json={"event_id": "EVT-100", "category": "discovery", "title": "Saw torn ledger", "detail": "Duplicate retry."})
    assert e1.json()["added"] is True
    assert e2.json()["added"] is False

    j = c.get("/api/v2/journal").json()
    assert len([x for x in j["entries"] if x["event_id"] == "EVT-100"]) == 1
    assert [q["title"] for q in j["quests"]] == ["Find the Manifest"]
    assert j["factions"][0]["name"] == "Harbor Watch"
    assert j["factions"][0]["attitude"] == "friendly"
    # Private fields absent
    raw = str(j)
    assert "Short on guards" not in raw
    assert "Vane drops a torn page" not in raw


def test_dnd009_frontend_scene_components_present():
    app_src = Path("e:/ai/dnd/client/src/App.jsx").read_text(encoding="utf-8")
    assert "WorldMapPanel" in app_src
    assert "CharacterPanel" in app_src
    assert "JournalPanel" in app_src
    assert Path("e:/ai/dnd/client/src/components/WorldMapPanel.jsx").exists()
    assert Path("e:/ai/dnd/client/src/components/CharacterPanel.jsx").exists()
    assert Path("e:/ai/dnd/client/src/components/JournalPanel.jsx").exists()
