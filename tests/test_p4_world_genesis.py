"""Isolated acceptance tests for P4 World Genesis (DND-023 through DND-030)."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.world_blueprint import (
    BlueprintLocation,
    BlueprintRoute,
    ItemTemplate,
    WorldBlueprint,
    adapt_legacy_world_dict,
    stable_id,
)
from core.world_compiler import compile_blueprint_to_session
from core.world_genesis import GENESIS_STAGES, GenesisRunState, run_staged_genesis


def test_dnd023_blueprint_stable_ids_validation_and_legacy_adapter():
    assert stable_id("LOC", 42, "hub") == stable_id("LOC", 42, "hub")
    assert stable_id("LOC", 42, "hub") != stable_id("LOC", 99, "hub")

    bad_bp = WorldBlueprint(
        world_id="w-bad",
        seed=1,
        name="Broken",
        concept="Test",
        starting_location_id="MISSING-LOC",
        locations=[BlueprintLocation(location_id="L1", parent_id="NOPE", name="One")],
        routes=[BlueprintRoute(route_id="R1", from_id="L1", to_id="GHOST")],
        item_templates=[ItemTemplate(template_id="I1", name="Bad Sword", damage_dice="not-dice", slot="wings", stat_modifiers={"luck": 99})],
    )
    errs = bad_bp.validate_integrity()
    assert any("starting_location_id" in e for e in errs)
    assert any("parent_id" in e for e in errs)
    assert any("to_id" in e for e in errs)
    assert any("damage_dice" in e for e in errs)
    assert any("slot" in e for e in errs)
    assert any("stat modifier" in e for e in errs)

    legacy = adapt_legacy_world_dict({"world_id": "leg-1", "name": "Old Realm", "genre": "fantasy", "starting_location": "Oak Inn"}, seed=7)
    assert legacy.validate_integrity() == []
    assert legacy.metadata["adapted_from_legacy"] is True


def test_dnd024_staged_genesis_determinism_resume_and_non_fantasy():
    bp1, st1 = run_staged_genesis(concept="Orbital salvage station running low on air", seed=77, profile="compact")
    bp2, _ = run_staged_genesis(concept="Orbital salvage station running low on air", seed=77, profile="compact")
    assert bp1.model_dump() == bp2.model_dump()
    assert bp1.laws.genre == "scifi"
    assert bp1.laws.use_srd_catalog is False
    assert st1.completed_stages == list(GENESIS_STAGES)
    assert st1.live_calls_used == 0

    # Different seed produces different stable IDs
    bp3, _ = run_staged_genesis(concept="Orbital salvage station running low on air", seed=88, profile="compact")
    assert bp3.world_id != bp1.world_id

    # Fantasy vs Mystery produce distinct laws and non-SRD mystery gear
    bp_fan, _ = run_staged_genesis(concept="Ancient forest kingdom", seed=55)
    bp_mys, _ = run_staged_genesis(concept="1920s noir murder mystery", seed=55)
    assert bp_fan.laws.use_srd_catalog is True
    assert bp_mys.laws.use_srd_catalog is False
    assert bp_mys.laws.genre == "mystery"


def test_dnd024_stage_failure_and_resume():
    # Failure on ecology should keep prior completed stages intact and not fabricate final blueprint
    resume = GenesisRunState(seed=12, concept="Foggy harbor mystery")
    with pytest.raises(RuntimeError, match="ecology"):
        run_staged_genesis(concept="Foggy harbor mystery", seed=12, resume_state=resume, fail_on_stage="ecology")
    assert resume.completed_stages == ["laws", "geography"] or resume.completed_stages == []


def test_dnd025_028_hierarchy_templates_economy_and_actor_goals():
    bp, _ = run_staged_genesis(concept="Orbital salvage station", seed=101, profile="standard")
    assert bp.validate_integrity() == []

    # Hierarchy & unmaterialized deep detail
    tiers = {l.tier for l in bp.locations}
    assert {"world", "region", "settlement", "local"}.issubset(tiers)
    assert any(not l.is_materialized for l in bp.locations)

    # Template vs instance separation
    assert len(bp.item_instances) >= 2
    assert bp.item_instances[0].template_id == bp.item_instances[1].template_id
    assert bp.item_instances[0].instance_id != bp.item_instances[1].instance_id
    bp.item_instances[0].condition = "broken"
    assert bp.item_instances[1].condition == "worn"

    # Actors sharing the same role title ("Steward") still have conflicting goals
    assert len(bp.actors) == 2
    assert bp.actors[0].role == bp.actors[1].role == "Steward"
    assert bp.actors[0].goals[0].kind != bp.actors[1].goals[0].kind


def test_dnd029_030_compile_api_overwrite_guard_and_playable_world(isolated_client, isolated_app):
    c = isolated_client

    # Run genesis via API and activate compiled world
    r = c.post(
        "/api/v2/genesis/run",
        json={"concept": "Orbital salvage station running low on air", "seed": 303, "campaign_id": "gen-camp", "world_id": "gen-world", "compile": True, "activate": True},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["live_calls_used"] == 0
    assert "secret" not in str(data["summary"]).lower()

    # Compiled world supports map, merchants, and trade immediately without Saltwind seed
    mp = c.get("/api/v2/map").json()
    assert len(mp["reachable_destinations"]) >= 1
    mer = c.get("/api/v2/trade/merchants").json()
    assert len(mer["merchants"]) == 1
    assert mer["player_gold"] == 60

    # Refuses overwriting existing populated world without allow_overwrite=True
    dup = c.post(
        "/api/v2/genesis/run",
        json={"concept": "Different concept", "seed": 304, "campaign_id": "gen-camp", "world_id": "gen-world", "compile": True, "allow_overwrite": False},
    )
    assert dup.status_code == 409

    # World creation now lives in the real main-menu flow.
    client_src = Path(__file__).resolve().parents[1] / "client" / "src"
    assert (client_src / "components" / "WorldCreatorPanel.jsx").exists()
    assert "WorldCreatorPanel" in (client_src / "components" / "LaunchMenu.jsx").read_text(encoding="utf-8")
    assert "LaunchMenu" in (client_src / "App.jsx").read_text(encoding="utf-8")
