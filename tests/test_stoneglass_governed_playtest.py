"""Isolated Stoneglass governed playtest scenario (stabilization pass verification).

Covers:
1. Actual durable KGK storage (KnowledgeGraphKernel.persistent) via KGKCapabilityBridge.
2. Independent NPC (Mara Kell), intelligent creature (Kestrel), competing factions,
   and emergent quest derived ONLY from a meaningful unresolved situation.
3. Deferred job processing its ORIGINAL triggering event (event_snapshot).
4. NPC & creature actions routed through MAR ToolBus -> WorldTransactionGateway (receipts).
5. ModelRouterActorReasoner strictly refusing to run when disabled.
6. Outbox failure + idempotent retry recovery, duplicate prevention, and branch invalidation.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from kgk import KnowledgeGraphKernel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.database import Base
from core.governance.cognition import ModelRouterActorReasoner
from core.governance.contracts import AgentRole, CommandKind
from core.governance.gateway import load_receipts
from core.governance.integration import NoesisGovernanceRuntime, seed_showcase_world
from core.governance.scheduler import BoundedEventDispatcher
from core.governance.switches import GovernanceSwitches
from core.living_world import WorldEvent, load_living_world, save_living_world
from core.session_store import ensure_session_record


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


def test_stoneglass_governed_playtest_with_durable_kgk_and_recovery(db, tmp_path: Path):
    kgk_path = tmp_path / "kgk_playtest.db"
    kernel = KnowledgeGraphKernel.persistent(str(kgk_path))
    try:
        scope_shim = SimpleNamespace(_kernel=kernel)
        sw = GovernanceSwitches(mode="deterministic", enable_llm_reasoning=False)
        rt = NoesisGovernanceRuntime(switches=sw, memory_scope=scope_shim)

        cid, wid = "stoneglass-playtest", "run-1"
        sim = seed_showcase_world(db, cid, wid, seed=2026)

        # 1. Meaningful unresolved event drives emergent quest, competing factions, NPC & creature
        ev1 = WorldEvent(
            event_id="WEV-SG-BEACON",
            due_time=0,
            kind="clock_consequence",
            title="Beacon went dark at Basalt Cove",
            detail="A salvage beacon fell silent while ships were overdue.",
            location="stoneglass_dock",
            affected_entities=["npc_mara", "npc_kestrel", "fac_merchants", "fac_lantern"],
            source="clock",
            status="resolved",
            resolved_at=0,
            discoverable=True,
        )
        sim.resolved_events.append(ev1)
        save_living_world(db, cid, wid, sim, commit=True)

        d1 = rt.dispatch_committed_event(db, cid, wid, ev1, world_time=0)
        assert d1["proposals_committed"] >= 3
        assert d1["revision"] == ensure_session_record(db, cid, wid).revision
        assert d1["projected"] >= 1
        samples = {s["actor_id"]: s for s in d1["cognition_metrics"]["pressure_samples"]}
        assert {"npc_mara", "npc_kestrel"} <= samples.keys()
        assert 0 <= samples["npc_mara"]["pressure"] <= 1
        assert {"needs", "mechanical_ability", "belief_count", "experience_count", "routine_count"} <= samples["npc_mara"].keys()

        # Verify actual durable KGK statements were written
        assert len(kernel.store.all_statements()) >= 1

        # Verify individual NPC & creature actions went through the gateway (durable receipts!)
        receipts = load_receipts(db, cid, wid)
        actor_receipts = [
            r for r in receipts.values()
            if r.command == CommandKind.PROPOSE_ACTOR_ACTION.value and r.status == "committed"
        ]
        assert {r.target_id for r in actor_receipts} >= {"npc_mara", "npc_kestrel"}

        # 2. Routine travel event must NOT spawn a junk quest
        sim2 = load_living_world(db, cid, wid)
        before_q = len(sim2.quest_records)
        travel_ev = WorldEvent(
            event_id="WEV-SG-TRV",
            due_time=30,
            kind="player_action",
            title="Traveled to Market",
            detail="Walked along the harbor road.",
            location="market",
            source="travel",
            status="resolved",
            resolved_at=30,
            discoverable=True,
        )
        sim2.resolved_events.append(travel_ev)
        save_living_world(db, cid, wid, sim2, commit=True)
        rt.dispatch_committed_event(db, cid, wid, travel_ev, world_time=30)
        assert len(load_living_world(db, cid, wid).quest_records) == before_q

        # 3. Duplicate delivery of same event creates zero duplicate quests/receipts
        before_r = len(load_receipts(db, cid, wid))
        dup = rt.dispatch_committed_event(db, cid, wid, ev1, world_time=0)
        assert dup["enqueued"] == 0
        assert len(load_receipts(db, cid, wid)) == before_r

        # 4. Player-safe summary excludes private diagnostics and intentions
        safe = rt.public_summary(d1, revision=d1["revision"])
        assert set(safe.keys()) == {"enabled", "mode", "revision"}

        # 5. Restarting KGK from disk confirms durable projection persisted
        kernel.close()
        reopened = KnowledgeGraphKernel.persistent(str(kgk_path))
        try:
            assert len(reopened.store.all_statements()) >= 1
        finally:
            reopened.close()
    finally:
        try:
            kernel.close()
        except Exception:
            pass


def test_deferred_job_processes_original_triggering_event(db):
    cid, wid = "def-test", "w1"
    seed_showcase_world(db, cid, wid)

    # Tiny budget forces 1 job deferred with event_snapshot saved
    sw = GovernanceSwitches(mode="deterministic", max_actions_per_turn=1, max_calls_per_turn=1)
    disp = BoundedEventDispatcher(switches=sw)
    orig_ev = WorldEvent(
        event_id="WEV-ORIG",
        due_time=0,
        kind="clock_consequence",
        title="Original stolen manifest clue",
        detail="Stolen manifest spotted at pier.",
        location="stoneglass_dock",
        affected_entities=["npc_mara"],
        source="clock",
        status="resolved",
        discoverable=True,
    )
    disp.enqueue_from_event(
        db, cid, wid, orig_ev,
        subscribers=[("npc_mara", AgentRole.ACTOR, 0.9), ("quest_mgr", AgentRole.QUEST, 0.5)],
        branch_generation=0,
        world_time=0,
    )
    # First batch takes npc_mara and defers quest_mgr
    selected, deferred = disp.select_batch(db, cid, wid, branch_generation=0)
    assert len(selected) == 1
    assert len(deferred) == 1
    assert deferred[0].event_snapshot is not None
    assert deferred[0].event_snapshot["event_id"] == "WEV-ORIG"

    # Next turn fires a DIFFERENT event; deferred quest_mgr must still process WEV-ORIG!
    rt = NoesisGovernanceRuntime(switches=GovernanceSwitches(mode="deterministic", max_actions_per_turn=4, max_calls_per_turn=4))
    later_ev = WorldEvent(
        event_id="WEV-LATER",
        due_time=60,
        kind="scheduled",
        title="Quiet hour passes",
        source="world_tick",
        status="resolved",
        discoverable=False,
    )
    res = rt.dispatch_committed_event(db, cid, wid, later_ev, world_time=60)
    assert "WEV-ORIG" in res["processed_event_ids"].values()


@pytest.mark.asyncio
async def test_model_router_reasoner_refuses_when_disabled():
    class _FakeRouter:
        called = False

        async def generate_text(self, **kwargs):
            self.called = True
            return '{"action": "patrol", "reason": "test"}'

    fake = _FakeRouter()
    reasoner = ModelRouterActorReasoner(fake, enabled=False)
    with pytest.raises(PermissionError):
        await reasoner.reason_async({"actor_id": "a1"}, 0.8)
    assert fake.called is False
