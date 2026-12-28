"""Isolated acceptance tests for P9 Emergent World Integration (DND-057–059)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.database import Base
from core.governance.integration import run_showcase_branch
from core.governance.jurisdiction import CreativeJurisdictionGuard


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


def test_dnd057_creative_jurisdiction_lifecycle_and_supersession(db):
    guard = CreativeJurisdictionGuard()
    ok, msg, rec = guard.materialize(db, "c", "w", entity_id="loc_pier", new_facts={"material": "basalt"}, target_tier="partially_established")
    assert ok and msg == "materialized_new"

    # Partial tier fills genuine gaps, rejects contradictions
    bad, bmsg, _ = guard.materialize(db, "c", "w", entity_id="loc_pier", new_facts={"material": "marble"})
    assert not bad and "contradicts" in bmsg
    ok2, msg2, rec2 = guard.materialize(db, "c", "w", entity_id="loc_pier", new_facts={"depth": "deep"}, target_tier="established")
    assert ok2 and msg2 == "gaps_filled"
    assert rec2.facts == {"material": "basalt", "depth": "deep"}

    # Established revisit without conflict is idempotent; conflict requires event
    ok3, msg3, _ = guard.materialize(db, "c", "w", entity_id="loc_pier", new_facts={"material": "basalt"})
    assert ok3 and msg3 == "idempotent_revisit"
    bad2, _, _ = guard.materialize(db, "c", "w", entity_id="loc_pier", new_facts={"material": "wood"})
    assert not bad2

    # Historical tier requires explicit provenance supersession
    guard.materialize(db, "c", "w", entity_id="hist_1", new_facts={"ruler": "King A"}, target_tier="historical")
    bad3, _, _ = guard.materialize(db, "c", "w", entity_id="hist_1", new_facts={"ruler": "King B"})
    assert not bad3
    from core.living_world import WorldEvent, load_living_world, save_living_world
    sim = load_living_world(db, "c", "w")
    sim.resolved_events.append(WorldEvent(event_id="WEV-CORR-1", title="Archival correction", status="resolved", branch_generation=0, canon_effect={"action":"supersede", "entity_id":"hist_1", "facts":{"ruler":"King B"}}))
    save_living_world(db, "c", "w", sim)
    ok4, _, rec4 = guard.supersede_historical(
        db, "c", "w", entity_id="hist_1", field_name="ruler", new_value="King B", reason="archival correction", provenance_event_id="WEV-CORR-1"
    )
    assert ok4 and rec4 is not None and len(rec4.supersessions) == 1


def test_dnd058_dnd059_divergent_showcase_branches_and_replayability(db):
    ally = run_showcase_branch(db, "demo", "branch-a", branch="ally_merchants")
    ignore = run_showcase_branch(db, "demo", "branch-b", branch="ignore_quest")

    assert ally["proposals_committed"] >= 2
    assert ignore["proposals_committed"] >= 2
    assert ally["quest_status"] == "discovered"
    assert ally["player_safe_quest_count"] == 1
    assert ignore["quest_status"] == "offered"
    assert ignore["player_safe_quest_count"] == 0  # Private until discovered
    assert ignore["completed_faction_ops"] >= 1  # Winning faction completed off-screen autonomously
    assert ally["completed_faction_ops"] < ignore["completed_faction_ops"]
    assert ally["mara_player_disposition"] > ignore["mara_player_disposition"]
    assert ally["usage"]["model_calls"] >= 1
    assert ally["usage"]["estimated_cost_usd"] == 0.0  # Deterministic substitute only
    assert ignore["usage"]["estimated_cost_usd"] == 0.0
