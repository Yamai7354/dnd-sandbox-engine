"""Isolated tests for P13 Intelligent Living World (DND-073–077) & P14 Authoring/Switches (DND-078–080)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.core.authoring_modes import (
    authorize_content_proposal,
    deterministic_materialization_id,
    list_canon_amendments,
    make_author_grant,
    make_player_grant,
    record_canon_amendment,
    verify_source_event_exists,
)
from src.core.database import Base
from src.core.ecology import (
    CraftingRecipe,
    PopulationState,
    SpeciesEcology,
    apply_scarcity_tick,
    attempt_population_spawn,
    craft_item_checked,
    resolve_creature_behavior,
)
from src.core.governance.switches import GovernanceSwitches
from src.core.living_world import WorldEvent, load_living_world, save_living_world
from src.core.switch_manifest import compute_switch_hash, get_switch_manifest, validate_switch_update


def _make_session(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'p13_p14.db'}", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def test_p13_ecology_capacity_scarcity_and_behavior() -> None:
    """DND-073 & DND-074: bounded populations, scarcity decline, non-hostile creature policies."""
    eco = SpeciesEcology(
        species_id="spec:brinecrawler",
        name="Brinecrawler",
        habitat_location_ids=["loc:tidewatch_pier"],
        diet="scavenger",
        temperament="territorial",
        cognition_kind="animal",
        min_population=0,
        max_population=2,
        harvestable_materials=["cat:material:chitin_plate"],
    )
    pop = PopulationState(species_id=eco.species_id, location_id="loc:tidewatch_pier", current_count=1, food_level=2, active_actor_ids=["cr:1"])

    # Invalid habitat refused
    bad_pop = PopulationState(species_id=eco.species_id, location_id="loc:highland", current_count=0, food_level=5)
    assert attempt_population_spawn(eco, bad_pop, "cr:x") == (False, "invalid_habitat")

    # Valid spawn up to capacity, then blocked
    assert attempt_population_spawn(eco, pop, "cr:2") == (True, "spawned")
    assert attempt_population_spawn(eco, pop, "cr:3") == (False, "at_carrying_capacity")

    # Scarcity reduces population deterministically
    res = apply_scarcity_tick(eco, pop, food_delta=-5)
    assert res["outcome"] == "declined_scarcity"
    assert pop.current_count == 1

    # Non-mandatory attack: low HP flees, distracted forages, calm territorial defends
    assert resolve_creature_behavior(eco, hp_ratio=0.2, hunger=0.2, intruder_present=True, intruder_hostile=True) == "flee"
    assert resolve_creature_behavior(eco, hp_ratio=0.9, hunger=0.8, intruder_present=True, intruder_hostile=False, distracted_by_food=True) == "forage"
    assert resolve_creature_behavior(eco, hp_ratio=0.9, hunger=0.2, intruder_present=True, intruder_hostile=False) == "defend"


def test_p13_crafting_validation_and_provenance() -> None:
    """DND-076: crafting requires known recipe, tool, and finite materials."""
    recipe = CraftingRecipe(
        recipe_id="cat:recipe:chitin_buckler",
        name="Chitin-Reinforced Guard",
        required_materials={"cat:material:chitin_plate": 2, "cat:material:salt_timber": 1},
        required_tool="smith_hammer",
        output_item_name="Chitin Buckler",
        output_category="armor",
        output_value_gold=42,
    )
    assert craft_item_checked(recipe, known_recipes=set(), inventory_materials={}, owned_tools=set())["reason"] == "recipe_not_known"
    assert craft_item_checked(recipe, known_recipes={recipe.recipe_id}, inventory_materials={}, owned_tools=set())["reason"] == "missing_tool:smith_hammer"
    assert craft_item_checked(recipe, known_recipes={recipe.recipe_id}, inventory_materials={"cat:material:chitin_plate": 1}, owned_tools={"smith_hammer"})["reason"] == "insufficient_material:cat:material:chitin_plate"

    ok = craft_item_checked(
        recipe,
        known_recipes={recipe.recipe_id},
        inventory_materials={"cat:material:chitin_plate": 3, "cat:material:salt_timber": 1},
        owned_tools={"smith_hammer"},
    )
    assert ok["ok"] is True
    assert ok["remaining_materials"] == {"cat:material:chitin_plate": 1}
    assert ok["output_item"]["provenance"] == f"crafted:{recipe.recipe_id}"


def test_p14_authoring_modes_and_source_event_verification(tmp_path: Path) -> None:
    """DND-078 & DND-079: player cannot impersonate author; arbitrary event IDs rejected."""
    player = make_player_grant("camp", "world", 0)
    author = make_author_grant("camp", "world", 0)
    assert authorize_content_proposal(player, action="create_content")[0] is False
    assert authorize_content_proposal(player, action="amend_rule")[0] is False
    assert authorize_content_proposal(author, action="create_content")[0] is True

    db = _make_session(tmp_path)
    try:
        # Arbitrary nonempty event ID must be rejected
        ok, reason = verify_source_event_exists(db, campaign_id="camp", world_id="world", branch_generation=0, source_event_id="FAKE-123")
        assert ok is False and "not_found" in reason

        sim = load_living_world(db, "camp", "world")
        sim.resolved_events.append(WorldEvent(event_id="EV-REAL-001", kind="player_action", title="Found pier ledger", summary="Found pier ledger"))
        save_living_world(db, "camp", "world", sim, commit=True)

        ok2, _ = verify_source_event_exists(db, campaign_id="camp", world_id="world", branch_generation=0, source_event_id="EV-REAL-001")
        assert ok2 is True

        # Deterministic materialization ID
        mid1 = deterministic_materialization_id("world", "EV-REAL-001", "NPC", "Old Bram")
        mid2 = deterministic_materialization_id("world", "EV-REAL-001", "NPC", "old bram")
        assert mid1 == mid2

        # Historical amendment requires author grant
        with pytest.raises(PermissionError):
            record_canon_amendment(db, player, target_id="loc:pier", summary="Change tide", reason="test")
        amd = record_canon_amendment(db, author, target_id="loc:pier", summary="Beacon lit after repair", reason="player_choice")
        assert amd["amendment_id"] == "AMD-0001"
        assert len(list_canon_amendments(db, "camp", "world")) == 1
    finally:
        db.close()


def test_p14_switch_manifest_and_guardrails() -> None:
    """DND-080: invariant protection, stale hash rejection, manifest truthfulness."""
    sw = GovernanceSwitches()
    manifest = get_switch_manifest(sw)
    assert manifest["shadow_commits_allowed"] is False
    assert manifest["msr_dependency"] is False
    assert "player_privacy" in manifest["non_disableable"]

    # Attempting to disable non-disableable invariant rejected
    ok, reason, _ = validate_switch_update(sw, {"player_privacy": False})
    assert ok is False and "cannot_disable_invariant" in reason

    # Stale hash rejected
    ok_stale, reason_stale, _ = validate_switch_update(sw, {}, expected_hash="deadbeef")
    assert ok_stale is False and "stale_switch_hash" in reason_stale

    # Valid update with matching hash passes
    h = compute_switch_hash(sw)
    ok_good, _, _ = validate_switch_update(sw, {}, expected_hash=h)
    assert ok_good is True
