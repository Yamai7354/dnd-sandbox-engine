"""Isolated tests for P11 Fantasy Content and Genesis (DND-063 through DND-067)."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.core.catalog_db import CURATED_FANTASY_VOCABULARY, CatalogDB, QUESTION_TAXONOMY
from src.core.database import Base
from src.core.fantasy_constraints import (
    GENRE_TEMPLATES,
    get_genre_template,
    migrate_world_laws_to_constraints,
    validate_world_constraints,
)
from src.core.governance.gateway import MAX_RECEIPTS, ProposalReceipt, load_receipts, save_receipts
from src.core.template_inheritance import (
    create_local_template,
    instantiate_template,
    list_personal_library,
    load_world_templates,
    promote_to_personal_library,
    save_content_instance,
    save_world_template,
    specialize_catalog_template,
)
from src.core.world_blueprint import WorldLaws
from src.core.world_compiler import compile_blueprint_to_session
from src.core.world_genesis import run_staged_genesis


def _make_session(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test_state.db'}", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def test_p11_receipt_retention_bounded(tmp_path: Path) -> None:
    """DND-063: receipt storage stays bounded at MAX_RECEIPTS while keeping newest entries."""
    db = _make_session(tmp_path)
    try:
        many: dict[str, ProposalReceipt] = {}
        for i in range(MAX_RECEIPTS + 50):
            pid = f"P-{i:04d}"
            many[pid] = ProposalReceipt(
                proposal_id=pid,
                payload_hash=f"h{i}",
                campaign_id="camp",
                world_id="world",
                branch_generation=0,
                agent_id="a1",
                role="quest",
                command="update_quest",
                target_id="t1",
                expected_revision=0,
                committed_revision=i,
                status="committed",
                ts=1000 + i,
            )
        save_receipts(db, "camp", "world", many, commit=True)
        loaded = load_receipts(db, "camp", "world")
        assert len(loaded) == MAX_RECEIPTS
        assert f"P-{MAX_RECEIPTS + 49:04d}" in loaded
        assert "P-0000" not in loaded
    finally:
        db.close()


def test_p11_catalog_migration_copy_taxonomy_and_privacy(tmp_path: Path) -> None:
    """DND-064: non-destructive v1->v2 migration on a copy, curated types, taxonomy, no auto-promotion."""
    # Create a legacy v1 schema DB copy (or copy live catalog.db if present)
    copy_db = tmp_path / "catalog_copy.db"
    live_catalog = Path("data/catalog.db")
    if live_catalog.exists():
        shutil.copy2(live_catalog, copy_db)
        conn = sqlite3.connect(str(copy_db))
        baseline_count = int(conn.execute("SELECT COUNT(*) FROM catalog_entries").fetchone()[0])
        conn.close()
    else:
        baseline_count = 0

    cat = CatalogDB(db_path=copy_db)
    assert cat.schema_version() == 2
    existing_curated = sum(cat.get(item["catalog_id"]) is not None for item in CURATED_FANTASY_VOCABULARY)
    added = cat.seed_curated_fantasy_vocabulary()
    assert added == len(CURATED_FANTASY_VOCABULARY)
    stats = cat.stats()
    assert stats["total"] == baseline_count + len(CURATED_FANTASY_VOCABULARY) - existing_curated

    # Question taxonomy covers core + new types
    tax = cat.get_question_taxonomy(["Biome", "Monster", "Recipe", "MagicTradition"])
    assert set(tax.keys()) == {"Biome", "Monster", "Recipe", "MagicTradition"}
    assert tax["Biome"]["required_for_world"] is True
    assert "habitat" in QUESTION_TAXONOMY["Monster"]["applicable_questions"]

    # Tag & exclusion filtering
    coastal = cat.search(node_type="Material", tags=["coastal"])
    assert any(c["label"] == "Salt-Cured Timber" for c in coastal)
    no_materials = cat.search(exclude_categories=["materials"], tags=["coastal"])
    assert all(r["category"] != "materials" for r in no_materials)

    # Private/local entries are NOT auto-promoted to shared catalog
    inserted = cat.upsert_entries(
        [{"catalog_id": "priv:secret_blade", "node_type": "Weapon", "label": "Secret Blade", "visibility": "world_local"}]
    )
    assert inserted == 0
    assert cat.get("priv:secret_blade") is None


def test_p11_template_inheritance_isolation_and_snapshot(tmp_path: Path) -> None:
    """DND-065: pinned snapshots survive catalog edits; same-name worlds & instances stay isolated."""
    cat = CatalogDB(db_path=tmp_path / "cat.db")
    cat.upsert_entries(
        [
            {
                "catalog_id": "cat:weapon:spear",
                "node_type": "Weapon",
                "category": "weapons",
                "label": "Ashwood Spear",
                "properties": {"damage_dice": "1d6", "base_price": 20},
                "template_version": 1,
            }
        ]
    )
    tpl_a = specialize_catalog_template(
        cat,
        "cat:weapon:spear",
        world_id="world_a",
        overrides={"base_price": 35},
    )
    tpl_b = specialize_catalog_template(
        cat,
        "cat:weapon:spear",
        world_id="world_b",
        overrides={"base_price": 15},
    )
    assert tpl_a.world_template_id != tpl_b.world_template_id
    assert tpl_a.origin_catalog_version == 1

    # Edit catalog later -> existing world snapshot must NOT change
    cat.upsert_entries(
        [
            {
                "catalog_id": "cat:weapon:spear",
                "node_type": "Weapon",
                "category": "weapons",
                "label": "Ashwood Spear",
                "properties": {"damage_dice": "1d10", "base_price": 999},
                "template_version": 2,
            }
        ]
    )
    assert tpl_a.effective_properties["damage_dice"] == "1d6"
    assert tpl_a.effective_properties["base_price"] == 35

    # Local original template & explicit personal-library consent
    db = _make_session(tmp_path)
    try:
        save_world_template(db, "camp", "world_a", tpl_a, commit=True)
        local = create_local_template(
            world_id="world_a",
            node_type="Item",
            category="items",
            label="Harbor Signet",
            properties={"rarity": "unique"},
        )
        save_world_template(db, "camp", "world_a", local, commit=True)
        inst1 = instantiate_template(tpl_a, instance_suffix="1", owner_id="hero")
        inst2 = instantiate_template(tpl_a, instance_suffix="2", owner_id="npc_1")
        assert inst1.instance_id != inst2.instance_id
        save_content_instance(db, "camp", "world_a", inst1, commit=True)
        save_content_instance(db, "camp", "world_a", inst2, commit=True)

        with pytest.raises(PermissionError):
            promote_to_personal_library(db, "camp", "world_a", local.world_template_id, explicit_consent=False)
        promoted = promote_to_personal_library(db, "camp", "world_a", local.world_template_id, explicit_consent=True)
        assert promoted.visibility == "personal_library"
        assert len(list_personal_library(db, "camp")) == 1
        # world_b remains isolated
        assert load_world_templates(db, "camp", "world_b") == {}
    finally:
        db.close()


def test_p11_fantasy_constraints_and_unsupported_mechanics() -> None:
    """DND-066: inspectable genre templates, conflict checks, unsupported mechanics flagged, migration."""
    assert set(GENRE_TEMPLATES.keys()) == {"heroic", "dark", "gothic", "war", "intrigue", "exploration"}
    gothic = get_genre_template("gothic")
    assert validate_world_constraints(gothic)["valid"] is True

    # Conflict: magic_level='none' with allowed magic traditions
    bad = gothic.model_copy(update={"magic_level": "none"})
    res = validate_world_constraints(bad)
    assert res["valid"] is False
    assert any("magic_level is 'none'" in e for e in res["errors"])

    # Unsupported non-fantasy request flagged clearly
    res_unsup = validate_world_constraints(
        get_genre_template("heroic"),
        requested_text="Include starship combat and cyberware implants.",
    )
    assert res_unsup["valid"] is False
    reqs = {u["requested"] for u in res_unsup["unsupported"]}
    assert "starship" in reqs and "cyberware" in reqs

    # Legacy migration preserves Stoneglass-like laws
    migrated = migrate_world_laws_to_constraints(WorldLaws(genre="fantasy", magic_level="low", tech_level="medieval"))
    assert validate_world_constraints(migrated)["valid"] is True


def test_p11_genesis_with_constraints_and_catalog_determinism(tmp_path: Path) -> None:
    """DND-067: deterministic Genesis from seed + constraints + pinned catalog snapshot; atomic compile."""
    cat = CatalogDB(db_path=tmp_path / "cat.db")
    cat.seed_curated_fantasy_vocabulary()
    cat.upsert_entries(
        [
            {"catalog_id": "cat:wep:1", "node_type": "Weapon", "category": "weapons", "label": "Mariner's Billhook", "genre": "fantasy"},
            {"catalog_id": "cat:mon:1", "node_type": "Monster", "category": "monsters", "label": "Salt Kelpie", "genre": "fantasy"},
        ]
    )
    constraints = get_genre_template("dark")
    bp1, _ = run_staged_genesis(
        concept="A grim coastal border march facing fog and scarce iron",
        seed=404,
        constraints=constraints,
        catalog_db=cat,
    )
    bp2, _ = run_staged_genesis(
        concept="A grim coastal border march facing fog and scarce iron",
        seed=404,
        constraints=constraints,
        catalog_db=cat,
    )
    assert bp1.model_dump() == bp2.model_dump()
    assert bp1.metadata["catalog_version"] == 2
    assert len(bp1.metadata.get("pinned_catalog_refs", [])) == 2

    # Compile atomically into isolated session
    db = _make_session(tmp_path)
    try:
        out = compile_blueprint_to_session(db, bp1, campaign_id="p11_test", world_id="grim_coast")
        assert out["revision"] >= 1
        assert out["live_calls_used"] == 0
    finally:
        db.close()
