"""Isolated tests for P12 Guided World and Character Creation (DND-068 through DND-072)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.core.catalog_db import CatalogDB
from src.core.character_creator import PlayerCharacter
from src.core.database import Base
from src.core.fantasy_constraints import get_genre_template
from src.core.world_aware_hero import (
    build_random_hero,
    get_world_hero_options,
    validate_hero_for_world,
)
from src.core.world_creation_draft import (
    MAX_LORE_BYTES,
    compile_approved_draft,
    create_draft,
    derive_next_questions,
    import_lore_markdown,
    load_draft,
    save_draft,
    update_decision,
)
from src.core.world_genesis import run_staged_genesis


def _make_session(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'p12_state.db'}", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def test_p12_draft_lifecycle_and_hidden_separation(tmp_path: Path) -> None:
    """DND-068: independent versioned draft, standard/custom/unknown/random branches, public vs author preview."""
    db = _make_session(tmp_path)
    try:
        draft = create_draft(
            campaign_id="camp_p12",
            genre_template_id="gothic",
            branch_mode="custom",
            concept="A misty cliffside abbey watching an old sea lane",
            seed=101,
        )
        assert draft.public_summary()["can_compile"] is False
        assert "biome" in draft.public_summary()["unresolved_keys"]

        # Add a hidden decision — must NOT appear in public_summary
        draft = update_decision(
            draft,
            "secret_cult",
            value="Abbot keeps a drowned bell",
            status="hidden",
            origin="author",
        )
        save_draft(db, "camp_p12", draft, commit=True)
        loaded = load_draft(db, "camp_p12", draft.draft_id)
        assert loaded is not None
        assert loaded.revision == 2
        pub = loaded.public_summary()
        assert "secret_cult" not in pub["decisions"]
        assert pub["hidden_secret_count"] == 1
        auth = loaded.author_preview()
        assert "secret_cult" in auth["hidden_decisions"]

        # Unknown fantasy variant stays clearly tagged
        unknown = create_draft(campaign_id="camp_p12", genre_template_id="clockwork_folk_fantasy")
        assert unknown.branch_mode == "unknown_variant"

        # Random branch yields ready-to-compile draft with zero model calls
        rand_draft = create_draft(campaign_id="camp_p12", genre_template_id="exploration", branch_mode="random", seed=7)
        assert rand_draft.public_summary()["can_compile"] is True
    finally:
        db.close()


def test_p12_catalog_driven_questions_and_lore_import(tmp_path: Path) -> None:
    """DND-069 & DND-070: adaptive question selection omits answered/excluded; lore parsed as data with conflict report."""
    cat = CatalogDB(db_path=tmp_path / "cat.db")
    cat.seed_curated_fantasy_vocabulary()

    draft = create_draft(
        campaign_id="camp_p12",
        genre_template_id="dark",
        branch_mode="custom",
        concept="A cold low-magic valley",
    )
    draft.constraints = draft.constraints.model_copy(
        update={"magic_level": "none", "allowed_magic_traditions": [], "excluded_categories": ["magic_traditions"]}
    )
    draft = update_decision(draft, "biome", value="Fogbound Moor", status="defined", origin="player")

    qs = derive_next_questions(draft, catalog_db=cat)
    keys = {q["key"] for q in qs}
    assert "biome" not in keys  # already answered
    assert "magic_tradition" not in keys  # excluded category
    assert "settlement" in keys
    settlement_q = next(q for q in qs if q["key"] == "settlement")
    assert len(settlement_q["examples"]) > 0

    lore = """
    # Geography
    - Steep shale cliffs above the bay.
    # Magic
    - Rumors speak of a wizard tower hidden inland.
    """
    res = import_lore_markdown(draft, lore)
    assert res["fact_count"] == 2
    assert res["coverage"]["has_biome"] is True
    assert res["coverage"]["has_magic"] is True
    assert len(res["conflicts"]) == 1  # magic mention conflicts with magic_level='none'

    with pytest.raises(ValueError):
        import_lore_markdown(draft, "x" * (MAX_LORE_BYTES + 10))


def test_p12_atomic_draft_compile_hash_guard(tmp_path: Path) -> None:
    """DND-071: compile binds to exact draft hash; stale hash or unresolved decisions fail cleanly."""
    db = _make_session(tmp_path)
    try:
        draft = create_draft(campaign_id="camp_p12", genre_template_id="heroic", branch_mode="random", seed=33)
        with pytest.raises(ValueError, match="hash mismatch"):
            compile_approved_draft(db, draft, expected_draft_hash="bad_hash")
        out = compile_approved_draft(db, draft, expected_draft_hash=draft.draft_hash(), target_world_id="p12_heroic")
        assert out["revision"] >= 1
        assert out["live_calls_used"] == 0
    finally:
        db.close()


def test_p12_world_aware_hero_validation() -> None:
    """DND-072: hero creation constrained to world species, magic, and provenanced gear."""
    constraints = get_genre_template("dark").model_copy(
        update={
            "magic_level": "none",
            "allowed_magic_traditions": [],
            "excluded_categories": ["magic"],
            "allowed_species_tags": ["human", "dwarf"],
        }
    )
    bp, _ = run_staged_genesis(concept="No-magic iron borderlands", seed=77, constraints=constraints)
    opts = get_world_hero_options(bp)
    assert opts["magic_allowed"] is False
    assert set(opts["allowed_species"]) == {"human", "dwarf"}

    # Random hero is guaranteed valid
    hero = build_random_hero(bp, seed=77, name="Mara Flint")
    res = validate_hero_for_world(hero, bp)
    assert res["valid"] is True
    assert res["hero_id"].startswith("HERO-")

    # Invalid hero (disallowed species + spell + unexplained gear) rejected
    bad = PlayerCharacter(
        name="Bad Hero",
        race="dragonborn",
        character_class="Mage",
        equipment=["Plasma Rifle"],
        spells=["Fireball"],
    )
    bad_res = validate_hero_for_world(bad, bp)
    assert bad_res["valid"] is False
    assert len(bad_res["errors"]) == 4
