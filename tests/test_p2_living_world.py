"""Isolated acceptance tests for P2 Living World (DND-013 through DND-018)."""

from __future__ import annotations

from core.campaign_state import DynamicClock
from core.living_world import (
    FactionOperation,
    FactionState,
    NPCActor,
    QuestRecord,
    WorldEvent,
    WorldSimulationState,
    advance_world_time,
    apply_faction_intervention,
    build_grounded_narration_context,
    grant_npc_knowledge,
    propose_npc_action,
    save_living_world,
    transition_quest,
)


# ── DND-013: World Time & Bounded Deterministic Scheduler ────────────────────

def test_dnd013_deterministic_replay_and_budget_preservation():
    def _make_state() -> WorldSimulationState:
        return WorldSimulationState(
            world_time=0,
            rng_seed=1234,
            pending_events=[
                WorldEvent(event_id="E1", due_time=10, title="Bell tolls"),
                WorldEvent(event_id="E2", due_time=20, title="Courier arrives"),
                WorldEvent(event_id="E3", due_time=30, title="Gate closes"),
            ],
        )

    s1 = _make_state()
    s2 = _make_state()

    r1 = advance_world_time(s1, minutes=30, action_id="ACT-1", max_events_per_tick=2)
    r2 = advance_world_time(s2, minutes=30, action_id="ACT-1", max_events_per_tick=2)
    assert r1 == r2
    assert r1["events_resolved"] == ["E1", "E2"]
    assert r1["events_still_pending"] == 1
    assert s1.pending_events[0].event_id == "E3"

    # Retrying the same action_id does NOT advance time twice
    dup = advance_world_time(s1, minutes=30, action_id="ACT-1", max_events_per_tick=2)
    assert dup["skipped_duplicate"] is True
    assert s1.world_time == 30


# ── DND-014: Persistent NPC Actors, Goals & Local Knowledge ──────────────────

def test_dnd014_conflicting_npc_goals_and_local_knowledge():
    state = WorldSimulationState()
    guard = NPCActor(npc_id="N1", name="Sergeant", role="Guard", location="Gate", goals=["Protect the gate"])
    smuggler = NPCActor(npc_id="N2", name="Rook", role="Smuggler", location="Docks", goals=["Smuggle cargo for profit"], resources=1)

    grant_npc_knowledge(guard, "Curfew starts at dusk")
    assert "Curfew starts at dusk" in guard.knowledge
    assert "Curfew starts at dusk" not in smuggler.knowledge

    p_guard = propose_npc_action(guard, state)
    p_smuggler = propose_npc_action(smuggler, state)
    assert p_guard["action"] == "patrol"
    assert p_smuggler["action"] == "scheme"
    assert p_guard["action"] != p_smuggler["action"]


# ── DND-015: Faction Strategies & Off-Screen Action ──────────────────────────

def test_dnd015_faction_resources_and_intervention_contrast():
    def _make() -> WorldSimulationState:
        return WorldSimulationState(
            faction_states=[
                FactionState(
                    faction_id="F1",
                    name="Iron Guild",
                    resources=2,
                    operations=[
                        FactionOperation(op_id="OP1", label="Blockade", resource_cost=1, required_progress=2, target="Bridge")
                    ],
                )
            ]
        )

    # Path A: No intervention -> operation progresses and completes
    a = _make()
    advance_world_time(a, minutes=60, action_id="T1")
    advance_world_time(a, minutes=60, action_id="T2")
    assert a.faction_states[0].operations[0].status == "completed"
    assert a.faction_states[0].resources == 0

    # Path B: Player disrupts operation -> halted before completion
    b = _make()
    apply_faction_intervention(b, "F1", standing_delta=-2, disrupt_operation=True)
    advance_world_time(b, minutes=60, action_id="T1")
    assert b.faction_states[0].operations[0].status == "disrupted"
    assert b.faction_states[0].resources == 2


# ── DND-016: Exactly-Once Threat Clocks & Delayed Consequences ───────────────

def test_dnd016_clock_resolves_exactly_once():
    clk = DynamicClock(id="CLK-1", label="Bridge Alarm", segments=2, filled=1, consequence="Bridge sealed")
    assert clk.tick(1) is True
    assert clk.status == "triggered"
    assert clk.completed is True

    state = WorldSimulationState()
    s1 = advance_world_time(state, minutes=15, action_id="W1", clocks=[clk])
    assert s1["clocks_resolved"] == ["CLK-1"]
    assert clk.status == "resolved"
    assert len([e for e in state.resolved_events if e.kind == "clock_consequence"]) == 1

    # Subsequent tick MUST NOT re-fire or re-resolve
    assert clk.tick(1) is False
    s2 = advance_world_time(state, minutes=15, action_id="W2", clocks=[clk])
    assert s2["clocks_resolved"] == []
    assert len([e for e in state.resolved_events if e.kind == "clock_consequence"]) == 1


# ── DND-017: Event-Driven Quest & Opportunity Transitions ────────────────────

def test_dnd017_quest_expiration_and_branching():
    state = WorldSimulationState(
        world_time=0,
        quest_records=[
            QuestRecord(quest_id="Q1", title="Escort Caravan", status="active", deadline_time=60, is_player_visible=True),
            QuestRecord(quest_id="Q2", title="Deliver Letter", status="offered", deadline_time=120, is_player_visible=False),
        ],
    )
    # Time passes deadline -> Q1 expires deterministically
    res = advance_world_time(state, minutes=60, action_id="WAIT-60")
    assert "Q1" in res["quests_expired"]
    assert state.quest_records[0].status == "expired"
    # Cannot transition out of terminal expired state
    assert transition_quest(state, "Q1", "resolved") is False
    # Q2 still offered and hidden
    assert state.quest_records[1].status == "offered"
    assert state.quest_records[1].is_player_visible is False


# ── DND-018: Grounded Narration Context ──────────────────────────────────────

def test_dnd018_grounded_narration_context_uses_local_perception():
    state = WorldSimulationState(
        world_time=90,
        npc_actors=[
            NPCActor(npc_id="N1", name="Mira", role="Innkeeper", location="Inn", goals=["Secretly poison the mayor"], knowledge=["Heard shouting outside"]),
            NPCActor(npc_id="N2", name="Shadow", role="Spy", location="Sewers", knowledge=["Tunnel password"]),
        ],
        resolved_events=[
            WorldEvent(event_id="E1", kind="clock_consequence", title="Curfew sounded", detail="Bells rang twice.", location="Inn", status="resolved", discoverable=True),
            WorldEvent(event_id="E2", kind="faction_action", title="Hidden ambush", detail="Secret plot.", location="Sewers", status="resolved", discoverable=False),
        ],
    )
    ctx = build_grounded_narration_context(state, current_location="Inn")
    assert "World Time: 90 minutes" in ctx
    assert "Curfew sounded" in ctx
    assert "Mira" in ctx
    assert "Heard shouting outside" in ctx
    # Secret goals, distant NPCs, and non-discoverable events must NOT leak
    assert "poison the mayor" not in ctx
    assert "Tunnel password" not in ctx
    assert "Hidden ambush" not in ctx


# ── API integration tests for P2 routes ──────────────────────────────────────

def test_p2_api_wait_intervene_and_save_roundtrip(isolated_client, isolated_app):
    db = isolated_app.state.db
    lw = WorldSimulationState(
        world_time=0,
        faction_states=[
            FactionState(
                faction_id="F1",
                name="Dock Union",
                resources=3,
                operations=[FactionOperation(op_id="O1", label="Strike", resource_cost=1, required_progress=3)],
            )
        ],
        npc_actors=[
            NPCActor(npc_id="N1", name="Bran", role="Foreman", location="Quay", goals=["Protect workers"], knowledge=["Warehouse locked"]),
        ],
        quest_records=[
            QuestRecord(quest_id="Q1", title="Hidden Plot", status="offered", is_player_visible=False),
            QuestRecord(quest_id="Q2", title="Public Notice", status="active", is_player_visible=True),
        ],
    )
    save_living_world(db, "test-campaign", "test-world", lw)
    c = isolated_client

    # Public quests omit hidden offered quest
    pq = c.get("/api/v2/world/quests").json()["quests"]
    assert [q["title"] for q in pq] == ["Public Notice"]

    # Wait advances time once; duplicate action_id skipped
    w1 = c.post("/api/v2/world/wait", json={"minutes": 30, "action_id": "WAIT-API-1"}).json()
    assert w1["world_time"] == 30
    w2 = c.post("/api/v2/world/wait", json={"minutes": 30, "action_id": "WAIT-API-1"}).json()
    assert w2["summary"]["skipped_duplicate"] is True
    assert w2["world_time"] == 30

    # Save & restore preserves world_time
    saved = c.post("/api/v2/dm/saves", json={"name": "At 30m"}).json()
    c.post("/api/v2/world/wait", json={"minutes": 60, "action_id": "WAIT-API-2"})
    assert c.get("/api/v2/world/time").json()["world_time"] == 90
    c.post(f"/api/v2/dm/saves/{saved['slot_id']}/load")
    assert c.get("/api/v2/world/time").json()["world_time"] == 30

    # Intervention disrupts operation
    iv = c.post("/api/v2/world/factions/F1/intervene", json={"standing_delta": -1, "disrupt_operation": True})
    assert iv.status_code == 200
    assert iv.json()["faction"]["operations"][0]["status"] == "disrupted"
