"""Isolated acceptance tests for P5 World Emergence (DND-031 through DND-038)."""

from __future__ import annotations

from core.living_world import NPCActor, WorldEvent, WorldSimulationState, FactionState
from core.world_emergence import (
    BeliefStore,
    EntityLifecycleLog,
    MaterializationManifest,
    SubjectiveClaim,
    assign_simulation_tiers,
    derive_opportunities_from_state,
    materialize_location_detail,
    propagate_claim,
    simulate_preplay_history,
)
from core.world_genesis import run_staged_genesis


def test_dnd031_preplay_history_determinism_and_divergence():
    bp, _ = run_staged_genesis(concept="Orbital salvage station", seed=401)
    h1 = simulate_preplay_history(bp, epochs=4)
    h2 = simulate_preplay_history(bp, epochs=4)
    assert h1.model_dump() == h2.model_dump()
    assert len(h1.events) == 4
    # Different history seed diverges cleanly
    h3 = simulate_preplay_history(bp, epochs=4, seed=999)
    assert h3.events[0].event_id != h1.events[0].event_id


def test_dnd032_materialization_is_idempotent_and_preserves_history():
    bp, _ = run_staged_genesis(concept="1920s noir harbor city", seed=502)
    target = next(l for l in bp.locations if not l.is_materialized)
    manifest = MaterializationManifest()

    d1 = materialize_location_detail(bp, manifest, target.location_id)
    d2 = materialize_location_detail(bp, manifest, target.location_id)
    assert d1.model_dump() == d2.model_dump()
    assert target.location_id in manifest.entries
    assert target.is_materialized is True


def test_dnd033_entity_lifecycle_transfer_and_retirement():
    log = EntityLifecycleLog()
    assert log.transfer("INS-1", to_owner="player", revision=1, event_id="EVT-T1") is True
    # Duplicate event_id does not duplicate transfer
    assert log.transfer("INS-1", to_owner="player", revision=1, event_id="EVT-T1") is False
    assert log.owners["INS-1"] == "player"

    assert log.retire("INS-1", reason="shattered", revision=2) is True
    assert log.is_active("INS-1") is False
    # Cannot transfer retired item, but history remains inspectable
    assert log.transfer("INS-1", to_owner="merchant", revision=3) is False
    assert len(log.history_for("INS-1")) == 2


def test_dnd034_035_subjective_beliefs_revision_and_propagation():
    store = BeliefStore()
    c1 = SubjectiveClaim(owner_actor_id="A1", subject_id="vault", statement="The vault is intact", source_kind="direct", confidence=0.95)
    assert store.record_claim(c1) is True

    # Actor A2 cannot receive claim without contact
    assert propagate_claim(store, claim_id=c1.claim_id, from_actor_id="A1", to_actor_id="A2", connected=False) is None
    assert store.active_claims_for("A2") == []

    # Connected contact transmits hearsay with reduced trust confidence & deduplication
    rec = propagate_claim(store, claim_id=c1.claim_id, from_actor_id="A1", to_actor_id="A2", connected=True, trust=0.6, distort=True)
    assert rec is not None
    assert rec.source_kind == "hearsay"
    assert rec.statement.startswith("Rumor:")
    assert propagate_claim(store, claim_id=c1.claim_id, from_actor_id="A1", to_actor_id="A2", connected=True, trust=0.6, distort=True) is None

    # A1 revises belief while A2 keeps its older hearsay belief (disagreement preserved!)
    rev = store.revise_claim(owner_actor_id="A1", old_claim_id=c1.claim_id, new_statement="The vault was forced open", source_kind="direct")
    assert rev is not None
    assert [x.statement for x in store.active_claims_for("A1")] == ["The vault was forced open"]
    assert store.active_claims_for("A2")[0].statement.startswith("Rumor:")

    # Legacy string migration marks unknown provenance
    assert store.migrate_legacy_strings("A3", ["Old rumor"]) == 1
    assert store.active_claims_for("A3")[0].source_kind == "legacy"


def test_dnd036_037_adaptive_tiers_and_emergent_opportunities():
    actors = [
        NPCActor(npc_id="N1", name="Local", location="Hub"),
        NPCActor(npc_id="N2", name="Far1", location="Rim"),
        NPCActor(npc_id="N3", name="Far2", location="Rim"),
        NPCActor(npc_id="N4", name="Gone", location="Rim", status="departed"),
    ]
    tiers = assign_simulation_tiers(actors, player_location="Hub", max_active=2)
    assert tiers["N1"] == "prominent"
    assert tiers["N4"] == "dormant"
    assert "background" in tiers.values()

    lw = WorldSimulationState(
        rng_seed=9,
        faction_states=[FactionState(faction_id="F1", name="Guild", resources=1)],
        resolved_events=[WorldEvent(event_id="E1", kind="faction_action", title="Pier sealed", detail="Gates locked.", location="Hub", status="resolved", discoverable=True)],
    )
    opps = derive_opportunities_from_state(lw, BeliefStore(), current_location="Hub")
    assert any("Supply Run" in o.title for o in opps)
    assert any("Pier sealed" in o.title for o in opps)


def test_dnd038_end_to_end_two_genres_emergence_api(isolated_client):
    c = isolated_client

    # Genre 1: Sci-Fi station
    g1 = c.post(
        "/api/v2/genesis/run",
        json={"concept": "Orbital salvage station", "seed": 808, "campaign_id": "em-scifi", "world_id": "scifi-1", "compile": True, "activate": True},
    )
    assert g1.status_code == 200
    assert g1.json()["live_calls_used"] == 0
    hist = c.post("/api/v2/emergence/history", json={"epochs": 3})
    assert hist.status_code == 200
    assert len(hist.json()["events"]) == 3

    # Materialize unmaterialized location idempotently
    bp = c.get("/api/v2/genesis/blueprint?include_private=true").json()["blueprint"]
    unmat = next(l["location_id"] for l in bp["locations"] if not l["is_materialized"])
    m1 = c.post("/api/v2/emergence/materialize", json={"location_id": unmat}).json()
    m2 = c.post("/api/v2/emergence/materialize", json={"location_id": unmat}).json()
    assert m1 == m2

    # Genre 2: Noir mystery
    g2 = c.post(
        "/api/v2/genesis/run",
        json={"concept": "1920s noir detective mystery", "seed": 909, "campaign_id": "em-noir", "world_id": "noir-1", "compile": True, "activate": True},
    )
    assert g2.status_code == 200
    assert g2.json()["summary"]["genre"] == "mystery"
    assert g2.json()["summary"]["use_srd_catalog"] is False
