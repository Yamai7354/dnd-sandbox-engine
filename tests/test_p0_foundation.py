"""Isolated acceptance tests for P0 Foundation (DND-001 through DND-007)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from core.memory.hub import CampaignMemoryHub
from core.memory.three_state import EpisodeChannelRecord, MemoryChannel, MemoryEpisode
from core.story_director import DirectorNotes


def _parse_sse(text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


# ── DND-002: Campaign & World Identity ───────────────────────────────────────

def test_dnd002_switch_worlds_isolates_state(isolated_client):
    c = isolated_client

    # Create and populate world A
    assert c.post("/api/v2/sessions", json={"campaign_id": "camp-a", "world_id": "world-a", "switch": True}).status_code == 200
    assert c.post("/api/v2/character", json={"name": "Alice", "hp": 18, "max_hp": 20}).status_code == 200
    assert c.post("/api/v2/clocks", json={"label": "Clock A", "segments": 4, "filled": 1}).status_code == 200

    # Create and populate world B
    assert c.post("/api/v2/sessions", json={"campaign_id": "camp-b", "world_id": "world-b", "switch": True}).status_code == 200
    assert c.post("/api/v2/character", json={"name": "Bob", "hp": 9, "max_hp": 12}).status_code == 200
    assert c.post("/api/v2/clocks", json={"label": "Clock B", "segments": 6, "filled": 3}).status_code == 200

    # Switch back to A -> verify zero cross-contamination
    sw_a = c.post("/api/v2/sessions/switch", json={"campaign_id": "camp-a", "world_id": "world-a"})
    assert sw_a.status_code == 200
    assert sw_a.json()["character"]["name"] == "Alice"
    assert [clk["label"] for clk in sw_a.json()["clocks"]] == ["Clock A"]

    # Switch back to B -> verify B intact
    sw_b = c.post("/api/v2/sessions/switch", json={"campaign_id": "camp-b", "world_id": "world-b"})
    assert sw_b.status_code == 200
    assert sw_b.json()["character"]["name"] == "Bob"
    assert [clk["label"] for clk in sw_b.json()["clocks"]] == ["Clock B"]


def test_dnd002_invalid_world_id_rejected(isolated_client):
    resp = isolated_client.post("/api/v2/sessions", json={"campaign_id": "../evil", "world_id": "ok"})
    assert resp.status_code == 400


def test_dnd002_resume_does_not_heal_dead_character_or_duplicate_clocks(isolated_client, isolated_app, monkeypatch):
    c = isolated_client

    # Stub generate_text and generate_world_blueprint
    async def fake_gen_text(prompt, **kwargs):
        return "You stand in the quiet square."

    async def fake_blueprint(router, **kwargs):
        notes = DirectorNotes(starting_location="Ash Square", premise="A mystery")
        from core.campaign_state import DynamicClock
        return notes, [DynamicClock(label="Watch Patrol", segments=4, filled=0)]

    monkeypatch.setattr(isolated_app.state.llm_router, "generate_text", fake_gen_text, raising=False)
    import api.v2_routes as routes_mod
    monkeypatch.setattr(routes_mod, "generate_world_blueprint", fake_blueprint)

    # First start creates blueprint and clock
    r1 = c.post("/api/v2/dm/start", json={"world_idea": "Foggy port"})
    assert r1.status_code == 200
    assert len(c.get("/api/v2/clocks").json()["clocks"]) == 1

    # Character dies
    c.post("/api/v2/character", json={"name": "Hero", "hp": 0, "max_hp": 20})
    assert c.get("/api/v2/character").json()["character"]["dead"] is True

    # Resume existing story without new_run -> must NOT heal and must NOT duplicate starter clocks
    r2 = c.post("/api/v2/dm/start", json={"world_idea": ""})
    assert r2.status_code == 200
    assert r2.json()["resumed"] is True
    assert r2.json()["player_dead"] is True
    assert r2.json()["hp"] == 0
    assert len(c.get("/api/v2/clocks").json()["clocks"]) == 1


def test_dnd002_world_generate_rejects_mismatched_world_id(isolated_client):
    resp = isolated_client.post(
        "/api/v2/world/generate",
        json={"concept": "Sky islands", "world_id": "different-world", "adopt_world": False},
    )
    assert resp.status_code == 409


# ── DND-003: Authoritative Action & Turn Transaction Contract ────────────────

def test_dnd003_turn_idempotency_and_stale_revision(isolated_client, isolated_app, monkeypatch):
    c = isolated_client
    c.post("/api/v2/character", json={"name": "Scout", "hp": 20, "max_hp": 20})

    async def fake_assess(msg, genre=""):
        return {"intent": "roleplay", "scene_mood": "calm", "needs_roll": False, "rules_fit": True, "story_shifted": False, "reply_mode": "calm_beat", "difficulty": "medium"}

    async def fake_stream(**kwargs):
        yield "The gatekeeper nods."

    pipeline = isolated_app.state.db  # unused
    # Access router's pipeline via monkeypatching DMPipelineV2 methods
    from core.dm_pipeline_v2 import DMPipelineV2
    monkeypatch.setattr(DMPipelineV2, "assess_turn", staticmethod(fake_assess))
    monkeypatch.setattr(DMPipelineV2, "stream_turn", lambda self, **kw: fake_stream(**kw))

    sess = c.get("/api/v2/dm/session").json()
    rev0 = sess["revision"]

    # First submission commits and bumps revision
    r1 = c.post("/api/v2/dm/turn/stream", json={"message": "Greet the guard", "turn_id": "TRN-ABC", "expected_revision": rev0})
    assert r1.status_code == 200
    ev1 = _parse_sse(r1.text)
    assert any(e["type"] == "token" and e.get("provisional") is True for e in ev1)
    done1 = [e for e in ev1 if e["type"] == "done"]
    assert len(done1) == 1
    assert done1[0]["committed"] is True
    final_revision = c.get("/api/v2/dm/session").json()["revision"]
    assert final_revision >= rev0 + 1  # governed proposals may commit additional revisions
    assert done1[0]["revision"] == final_revision

    # Duplicate turn_id returns idempotent replay without creating a second revision
    r2 = c.post("/api/v2/dm/turn/stream", json={"message": "Greet the guard", "turn_id": "TRN-ABC"})
    assert r2.status_code == 200
    ev2 = _parse_sse(r2.text)
    done2 = [e for e in ev2 if e["type"] == "done"]
    assert len(done2) == 1
    assert done2[0].get("idempotent_replay") is True
    assert done2[0]["revision"] == final_revision
    assert c.get("/api/v2/dm/session").json()["revision"] == final_revision

    # Stale revision is rejected explicitly with 409
    r3 = c.post("/api/v2/dm/turn/stream", json={"message": "Walk inside", "turn_id": "TRN-DEF", "expected_revision": rev0})
    assert r3.status_code == 409


def test_dnd003_failed_stream_leaves_no_partial_mutation(isolated_client, monkeypatch):
    c = isolated_client
    c.post("/api/v2/character", json={"name": "Scout", "hp": 20, "max_hp": 20})

    async def fake_assess(msg, genre=""):
        return {"intent": "combat", "scene_mood": "tense", "needs_roll": False, "rules_fit": True, "story_shifted": False, "reply_mode": "action_beat", "difficulty": "hard"}

    async def failing_stream(**kwargs):
        yield "Partial..."
        raise RuntimeError("Simulated LLM outage")

    from core.dm_pipeline_v2 import DMPipelineV2
    monkeypatch.setattr(DMPipelineV2, "assess_turn", staticmethod(fake_assess))
    monkeypatch.setattr(DMPipelineV2, "stream_turn", lambda self, **kw: failing_stream(**kw))

    rev_before = c.get("/api/v2/dm/session").json()["revision"]
    msg_before = len(c.get("/api/v2/dm/session").json()["messages"])

    r = c.post("/api/v2/dm/turn/stream", json={"message": "Swing sword", "turn_id": "TRN-FAIL"})
    assert r.status_code == 200
    events = _parse_sse(r.text)
    assert events[-1]["type"] == "error"
    assert events[-1]["committed"] is False
    # No revision bump and no partial chat committed
    sess_after = c.get("/api/v2/dm/session").json()
    assert sess_after["revision"] == rev_before
    assert len(sess_after["messages"]) == msg_before


# ── DND-004: Server-Owned Pending Checks ─────────────────────────────────────

def test_dnd004_pending_check_rejects_forged_and_duplicate(isolated_client, monkeypatch):
    c = isolated_client
    c.post("/api/v2/character", json={"name": "Thief", "hp": 20, "max_hp": 20})

    # Forged client-supplied roll_result without check_id is rejected
    forged = c.post(
        "/api/v2/dm/turn/stream",
        json={"message": "Pick lock", "roll_result": {"system": "d20", "rolls": [20], "chosen": 20, "modifier": 0, "total": 20, "outcome": "critical_success", "summary": "nat 20"}},
    )
    assert forged.status_code == 400

    async def fake_assess(msg, genre=""):
        return {"intent": "investigate", "scene_mood": "tense", "needs_roll": True, "rules_fit": True, "story_shifted": False, "reply_mode": "action_beat", "difficulty": "medium"}

    from core.dm_pipeline_v2 import DMPipelineV2
    monkeypatch.setattr(DMPipelineV2, "assess_turn", staticmethod(fake_assess))

    # Turn pauses and returns server-owned check_id
    r_prompt = c.post("/api/v2/dm/turn/stream", json={"message": "Pick the iron lock", "turn_id": "TRN-CHK"})
    ev = _parse_sse(r_prompt.text)
    assert ev[0]["type"] == "roll_required"
    check_id = ev[0]["check_id"]
    assert check_id.startswith("CHK-")

    # Manual roll with invalid face value rejected
    bad_manual = c.post(f"/api/v2/checks/{check_id}/resolve", json={"manual_rolls": [99]})
    assert bad_manual.status_code == 400

    # Valid manual roll resolves once with identical ruleset logic (nat 20 = critical_success)
    ok_res = c.post(f"/api/v2/checks/{check_id}/resolve", json={"manual_rolls": [20]})
    assert ok_res.status_code == 200
    assert ok_res.json()["outcome"]["outcome"] == "critical_success"

    # Duplicate resolution rejected with 409
    dup = c.post(f"/api/v2/checks/{check_id}/resolve", json={"manual_rolls": [1]})
    assert dup.status_code == 409


# ── DND-005: Versioned Save, Restore, Reset, Undo ────────────────────────────

def test_dnd005_save_restore_schema_version_and_export_roundtrip(isolated_client):
    c = isolated_client

    # Set initial state A
    c.post("/api/v2/character", json={"name": "Mira", "hp": 18, "max_hp": 20})
    clk = c.post("/api/v2/clocks", json={"label": "Storm", "segments": 4, "filled": 1}).json()
    saved = c.post("/api/v2/dm/saves", json={"name": "Checkpoint A"}).json()
    assert saved["schema_version"] == 2
    slot_id = saved["slot_id"]

    # Mutate state
    c.post("/api/v2/character", json={"name": "Mira", "hp": 5, "max_hp": 20})
    c.post(f"/api/v2/clocks/{clk['id']}/tick", json={"amount": 2})

    # Export and verify schema version 2
    exported = c.get("/api/v2/campaign/export").json()
    assert exported["schema_version"] == 2

    # Restore A
    assert c.post(f"/api/v2/dm/saves/{slot_id}/load").status_code == 200
    assert c.get("/api/v2/character").json()["character"]["hp"] == 18
    clocks = c.get("/api/v2/clocks").json()["clocks"]
    assert clocks[0]["filled"] == 1

    # Refuse incompatible future schema version visibly
    bad_import = c.post("/api/v2/campaign/import", json={"schema_version": 99})
    assert bad_import.status_code == 400


def test_dnd005_reset_scoped_to_active_campaign_only(isolated_client):
    c = isolated_client

    c.post("/api/v2/sessions", json={"campaign_id": "keep-me", "world_id": "w1", "switch": True})
    c.post("/api/v2/character", json={"name": "Keeper", "hp": 15, "max_hp": 15})

    c.post("/api/v2/sessions", json={"campaign_id": "wipe-me", "world_id": "w2", "switch": True})
    c.post("/api/v2/character", json={"name": "Gone", "hp": 10, "max_hp": 10})
    assert c.post("/api/v2/dm/reset", json={"clear_lore": True, "clear_character": True}).status_code == 200
    assert c.get("/api/v2/character").json()["character"] is None

    # Other campaign untouched
    sw = c.post("/api/v2/sessions/switch", json={"campaign_id": "keep-me", "world_id": "w1"}).json()
    assert sw["character"]["name"] == "Keeper"


# ── DND-006: KG & Semantic Memory Sync & Filtering ───────────────────────────

def test_dnd006_idempotent_episode_and_retired_world_vector_filter(isolated_data_dir, mock_vector_store):
    hub = CampaignMemoryHub(
        "mem-test",
        data_root=isolated_data_dir,
        qdrant_url="",
        qdrant_store=mock_vector_store,
        use_memory_only=True,
    )
    scope = hub.issue_campaign("world-new")
    ep = MemoryEpisode(
        episode_id="EP-001",
        player_id="p1",
        intent="roleplay",
        location="Harbor",
        channels=[
            EpisodeChannelRecord(
                record_id="REC-1",
                episode_id="EP-001",
                channel=MemoryChannel.CONTENT,
                text="The harbor bell rang three times.",
                location="Harbor",
            )
        ],
    )
    assert hub is not None
    assert scope.record_episode(ep, revision=2) is True
    count_after_first = len(list(scope._kernel.store.all_statements()))
    # Retry same episode -> idempotent, zero duplicate statements
    assert scope.record_episode(ep, revision=2) is True
    count_after_second = len(list(scope._kernel.store.all_statements()))
    assert count_after_first == count_after_second

    # Vector provenance filtering: stale revision and retired/wrong world excluded
    scope.upsert_vector(entity_id="v1", vector=[0.1, 0.2], text="Current fact", revision=2)
    scope.upsert_vector(entity_id="v2", vector=[0.1, 0.2], text="Future fact after restore", revision=10)
    scope.upsert_vector(entity_id="v3", vector=[0.1, 0.2], text="Superseded note", revision=2, is_current=False)

    hits = scope.search_semantic([0.1, 0.2], max_revision=5)
    assert hits == ["Current fact"]
    hub.close()


# ── DND-007: Integration Drift & Hide Private World Data ─────────────────────

def test_dnd007_hidden_clocks_and_debug_endpoints_protected(isolated_client, monkeypatch):
    c = isolated_client
    c.post("/api/v2/clocks", json={"label": "Visible Alarm", "segments": 4, "hidden": False})
    c.post("/api/v2/clocks", json={"label": "Secret Plot", "segments": 4, "hidden": True})

    # Public player view omits hidden clocks
    pub_clocks = c.get("/api/v2/clocks").json()["clocks"]
    assert [clk["label"] for clk in pub_clocks] == ["Visible Alarm"]

    # When invite token is set, hidden clocks and debug endpoints require token
    monkeypatch.setenv("DND_INVITE_TOKEN", "dev-secret")
    assert c.get("/api/v2/clocks?include_hidden=true").status_code == 401
    assert c.get("/api/v2/kg/stats").status_code == 401
    assert c.get("/api/v2/kg/view").status_code == 401
    assert c.get("/api/v2/dm/director").status_code == 401

    headers = {"X-DND-Token": "dev-secret"}
    all_clocks = c.get("/api/v2/clocks?include_hidden=true", headers=headers).json()["clocks"]
    assert len(all_clocks) == 2
    assert c.get("/api/v2/kg/stats", headers=headers).status_code == 200


def test_dnd007_vite_proxy_and_diceroller_clean():
    vite_cfg = Path("e:/ai/dnd/client/vite.config.js").read_text(encoding="utf-8")
    assert "8000" not in vite_cfg
    assert "8001" in vite_cfg

    dice_src = Path("e:/ai/dnd/client/src/components/DiceRoller.jsx").read_text(encoding="utf-8")
    assert "/api/combat/start" not in dice_src
