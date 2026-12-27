"""Isolated acceptance tests for P3 Gameplay Depth & Showcase (DND-019 through DND-022)."""

from __future__ import annotations


def test_dnd019_atomic_trade_double_spend_and_rest(isolated_client):
    c = isolated_client
    assert c.post("/api/v2/showcase/seed").status_code == 200

    # Gold starts at 50; Storm Lantern is 25g (stock 2), Dock Axe is 40g (stock 1)
    m0 = c.get("/api/v2/trade/merchants").json()
    assert m0["player_gold"] == 50

    # Purchase succeeds and updates gold, stock, and inventory atomically
    b1 = c.post("/api/v2/trade/buy", json={"merchant_id": "MER-BRAM", "item_id": "OIL-1", "action_id": "BUY-1"})
    assert b1.status_code == 200
    assert b1.json()["player_gold"] == 25
    assert len(b1.json()["inventory"]["items"]) == 1

    # Duplicate action_id does NOT double-spend
    b1_dup = c.post("/api/v2/trade/buy", json={"merchant_id": "MER-BRAM", "item_id": "OIL-1", "action_id": "BUY-1"})
    assert b1_dup.status_code == 200
    assert b1_dup.json()["player_gold"] == 25
    assert len(b1_dup.json()["inventory"]["items"]) == 1

    # Insufficient funds rejected atomically (Dock Axe costs 40g, have 25g)
    poor = c.post("/api/v2/trade/buy", json={"merchant_id": "MER-BRAM", "item_id": "AXE-1", "action_id": "BUY-POOR"})
    assert poor.status_code == 400
    assert c.get("/api/v2/trade/merchants").json()["player_gold"] == 25

    # Sell item back
    bought_id = b1.json()["inventory"]["items"][0]["id"]
    sold = c.post("/api/v2/trade/sell", json={"merchant_id": "MER-BRAM", "item_id": bought_id, "price": 15})
    assert sold.status_code == 200
    assert sold.json()["player_gold"] == 40

    # Rest advances deterministic world time and heals HP idempotently
    c.post("/api/v2/character", json={"name": "Traveler", "hp": 10, "max_hp": 20})
    r1 = c.post("/api/v2/rest", json={"kind": "short", "action_id": "REST-1"}).json()
    assert r1["hp"] == 15
    assert r1["world_time"] == 60
    r1_dup = c.post("/api/v2/rest", json={"kind": "short", "action_id": "REST-1"}).json()
    assert r1_dup["summary"]["skipped_duplicate"] is True
    assert r1_dup["world_time"] == 60


def test_dnd020_encounter_equipment_bonus_and_exactly_once_rewards(isolated_client):
    c = isolated_client
    c.post("/api/v2/character", json={"name": "Fighter", "hp": 20, "max_hp": 20, "xp": 0})
    c.post("/api/v2/inventory/items", json={"id": "BLD-1", "name": "Fine Sword", "item_category": "weapon", "slot": "main_hand", "stat_modifiers": {"attack": 2}})
    c.post("/api/v2/inventory/equip", json={"item_id": "BLD-1", "slot": "main_hand"})

    # Victory grants XP & gold once and reflects equipment bonus
    e1 = c.post(
        "/api/v2/encounters/resolve",
        json={"encounter_id": "ENC-1", "mode": "structured", "outcome": "victory", "xp_reward": 75, "gold_reward": 20},
    ).json()
    assert e1["result"]["equipment_bonus"] == 2
    assert e1["result"]["xp_awarded"] == 75
    assert e1["player_gold"] == 20

    # Duplicate resolution does NOT award XP/gold twice
    e1_dup = c.post(
        "/api/v2/encounters/resolve",
        json={"encounter_id": "ENC-1", "mode": "structured", "outcome": "victory", "xp_reward": 75, "gold_reward": 20},
    ).json()
    assert e1_dup["result"]["already_resolved"] is True
    assert e1_dup["result"]["xp_awarded"] == 0
    assert c.get("/api/v2/character").json()["character"]["xp"] == 75

    # Narrative flee deals explicit reduced damage
    flee = c.post(
        "/api/v2/encounters/resolve",
        json={"encounter_id": "ENC-2", "mode": "narrative", "outcome": "flee", "damage_on_fail": 6},
    ).json()
    assert flee["result"]["damage_taken"] == 3
    assert flee["result"]["hp"] == 17


def test_dnd021_saltwind_showcase_two_diverging_branches(isolated_client):
    c = isolated_client
    seeded = c.post("/api/v2/showcase/seed").json()
    assert seeded["showcase_id"] == "saltwind-crossing"

    # Privacy check: player view omits secrets
    pv = c.get("/api/v2/state/player").json()
    raw_pv = str(pv)
    assert "smuggler cellar" not in raw_pv
    assert "Hired the saboteur" not in raw_pv
    assert "Foundry Keepers" not in raw_pv  # undiscovered faction

    # Save initial baseline
    base_save = c.post("/api/v2/dm/saves", json={"name": "Saltwind Start"}).json()

    # ── Branch A: Disrupt Harbor Guild and let time expire the quest ──
    c.post("/api/v2/travel", json={"destination": "Tidewatch Pier"})
    c.post("/api/v2/world/factions/FAC-GUILD/intervene", json={"standing_delta": -2, "disrupt_operation": True})
    c.post("/api/v2/world/wait", json={"minutes": 120, "action_id": "BRANCH-A-WAIT"})
    q_a = {q["quest_id"]: q["status"] for q in c.get("/api/v2/world/quests?include_private=true").json()["quests"]}
    f_a = {f["faction_id"]: f["operations"][0]["status"] for f in c.get("/api/v2/world/factions?include_private=true").json()["factions"]}
    assert q_a["QST-BREAKWATER"] == "expired"
    assert f_a["FAC-GUILD"] == "disrupted"

    # ── Branch B: Restore initial save and reinforce Harbor Guild ──
    c.post(f"/api/v2/dm/saves/{base_save['slot_id']}/load")
    c.post("/api/v2/world/factions/FAC-GUILD/intervene", json={"standing_delta": 2, "resource_delta": 2})
    c.post("/api/v2/world/wait", json={"minutes": 30, "action_id": "BRANCH-B-1"})
    c.post("/api/v2/world/wait", json={"minutes": 30, "action_id": "BRANCH-B-2"})
    f_b = {f["faction_id"]: f["operations"][0]["status"] for f in c.get("/api/v2/world/factions?include_private=true").json()["factions"]}
    assert f_b["FAC-GUILD"] == "completed"
    # Materially different causal outcomes confirmed
    assert f_a["FAC-GUILD"] != f_b["FAC-GUILD"]
