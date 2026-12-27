"""End-to-end API integration tests for P6-P10 governance hooks using isolated_client."""

from __future__ import annotations

import json


_PRIVATE_KEYS = {
    "shadow_logged",
    "actor_decisions",
    "committed",
    "rejected",
    "omniscient_exposures",
    "processed_event_ids",
}


def test_governance_status_switches_and_player_safe_wait(isolated_client):
    client = isolated_client

    status = client.get("/api/v2/governance/status")
    assert status.status_code == 200
    data = status.json()
    assert data["switches"]["mode"] == "deterministic"
    assert data["switches"]["enable_llm_reasoning"] is False

    # World wait triggers scheduler + autonomous actors, returns ONLY player-safe summary
    wait_res = client.post("/api/v2/world/wait", json={"minutes": 30, "action_id": "wait-gov-1"})
    assert wait_res.status_code == 200
    body = wait_res.json()
    gov = body["governance"]
    assert gov["enabled"] is True
    assert gov["mode"] == "deterministic"
    assert gov["revision"] == body["revision"]
    # No private agent diagnostics leak to player payloads
    assert not (set(gov.keys()) & _PRIVATE_KEYS)

    # Routine wait must NOT create a junk quest
    quests = client.get("/api/v2/world/quests")
    assert quests.status_code == 200
    assert quests.json().get("quests", []) == []

    # Duplicate world wait skips governance cleanly
    dup = client.post("/api/v2/world/wait", json={"minutes": 30, "action_id": "wait-gov-1"})
    assert dup.status_code == 200
    assert dup.json()["governance"].get("skipped") == "duplicate_action_id"


def test_global_shadow_mode_blocks_mutations_and_scrubs_payload(isolated_client):
    client = isolated_client

    sw_res = client.post(
        "/api/v2/governance/switches",
        json={"mode": "shadow", "domain_modes": {"quest": "active", "faction": "deterministic", "story": "active", "actor": "active"}},
    )
    assert sw_res.status_code == 200

    enc = client.post(
        "/api/v2/encounters/resolve",
        json={"encounter_id": "enc_shadow_1", "mode": "structured", "outcome": "victory", "xp_reward": 50, "gold_reward": 10},
    )
    assert enc.status_code == 200
    gov = enc.json()["governance"]
    assert gov["mode"] == "shadow"
    assert not (set(gov.keys()) & _PRIVATE_KEYS)

    # Verify zero agent quests were committed in shadow mode
    quests = client.get("/api/v2/world/quests")
    assert quests.status_code == 200
    assert quests.json().get("quests", []) == []

    # Duplicate encounter resolve skips governance
    dup_enc = client.post(
        "/api/v2/encounters/resolve",
        json={"encounter_id": "enc_shadow_1", "mode": "structured", "outcome": "victory", "xp_reward": 50, "gold_reward": 10},
    )
    assert dup_enc.status_code == 200
    assert dup_enc.json()["governance"].get("skipped") == "already_resolved"


def test_disabled_mode_skips_governance_on_travel(isolated_client):
    client = isolated_client

    seed = client.post("/api/v2/showcase/seed")
    assert seed.status_code == 200

    sw_res = client.post("/api/v2/governance/switches", json={"mode": "disabled"})
    assert sw_res.status_code == 200

    map_res = client.get("/api/v2/map")
    assert map_res.status_code == 200
    reachable = map_res.json().get("reachable_destinations") or []
    if reachable:
        trv = client.post("/api/v2/travel", json={"destination": reachable[0]})
        assert trv.status_code == 200
        assert trv.json()["governance"]["enabled"] is False
        assert trv.json()["governance"]["mode"] == "disabled"
        assert trv.json()["revision"] == trv.json()["governance"]["revision"]


def test_dm_turn_stream_wires_governance_and_returns_latest_revision(isolated_client, monkeypatch):
    from core.dm_pipeline_v2 import DMPipelineV2

    async def fake_assess(msg, genre=""):
        return {
            "intent": "roleplay",
            "scene_mood": "calm",
            "needs_roll": False,
            "rules_fit": True,
            "story_shifted": False,
            "reply_mode": "calm_beat",
            "difficulty": "medium",
        }

    async def fake_stream(**kwargs):
        yield "The harbor lamp flickers near the missing ship manifest."

    monkeypatch.setattr(DMPipelineV2, "assess_turn", staticmethod(fake_assess))
    monkeypatch.setattr(DMPipelineV2, "stream_turn", lambda self, **kw: fake_stream(**kw))

    client = isolated_client
    client.post("/api/v2/character", json={"name": "Scout", "hp": 20, "max_hp": 20})
    res = client.post(
        "/api/v2/dm/turn/stream",
        json={"player_id": "player_1", "message": "Look around the quiet harbor for clues about the missing ship."},
    )
    assert res.status_code == 200
    done_events = []
    for line in res.text.splitlines():
        if line.startswith("data: "):
            payload = json.loads(line[6:])
            if payload.get("type") == "done":
                done_events.append(payload)
    assert len(done_events) == 1
    done = done_events[0]
    assert "governance" in done
    assert done["governance"]["enabled"] is True
    assert done["governance"]["revision"] == done["revision"]
    assert not (set(done["governance"].keys()) & _PRIVATE_KEYS)
